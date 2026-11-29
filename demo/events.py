"""Validated inputs for the offline CLOPAI replay."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unicodedata


# The staged policies specify Istanbul UTC+3. Fixtures model that offset explicitly.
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
    text: str
    tier: int
    deadline: datetime | None
    official: bool


@dataclass(frozen=True)
class Event:
    at: datetime
    kind: str
    report: MinderReport | None = None
    delivery_ok: bool = True


def ascii_text(value: str) -> str:
    value = value.replace("ı", "i")
    folded = unicodedata.normalize("NFKD", value)
    return "".join(
        c for c in folded if not unicodedata.combining(c)
    ).encode("ascii", errors="replace").decode("ascii")


def parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Zaman, UTC ofseti olan ISO 8601 metni olmalı.")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Zaman, UTC ofseti olan ISO 8601 metni olmalı.")
    return parsed.astimezone(ISTANBUL)


def read_event(row: object) -> Event:
    if not isinstance(row, dict):
        raise ValueError("Her olay bir JSON nesnesi olmalı.")
    at = parse_time(row.get("at"))
    kind = row.get("kind")
    delivery_ok = row.get("delivery_ok", True)
    if type(delivery_ok) is not bool:
        raise ValueError("delivery_ok true veya false olmalı.")
    if kind == "user":
        text = row.get("text")
        if isinstance(text, str):
            normalized = ascii_text(text.casefold())
            command = COMMANDS.get(" ".join(normalized.split()))
            if command is not None:
                return Event(at, command, delivery_ok=delivery_ok)
        raise ValueError("Bilinmeyen Komutan komutu.")
    if kind == "minder":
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
        return Event(at, kind, MinderReport(text.strip(), tier, deadline, official), delivery_ok)
    if kind in ("heartbeat", "morning_briefing", "auto_close"):
        return Event(at, kind, delivery_ok=delivery_ok)
    raise ValueError("Bilinmeyen olay türü.")


def load_events(path: Path) -> list[Event]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Senaryo boş olmayan bir JSON olay dizisi olmalı.")
    events = []
    for number, row in enumerate(rows, 1):
        try:
            event = read_event(row)
            if events and event.at < events[-1].at:
                raise ValueError("Olaylar zaman sırasıyla verilmelidir.")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Olay {number}: {exc}") from exc
        events.append(event)
    return events
