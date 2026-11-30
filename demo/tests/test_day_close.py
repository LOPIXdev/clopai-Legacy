import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo.events import Scenario, load_scenario, read_event
from demo.replay import replay
from demo.storage import replace_bytes, writer_lock


DEMO = Path(__file__).resolve().parents[1]


def event(id, at, kind="heartbeat", **fields):
    return read_event({"id": id, "at": at, "kind": kind, **fields})


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes()
            for p in directory.rglob("*") if p.is_file()}


class DayCloseTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="close-test-", dir=DEMO / "runs")
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.output = self.scratch / "karargah"

    def json_file(self, name):
        return json.loads((self.output / name).read_bytes())

    def test_walkthrough_from_odak_to_closed_heartbeat(self):
        scenario = load_scenario(DEMO / "fixtures/gunu-bitir.json")
        trace = replay(scenario, self.output)
        self.assertEqual([r["attention"] for r in trace[:3]], ["SILENT", "DEFERRED", "URGENT_OVERRIDE"])
        self.assertEqual(trace[0]["protocol"], "Odak")
        self.assertEqual(trace[2]["directive"]["recipient"], "Forcer")
        close, duplicate, heartbeat = trace[3:]
        self.assertEqual((close["policy"], close["close_result"], close["close_target"]),
                         ("GUNU_BITIR", "CLOSED", "2029-12-31"))
        self.assertEqual(close["actions"][:3], ["STATE.md", "CONTEXT_BRIDGE.md", "memory/2029-12-31.md"])
        self.assertFalse(close["notification_attempted"])
        self.assertEqual(duplicate["close_result"], "NO_ACTION")
        self.assertEqual(duplicate["actions"], [])
        self.assertEqual(duplicate["changes"], {})
        self.assertEqual(heartbeat["protocol"], "Gece modu")
        self.assertEqual(heartbeat["reports"]["Minder"], "STALE")
        self.assertFalse(heartbeat["notification_attempted"])
        self.assertEqual([r["id"] for r in self.json_file("outbox.json")], ["teslim"])
        self.assertEqual(self.json_file("trace.json"), trace)
        for name in ("STATE.md", "CONTEXT_BRIDGE.md", "memory/2029-12-31.md"):
            self.assertTrue((self.output / name).read_bytes().isascii())
        self.assertIn(b"Gun kapandi 2029-12-31", (self.output / "STATE.md").read_bytes())
        self.assertEqual((self.output / "CONTEXT_BRIDGE.md").read_bytes().count(b"Gece modu."), 5)
        self.assertIn(b"Telegram message skipped", (self.output / "memory/2029-12-31.md").read_bytes())

    def test_exact_local_slot_and_leap_month_rollover(self):
        trace = replay(Scenario([
            event("early", "2032-03-01T00:59:59Z", "auto_close"),
            event("slot", "2032-03-01T01:00:00Z", "auto_close"),
        ]), self.output)
        self.assertEqual([r["close_result"] for r in trace], ["NO_ACTION", "CLOSED"])
        self.assertEqual(trace[1]["close_target"], "2032-02-29")
        self.assertEqual(self.json_file("outbox.json"), [])
        ledger = self.json_file("state/day-close/2032-02-29.json")
        self.assertEqual(ledger["key"], "GUNU_BITIR/Europe-Istanbul/2032-02-29")
        self.assertEqual(ledger["status"], "committed")
        for name, digest in ledger["artifacts"].items():
            self.assertEqual(sha256((self.output / name).read_bytes()).hexdigest(), digest)

    def test_manual_today_and_failure_preserve_closed_files(self):
        trace = replay(load_scenario(DEMO / "fixtures/manuel-kapanis.json"), self.output)
        self.assertEqual((trace[0]["close_target"], trace[0]["delivery_status"]), ("2030-01-02", "DELIVERED"))
        failed = trace[1]
        self.assertEqual((failed["close_result"], failed["delivery_status"]), ("CLOSED", "FAILED"))
        self.assertTrue(failed["notification_attempted"])
        self.assertFalse(failed["notification_emitted"])
        self.assertEqual(failed["actions"][:3], ["STATE.md", "CONTEXT_BRIDGE.md", "memory/2030-01-03.md"])
        self.assertEqual(failed["actions"][-1], "simulated_delivery")
        self.assertEqual(trace[2]["close_result"], "NO_ACTION")
        self.assertEqual(trace[3]["protocol"], "Gece modu")
        self.assertIn(b"Gun kapandi 2030-01-03", (self.output / "STATE.md").read_bytes())
        self.assertTrue((self.output / "memory/2030-01-03.md").is_file())
        self.assertEqual(self.json_file("state/day-close/2030-01-03.json")["status"], "committed")
        self.assertEqual([r["status"] for r in self.json_file("outbox.json")], ["DELIVERED", "FAILED"])

    def test_overlapping_manual_and_auto_share_date_guard_after_reopen(self):
        scenario = Scenario([
            event("first", "2030-12-31T23:50:00+03:00", "user", text="gün bitti"),
            event("reopen", "2030-12-31T23:51:00+03:00", "user", text="Odak modu"),
            event("different-id", "2030-12-31T23:52:00+03:00", "user", text="kapat"),
            event("automatic", "2031-01-01T04:00:00+03:00", "auto_close"),
            event("automatic", "2031-01-01T04:00:00+03:00", "auto_close"),
        ])
        trace = replay(scenario, self.output)
        self.assertEqual([r["close_result"] for r in trace], ["CLOSED", None, "NO_ACTION", "NO_ACTION", "NO_ACTION"])
        self.assertEqual(trace[2]["protocol"], "Odak")
        self.assertEqual(len(list((self.output / "state/day-close").glob("*.json"))), 1)
        self.assertEqual(len(list((self.output / "memory").glob("*.md"))), 1)
        self.assertEqual([r["id"] for r in self.json_file("outbox.json")], ["first"])
        before = snapshot(self.output)
        self.assertEqual(replay(scenario, self.output, resume=True), trace)
        self.assertEqual(snapshot(self.output), before)

    def test_previous_date_cannot_overwrite_newer_closed_day(self):
        trace = replay(Scenario([
            event("today", "2031-01-01T00:05:00+03:00", "user", text="gunu bitir"),
            event("yesterday", "2031-01-01T04:00:00+03:00", "auto_close"),
        ]), self.output)
        self.assertEqual(trace[1]["close_result"], "NO_ACTION")
        self.assertEqual(trace[1]["close_target"], "2030-12-31")
        self.assertIn(b"Gun kapandi 2031-01-01", (self.output / "STATE.md").read_bytes())

    def test_delivery_publication_observes_committed_local_files(self):
        scenario = Scenario([event("ask", "2031-01-01T22:05:00+03:00", "user", text="kapat")])

        def inspect_replace(path, content):
            if path.name == "outbox.json":
                ledger = self.json_file("state/day-close/2031-01-01.json")
                self.assertEqual(ledger["status"], "committed")
                for name, digest in ledger["artifacts"].items():
                    self.assertEqual(sha256((self.output / name).read_bytes()).hexdigest(), digest)
            replace_bytes(path, content)

        with patch("demo.storage.replace_bytes", side_effect=inspect_replace):
            replay(scenario, self.output)
        self.assertEqual(self.json_file("outbox.json")[0]["status"], "DELIVERED")

    def test_interrupted_writes_resume_to_identical_artifacts(self):
        scenario = Scenario([event("ask", "2031-01-01T22:05:00+03:00", "user", text="kapat", delivery_ok=False)])
        clean = self.scratch / "clean"
        expected = replay(scenario, clean)
        for index, (filename, status) in enumerate((
            ("CONTEXT_BRIDGE.md", "pending"), ("2031-01-01.md", "pending"),
            ("outbox.json", "committed"), ("trace.json", "committed"),
        )):
            with self.subTest(filename=filename):
                target = self.scratch / f"partial-{index}"

                def interrupt(path, content):
                    if path.name == filename:
                        raise OSError("simulated write interruption")
                    replace_bytes(path, content)

                with patch("demo.storage.replace_bytes", side_effect=interrupt):
                    with self.assertRaisesRegex(OSError, "write interruption"):
                        replay(scenario, target)
                ledger = json.loads((target / "state/day-close/2031-01-01.json").read_bytes())
                self.assertEqual(ledger["status"], status)
                self.assertEqual(json.loads((target / "run.json").read_bytes())["next_event"], 0)
                self.assertTrue((target / "STATE.md").is_file())
                self.assertEqual((target / "outbox.json").exists(), filename == "trace.json")
                self.assertEqual(replay(scenario, target, resume=True), expected)
                self.assertEqual(snapshot(target), snapshot(clean))

    def test_incompatible_resume_cannot_reuse_durable_close_record(self):
        scenario = Scenario([event("ask", "2031-01-01T22:05:00+03:00", "user", text="kapat")])
        replay(scenario, self.output)
        before = snapshot(self.output)
        altered = Scenario([event("other", "2031-01-01T22:05:00+03:00", "user", text="kapat")])
        with self.assertRaisesRegex(ValueError, "aynı L2 senaryosu"):
            replay(altered, self.output, resume=True)
        self.assertEqual(snapshot(self.output), before)

    def test_interrupted_later_close_keeps_the_committed_prefix(self):
        scenario = load_scenario(DEMO / "fixtures/manuel-kapanis.json")
        clean = self.scratch / "clean"
        expected = replay(scenario, clean)

        def interrupt(path, content):
            if path.name == "2030-01-03.md":
                raise OSError("second close interrupted")
            replace_bytes(path, content)

        with patch("demo.storage.replace_bytes", side_effect=interrupt):
            with self.assertRaisesRegex(OSError, "second close interrupted"):
                replay(scenario, self.output)
        self.assertEqual(self.json_file("run.json")["next_event"], 1)
        self.assertEqual(self.json_file("state/day-close/2030-01-02.json")["status"], "committed")
        self.assertEqual([row["id"] for row in self.json_file("outbox.json")], ["manuel"])
        self.assertEqual(replay(scenario, self.output, resume=True), expected)
        self.assertEqual(snapshot(self.output), snapshot(clean))

    def test_second_process_cannot_write_while_workspace_locked(self):
        source = DEMO / "fixtures/manuel-kapanis.json"
        scenario = load_scenario(source)
        replay(scenario, self.output)
        before = snapshot(self.output)
        with writer_lock(self.output):
            result = subprocess.run(
                [sys.executable, "-B", "-m", "demo", "--resume", "--fixture", str(source),
                 "--output", str(self.output)], cwd=DEMO.parent,
                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=10,
            )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("taraf", result.stderr)
        self.assertEqual(snapshot(self.output), before)


if __name__ == "__main__":
    unittest.main()
