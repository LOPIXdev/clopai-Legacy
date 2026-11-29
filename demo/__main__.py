from argparse import ArgumentParser
from pathlib import Path
import sys

from .events import load_events
from .replay import replay


def main() -> int:
    parser = ArgumentParser(description="C-LOPAI Komutan | Çevrimdışı Karargâh senaryosu")
    parser.add_argument("--fixture", type=Path, required=True, help="Sentetik JSON olay dizisi")
    parser.add_argument("--output", type=Path, required=True, help="Yeni Karargâh dizini")
    args = parser.parse_args()

    try:
        events = load_events(args.fixture)
        entries = replay(events, args.output)
    except (OSError, ValueError) as exc:
        print(f"Karargâh hatası: {exc}", file=sys.stderr)
        return 1

    print(f"C-LOPAI Komutan | Karargâh: {args.output}")
    for entry in entries:
        outcome = entry["result"] or entry["attention"]
        print(f"{entry['at']}  {entry['event']:<17} {outcome:<15} {entry['reason']}")
    print("Karar izi: trace.json | Benzetilmiş teslimatlar: outbox.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
