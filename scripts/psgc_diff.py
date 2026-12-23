"""What a new PSGC edition changes, before the pin in pyproject.toml is moved.

Loads the candidate edition in a throwaway environment (`uv run --no-project --with psgc==X`),
compares its towns and barangays with the pinned edition by PSGC code, and lists what was added,
removed or renamed, and which curated files name a code that changed. Nothing in the project's
environment changes. See docs/PSGC_UPDATES.md for the steps that follow.

    uv run python scripts/psgc_diff.py 2026.10.12.0
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEVELS = ("provinces", "cities", "barangays")  # "cities" holds every town in this layout
COMPARED = (*LEVELS, "zip_codes")  # the ZIP list feeds the ZIP index R1 reads

DUMP = """
import json, sys
from pathlib import Path
from psgc.config import config
folder = Path(config.core_data_dir)
if not (folder / "barangays.json").exists():
    sys.exit(f"this psgc release keeps its data elsewhere than {folder}; update DUMP")
out = {}
for level in %r:
    path = folder / f"{level}.json"
    if path.exists():
        rows = json.loads(path.read_text("utf-8"))
        # the name and the parent: a place can move to another town or province
        parent = lambda r: r.get("city_code") or r.get("province_code") or ""
        out[level] = {str(r["psgc_code"]): f"{r['name']} | {parent(r)}" for r in rows}
zips = json.loads((folder / "zip_codes.json").read_text("utf-8"))
out["zip_codes"] = {z: str(e.get("area")) + " | " + str(e.get("city")) for z, e in zips.items()}
import psgc
out["version"] = getattr(psgc, "PSGC_VERSION", "unknown")
Path(sys.argv[1]).write_text(json.dumps(out), encoding="utf-8")
""" % (LEVELS,)  # noqa: UP031


def dump(requirement: str | None, out: Path) -> dict[str, dict[str, str]]:
    """The edition's codes and names; `requirement` None means the project's pinned edition."""
    script = out.with_suffix(".py")
    script.write_text(DUMP, encoding="utf-8")
    command = (
        ["uv", "run", "--no-sync", "python", "-I", str(script), str(out)]
        if requirement is None
        else ["uv", "run", "--no-project", "--with", requirement, "python", "-I", str(script),
              str(out)]
    )  # fmt: skip
    subprocess.run(command, check=True, cwd=ROOT)
    data: dict[str, dict[str, str]] = json.loads(out.read_text(encoding="utf-8"))
    return data


def curated_codes() -> dict[str, set[str]]:
    """10-digit codes named in the curated reference files, by file."""
    found: dict[str, set[str]] = {}
    for path in sorted((ROOT / "src" / "ph_address" / "reference" / "data").glob("*.csv")):
        with path.open(encoding="utf-8") as handle:
            codes = {
                cell
                for row in csv.reader(handle)
                for cell in row
                if cell.isdigit() and len(cell) == 10
            }
        if codes:
            found[path.name] = codes
    return found


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: psgc_diff.py NEW_EDITION   (e.g. 2026.10.12.0)")
    with tempfile.TemporaryDirectory() as folder:
        old = dump(None, Path(folder) / "old.json")
        new = dump(f"psgc=={sys.argv[1]}", Path(folder) / "new.json")
    print(f"pinned {old['version']} -> candidate {new['version']}")
    changed: set[str] = set()
    for level in COMPARED:
        before, after = old.get(level, {}), new.get(level, {})
        added = sorted(set(after) - set(before))
        removed = sorted(set(before) - set(after))
        renamed = sorted(c for c in set(before) & set(after) if before[c] != after[c])  # or moved
        changed |= set(removed) | set(renamed)
        counts = f"{len(added)} added, {len(removed)} removed, {len(renamed)} renamed or moved"
        print(f"{level:20} {len(before):6} -> {len(after):6}: {counts}")
        for code in (added[:5], removed[:5], renamed[:5]):
            for c in code:
                print(f"    {c}  {before.get(c, '-')}  ->  {after.get(c, '-')}")
    for name, codes in curated_codes().items():
        hit = sorted(codes & changed)
        if hit:
            print(f"curated file {name} names {len(hit)} changed codes: {', '.join(hit[:10])}")
    print("next: docs/PSGC_UPDATES.md")


if __name__ == "__main__":
    main()
