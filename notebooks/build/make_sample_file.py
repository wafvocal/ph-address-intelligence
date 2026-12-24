"""Write notebooks/sample_addresses.csv: a synthetic address export for check_your_dataset.ipynb.

Every row is made by the generator (seed 11, realistic suite); none is a real address. It is
laid out like a typical system export: in 60% of rows the address column stops before the town,
which sits in a separate town column filled by (simulated) staff, errors included. Seed 11 is
used only for this demo file, never to measure anything.

    uv run python notebooks/make_sample_file.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pandas as pd

from ph_address.synth.generator import generate

OUT = Path(__file__).resolve().parent / "sample_addresses.csv"
SEED, N, SPLIT = 11, 1500, 0.6
DROP = {"town", "province", "country", "zip"}


def without_town(clean: str, spans: str | list[list[object]]) -> str:
    """The address with its town, province, ZIP and country parts removed."""
    roles = json.loads(spans) if isinstance(spans, str) else spans
    kept = [clean[int(str(s)) : int(str(e))] for s, e, role in roles if role not in DROP]
    return ", ".join(part.strip(" ,") for part in kept if part.strip(" ,"))


cases, _ = generate(N, SEED, "realistic")
rng = random.Random(SEED)
rows = []
for i, case in enumerate(cases.itertuples(index=False), start=1):
    split = rng.random() < SPLIT
    address = without_town(case.clean_text, case.spans) if split else case.text
    rows.append(
        {
            "account_no": f"SMP-{i:05d}",
            "address": address,
            "city_municipality": case.staff_town if split else "",
            "province": case.staff_province if split else "",
        }
    )
pd.DataFrame(rows).to_csv(OUT, index=False, encoding="utf-8", lineterminator="\n")
print(f"wrote {OUT} ({len(rows):,} rows)")
