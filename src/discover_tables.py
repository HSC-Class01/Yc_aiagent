"""Search KOSIS for candidate statistical tables without exposing the API key."""
from __future__ import annotations

import argparse
import json

from src.kosis_client import KosisClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", required=True, help="예: 병상 수")
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    result = KosisClient().search_tables(args.query, args.count)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
