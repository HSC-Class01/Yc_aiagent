"""Collect annual total and 65+ population by Korean Si/Gun/Gu."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.kosis_client import KosisClient

ORG_ID = "101"
TABLE_ID = "DT_1B04006"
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
    client = KosisClient(timeout=60)

    # ITM metadata contains both district and age classification codes.
    metadata = rows(client.get_table_meta(org_id=ORG_ID, table_id=TABLE_ID, meta_type="ITM"))
    elderly_codes = []
    for item in metadata:
        if item.get("OBJ_NM") != "연령별":
            continue
        label = str(item.get("ITM_NM", ""))
        if re.match(r"^(?:6[5-9]|[7-9]\d|100)세", label):
            elderly_codes.append(str(item["ITM_ID"]))
    if not elderly_codes:
        raise RuntimeError("Could not identify 65+ age codes in KOSIS metadata.")
    requested_age_codes = ["000", *elderly_codes]

    results: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    for year in YEARS:
        payload = client.get_table_data(
            org_id=ORG_ID,
            table_id=TABLE_ID,
            item_id="T2",  # 총인구수
            obj_l1="ALL",  # all administrative districts
            start=str(year),
            end=str(year),
            frequency="Y",
            objL2=" ".join(requested_age_codes),
        )
        data = rows(payload)
        if not data:
            raise RuntimeError(f"No population data returned for {year}.")
        df = pd.DataFrame(data)
        required = {"DT"}
        if not required.issubset(df.columns):
            raise RuntimeError(f"Unexpected population columns: {list(df.columns)}")
        region_code_col = "C1" if "C1" in df.columns else None
        region_name_col = "C1_NM" if "C1_NM" in df.columns else None
        age_code_col = "C2" if "C2" in df.columns else None
        age_name_col = "C2_NM" if "C2_NM" in df.columns else None
        if not all((region_code_col, region_name_col, age_code_col, age_name_col)):
            raise RuntimeError(f"Missing region/age classifier columns: {list(df.columns)}")
        df["DT"] = pd.to_numeric(df["DT"].astype(str).str.replace(",", ""), errors="coerce")
        df[region_code_col] = df[region_code_col].astype(str)
        # Keep actual 5-digit Si/Gun/Gu rows, not province or national subtotals.
        df = df[df[region_code_col].str.fullmatch(r"\d{5}")]
        if df.empty:
            raise RuntimeError(f"No 5-digit Si/Gun/Gu codes found for {year}.")
        df["is_total"] = (df[age_code_col].astype(str) == "000") | (df[age_name_col] == "계")
        df["is_elderly"] = df[age_code_col].astype(str).isin(elderly_codes)
        total = (
            df[df["is_total"]]
            .groupby([region_code_col, region_name_col], as_index=False)["DT"]
            .sum(min_count=1)
            .rename(columns={"DT": "total_population"})
        )
        elderly = (
            df[df["is_elderly"]]
            .groupby([region_code_col, region_name_col], as_index=False)["DT"]
            .sum()
            .rename(columns={"DT": "elderly_population"})
        )
        merged = total.merge(elderly, on=[region_code_col, region_name_col], how="outer")
        merged["year"] = year
        merged["elderly_ratio_pct"] = (
            merged["elderly_population"] / merged["total_population"] * 100
        )
        merged = merged.rename(columns={
            region_code_col: "region_code",
            region_name_col: "region_name",
        })
        results.extend(merged.to_dict(orient="records"))
        audit.append({
            "year": year,
            "source_rows": len(data),
            "sigungu_rows": len(merged),
            "elderly_age_categories": len(elderly_codes),
        })
        print(f"{year}: {len(merged)} Si/Gun/Gu rows")

    out = Path("data/raw")
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "population_by_sigungu_2016_2025.csv"
    pd.DataFrame(results).to_csv(csv_path, index=False, encoding="utf-8-sig")
    (out / "population_collection_audit.json").write_text(
        json.dumps({
            "source": "KOSIS",
            "org_id": ORG_ID,
            "table_id": TABLE_ID,
            "item_id": "T2",
            "population_definition": "주민등록 총인구수",
            "elderly_definition": "65세 이상 연령별 인구 합계",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "years": audit,
            "total_rows": len(results),
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved {len(results)} rows to {csv_path}")


if __name__ == "__main__":
    main()
