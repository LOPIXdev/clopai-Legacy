import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from demo.events import load_events, read_event
from demo.replay import replay


DEMO = Path(__file__).resolve().parents[1]


class ReplayTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="test-", dir=DEMO / "runs")
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.output = self.scratch / "karargah"

    def run_rows(self, *rows):
        return replay([read_event(row) for row in rows], self.output)

    def run_fixture(self, name, directory=None):
        return replay(load_events(DEMO / "fixtures" / name), directory or self.output)

    def text(self, name):
        return (self.output / name).read_text(encoding="utf-8")

    def outbox(self):
        return json.loads(self.text("outbox.json"))

    def test_commander_scenario(self):
        trace = self.run_fixture("karargah.json")
        self.assertEqual(trace[0]["protocol"], "Odak")
        self.assertEqual(trace[1]["attention"], "DEFERRED")
        self.assertEqual(trace[2]["protocol"], "Deadline")
        self.assertEqual(trace[2]["attention"], "URGENT_OVERRIDE")
        self.assertIn("Deadline disi", trace[2]["changes"]["CONTEXT_BRIDGE.md"])
        self.assertIn("specialists/minder/CONTEXT_REPORT.md", trace[2]["actions"])
        self.assertIn("specialists/forcer/CONTEXT_REPORT.md", trace[2]["actions"])
        self.assertEqual(trace[3]["attention"], "SILENT")
        self.assertEqual([row["event"] for row in self.outbox()], ["minder", "morning_briefing"])
        self.assertIn("Örnek çalışma planını", self.outbox()[1]["message"])
        self.assertIn("Gece modu", self.text("specialists/forcer/CONTEXT_REPORT.md"))
        self.assertIn("Sentetik proje teslimi", self.text("specialists/minder/CONTEXT_REPORT.md"))
        self.assertTrue(all(f"### {name}" in self.text("CONTEXT_BRIDGE.md")
                            for name in ("Fixer", "Minder", "Forcer", "Shaper", "Healer")))

    def test_automatic_close_rollover_duplicate_and_heartbeat(self):
        trace = self.run_fixture("karargah.json")
        close, duplicate, heartbeat = trace[4:7]
        self.assertEqual((close["result"], close["close_target"]), ("CLOSED", "2029-12-31"))
        self.assertEqual(close["actions"][:3], [
            "STATE.md", "CONTEXT_BRIDGE.md", "memory/2029-12-31.md",
        ])
        self.assertNotIn("simulated_delivery", close["actions"])
        self.assertEqual(duplicate["result"], "NO_ACTION")
        self.assertEqual(duplicate["actions"], [])
        self.assertEqual(duplicate["changes"], {})
        self.assertEqual(heartbeat["protocol"], "GUNU_BITIR")
        self.assertIn("Gun kapandi 2029-12-31", self.text("STATE.md"))
        self.assertNotIn("Gun acik", self.text("STATE.md"))
        self.assertEqual(self.text("CONTEXT_BRIDGE.md").count("Gece modu"), 5)
        self.assertEqual(len(list((self.output / "memory").iterdir())), 1)
        for name in ("STATE.md", "CONTEXT_BRIDGE.md", "memory/2029-12-31.md"):
            self.assertTrue((self.output / name).read_bytes().isascii(), name)
        self.assertIn("Telegram message skipped", self.text("memory/2029-12-31.md"))

    def test_manual_failure_keeps_local_date_and_written_state(self):
        trace = self.run_fixture("manuel-kapanis.json")
        close = trace[1]
        self.assertEqual(close["result"], "CLOSED")
        self.assertEqual(close["close_target"], "2030-01-02")
        self.assertEqual(close["actions"][:3], [
            "STATE.md", "CONTEXT_BRIDGE.md", "memory/2030-01-02.md",
        ])
        self.assertEqual(close["actions"][-1], "simulated_delivery")
        self.assertEqual(trace[-1]["result"], "NO_ACTION")
        self.assertEqual(len(self.outbox()), 1)
        self.assertEqual(self.outbox()[0]["status"], "FAILED")
        self.assertIn("Gun kapandi 2030-01-02", self.text("STATE.md"))
        self.assertIn("Gece modu", self.text("CONTEXT_BRIDGE.md"))
        self.assertIn("Manuel gun kapanisi", self.text("memory/2030-01-02.md"))

    def test_manual_confirmation_delivered_once(self):
        trace = self.run_rows(
            {"at": "2030-01-02T21:00:00+03:00", "kind": "user", "text": "İyi geceler"},
            {"at": "2030-01-02T21:01:00+03:00", "kind": "user", "text": "kapat"},
        )
        self.assertEqual(trace[0]["attention"], "MANUAL_CONFIRMATION")
        self.assertEqual(trace[1]["result"], "NO_ACTION")
        self.assertEqual(len(self.outbox()), 1)
        self.assertEqual(self.outbox()[0]["status"], "DELIVERED")
        self.assertEqual(self.outbox()[0]["message"], "Gun kapandi. 2030-01-02. Iyi geceler.")

    def test_thresholds_and_quiet_hours(self):
        def report(at, deadline, tier=1):
            return {
                "at": at, "kind": "minder", "text": "Sentetik deadline",
                "tier": tier, "deadline": deadline, "official": True,
            }

        trace = self.run_rows(
            report("2030-01-01T07:29:00+03:00", "2030-01-03T07:29:00+03:00"),
            report("2030-01-01T07:29:30+03:00", "2030-01-02T07:29:30+03:00"),
            report("2030-01-01T07:30:00+03:00", "2030-01-02T07:30:00+03:00"),
            report("2030-01-01T07:31:00+03:00", "2030-01-02T07:30:00+03:00", tier=2),
            report("2030-01-01T07:32:00+03:00", "2030-01-02T07:30:00+03:00"),
            report("2030-01-01T23:00:00+03:00", "2030-01-03T01:00:00+03:00"),
        )
        self.assertEqual([row["attention"] for row in trace], [
            "DEFERRED", "DEFERRED", "ACTIVE", "DEFERRED", "URGENT_OVERRIDE", "DEFERRED",
        ])
        self.assertEqual([row["protocol"] for row in trace[:2]], ["Gun acik", "Deadline"])
        self.assertEqual(len(self.outbox()), 2)

    def test_spacing_budget_and_override(self):
        rows = [
            {"at": f"2030-01-01T{hour}:00:00+03:00", "kind": "minder", "tier": 1,
             "text": f"Sentetik teslim {hour}", "deadline": "2030-01-03T07:00:00+03:00"}
            for hour in ("09", "10", "11", "12", "13", "14")
        ]
        rows.insert(1, dict(rows[0], at="2030-01-01T09:20:00+03:00"))
        rows.append(dict(rows[-1], at="2030-01-01T14:01:00+03:00",
                         deadline="2030-01-02T01:00:00+03:00", official=True))
        trace = self.run_rows(*rows)
        self.assertIn("bir saat", trace[1]["reason"])
        self.assertEqual([row["attention"] for row in trace].count("ACTIVE"), 5)
        self.assertIn("bütçesi dolu", trace[-2]["reason"])
        self.assertEqual(trace[-1]["attention"], "URGENT_OVERRIDE")
        self.assertEqual(len(self.outbox()), 6)

    def test_urgent_signal_reopens_but_duplicate_close_does_not(self):
        trace = self.run_rows(
            {"at": "2030-01-01T21:00:00+03:00", "kind": "user", "text": "gün bitti"},
            {"at": "2030-01-01T23:15:00+03:00", "kind": "minder", "tier": 1,
             "text": "Sentetik teslim", "deadline": "2030-01-02T10:00:00+03:00",
             "official": True},
            {"at": "2030-01-02T04:00:00+03:00", "kind": "auto_close"},
        )
        self.assertEqual(trace[1]["attention"], "URGENT_OVERRIDE")
        self.assertEqual(trace[1]["protocol"], "Deadline")
        self.assertEqual(trace[2]["result"], "NO_ACTION")
        self.assertIn("Aktif Protokol: Deadline", self.text("STATE.md"))

    def test_briefing_window_and_failed_queue_carries_over(self):
        trace = self.run_rows(
            {"at": "2030-01-01T07:25:00+03:00", "kind": "minder", "tier": 3, "text": "Örnek"},
            {"at": "2030-01-01T07:59:00+03:00", "kind": "morning_briefing"},
            {"at": "2030-01-01T08:00:00+03:00", "kind": "morning_briefing", "delivery_ok": False},
            {"at": "2030-01-01T08:59:00+03:00", "kind": "morning_briefing"},
            {"at": "2030-01-02T08:30:00+03:00", "kind": "morning_briefing"},
            {"at": "2030-01-03T08:30:00+03:00", "kind": "morning_briefing"},
        )
        self.assertEqual([row["attention"] for row in trace], [
            "DEFERRED", "SILENT", "BRIEFING", "SILENT", "BRIEFING", "SILENT",
        ])
        self.assertEqual([row["status"] for row in self.outbox()], ["FAILED", "DELIVERED"])
        self.assertEqual(self.outbox()[0]["message"], self.outbox()[1]["message"])

    def test_focus_expiry_manual_exit_and_deadline_priority(self):
        trace = self.run_rows(
            {"at": "2030-01-01T10:00:00+03:00", "kind": "user", "text": "Rahatsız etme"},
            {"at": "2030-01-01T12:59:00+03:00", "kind": "heartbeat"},
            {"at": "2030-01-01T13:00:00+03:00", "kind": "heartbeat"},
            {"at": "2030-01-01T13:10:00+03:00", "kind": "user", "text": "Odak modu"},
            {"at": "2030-01-01T13:30:00+03:00", "kind": "user", "text": "bitti"},
            {"at": "2030-01-01T14:00:00+03:00", "kind": "minder", "tier": 1,
             "text": "Sentetik teslim", "deadline": "2030-01-02T20:00:00+03:00"},
            {"at": "2030-01-01T14:10:00+03:00", "kind": "user", "text": "Odak modu"},
        )
        self.assertEqual([row["protocol"] for row in trace], [
            "Odak", "Odak", "Gun acik", "Odak", "Gun acik", "Deadline", "Deadline",
        ])

    def test_replay_produces_identical_files(self):
        self.run_fixture("karargah.json")
        second = self.scratch / "repeat"
        self.run_fixture("karargah.json", second)

        def snapshot(directory):
            return {p.relative_to(directory): p.read_bytes()
                    for p in directory.rglob("*") if p.is_file()}

        self.assertEqual(snapshot(self.output), snapshot(second))

    def test_existing_workspace_is_not_overwritten(self):
        self.output.mkdir()
        existing = self.output / "STATE.md"
        existing.write_text("previous run", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.run_fixture("karargah.json")
        self.assertEqual(existing.read_text(encoding="utf-8"), "previous run")

    def test_cli_validates_all_events_before_creating_workspace(self):
        invalid = self.scratch / "invalid.json"
        invalid.write_text(json.dumps([
            {"at": "2030-01-02T10:15:00+03:00", "kind": "heartbeat"},
            {"at": "2030-01-02T10:00:00+03:00", "kind": "heartbeat"},
        ]), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", "-m", "demo", "--fixture", str(invalid),
             "--output", str(self.output)],
            cwd=DEMO.parent, text=True, encoding="utf-8", errors="replace", capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Olay 2", result.stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
