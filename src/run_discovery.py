"""Discover KOSIS statistical-table candidates and fetch their metadata."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.kosis_client import KosisClient

QUERIES = {
    "population_age": "시군구별 연령별 주민등록인구",
    "medical_facilities": "시군구별 종별 요양기관 현황",
    "hospital_beds": "시군구별 의료기관 병상 수",
    "elderly_population": "시군구별 고령인구",
}


def as_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("data", "result", "list", "items"):
            if isinstance(payload.get(key), list):
                return [item for item in payload[key] if isinstance(item, dict)]
    return []


def get_value(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if row.get(key) not in (None, ""):
            return row[key]
    return None


def main() -> None:
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    client = KosisClient()
    out = Path("discovery")
    out.mkdir(exist_ok=True)
    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "notice": "검색 후보입니다. 지역 단위·기간·지표 정의 검증 전에는 확정 통계표가 아닙니다.",
        "queries": {},
    }

    for purpose, query in QUERIES.items():
        section: dict[str, Any] = {"query": query, "candidates": [], "error": None}
        try:
            raw = client.search_tables(query, count=100)
            candidates = as_rows(raw)
            section["candidate_count"] = len(candidates)
            section["raw_search_response"] = raw
            for row in candidates[:12]:
                org_id = get_value(row, "ORG_ID", "orgId", "org_id")
                tbl_id = get_value(row, "TBL_ID", "tblId", "tbl_id")
                item: dict[str, Any] = {
                    "org_id": org_id,
                    "table_id": tbl_id,
                    "table_name": get_value(row, "TBL_NM", "tblNm", "tbl_nm"),
                    "organization_name": get_value(row, "ORG_NM", "orgNm", "org_nm"),
                    "metadata": {},
                    "metadata_errors": {},
                }
                if org_id and tbl_id:
                    for meta_type in ("TBL", "PRD", "ITM"):
                        try:
                            item["metadata"][meta_type] = client.get_table_meta(
                                org_id=str(org_id), table_id=str(tbl_id), meta_type=meta_type
                            )
                        except Exception as exc:
                            item["metadata_errors"][meta_type] = str(exc)[:500]
                section["candidates"].append(item)
        except Exception as exc:
            section["error"] = str(exc)[:1000]
        report["queries"][purpose] = section

    target = out / "kosis_table_discovery.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"검색 결과 저장: {target}")
    for purpose, section in report["queries"].items():
        print(f"[{purpose}] 후보 {len(section['candidates'])}개")
        if section["error"]:
            print(f"  검색 오류: {section['error']}")
    if all(not section["candidates"] for section in report["queries"].values()):
        raise SystemExit("통계표 후보를 찾지 못했습니다. discovery artifact와 로그를 확인하세요.")


if __name__ == "__main__":
    main()
