"""Probe real KOSIS data endpoints for HIRA and population tables."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.kosis_client import KosisClient


def to_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("data", "result", "list", "items"):
            if isinstance(payload.get(key), list):
                return [row for row in payload[key] if isinstance(row, dict)]
    return []


def main() -> None:
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    client = KosisClient(timeout=60)
    out = Path("discovery")
    out.mkdir(exist_ok=True)

    # HIRA: district x institution type, quarterly series.
    hira_payload = client.get_table_data(
        org_id="354", table_id="DT_HIRA4B", item_id="ALL",
        obj_l1="ALL", start="202504", end="202504",
        frequency="Q", objL2="ALL",
    )
    hira_rows = to_rows(hira_payload)
    if not hira_rows:
        raise SystemExit(f"No HIRA rows returned: {str(hira_payload)[:500]}")
    (out / "hira_facility_data_probe.json").write_text(
        json.dumps({
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "table": "354/DT_HIRA4B",
            "period": "2025 Q4",
            "row_count": len(hira_rows),
            "columns": list(hira_rows[0]),
            "sample_rows": hira_rows[:10],
        }, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"HIRA data endpoint returned {len(hira_rows)} rows for 2025 Q4.")

    # Population: fetch total population plus 65+ age codes for all districts.
    meta_payload = client.get_table_meta(
        org_id="101", table_id="DT_1B04006", meta_type="ITM"
    )
    meta_rows = to_rows(meta_payload)
    elderly_codes = [
        str(item["ITM_ID"]) for item in meta_rows
        if item.get("OBJ_NM") == "연령별"
        and re.match(r"^(?:6[5-9]|[7-9]\d|100)세", str(item.get("ITM_NM", "")))
    ]
    if not elderly_codes:
        raise SystemExit("Could not identify 65+ age codes from population metadata.")
    pop_payload = client.get_table_data(
        org_id="101", table_id="DT_1B04006", item_id="T2",
        obj_l1="ALL", start="2025", end="2025",
        frequency="Y", objL2=" ".join(["000", *elderly_codes]),
    )
    pop_rows = to_rows(pop_payload)
    if not pop_rows:
        raise SystemExit(f"No population rows returned: {str(pop_payload)[:500]}")
    (out / "population_data_probe.json").write_text(
        json.dumps({
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "table": "101/DT_1B04006",
            "period": "2025",
            "elderly_age_code_count": len(elderly_codes),
            "row_count": len(pop_rows),
            "columns": list(pop_rows[0]),
            "sample_rows": pop_rows[:10],
        }, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Population data endpoint returned {len(pop_rows)} rows for 2025.")


    # Bed availability indicator: official KOSIS e-local indicator.
    bed_meta = client.get_table_meta(
        org_id="101", table_id="DT_1YL20971", meta_type="ITM"
    )
    bed_periods = client.get_table_meta(
        org_id="101", table_id="DT_1YL20971", meta_type="PRD"
    )
    bed_payload = client.get_table_data(
        org_id="101", table_id="DT_1YL20971", item_id="ALL",
        obj_l1="ALL", start="2025", end="2025", frequency="Y",
    )
    bed_rows = to_rows(bed_payload)
    bed_meta_rows = to_rows(bed_meta)
    bed_prd_rows = to_rows(bed_periods)
    (out / "beds_per_1000_probe.json").write_text(
        json.dumps({
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "table": "101/DT_1YL20971",
            "period": "2025",
            "metadata_row_count": len(bed_meta_rows),
            "period_metadata": bed_prd_rows,
            "row_count": len(bed_rows),
            "columns": list(bed_rows[0]) if bed_rows else [],
            "sample_rows": bed_rows[:20],
            "metadata_sample": bed_meta_rows[:20],
            "response_excerpt": bed_payload if not bed_rows else None,
        }, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Bed-per-1,000 indicator returned {len(bed_rows)} rows for 2025.")
    if not bed_rows:
        raise SystemExit(f"No bed indicator rows returned: {str(bed_payload)[:500]}")


if __name__ == "__main__":
    main()
