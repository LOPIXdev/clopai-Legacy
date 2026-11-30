"""Single-writer, restartable scratch storage for a fixed offline scenario."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path

from .events import Scenario


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


@contextmanager
def writer_lock(directory: Path):
    # Keep one stable lock file. Closing the descriptor releases the OS lock,
    # including after process termination.
    with (directory / "writer.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise BlockingIOError("Karargâh başka bir replay tarafından kullanılıyor.") from exc
        yield


def replace_bytes(path: Path, content: bytes) -> None:
    """Publish one file at a time, skipping identical bytes on recovery."""
    if path.exists() and path.read_bytes() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        with temporary.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class CloseRecord:
    day: date
    event_id: str
    origin: str
    index: int
    artifacts: dict[str, str]

    @property
    def path(self) -> str:
        return f"state/day-close/{self.day.isoformat()}.json"

    def content(self, status: str) -> bytes:
        return json_bytes({
            "key": f"GUNU_BITIR/Europe-Istanbul/{self.day.isoformat()}",
            "status": status,
            "event_id": self.event_id,
            "origin": self.origin,
            "index": self.index,
            "artifacts": self.artifacts,
        })


class Workspace:
    def __init__(self, directory: Path, scenario: Scenario):
        self.directory = directory
        initial = scenario.initial_closed_day
        payload = [initial.isoformat() if initial else None, [event.input for event in scenario.events]]
        self.fingerprint = sha256(json_bytes(payload)).hexdigest()

    def read_progress(self, event_count: int) -> int:
        path = self.directory / "run.json"
        if not path.exists():
            if any(p.name not in ("writer.lock", "run.json.tmp") for p in self.directory.iterdir()):
                raise ValueError("Karargâh kayıt dosyası yok. Temiz bir çıktı dizini kullanın.")
            self.advance(0)
            return 0
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or data.get("version") != 2 or data.get("scenario") != self.fingerprint:
            raise ValueError("Devam etmek için aynı L2 senaryosu ve Karargâh gerekli.")
        index = data.get("next_event")
        if type(index) is not int or not 0 <= index <= event_count:
            raise ValueError("Karargâh ilerleme kaydı geçersiz.")
        return index

    def advance(self, next_event: int) -> None:
        self.write("run.json", json_bytes({
            "version": 2, "scenario": self.fingerprint, "next_event": next_event,
        }))

    def write(self, path: str, payload: bytes) -> None:
        replace_bytes(self.directory / path, payload)

    def verify_completed_close(self, record: CloseRecord) -> None:
        path = self.directory / record.path
        if not path.is_file() or path.read_bytes() != record.content("committed"):
            raise ValueError("Tamamlanan gun kapatma kaydi eksik veya beklenmeyen icerikte.")

    def apply(self, writes: dict[str, bytes], record: CloseRecord | None) -> None:
        if record is not None:
            path = self.directory / record.path
            if not path.exists():
                self.write(record.path, record.content("pending"))
            elif path.read_bytes() not in (record.content("pending"), record.content("committed")):
                raise ValueError("Bu tarih icin uyumsuz bir gun kapatma kaydi var.")

        for path, content in writes.items():
            self.write(path, content)

        if record is not None:
            for path, expected in record.artifacts.items():
                if sha256((self.directory / path).read_bytes()).hexdigest() != expected:
                    raise OSError(f"Kapanis dosyasi dogrulanamadi: {path}")
            self.write(record.path, record.content("committed"))
