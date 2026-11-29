"""New deterministic CLOPAI L1 runtime. The historical policies are reference inputs."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from difflib import unified_diff
import json
from pathlib import Path

from .events import Event, MinderReport, ascii_text


ROLES = ("Fixer", "Minder", "Forcer", "Shaper", "Healer")
DIRECTIVES = {
    "Gun acik": (
        "Genel asistan gorevleri.",
        "Hatirlatma sinyallerini raporla.",
        "Standart odak takibi.",
        "Rutin takibe devam.",
        "Koordinasyon sinyali gerekirse raporla.",
    ),
    "Odak": (
        "Sessiz mod.",
        "Sadece acil Tier 1 uyarilari gecsin.",
        "Odak modu. Kesintileri azalt.",
        "Sessiz mod.",
        "Sessiz mod.",
    ),
    "Deadline": (
        "Deadline ile ilgili destek.",
        "Tier 1 deadline takibi.",
        "Odak modu. Deadline disi kesinti yok.",
        "Pasif izleme.",
        "Pasif izleme.",
    ),
    "GUNU_BITIR": (
        "Gece modu. Rutin isi sabaha birak.",
        "Gece modu. Sadece acil Tier 1 uyarilari.",
        "Gece modu. Yarin yeni baslangic.",
        "Gece modu. Rutin bildirim yok.",
        "Gece modu. Rutin bildirim yok.",
    ),
}
ONE_HOUR = timedelta(hours=1)
QUIET_START = time(23)
QUIET_END = time(7, 30)
DAILY_BUDGET = 5
NO_ACTION = "NO_ACTION"


@dataclass(frozen=True)
class Decision:
    attention: str
    reason: str
    message: str | None = None
    result: str | None = None
    target: date | None = None
    record: str | None = None


def minder_report(at: datetime, report: MinderReport, urgent: bool) -> str:
    """Render the inbound synthetic specialist report using the historical headings."""
    risk = f"Tier {report.tier}, {report.deadline.isoformat()}" if report.deadline else "YOK"
    flag = "VAR" if urgent else "YOK"
    return (
        "# CONTEXT_REPORT.md — Minder\n\n"
        f"## Son Güncelleme\n{at.isoformat()}\n\n"
        "## Kullanıcının Bu Ajandaki Durumu\nSentetik hatırlatma sinyali.\n\n"
        f"## Önemli Notlar\n{report.text}\n\n"
        f"## Tespit Ettiğim Risk\n{risk}\n\n"
        f"## Acil Bayrak\n{flag}\n"
    )


class Karargah:
    def __init__(self, directory: Path):
        self.directory = directory
        self.protocol = "Gun acik"
        self.protocol_until: datetime | None = None
        self.closed_day: date | None = None
        self.completed_days: set[date] = set()
        self.days: dict[date, list[str]] = {}
        self.pending: list[str] = []
        self.briefing_days: set[date] = set()
        self.notification_counts: dict[date, int] = {}
        self.last_active: datetime | None = None
        self.trace: list[dict] = []
        self.outbox: list[dict] = []
        self.documents: dict[str, str] = {}
        self.actions: list[str] = []
        self.changes: dict[str, str] = {}
        self.forcer_directive: str | None = None

    def write(self, name: str, content: str) -> None:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        self.actions.append(name)
        if name in ("STATE.md", "CONTEXT_BRIDGE.md"):
            previous = self.documents.get(name, "")
            if previous != content:
                self.changes[name] = "".join(unified_diff(
                    previous.splitlines(keepends=True), content.splitlines(keepends=True),
                    fromfile=f"onceki/{name}", tofile=f"sonraki/{name}",
                ))
            self.documents[name] = content

    def set_protocol(self, protocol: str, until: datetime | None = None) -> None:
        self.protocol = protocol
        self.protocol_until = until
        self.closed_day = None

    def expire_protocol(self, at: datetime) -> None:
        if self.protocol_until is not None and at >= self.protocol_until:
            self.set_protocol("Gun acik")

    def defer(self, report: MinderReport, reason: str) -> Decision:
        self.pending.append(report.text)
        return Decision("DEFERRED", reason, record=f"Minder: {report.text} (sabah brifingi)")

    def handle_reminder(self, event: Event, report: MinderReport) -> Decision:
        deadline = report.deadline
        remaining = deadline - event.at if deadline is not None else None
        urgent = (
            report.tier == 1 and report.official and remaining is not None
            and timedelta(0) < remaining < timedelta(hours=24)
        )
        self.write("specialists/minder/CONTEXT_REPORT.md", minder_report(event.at, report, urgent))
        if remaining is not None and remaining <= timedelta(0):
            return Decision("SILENT", "Deadline geçmiş. Sinyal raporda kaldı.")
        if report.tier != 1 or remaining is None or remaining >= timedelta(hours=48):
            return self.defer(report, "Rutin MINDER sinyali sabah brifingine alındı.")

        was_restricted = self.protocol in ("Odak", "GUNU_BITIR")
        if self.closed_day is None or urgent:
            earliest = deadline
            if self.protocol == "Deadline" and self.protocol_until is not None:
                earliest = min(deadline, self.protocol_until)
            self.set_protocol("Deadline", earliest)

        message = f"Tier 1 deadline: {report.text} ({deadline.isoformat()})"
        if urgent:
            return Decision(
                "URGENT_OVERRIDE", "Resmi Tier 1 deadline 24 saatten az.", message,
                record=f"Minder: {report.text} (Tier 1 alarmı)",
            )

        at = event.at
        if was_restricted or at.time() >= QUIET_START or at.time() < QUIET_END:
            return self.defer(report, "Dikkat politikası kesintiyi erteledi.")
        if self.notification_counts.get(at.date(), 0) >= DAILY_BUDGET:
            return self.defer(report, "Günlük 5 aktif bildirim bütçesi dolu.")
        if self.last_active is not None and at - self.last_active < ONE_HOUR:
            return self.defer(report, "Son aktif bildirimden beri bir saat geçmedi.")
        return Decision("ACTIVE", "Tier 1 deadline dikkat bütçesi içinde.", message, record=message)

    def handle_briefing(self, at: datetime) -> Decision:
        if not time(8) <= at.time() < time(9):
            return Decision("SILENT", "Sabah brifingi 08:00–09:00 aralığı dışında.")
        if at.date() in self.briefing_days:
            return Decision("SILENT", "Bugünkü sabah brifingi zaten denendi.")
        if self.protocol == "Odak":
            return Decision("SILENT", "Odak modu sürüyor. Brifing bekliyor.")
        if not self.pending:
            return Decision("SILENT", "Sabah brifingi için bekleyen madde yok.")
        self.briefing_days.add(at.date())
        message = "Sabah Brifingi\n" + "\n".join(f"- {item}" for item in self.pending)
        return Decision("BRIEFING", "Bekleyen MINDER maddeleri brifinge alındı.", message)

    def close(self, event: Event) -> Decision:
        automatic = event.kind == "auto_close"
        day = event.at.date() - timedelta(days=1) if automatic else event.at.date()
        if day in self.completed_days:
            return Decision("SILENT", "Bu tarih zaten kapatıldı.", result=NO_ACTION, target=day)
        self.set_protocol("GUNU_BITIR")
        self.closed_day = day
        self.completed_days.add(day)
        if automatic:
            return Decision("SILENT", "Otomatik sessiz gun kapanisi.", result="CLOSED", target=day)
        return Decision(
            "MANUAL_CONFIRMATION", "Kullanici istegiyle gun kapandi.",
            f"Gun kapandi. {day.isoformat()}. Iyi geceler.", "CLOSED", day,
        )

    def decide(self, event: Event) -> Decision:
        if event.kind in ("auto_close", "manual_close"):
            return self.close(event)

        self.expire_protocol(event.at)
        if event.report is not None:
            return self.handle_reminder(event, event.report)
        if event.kind == "morning_briefing":
            return self.handle_briefing(event.at)
        if event.kind == "focus":
            if self.protocol == "Deadline":
                return Decision("SILENT", "Deadline protokolü Odak'tan öncelikli.")
            self.set_protocol("Odak", event.at + timedelta(hours=3))
            return Decision("SILENT", "Odak modu başladı.", record="Forcer: Odak modu.")
        if event.kind == "focus_end":
            if self.protocol == "Odak":
                self.set_protocol("Gun acik")
                return Decision("SILENT", "Odak modu bitti.", record="Forcer: Odak tamamlandı.")
            return Decision("SILENT", "Bitirilecek Odak oturumu yok.")
        if self.closed_day is not None:
            return Decision("SILENT", "Rutin heartbeat: kapali gun ve gece modu korundu.")
        return Decision("SILENT", "Rutin heartbeat. Silence is a valid action.")

    def write_commander(self, event: Event, decision: Decision) -> None:
        status = f"Gun kapandi {self.closed_day}" if self.closed_day is not None else self.protocol
        local_time = event.at.strftime("%Y-%m-%d %H:%M")
        note = (
            "Automatic silent day close; Telegram message skipped."
            if event.kind == "auto_close" else "Benzetilmis Karargah oturumu."
        )
        self.write("STATE.md", (
            "# STATE.md - Komutan Durumu\n\n"
            f"- Son guncelleme: {local_time} Europe/Istanbul\n"
            f"- Aktif Protokol: {status}\n"
            f"- Kullanici durumu: {status}\n"
            f"- Son Islem: {ascii_text(decision.reason)}\n"
            f"- Sistem notu: {note}\n"
        ))
        directives = [
            f"### {role}\n{text}\n"
            for role, text in zip(ROLES, DIRECTIVES[self.protocol], strict=True)
        ]
        self.write("CONTEXT_BRIDGE.md", (
            "# CONTEXT_BRIDGE.md - Komutan Direktifleri\n\n"
            f"Son guncelleme: {local_time} Europe/Istanbul\n\n"
            f"## Kullanici genel durumu\n{status}\n\n"
            "## Ajan direktifleri\n" + "\n".join(directives)
            + "\n## Aktif catismalar\nYOK\n\n"
            "## Kritik baglam\nFixer, Shaper ve Healer L1'de temsili rollerdir.\n"
        ))

    def write_daily_note(self, day: date, automatic: bool) -> None:
        notes = self.days.get(day, [])
        summary = "\n".join(f"- {ascii_text(note)}" for note in notes) or "- Kayitli sentetik sinyal yok."
        source = (
            "Automatic silent day close; Telegram message skipped."
            if automatic else "Manuel gun kapanisi."
        )
        self.write(f"memory/{day.isoformat()}.md", (
            f"# Gunluk Not - {day}\n\n"
            f"## Gun Ozeti\n{summary}\n\n"
            f"## Sistem notu\n{source}\n"
        ))

    def update_forcer_report(self, at: datetime) -> None:
        directive = DIRECTIVES[self.protocol][ROLES.index("Forcer")]
        if directive == self.forcer_directive:
            return
        self.forcer_directive = directive
        self.write("specialists/forcer/CONTEXT_REPORT.md", (
            "# CONTEXT_REPORT.md - Forcer\n\n"
            f"## Son guncelleme\n{at.isoformat()}\n\n"
            f"## Onemli notlar\nDirektif alindi: {directive}\n\n"
            "## Acil Bayrak\nYOK\n"
        ))

    def deliver(self, event: Event, decision: Decision) -> None:
        self.outbox.append({
            "at": event.at.isoformat(),
            "event": event.kind,
            "recipient": "kullanici",
            "transport": "simulation",
            "status": "DELIVERED" if event.delivery_ok else "FAILED",
            "message": decision.message,
        })
        self.actions.append("simulated_delivery")
        if not event.delivery_ok:
            return
        if decision.attention == "BRIEFING":
            self.pending.clear()
        if decision.attention in ("ACTIVE", "URGENT_OVERRIDE"):
            day = event.at.date()
            self.notification_counts[day] = self.notification_counts.get(day, 0) + 1
            self.last_active = event.at

    def step(self, event: Event) -> None:
        self.actions = []
        self.changes = {}
        decision = self.decide(event)
        if decision.record is not None and event.at.date() not in self.completed_days:
            self.days.setdefault(event.at.date(), []).append(decision.record)
        if decision.result != NO_ACTION:
            self.write_commander(event, decision)
            if decision.result == "CLOSED":
                self.write_daily_note(decision.target, event.kind == "auto_close")
            self.update_forcer_report(event.at)
            if decision.message is not None:
                self.deliver(event, decision)

        self.trace.append({
            "at": event.at.isoformat(),
            "event": event.kind,
            "protocol": self.protocol,
            "attention": decision.attention,
            "reason": decision.reason,
            "result": decision.result,
            "close_target": decision.target.isoformat() if decision.target is not None else None,
            "actions": self.actions,
            "changes": self.changes,
        })


def replay(events: list[Event], directory: Path) -> list[dict]:
    # Each replay owns a new scratch workspace. Accidental overwrites are errors.
    directory.mkdir(parents=True, exist_ok=False)
    karargah = Karargah(directory)
    for event in events:
        karargah.step(event)
    for name, data in (("trace.json", karargah.trace), ("outbox.json", karargah.outbox)):
        (directory / name).write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
        )
    return karargah.trace
