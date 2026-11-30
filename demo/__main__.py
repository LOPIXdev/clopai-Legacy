from argparse import ArgumentParser
from pathlib import Path
import sys

from .events import load_scenario
from .replay import replay


def main() -> int:
    parser = ArgumentParser(description="C-LOPAI Komutan | Çevrimdışı Karargâh senaryosu")
    parser.add_argument("--fixture", type=Path, required=True, help="Sentetik JSON senaryosu")
    parser.add_argument("--output", type=Path, required=True, help="Karargâh çıktı dizini")
    parser.add_argument("--resume", action="store_true", help="Aynı senaryonun mevcut Karargâhını sürdür")
    args = parser.parse_args()

    try:
        scenario = load_scenario(args.fixture)
        entries = replay(scenario, args.output, resume=args.resume)
    except (OSError, ValueError) as exc:
        print(f"Karargâh hatası: {exc}", file=sys.stderr)
        return 1

    print(f"C-LOPAI Komutan | Karargâh: {args.output}")
    for entry in entries:
        outcome = entry["close_result"] or entry["attention"]
        delivery = f" [{entry['delivery_status']}]" if entry["delivery_status"] else ""
        print(f"{entry['at']}  {entry['id']:<17} {outcome:<15} {entry['reason']}{delivery}")
    print("Karar izi: trace.json | Benzetilmiş teslimatlar: outbox.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
