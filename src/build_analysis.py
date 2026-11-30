"""Merge population and HIRA facility counts into regional indicators."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# HIRA uses its own two-digit province prefixes; map them to resident-register codes.
HIRA_TO_POP_PREFIX = {
    "11": "11", "21": "26", "22": "27", "23": "28", "24": "29",
    "25": "30", "26": "31", "31": "41", "32": "51", "33": "43",
    "34": "44", "35": "52", "36": "46", "37": "47", "38": "48",
    "39": "50", "41": "36",
}


def normalize_hira_region(row: pd.Series) -> str:
    name = str(row["C1_NM"]).strip()
    prefix = str(row["hira_prefix"])
    # HIRA may write "수원시 장안구" or "고양시 일산 서구";
    # resident-register labels are "장안구" and "일산서구".
    if prefix in {"31", "33", "34", "35", "37", "38"} and " " in name:
        first, remainder = name.split(" ", 1)
        if first.endswith("시"):
            name = remainder.replace(" ", "")
    if prefix == "21" and name == "진구":
        name = "부산진구"
    if prefix == "41" and name == "세종시":
        name = "세종특별자치시"
    return name


def main() -> None:
    raw = Path("data/raw")
    population_path = raw / "population_by_sigungu_2016_2025.csv"
    hira_path = raw / "hira_facility_counts_q4_2016_2025.csv"
    if not population_path.exists() or not hira_path.exists():
        raise SystemExit("Population and HIRA raw CSV files must both exist.")

    pop = pd.read_csv(population_path, dtype={"region_code": str})
    hira = pd.read_csv(hira_path, dtype={"C1": str})
    population_rows_before_filter = len(pop)

    # Remove only city subtotals that have subordinate gu rows.
    # Do not remove the child gu rows that happen to share the same 4-digit prefix.
    parent_codes: set[tuple[int, str]] = set()
    for year, group in pop.groupby("year"):
        codes = group["region_code"].dropna().astype(str).tolist()
        code_set = set(codes)
        for code in codes:
            if code.endswith("0") and any(
                other != code and other.startswith(code[:4]) for other in code_set
            ):
                parent_codes.add((int(year), code))
    pop["is_parent_city_aggregate"] = [
        (int(year), str(code)) in parent_codes
        for year, code in zip(pop["year"], pop["region_code"])
    ]
    dropped_parent_city_aggregates = int(pop["is_parent_city_aggregate"].sum())
    pop = pop[~pop["is_parent_city_aggregate"]].copy()
    pop = pop.drop(columns=["is_parent_city_aggregate"])
    pop["region_prefix"] = pop["region_code"].str[:2]
    pop["join_key"] = pop["region_prefix"] + "|" + pop["region_name"].astype(str)

    hira["region_suffix"] = hira["C1"].astype(str).str.rsplit(".", n=1).str[-1]
    # Six-digit HIRA codes represent Si/Gun/Gu rows; two-digit codes are province totals.
    hira = hira[hira["region_suffix"].str.fullmatch(r"\d{6}")].copy()
    hira["hira_prefix"] = hira["region_suffix"].str[:2]
    hira["region_prefix"] = hira["hira_prefix"].map(HIRA_TO_POP_PREFIX)
    hira = hira[hira["region_prefix"].notna()].copy()
    hira["region_name_normalized"] = hira.apply(normalize_hira_region, axis=1)
    hira["join_key"] = hira["region_prefix"] + "|" + hira["region_name_normalized"]
    hira["DT"] = pd.to_numeric(hira["DT"], errors="coerce")

    facility = hira.pivot_table(
        index=["reference_year", "join_key"],
        columns="C2_NM",
        values="DT",
        aggfunc="first",
    ).reset_index()
    facility.columns.name = None
    merged = pop.merge(
        facility,
        left_on=["year", "join_key"],
        right_on=["reference_year", "join_key"],
        how="left",
    )
    merged = merged.drop(columns=["reference_year"], errors="ignore")
    if "계" in merged.columns:
        merged["institutions_per_10000_elderly"] = (
            merged["계"] / merged["elderly_population"] * 10000
        )
    else:
        merged["institutions_per_10000_elderly"] = pd.NA

    # Missing source values remain missing; they are never converted to zero.
    merged["data_coverage"] = merged["계"].notna() if "계" in merged.columns else False
    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    target = out / "regional_healthcare_indicators_2016_2025.csv"
    merged.to_csv(target, index=False, encoding="utf-8-sig")

    audit = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "population_rows_before_filter": population_rows_before_filter,
        "dropped_parent_city_aggregates": dropped_parent_city_aggregates,
        "population_sigungu_rows": int(len(pop)),
        "hira_district_rows": int(len(hira)),
        "merged_rows": int(len(merged)),
        "matched_rows": int(merged["data_coverage"].sum()),
        "unmatched_rows": int((~merged["data_coverage"]).sum()),
        "match_rate_pct": round(float(merged["data_coverage"].mean() * 100), 2),
        "facility_categories": [c for c in facility.columns if c not in {"reference_year", "join_key"}],
        "note": "병상 수는 별도 지표로 추가 예정. 미매칭 지역은 0으로 대체하지 않고 결측으로 유지.",
    }
    (out / "merge_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == "__main__":
    main()
