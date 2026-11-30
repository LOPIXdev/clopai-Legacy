"""Deterministic CLOPAI commander for a synthetic Karargâh."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import unicodedata

from .events import Event, MinderReport, Scenario
from .storage import CloseRecord, Workspace, json_bytes, writer_lock


ROLES = ("Fixer", "Minder", "Forcer", "Shaper", "Healer")
FORCER_DIRECTIVES = {
    "Gün açık": "Standart odak takibi.",
    "Odak": "Odak modu. Kesintileri azalt.",
    "Deadline": "Odak modu. Deadline dışı kesinti yok.",
    "Gece modu": "Gece modu. Yarın yeni başlangıç.",
}
ONE_HOUR = timedelta(hours=1)
REPORT_TTL = timedelta(hours=1)
QUIET_START = time(23)
QUIET_END = time(7, 30)
DAILY_BUDGET = 5
CLOSE_EVENTS = ("manual_close", "auto_close")


@dataclass(frozen=True)
class Decision:
    policy: str
    attention: str
    reason: str
    priority: int | None = None
    intended_recipient: str | None = None
    message: str | None = None
    close_result: str | None = None
    close_target: date | None = None


def close_day(event: Event) -> date:
    local = event.at.date()
    return local - timedelta(days=1) if event.kind == "auto_close" else local


def close_text(text: str) -> str:
    # V0.6 requires ASCII for close artifacts, including Turkish wording.
    text = text.replace("ı", "i").replace("—", "-").replace("’", "'")
    folded = unicodedata.normalize("NFKD", text)
    return "".join(c for c in folded if not unicodedata.combining(c)).encode("ascii", "replace").decode("ascii")


def report_status(as_of: datetime | None, now: datetime) -> str:
    if as_of is None:
        return "MISSING"
    return "STALE" if now - as_of > REPORT_TTL else "FRESH"


def render_report(
    role: str, as_of: datetime, status: str, notes: str, risk: str = "YOK", emergency: str = "YOK",
) -> str:
    return (
        f"# CONTEXT_REPORT.md — {role}\n\n"
        f"## Son Güncelleme\n{as_of.isoformat()}\n\n"
        f"## Kullanıcının Bu Ajandaki Durumu\n{status}\n\n"
        f"## Önemli Notlar\n{notes}\n\n"
        f"## Tespit Ettiğim Risk\n{risk}\n\n"
        "## Tespit Ettiğim Fırsat\nYOK\n\n"
        "## Başka Ajandan İstediğim Destek\nYOK\n\n"
        "## Kararsız Kaldığım Konu\nYOK\n\n"
        f"## Acil Bayrak\n{emergency}\n"
    )


class Karargah:
    def __init__(self, initial_closed_day: date | None):
        self.closed_day = initial_closed_day
        self.closed_dates = {initial_closed_day} if initial_closed_day is not None else set()
        self.focus_until: datetime | None = None
        self.deadline_until: datetime | None = None
        self.minder_as_of: datetime | None = None
        self.forcer_as_of: datetime | None = None
        self.forcer_directive: str | None = None
        self.seen_ids: set[str] = set()
        self.pending: list[str] = []
        self.briefing_days: set[date] = set()
        self.notification_counts: dict[date, int] = {}
        self.last_active: datetime | None = None
        self.trace: list[dict] = []
        self.outbox: list[dict] = []
        self.documents: dict[str, str] = {}
        self.actions: list[str] = []
        self.changes: dict[str, str] = {}
        self.writes: dict[str, bytes] = {}

    @property
    def protocol(self) -> str:
        if self.closed_day is not None:
            return "Gece modu"
        if self.deadline_until is not None:
            return "Deadline"
        return "Odak" if self.focus_until is not None else "Gün açık"

    def write(self, name: str, content: str) -> None:
        if self.closed_day is not None:
            content = close_text(content)
        self.writes[name] = content.encode("utf-8")
        self.actions.append(name)
        if name in ("STATE.md", "CONTEXT_BRIDGE.md"):
            previous = self.documents.get(name, "")
            if previous != content:
                self.changes[name] = "".join(unified_diff(
                    previous.splitlines(keepends=True), content.splitlines(keepends=True),
                    fromfile=f"onceki/{name}", tofile=f"sonraki/{name}",
                ))
            self.documents[name] = content

    def sense(self, event: Event) -> dict[str, str]:
        minder_as_of = self.minder_as_of
        if event.kind == "minder":
            minder_as_of = event.report.as_of if event.report is not None else None
        return {
            "Fixer": "OFFLINE",
            "Minder": report_status(minder_as_of, event.at),
            "Forcer": report_status(self.forcer_as_of, event.at),
            "Shaper": "OFFLINE",
            "Healer": "OFFLINE",
        }

    def defer(self, report: MinderReport, policy: str, reason: str) -> Decision:
        self.pending.append(report.text)
        return Decision(policy, "DEFERRED", reason, report.tier, "kullanıcı")

    def interpret_minder(self, event: Event, report: MinderReport) -> Decision:
        deadline = report.deadline
        remaining = deadline - event.at if deadline is not None else None
        urgent = (
            report.tier == 1 and report.official and remaining is not None
            and timedelta(0) < remaining < timedelta(hours=24)
        )
        risk = f"Tier {report.tier}, {deadline.isoformat()}" if deadline else "YOK"
        self.minder_as_of = report.as_of
        self.write("specialists/minder/CONTEXT_REPORT.md", render_report(
            "Minder", report.as_of, "Sentetik hatırlatma sinyali.", report.text,
            risk, "VAR" if urgent else "YOK",
        ))

        if remaining is not None and remaining <= timedelta(0):
            return Decision("Sessizlik", "SILENT", "Deadline geçmiş. Sinyal raporda kaldı.", report.tier)
        if report.tier != 1 or remaining is None or remaining >= timedelta(hours=48):
            return self.defer(report, "Dikkat Bütçesi", "Rutin MINDER sinyali sabah brifingine alındı.")
        if self.closed_day is not None and not urgent:
            return self.defer(report, "Kapalı Gün Koruması", "V0.6 gece modu korundu.")

        self.closed_day = None
        if self.deadline_until is None or deadline > self.deadline_until:
            self.deadline_until = deadline
        message = f"Tier 1 deadline: {report.text} ({deadline.isoformat()})"
        if urgent:
            return Decision(
                "Deadline", "URGENT_OVERRIDE", "Resmi Tier 1 deadline 24 saatten az.",
                report.tier, "kullanıcı", message,
            )
        if self.focus_until is not None:
            return self.defer(report, "Deadline", "Odak modu kesintiyi erteledi.")
        if event.at.time() >= QUIET_START or event.at.time() < QUIET_END:
            return self.defer(report, "Deadline", "Sessiz saat kesintiyi erteledi.")
        if self.notification_counts.get(event.at.date(), 0) >= DAILY_BUDGET:
            return self.defer(report, "Deadline", "Günlük 5 aktif bildirim bütçesi dolu.")
        if self.last_active is not None and event.at - self.last_active < ONE_HOUR:
            return self.defer(report, "Deadline", "Son aktif bildirimden beri bir saat geçmedi.")
        return Decision(
            "Deadline", "ACTIVE", "Tier 1 deadline dikkat bütçesi içinde.",
            report.tier, "kullanıcı", message,
        )

    def handle_briefing(self, at: datetime) -> Decision:
        if not time(8) <= at.time() < time(9):
            reason = "Sabah brifingi 08:00–09:00 aralığı dışında."
        elif at.date() in self.briefing_days:
            reason = "Bugünkü sabah brifingi zaten verildi."
        elif self.closed_day is not None or self.focus_until is not None:
            reason = "Gece veya Odak modu sürüyor. Brifing bekliyor."
        elif not self.pending:
            reason = "Sabah brifingi için bekleyen madde yok."
        else:
            self.briefing_days.add(at.date())
            message = "Sabah Brifingi\n" + "\n".join(f"- {item}" for item in self.pending)
            self.pending.clear()
            return Decision(
                "Sabah Brifingi", "BRIEFING", "Bekleyen MINDER maddeleri brifinge alındı.",
                intended_recipient="kullanıcı", message=message,
            )
        return Decision("Sabah Brifingi", "SILENT", reason)

    def close(self, event: Event) -> Decision:
        target = close_day(event)
        automatic = event.kind == "auto_close"
        if automatic and event.at.time() != time(4):
            reason = "Otomatik kapanis icin yerel saat 04:00 olmali."
        elif target in self.closed_dates:
            reason = "Bu Istanbul tarihi zaten kapatildi."
        elif self.closed_day is not None and target < self.closed_day:
            reason = "Daha yeni bir kapali gun korunuyor."
        else:
            self.closed_day = target
            self.closed_dates.add(target)
            self.focus_until = None
            self.deadline_until = None
            return Decision(
                "GUNU_BITIR", "SILENT" if automatic else "MANUAL_CONFIRMATION",
                "Otomatik sessiz gun kapanisi." if automatic else "Komutan gunu kapatti.",
                intended_recipient=None if automatic else "kullanıcı",
                message=None if automatic else f"Gun kapandi. {target.isoformat()}. Iyi geceler.",
                close_result="CLOSED", close_target=target,
            )
        return Decision("GUNU_BITIR", "SILENT", reason, close_result="NO_ACTION", close_target=target)

    def decide(self, event: Event, reports: dict[str, str]) -> Decision:
        if event.kind in CLOSE_EVENTS:
            return self.close(event)
        if self.focus_until is not None and event.at >= self.focus_until:
            self.focus_until = None
        if self.deadline_until is not None and event.at >= self.deadline_until:
            self.deadline_until = None

        if event.kind == "minder":
            if event.report is None:
                return Decision("Sessizlik", "SILENT", "MINDER raporu yok. İşlem gerekmiyor.")
            if reports["Minder"] == "STALE":
                return Decision("Sessizlik", "SILENT", "MINDER raporu 60 dakikadan eski. Sinyal kullanılmadı.")
            return self.interpret_minder(event, event.report)
        if event.kind == "morning_briefing":
            return self.handle_briefing(event.at)
        if event.kind == "focus":
            if self.deadline_until is not None:
                return Decision("Deadline", "SILENT", "Deadline protokolü Odak'tan öncelikli.")
            self.closed_day = None
            self.focus_until = event.at + timedelta(hours=3)
            return Decision("Odak", "SILENT", "Odak modu başladı.")
        if event.kind == "focus_end":
            if self.focus_until is not None:
                self.focus_until = None
                return Decision("Odak", "SILENT", "Odak modu bitti.")
            return Decision("Sessizlik", "SILENT", "Bitirilecek Odak oturumu yok.")
        if self.closed_day is not None:
            return Decision("Kapalı Gün Koruması", "SILENT", "V0.6 heartbeat gece modunu korudu.")
        return Decision("Sessizlik", "SILENT", "Rutin heartbeat. Silence is a valid action.")

    def directives(self) -> dict[str, str]:
        values = dict.fromkeys(ROLES, "Çevrimdışı rol. Bu replay'de çalışmıyor.")
        values["Forcer"] = FORCER_DIRECTIVES[self.protocol]
        values["Minder"] = {
            "Gün açık": "Hatırlatma sinyallerini raporla.",
            "Odak": "Sadece acil Tier 1 uyarılarını geçir.",
            "Deadline": "Tier 1 deadline takibi.",
            "Gece modu": "Gece modu. Sadece acil Tier 1 uyarıları.",
        }[self.protocol]
        if self.closed_day is not None:
            for role in ("Fixer", "Shaper", "Healer"):
                values[role] = "Gece modu. " + values[role]
            values = {role: close_text(directive) for role, directive in values.items()}
        return values

    def write_commander(self, event: Event, decision: Decision, directives: dict[str, str]) -> None:
        status = f"Gun kapandi {self.closed_day}" if self.closed_day is not None else self.protocol
        local_time = event.at.strftime("%Y-%m-%d %H:%M")
        self.write("STATE.md", (
            "# STATE.md — Komutan Durumu\n\n"
            f"- Son guncelleme: {local_time} Europe/Istanbul\n"
            f"- Aktif Protokol: {status}\n"
            f"- Kullanici durumu: {status}\n"
            f"- Son Islem: {decision.reason}\n"
            "- Sistem notu: Sentetik Karargâh replay.\n"
        ))
        sections = "".join(f"### {role}\n{text}\n\n" for role, text in directives.items())
        self.write("CONTEXT_BRIDGE.md", (
            "# CONTEXT_BRIDGE.md — Komutan Direktifleri\n\n"
            f"Son Güncelleme: {local_time} Europe/Istanbul\n\n"
            f"## Kullanıcının Genel Durumu\n{status}\n\n"
            f"## Ajan Direktifleri\n{sections}"
            "## Aktif Çatışmalar\nYOK\n\n"
            "## Kritik Bağlam\nSadece FORCER ve MINDER sentetik stub olarak çalışır.\n"
        ))

    def update_forcer_report(self, at: datetime, directive: str) -> None:
        if directive != self.forcer_directive:
            self.forcer_directive = directive
            self.forcer_as_of = at
            self.write("specialists/forcer/CONTEXT_REPORT.md", render_report(
                "Forcer", at, "Sentetik odak takibi.", f"Direktif alındı. {directive}",
            ))

    def write_daily_note(self, target: date, automatic: bool) -> None:
        notes = [
            f"- {row['id']}: {row['reason']}"
            for row in self.trace
            if row["at"][:10] == target.isoformat()
            and row["attention"] in ("DEFERRED", "ACTIVE", "URGENT_OVERRIDE", "BRIEFING")
        ]
        history = "\n".join(notes) or "- Kayitli sentetik sinyal yok."
        note = ("Automatic silent day close; Telegram message skipped." if automatic
                else "Manuel gun kapanisi. Teslimat sonucu trace.json dosyasinda.")
        self.write(f"memory/{target.isoformat()}.md", (
            f"# Gunluk Not - {target.isoformat()}\n\n"
            f"## Gun Ozeti\n{history}\n\n## Sistem notu\n{note}\n"
        ))

    def collect_delivery(self, event: Event, decision: Decision) -> None:
        self.outbox.append({
            "id": event.id,
            "at": event.at.isoformat(),
            "recipient": decision.intended_recipient,
            "transport": "simulation",
            "message": decision.message,
            "status": "DELIVERED" if event.delivery_ok else "FAILED",
        })
        self.actions.append("simulated_delivery")
        if decision.attention in ("ACTIVE", "URGENT_OVERRIDE"):
            day = event.at.date()
            self.notification_counts[day] = self.notification_counts.get(day, 0) + 1
            self.last_active = event.at

    def step(self, event: Event) -> Decision:
        self.actions = []
        self.changes = {}
        self.writes = {}
        reports = self.sense(event)
        directive = None
        if event.id in self.seen_ids:
            if event.kind in CLOSE_EVENTS:
                decision = Decision("GUNU_BITIR", "DUPLICATE", "Bu olay kimliği daha önce işlendi.",
                                    close_result="NO_ACTION", close_target=close_day(event))
            else:
                decision = Decision("Replay Kimliği", "DUPLICATE", "Bu olay kimliği daha önce işlendi.")
        else:
            self.seen_ids.add(event.id)
            decision = self.decide(event, reports)
            if decision.close_result != "NO_ACTION":
                directives = self.directives()
                self.write_commander(event, decision, directives)
                if decision.close_result == "CLOSED":
                    self.write_daily_note(decision.close_target, event.kind == "auto_close")
                directive = {"recipient": "Forcer", "text": directives["Forcer"]}
                self.update_forcer_report(event.at, directives["Forcer"])
        self.trace.append({
            "id": event.id,
            "at": event.at.isoformat(),
            "input": event.input,
            "event": event.kind,
            "reports": reports,
            "policy": decision.policy,
            "priority": f"Tier {decision.priority}" if decision.priority is not None else None,
            "protocol": self.protocol,
            "attention": decision.attention,
            "reason": decision.reason,
            "intended_recipient": decision.intended_recipient,
            "directive": directive,
            "notification_attempted": False,
            "notification_emitted": False,
            "delivery_status": None,
            "close_result": decision.close_result,
            "close_target": decision.close_target.isoformat() if decision.close_target is not None else None,
            "actions": self.actions,
            "changes": self.changes,
        })
        return decision

    def record_delivery(self, event: Event, decision: Decision) -> None:
        if decision.message is not None:
            self.collect_delivery(event, decision)
            self.trace[-1].update(
                notification_attempted=True,
                notification_emitted=event.delivery_ok,
                delivery_status=self.outbox[-1]["status"],
            )


def replay(scenario: Scenario, directory: Path, *, resume: bool = False) -> list[dict]:
    if not resume:
        directory.mkdir(parents=True, exist_ok=False)
    karargah = Karargah(scenario.initial_closed_day)
    with writer_lock(directory):
        workspace = Workspace(directory, scenario)
        progress = workspace.read_progress(len(scenario.events))
        for index, event in enumerate(scenario.events):
            decision = karargah.step(event)
            record = None
            if decision.close_result == "CLOSED":
                target = decision.close_target
                names = ("STATE.md", "CONTEXT_BRIDGE.md", f"memory/{target.isoformat()}.md")
                record = CloseRecord(target, event.id, event.kind, index, {
                    name: sha256(karargah.writes[name]).hexdigest() for name in names
                })
            if index < progress:
                if record is not None:
                    workspace.verify_completed_close(record)
                # Reconstruct accounting only. The committed prefix never writes files.
                karargah.record_delivery(event, decision)
                continue
            workspace.apply(karargah.writes, record)
            karargah.record_delivery(event, decision)
            workspace.write("outbox.json", json_bytes(karargah.outbox))
            workspace.write("trace.json", json_bytes(karargah.trace))
            workspace.advance(index + 1)
    return karargah.trace
