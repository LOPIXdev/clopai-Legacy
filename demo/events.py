"""Synthetic input for the offline CLOPAI replay."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import unicodedata


# The staged policies specify Istanbul UTC+3. The replay never reads the host clock.
ISTANBUL = timezone(timedelta(hours=3), "Europe/Istanbul")

COMMANDS = {
    "odak modu": "focus",
    "calisiyorum": "focus",
    "calisma zamani": "focus",
    "rahatsiz etme": "focus",
    "bitti": "focus_end",
    "gunu bitir": "manual_close",
    "gun bitti": "manual_close",
    "iyi geceler": "manual_close",
    "kapat": "manual_close",
}


@dataclass(frozen=True)
class MinderReport:
    as_of: datetime
    text: str
    tier: int
    deadline: datetime | None
    official: bool


@dataclass(frozen=True)
class Event:
    id: str
    at: datetime
    kind: str
    input: dict
    report: MinderReport | None = None
    delivery_ok: bool = True


@dataclass(frozen=True)
class Scenario:
    events: list[Event]
    initial_closed_day: date | None = None


def normalize_command(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


def parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Zaman, UTC ofseti olan ISO 8601 metni olmalı.")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Zaman, UTC ofseti olan ISO 8601 metni olmalı.")
    return parsed.astimezone(ISTANBUL)


def read_report(row: object, at: datetime) -> MinderReport | None:
    if row is None:
        return None
    if not isinstance(row, dict):
        raise ValueError("MINDER raporu nesne veya null olmalı.")
    as_of = parse_time(row.get("as_of"))
    if as_of > at:
        raise ValueError("MINDER raporu olay zamanından ileri tarihli olamaz.")
    text = row.get("text")
    tier = row.get("tier")
    official = row.get("official", False)
    if not isinstance(text, str) or not text.strip() or text.splitlines() != [text]:
        raise ValueError("MINDER özeti boş olmayan tek satır olmalı.")
    if type(tier) is not int or tier not in (1, 2, 3):
        raise ValueError("MINDER Tier değeri 1, 2 veya 3 olmalı.")
    if type(official) is not bool:
        raise ValueError("official true veya false olmalı.")
    deadline = parse_time(row["deadline"]) if "deadline" in row else None
    if official and deadline is None:
        raise ValueError("Resmi deadline için deadline zamanı gerekli.")
    return MinderReport(as_of, text.strip(), tier, deadline, official)


def read_event(row: object) -> Event:
    if not isinstance(row, dict):
        raise ValueError("Her olay bir JSON nesnesi olmalı.")
    event_id = row.get("id")
    if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", event_id):
        raise ValueError("id 1–64 harf, rakam, nokta, tire veya alt çizgi içermeli.")
    at = parse_time(row.get("at"))
    kind = row.get("kind")
    if kind == "user":
        text = row.get("text")
        command = COMMANDS.get(normalize_command(text)) if isinstance(text, str) else None
        if command is None:
            raise ValueError("Bilinmeyen Komutan komutu.")
        delivery_ok = row.get("delivery_ok", True)
        if "delivery_ok" in row and (command != "manual_close" or type(delivery_ok) is not bool):
            raise ValueError("delivery_ok yalnızca manuel kapanış için true veya false olabilir.")
        return Event(event_id, at, command, row, delivery_ok=delivery_ok)
    if "delivery_ok" in row:
        raise ValueError("delivery_ok yalnızca manuel kapanış için kullanılabilir.")
    if kind == "minder":
        return Event(event_id, at, kind, row, read_report(row.get("report"), at))
    if kind in ("heartbeat", "morning_briefing", "auto_close"):
        return Event(event_id, at, kind, row)
    raise ValueError("Bilinmeyen replay olay türü.")


def load_scenario(path: Path) -> Scenario:
    root = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(root, dict) or not isinstance(root.get("events"), list) or not root["events"]:
        raise ValueError("Senaryo boş olmayan bir events dizisi içermeli.")
    events = []
    for number, row in enumerate(root["events"], 1):
        try:
            event = read_event(row)
            if events and event.at < events[-1].at:
                raise ValueError("Olaylar zaman sırasıyla verilmelidir.")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Olay {number}: {exc}") from exc
        events.append(event)

    closed = root.get("initial_closed_day")
    if closed is None:
        return Scenario(events)
    if not isinstance(closed, str):
        raise ValueError("initial_closed_day YYYY-MM-DD biçiminde olmalı.")
    day = date.fromisoformat(closed)
    if day.isoformat() != closed or day > events[0].at.date():
        raise ValueError("initial_closed_day ilk olayın yerel tarihinden sonra olamaz ve YYYY-MM-DD olmalı.")
    return Scenario(events, day)
