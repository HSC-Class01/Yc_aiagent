"""Merge population, HIRA facility counts, and bed supply into regional indicators."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HIRA_TO_POP_PREFIX = {
    "11": "11", "21": "26", "22": "27", "23": "28", "24": "29",
    "25": "30", "26": "31", "31": "41", "32": "51", "33": "43",
    "34": "44", "35": "52", "36": "46", "37": "47", "38": "48",
    "39": "50", "41": "36",
}


def normalize_hira_region(row: pd.Series) -> str:
    name = str(row["C1_NM"]).strip()
    prefix = str(row["hira_prefix"])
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
    beds_path = raw / "beds_by_sigungu_2016_2025.csv"
    if not population_path.exists() or not hira_path.exists() or not beds_path.exists():
        raise SystemExit("Population, HIRA, and bed raw CSV files must all exist.")

    pop = pd.read_csv(population_path, dtype={"region_code": str})
    hira = pd.read_csv(hira_path, dtype={"C1": str})
    beds = pd.read_csv(beds_path, dtype={"region_code": str})
    population_rows_before_filter = len(pop)

    # Remove only city subtotals that have subordinate gu rows.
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
    ).drop(columns=["reference_year"], errors="ignore")

    # The bed indicator table uses HIRA-style province prefixes, not resident-register prefixes.
    beds["bed_prefix"] = beds["region_code"].str[:2]
    beds["region_prefix"] = beds["bed_prefix"].map(HIRA_TO_POP_PREFIX)
    beds = beds[beds["region_prefix"].notna()].copy()
    beds["join_key"] = beds["region_prefix"] + "|" + beds["region_name"].astype(str)
    bed_values = beds[
        ["year", "join_key", "total_beds", "beds_source_population", "beds_per_1000"]
    ]
    bed_source_coverage = bed_values[["year", "join_key"]].merge(
        pop[["year", "join_key"]].drop_duplicates(),
        on=["year", "join_key"],
        how="left",
        indicator=True,
    )
    beds_source_matched_rows = int((bed_source_coverage["_merge"] == "both").sum())
    beds_source_unmatched_rows = int((bed_source_coverage["_merge"] == "left_only").sum())
    merged = merged.merge(bed_values, on=["year", "join_key"], how="left")
    merged["beds_per_10000_elderly"] = (
        merged["total_beds"] / merged["elderly_population"] * 10000
    )

    if "계" in merged.columns:
        merged["institutions_per_10000_elderly"] = (
            merged["계"] / merged["elderly_population"] * 10000
        )
    else:
        merged["institutions_per_10000_elderly"] = pd.NA

    # Missing source values remain missing; they are never converted to zero.
    merged["data_coverage"] = merged["계"].notna() if "계" in merged.columns else False
    merged["beds_coverage"] = merged["total_beds"].notna()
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
        "beds_source_rows": int(len(beds)),
        "merged_rows": int(len(merged)),
        "matched_rows": int(merged["data_coverage"].sum()),
        "unmatched_rows": int((~merged["data_coverage"]).sum()),
        "match_rate_pct": round(float(merged["data_coverage"].mean() * 100), 2),
        "beds_matched_rows": int(merged["beds_coverage"].sum()),
        "beds_unmatched_rows": int((~merged["beds_coverage"]).sum()),
        "beds_match_rate_pct": round(float(merged["beds_coverage"].mean() * 100), 2),
        "beds_source_matched_rows": beds_source_matched_rows,
        "beds_source_unmatched_rows": beds_source_unmatched_rows,
        "beds_source_match_rate_pct": round(
            beds_source_matched_rows / len(bed_source_coverage) * 100, 2
        ) if len(bed_source_coverage) else 0.0,
        "facility_categories": [
            c for c in facility.columns if c not in {"reference_year", "join_key"}
        ],
        "note": "병상 수는 KOSIS T001 총병상수 및 T10 인구 천명당 병상수. 병상 통계가 시 단위 합계로만 공표된 지역은 하위 구에 배분하지 않음. 미매칭 지역은 0으로 대체하지 않고 결측으로 유지.",
    }
    (out / "merge_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == "__main__":
    main()
