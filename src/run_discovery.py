"""Discover KOSIS statistical-table candidates and metadata."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.kosis_client import KosisClient

QUERIES = {
    "population_age": [
        "행정구역별 1세별 주민등록인구",
        "시군구별 연령별 주민등록인구",
        "주민등록인구 연령별 시군구",
        "주민등록인구현황 연령별",
    ],
    "medical_facilities": ["시군구별 종별 요양기관 현황"],
    "hospital_beds": [
        "시군구별 병상수",
        "의료기관 종별 병상수",
        "의료기관 소재지 유형별 병상수",
        "병상수 시군구",
        "요양기관 병상수",
        "병원 병상수",
    ],
    "elderly_population": [
        "시군구별 65세 이상 인구",
        "고령인구 시군구별",
        "주요 연령계층별 추계인구 고령인구",
    ],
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
        "notice": "검색 후보이며 지역 단위·기간·지표 정의 검증 전에는 확정 통계표가 아닙니다.",
        "queries": {},
    }

    for purpose, query_list in QUERIES.items():
        section: dict[str, Any] = {
            "queries": query_list, "candidates": [], "errors": [], "candidate_count": 0
        }
        seen: set[tuple[str, str]] = set()
        for query in query_list:
            try:
                raw = client.search_tables(query, count=100)
                for row in as_rows(raw)[:10]:
                    org_id = get_value(row, "ORG_ID", "orgId", "org_id")
                    table_id = get_value(row, "TBL_ID", "tblId", "tbl_id")
                    if not org_id or not table_id:
                        continue
                    identity = (str(org_id), str(table_id))
                    if identity in seen:
                        continue
                    seen.add(identity)
                    candidate: dict[str, Any] = {
                        "org_id": str(org_id),
                        "table_id": str(table_id),
                        "table_name": get_value(row, "TBL_NM", "tblNm", "tbl_nm"),
                        "organization_name": get_value(row, "ORG_NM", "orgNm", "org_nm"),
                        "matched_query": query,
                        "metadata": {},
                        "metadata_errors": {},
                    }
                    for meta_type in ("TBL", "PRD", "ITM", "OBJ"):
                        try:
                            candidate["metadata"][meta_type] = client.get_table_meta(
                                org_id=str(org_id), table_id=str(table_id), meta_type=meta_type
                            )
                        except Exception as exc:
                            candidate["metadata_errors"][meta_type] = str(exc)[:500]
                    section["candidates"].append(candidate)
            except Exception as exc:
                section["errors"].append({"query": query, "message": str(exc)[:1000]})
        section["candidate_count"] = len(section["candidates"])
        report["queries"][purpose] = section

    target = out / "kosis_table_discovery.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"검색 결과 저장: {target}")
    for purpose, section in report["queries"].items():
        print(f"[{purpose}] 후보 {section['candidate_count']}개 / 검색 오류 {len(section['errors'])}건")
    if all(section["candidate_count"] == 0 for section in report["queries"].values()):
        raise SystemExit("통계표 후보를 찾지 못했습니다. discovery artifact와 로그를 확인하세요.")


if __name__ == "__main__":
    main()
