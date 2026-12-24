"""Aggregate profile of the three real public address sets, for the technical report (main.ipynb).

Writes benchmarks/eda_sources.json: counts, shares and quantiles only. No address, name or
identifier leaves data/, so the file can be published (OpenStreetMap data is ODbL: aggregates
only). Needs the extracted sets in data/real/ (`ph-address fetch-philhealth`, `fetch-osm`,
`fetch-overture`).

    uv run python scripts/eda_sources.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ph_address.reference.gazetteer import load_gazetteer

OUT = Path("benchmarks/eda_sources.json")
REAL = Path("data/real")

# The column that holds the address text in each source, and the columns that hold a place
SOURCES = {
    "philhealth": {"text": "street", "town": "town", "province": "province", "zip": None},
    "osm": {"text": "site", "town": "city", "province": "province_tag", "zip": "postcode"},
    "overture": {"text": "freeform", "town": "locality", "province": None, "zip": "postcode"},
}


def filled(series: pd.Series) -> pd.Series:
    """True where a text cell holds something other than blanks (missing or empty is unfilled)."""
    return series.fillna("").astype(str).str.strip() != ""


def profile(name: str, spec: dict[str, str | None], gaz_regions: dict[str, str]) -> dict:
    """Counts and shares for one source; every value is an aggregate."""
    table = pd.read_parquet(REAL / name / "addresses.parquet")
    extract = json.loads((REAL / name / "extract.json").read_text(encoding="utf-8"))
    rows = len(table)
    dropped = extract.get("dropped", {})
    read = rows + sum(dropped.values())
    text = table[str(spec["text"])].fillna("").astype(str)
    words = text.str.split().str.len()
    out: dict = {
        "rows_read": read,
        "rows_kept": rows,
        "dropped": dropped,
        "by_half": extract.get("by_half", {}),
        # missing or empty cells per column, before any handling
        "unfilled_share": {
            col: round(float(1 - filled(table[col]).mean()), 4) for col in table.columns
        },
        "text_chars": {q: int(text.str.len().quantile(p)) for q, p in QUANTILES.items()},
        "text_words": {q: int(words.quantile(p)) for q, p in QUANTILES.items()},
        "has_comma": round(float(text.str.contains(",").mean()), 4),
        "town_written_share": round(float(filled(table[str(spec["town"])]).mean()), 4),
    }
    if spec["province"]:
        out["province_written_share"] = round(float(filled(table[spec["province"]]).mean()), 4)
    if spec["zip"]:
        zips = table[spec["zip"]].fillna("").astype(str).str.strip()
        out["zip_written_share"] = round(float((zips != "").mean()), 4)
        out["zip_four_digit_share"] = round(float(zips.str.fullmatch(r"\d{4}").mean()), 4)
    if "town_code" in table:
        out["town_matched_share"] = round(float(filled(table["town_code"]).mean()), 4)
        codes = table.loc[filled(table["town_code"]), "town_code"]
        towns = gaz.towns
        region = codes.map(lambda c: gaz_regions.get(towns[c].region_code) if c in towns else None)
        out["by_region"] = {str(k): int(v) for k, v in region.value_counts().items()}
        out["distinct_towns"] = int(codes.nunique())
    if name == "philhealth":
        out["by_list"] = {str(k): int(v) for k, v in table["list"].value_counts().items()}
        out["by_region"] = {str(k): int(v) for k, v in table["region"].value_counts().items()}
    if name == "osm":
        out["by_element"] = {str(k): int(v) for k, v in table["osm_type"].value_counts().items()}
    if name == "overture":
        out["by_dataset"] = {str(k): int(v) for k, v in table["dataset"].value_counts().items()}
    return out


QUANTILES = {"p10": 0.10, "median": 0.50, "p90": 0.90}

gaz = load_gazetteer()
report = {
    "psgc_edition": gaz.edition,
    "note": "Aggregates only; produced by scripts/eda_sources.py from data/real/.",
    "sources": {name: profile(name, spec, gaz.regions) for name, spec in SOURCES.items()},
}
OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {OUT}")
