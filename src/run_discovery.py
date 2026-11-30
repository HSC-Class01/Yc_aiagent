"""Run a safe KOSIS table discovery smoke test and save results as an artifact."""
from __future__ import annotations

import json
import os
from pathlib import Path

from src.kosis_client import KosisClient

QUERIES = [
    "시군구별 연령별 주민등록인구",
    "시군구별 종별 요양기관 현황",
    "시군구별 의료기관 병상 수",
]


def main() -> None:
    client = KosisClient()
    out = Path("discovery")
    out.mkdir(exist_ok=True)
    summary = []
    for query in QUERIES:
        try:
            result = client.search_tables(query, count=100)
            path = out / ({"시군구별 연령별 주민등록인구": "population",
                           "시군구별 종별 요양기관 현황": "medical_facilities",
                           "시군구별 의료기관 병상 수": "beds"}[query] + ".json")
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            count = len(result) if isinstance(result, list) else None
            summary.append({"query": query, "status": "success", "result_count": count,
                            "saved_to": str(path)})
            print(f"[OK] {query}: response saved")
        except Exception as exc:
            # Exception text from the client is designed not to contain the request URL/API key.
            summary.append({"query": query, "status": "error", "message": str(exc)})
            print(f"[ERROR] {query}: {exc}")
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if any(item["status"] == "error" for item in summary):
        raise SystemExit("One or more KOSIS searches failed. See the workflow log and artifact.")


if __name__ == "__main__":
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    main()
