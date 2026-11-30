"""Collect quarterly HIRA institution counts at year-end for 2016-2025."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.kosis_client import KosisClient

ORG_ID = "354"
TABLE_ID = "DT_HIRA4B"
YEARS = range(2016, 2026)


def to_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("data", "result", "list", "items"):
            if isinstance(payload.get(key), list):
                return [row for row in payload[key] if isinstance(row, dict)]
        if payload.get("err") or payload.get("errMsg"):
            raise RuntimeError(f"KOSIS API error: {payload}")
    return []


def main() -> None:
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    client = KosisClient(timeout=60)
    collected: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []

    for year in YEARS:
        period = f"{year}04"  # KOSIS quarterly code: YYYYQQ; 04 = Q4
        payload = client.get_table_data(
            org_id=ORG_ID,
            table_id=TABLE_ID,
            item_id="ALL",
            obj_l1="ALL",
            start=period,
            end=period,
            frequency="Q",
            objL2="ALL",
        )
        rows = to_rows(payload)
        if not rows:
            raise RuntimeError(f"No HIRA facility rows returned for {year} Q4.")
        for row in rows:
            row["reference_year"] = year
        collected.extend(rows)
        audit.append({"year": year, "period": period, "row_count": len(rows)})
        print(f"{year} Q4: {len(rows)} rows")

    df = pd.DataFrame(collected)
    required = {"DT"}
    if not required.issubset(df.columns):
        raise RuntimeError(f"Unexpected KOSIS response columns: {list(df.columns)}")
    df["DT"] = pd.to_numeric(df["DT"].astype(str).str.replace(",", ""), errors="coerce")
    out = Path("data/raw")
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "hira_facility_counts_q4_2016_2025.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    audit_path = out / "hira_facility_counts_audit.json"
    audit_path.write_text(
        json.dumps({
            "source": "KOSIS",
            "org_id": ORG_ID,
            "table_id": TABLE_ID,
            "period_selection": "Q4 snapshot for each year, 2016-2025",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "years": audit,
            "total_rows": len(df),
            "columns": list(df.columns),
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved {len(df)} rows to {csv_path}")


if __name__ == "__main__":
    main()
