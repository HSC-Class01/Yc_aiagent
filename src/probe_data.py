"""Probe the verified HIRA facility table with a bounded one-quarter data request."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from src.kosis_client import KosisClient

def main() -> None:
    if not os.getenv("KOSIS_API_KEY"):
        raise SystemExit("KOSIS_API_KEY secret is missing.")
    client = KosisClient()
    # Verified from KOSIS metadata: HIRA district x institution-type table,
    # quarterly series from 2009 Q1 through 2026 Q2.
    payload = client.get_table_data(
        org_id="354",
        table_id="DT_HIRA4B",
        item_id="ALL",
        obj_l1="ALL",
        start="202504",
        end="202504",
        frequency="Q",
        objL2="ALL",
    )
    rows = payload if isinstance(payload, list) else []
    if not rows and isinstance(payload, dict):
        for key in ("data", "result", "list", "items"):
            if isinstance(payload.get(key), list):
                rows = payload[key]
                break
    out = Path("discovery")
    out.mkdir(exist_ok=True)
    result = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {"org_id": "354", "table_id": "DT_HIRA4B"},
        "period": "2025 Q4",
        "row_count": len(rows),
        "sample_rows": rows[:20],
        "response": payload,
    }
    (out / "hira_facility_data_probe.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"HIRA data endpoint returned {len(rows)} rows for 2025 Q4.")
    if not rows:
        raise SystemExit("No data rows returned; inspect discovery/hira_facility_data_probe.json.")

if __name__ == "__main__":
    main()
