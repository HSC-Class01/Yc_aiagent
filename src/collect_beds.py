"""Collect annual total beds and beds-per-1,000 residents by Si/Gun/Gu (2016-2025)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ORG_ID = "101"
TABLE_ID = "DT_1YL20971"
YEARS = range(2016, 2026)


def rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("data", "result", "list", "items"):
            if isinstance(payload.get(key), list):
                return [x for x in payload[key] if isinstance(x, dict)]
        if payload.get("err") or payload.get("errMsg"):
            raise RuntimeError(f"KOSIS API error: {payload}")
    return []


def main() -> None:
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    from src.kosis_client import KosisClient

    client = KosisClient(timeout=60)
    collected: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []

    for year in YEARS:
        payload = client.get_table_data(
            org_id=ORG_ID,
            table_id=TABLE_ID,
            item_id="ALL",
            obj_l1="ALL",
            start=str(year),
            end=str(year),
            frequency="Y",
        )
        data = rows(payload)
        if not data:
            raise RuntimeError(f"No bed data returned for {year}.")
        df = pd.DataFrame(data)
        required = {"C1", "C1_NM", "ITM_ID", "DT"}
        if not required.issubset(df.columns):
            raise RuntimeError(f"Unexpected bed-table columns: {list(df.columns)}")
        df["C1"] = df["C1"].astype(str)
        df = df[df["C1"].str.fullmatch(r"\d{5}")].copy()
        df["DT"] = pd.to_numeric(df["DT"].astype(str).str.replace(",", ""), errors="coerce")
        pivot = df.pivot_table(
            index=["C1", "C1_NM"],
            columns="ITM_ID",
            values="DT",
            aggfunc="first",
        ).reset_index()
        pivot.columns.name = None
        pivot = pivot.rename(columns={
            "C1": "region_code",
            "C1_NM": "region_name",
            "T001": "total_beds",
            "T002": "beds_source_population",
            "T10": "beds_per_1000",
        })
        for required_item in ("total_beds", "beds_source_population", "beds_per_1000"):
            if required_item not in pivot.columns:
                pivot[required_item] = pd.NA
        pivot["year"] = year
        collected.extend(pivot.to_dict(orient="records"))
        audit.append({
            "year": year,
            "source_rows": len(data),
            "sigungu_rows": len(pivot),
            "available_bed_values": int(pivot["total_beds"].notna().sum()),
            "available_rate_values": int(pivot["beds_per_1000"].notna().sum()),
        })
        print(f"{year}: {len(pivot)} district rows")

    out = Path("data/raw")
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "beds_by_sigungu_2016_2025.csv"
    pd.DataFrame(collected).to_csv(csv_path, index=False, encoding="utf-8-sig")
    (out / "beds_collection_audit.json").write_text(
        json.dumps({
            "source": "KOSIS",
            "org_id": ORG_ID,
            "table_id": TABLE_ID,
            "item_ids": {
                "T001": "총병상수",
                "T002": "주민등록인구",
                "T10": "인구 천명당 의료기관병상수",
            },
            "period": "annual, 2016-2025",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "years": audit,
            "total_rows": len(collected),
            "note": "총병상수는 원 통계표의 T001 값이며, 비율은 T10 값을 그대로 보존.",
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved {len(collected)} rows to {csv_path}")


if __name__ == "__main__":
    main()
