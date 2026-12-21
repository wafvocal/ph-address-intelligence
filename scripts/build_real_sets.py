"""Rebuild the OpenStreetMap and Overture sets from their downloads, after checking each
download against the checksum in its manifest. Writes data/real/<source>/addresses.parquet
and extract.json (rows, halves, match rate, dropped lines).

    uv run python scripts/build_real_sets.py
"""

import hashlib
import json
from pathlib import Path

from ph_address.reference.gazetteer import load_gazetteer
from ph_address.sources import osm, overture

gaz = load_gazetteer()
for name, module, raw in (("osm", osm, osm.RAW), ("overture", overture, overture.RAW)):
    expected = module.manifest()["sha256"]
    if hashlib.sha256(raw.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"{raw} doesn't match {module.MANIFEST.name}; download it again")
    rows = module.extract(raw, gaz)
    out = Path("data/real") / name
    out.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(out / "addresses.parquet", index=False)
    summary = {
        "rows": len(rows),
        "town_matched": round(float(rows["town_code"].notna().mean()), 4),
        "by_half": rows["half"].value_counts().sort_index().to_dict(),
        "dropped": rows.attrs.get("dropped", {}),
    }
    (out / "extract.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(name, summary)
