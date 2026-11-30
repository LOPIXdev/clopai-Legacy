from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from demo.events import Scenario, load_scenario, read_event
from demo.replay import replay


DEMO = Path(__file__).resolve().parents[1]


def event(id, at, kind="heartbeat", **fields):
    return {"id": id, "at": at, "kind": kind, **fields}


def reminder(id, at, *, text="Sentetik teslim", tier=1, deadline=None, official=False, as_of=None):
    report = {"text": text, "tier": tier, "as_of": as_of or at, "official": official}
    if deadline is not None:
        report["deadline"] = deadline
    return event(id, at, "minder", report=report)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="test-", dir=DEMO / "runs")
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.output = self.scratch / "karargah"

    def run_rows(self, *rows, closed=None):
        return replay(Scenario([read_event(row) for row in rows], closed), self.output)

    def run_fixture(self, name, directory=None):
        return replay(load_scenario(DEMO / "fixtures" / name), directory or self.output)

    def text(self, name):
        return (self.output / name).read_text(encoding="utf-8")

    def outbox(self):
        return json.loads(self.text("outbox.json"))

    def test_fixture_routes_and_renders_karargah(self):
        trace = self.run_fixture("karargah.json")
        self.assertEqual(json.loads(self.text("trace.json")), trace)
        self.assertEqual([row["attention"] for row in trace], [
            "SILENT", "DEFERRED", "SILENT", "SILENT", "URGENT_OVERRIDE", "DUPLICATE",
            "SILENT", "BRIEFING",
        ])
        focus, urgent, heartbeat = trace[0], trace[4], trace[6]
        self.assertEqual(focus["policy"], "Odak")
        self.assertIn("Kesintileri azalt", focus["directive"]["text"])
        self.assertEqual(urgent["input"]["report"]["text"], "Sentetik proje teslimi")
        self.assertEqual((urgent["policy"], urgent["priority"]), ("Deadline", "Tier 1"))
        self.assertEqual(urgent["intended_recipient"], "kullanıcı")
        self.assertEqual(urgent["directive"]["recipient"], "Forcer")
        self.assertTrue(urgent["notification_emitted"])
        self.assertIn("24 saatten az", urgent["reason"])
        self.assertIn("+### Forcer", focus["changes"]["CONTEXT_BRIDGE.md"])
        self.assertIn("+Odak modu. Deadline dışı kesinti yok.", urgent["changes"]["CONTEXT_BRIDGE.md"])
        self.assertEqual(heartbeat["at"], "2030-01-01T04:30:00+03:00")
        self.assertEqual([item["id"] for item in self.outbox()], ["teslim", "brifing"])
        self.assertIn("Örnek çalışma planını", self.outbox()[1]["message"])
        self.assertIn("Aktif Protokol: Deadline", self.text("STATE.md"))
        for name in ("Fixer", "Minder", "Forcer", "Shaper", "Healer"):
            self.assertIn(f"### {name}", self.text("CONTEXT_BRIDGE.md"))
        for name in ("STATE.md", "CONTEXT_BRIDGE.md"):
            self.assertIn("2030-01-01 08:15 Europe/Istanbul", self.text(name))
        reports = self.output / "specialists"
        self.assertEqual({p.name for p in reports.iterdir()}, {"minder", "forcer"})
        self.assertIn("Deadline dışı kesinti yok.", self.text("specialists/forcer/CONTEXT_REPORT.md"))
        self.assertIn("Sentetik proje teslimi", self.text("specialists/minder/CONTEXT_REPORT.md"))

    def test_missing_and_stale_reports_never_produce_notifications(self):
        trace = self.run_rows(
            event("tick", "2030-01-01T10:00:00+03:00"),
            reminder("normal", "2030-01-01T10:05:00+03:00", tier=3, text="Güncel rapor"),
            event("missing", "2030-01-01T11:00:00+03:00", "minder", report=None),
            reminder("stale", "2030-01-01T11:06:00+03:00",
                     as_of="2030-01-01T10:05:00+03:00",
                     deadline="2030-01-01T12:00:00+03:00", official=True),
            event("later", "2030-01-01T11:07:00+03:00"),
        )
        self.assertEqual(trace[0]["reports"]["Forcer"], "MISSING")
        self.assertEqual([row["reports"]["Minder"] for row in trace], [
            "MISSING", "FRESH", "MISSING", "STALE", "STALE",
        ])
        self.assertEqual(trace[-1]["reports"]["Forcer"], "STALE")
        self.assertEqual(trace[-1]["reports"]["Healer"], "OFFLINE")
        for row in trace[2:]:
            self.assertEqual(row["attention"], "SILENT")
            self.assertIsNone(row["priority"])
            self.assertFalse(row["notification_emitted"])
            self.assertNotIn("specialists/minder/CONTEXT_REPORT.md", row["actions"])
        self.assertIn("Güncel rapor", self.text("specialists/minder/CONTEXT_REPORT.md"))
        self.assertEqual(self.outbox(), [])

    def test_sixty_minute_report_is_still_fresh(self):
        trace = self.run_rows(reminder(
            "boundary", "2030-01-01T11:00:00+03:00", as_of="2030-01-01T10:00:00+03:00",
            deadline="2030-01-01T18:00:00+03:00", official=True,
        ))
        self.assertEqual(trace[0]["reports"]["Minder"], "FRESH")
        self.assertTrue(trace[0]["notification_emitted"])

    def test_tier_and_deadline_thresholds_with_quiet_hours(self):
        trace = self.run_rows(
            reminder("48", "2030-01-01T07:29:00+03:00", deadline="2030-01-03T07:29:00+03:00", official=True),
            reminder("quiet", "2030-01-01T07:29:30+03:00", deadline="2030-01-02T07:29:30+03:00", official=True),
            reminder("24", "2030-01-01T07:30:00+03:00", deadline="2030-01-02T07:30:00+03:00", official=True),
            reminder("tier2", "2030-01-01T07:31:00+03:00", deadline="2030-01-02T07:30:00+03:00", official=True, tier=2),
            reminder("urgent", "2030-01-01T07:32:00+03:00", deadline="2030-01-02T07:30:00+03:00", official=True),
            reminder("quiet-start", "2030-01-01T23:00:00+03:00", deadline="2030-01-03T01:00:00+03:00"),
        )
        self.assertEqual([row["attention"] for row in trace], [
            "DEFERRED", "DEFERRED", "ACTIVE", "DEFERRED", "URGENT_OVERRIDE", "DEFERRED",
        ])
        self.assertEqual([row["protocol"] for row in trace[:2]], ["Gün açık", "Deadline"])
        self.assertIn("Sessiz saat", trace[1]["reason"])
        self.assertEqual([item["id"] for item in self.outbox()], ["24", "urgent"])

    def test_spacing_budget_override_and_local_date_reset(self):
        rows = [
            reminder(f"task-{hour}", f"2030-01-01T{hour}:00:00+03:00",
                     deadline="2030-01-02T23:00:00+03:00")
            for hour in ("09", "10", "11", "12", "13", "14")
        ]
        rows.insert(1, reminder("spacing", "2030-01-01T09:20:00+03:00", deadline="2030-01-02T23:00:00+03:00"))
        rows.extend([
            reminder("urgent", "2030-01-01T14:01:00+03:00",
                     deadline="2030-01-02T01:00:00+03:00", official=True),
            reminder("new-day", "2030-01-02T09:00:00+03:00", deadline="2030-01-03T20:00:00+03:00"),
        ])
        trace = self.run_rows(*rows)
        self.assertIn("bir saat", trace[1]["reason"])
        self.assertIn("bütçesi dolu", trace[-3]["reason"])
        self.assertEqual([r["attention"] for r in trace[-2:]], ["URGENT_OVERRIDE", "ACTIVE"])
        self.assertEqual(len(self.outbox()), 7)

    def test_tier_one_deadline_directs_forcer_without_breaking_odak_for_ordinary_alerts(self):
        trace = self.run_rows(
            event("focus", "2030-01-01T09:00:00+03:00", "user", text="Çalışıyorum"),
            reminder("first", "2030-01-01T09:05:00+03:00", deadline="2030-01-02T13:00:00+03:00"),
            reminder("second", "2030-01-01T09:06:00+03:00", deadline="2030-01-02T14:00:00+03:00"),
            reminder("after", "2030-01-01T12:00:00+03:00", deadline="2030-01-02T14:00:00+03:00"),
        )
        self.assertEqual([r["attention"] for r in trace], ["SILENT", "DEFERRED", "DEFERRED", "ACTIVE"])
        self.assertIn("Odak modu", trace[1]["reason"])
        self.assertEqual(trace[1]["directive"]["text"], "Odak modu. Deadline dışı kesinti yok.")
        self.assertEqual([r["id"] for r in self.outbox()], ["after"])

    def test_repeated_event_id_neither_requeues_nor_notifies(self):
        trace = self.run_rows(
            reminder("repeat", "2030-01-01T07:45:00+03:00", text="Önceki", tier=2),
            reminder("repeat", "2030-01-01T07:46:00+03:00", text="Tekrar", tier=2),
            reminder("repeat", "2030-01-01T07:47:00+03:00", text="Acil tekrar",
                     deadline="2030-01-01T10:00:00+03:00", official=True),
            event("brief", "2030-01-01T08:30:00+03:00", "morning_briefing"),
            event("brief-again", "2030-01-01T08:40:00+03:00", "morning_briefing"),
        )
        for row in trace[1:3]:
            self.assertEqual(row["attention"], "DUPLICATE")
            self.assertEqual(row["actions"], [])
            self.assertEqual(row["changes"], {})
            self.assertIsNone(row["directive"])
            self.assertFalse(row["notification_emitted"])
        self.assertEqual(trace[-1]["attention"], "SILENT")
        self.assertEqual([item["message"] for item in self.outbox()], ["Sabah Brifingi\n- Önceki"])

    def test_seeded_closed_day_keeps_night_mode_and_silence(self):
        trace = self.run_rows(
            event("morning", "2030-01-01T08:00:00+03:00"), closed=date(2029, 12, 31),
        )
        self.assertEqual(trace[0]["policy"], "Kapalı Gün Koruması")
        self.assertIn("Gun kapandi 2029-12-31", self.text("STATE.md"))
        self.assertIn("Gece modu. Yarin yeni baslangic.", self.text("CONTEXT_BRIDGE.md"))
        self.assertEqual(self.outbox(), [])
        self.assertFalse((self.output / "memory").exists())

    def test_only_qualifying_event_reopens_seeded_closed_day(self):
        trace = self.run_fixture("kapali-gun.json")
        self.assertEqual([r["protocol"] for r in trace], [
            "Gece modu", "Gece modu", "Gece modu", "Deadline",
        ])
        self.assertEqual([item["id"] for item in self.outbox()], ["acil"])
        self.assertNotIn("Gun kapandi", self.text("STATE.md"))
        self.assertIn("Deadline dışı kesinti yok.", self.text("CONTEXT_BRIDGE.md"))

    def test_new_focus_command_reopens_seeded_closed_day(self):
        trace = self.run_rows(event("focus", "2030-01-01T08:00:00+03:00", "user", text="Odak modu"),
                              closed=date(2029, 12, 31))
        self.assertEqual(trace[0]["protocol"], "Odak")
        self.assertEqual(self.outbox(), [])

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

    def test_cli_validates_before_creating_workspace(self):
        invalid = self.scratch / "invalid.json"
        tick = event("first", "2030-01-02T10:15:00+03:00")
        cases = (
            event("backwards", "2030-01-02T10:00:00+03:00"),
            event("bad-auto", "2030-01-02T10:20:00+03:00", "auto_close", delivery_ok=True),
            event("bad-manual", "2030-01-02T10:20:00+03:00", "user", text="günü bitir", delivery_ok="no"),
            reminder("future", "2030-01-02T10:20:00+03:00", as_of="2030-01-02T10:21:00+03:00"),
        )
        for row in cases:
            with self.subTest(row=row):
                invalid.write_text(json.dumps({"events": [tick, row]}), encoding="utf-8")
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
