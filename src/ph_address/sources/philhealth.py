"""PhilHealth's accredited-facility lists as a real public address set (see DATA_SOURCES.md).

Fetching is checked against `config/sources/philhealth.json`: a file whose checksum differs is
refused, so a republished list becomes a new version on purpose, never silently. Extraction
keeps only the address columns and the region and province headings: names, phone numbers and
emails are never stored, and street text that still holds a phone number, an email address or
a personal title is dropped and counted. Headings are matched to PSGC provinces; unmatched ones
are listed, not guessed. Rows are deduplicated and split by province into two halves: one to
check the generator (gate 0), the other to score resolvers.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer
from ph_address.text import key

MANIFEST = Path(__file__).resolve().parents[3] / "config" / "sources" / "philhealth.json"
RAW = Path("data/raw/philhealth")
USER_AGENT = "ph-address-intelligence (research; fetches public lists)"
PAUSE_SECONDS = 3.0  # between downloads, to be polite to the server
_PHONE = re.compile(r"(\+?63|0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}|\b\d{3}[\s-]\d{4}\b|\(0\d{1,3}\)")
_EMAIL = re.compile(r"\S+@\S+\.\w+")
_PERSONAL_TITLE = re.compile(r"\b(DR|DRA|ATTY|ENGR)\.?\s+[A-Z]", re.IGNORECASE)
REGION_WORDS = ("REGION", "AUTONOMOUS", "CORDILLERA", "NATIONAL CAPITAL", "MIMAROPA", "CALABARZON")


class SourceError(ValueError):
    """A download or a file that doesn't match the recorded version."""


def manifest() -> dict[str, object]:
    data: dict[str, object] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data


def _verified(path: Path, entry: dict[str, object]) -> bool:
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]


def fetch(raw_dir: Path = RAW) -> list[Path]:
    """Download each list unless a verified copy is already there; refuse a changed file."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for entry in manifest()["files"]:  # type: ignore[attr-defined]
        path = raw_dir / f"{entry['name']}.pdf"
        if not _verified(path, entry):
            request = urllib.request.Request(entry["url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response:
                path.write_bytes(response.read())
            time.sleep(PAUSE_SECONDS)
            if not _verified(path, entry):
                raise SourceError(
                    f"{entry['url']} no longer matches the recorded version "
                    f"({entry['list_date']}); PhilHealth may have republished it. Review the new "
                    "file and update config/sources/philhealth.json before using it."
                )
        paths.append(path)
    return paths


@dataclass(slots=True)
class Extracted:
    rows: pd.DataFrame  # list, region, heading, province, street, town, half
    dropped: dict[str, int] = field(default_factory=dict)
    unmatched_headings: list[str] = field(default_factory=list)


def _rows(path: Path, list_name: str) -> list[dict[str, str | None]]:
    import pdfplumber  # the `sources` extra

    out: list[dict[str, str | None]] = []
    region = heading = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for row in page.extract_table() or []:
                cells = [(cell or "").replace("\n", " ").strip() for cell in row]
                if not cells or (len(cells) > 1 and cells[1] == "NAME OF HEALTH FACILITY"):
                    continue
                first = cells[0]
                if first and not first.isdigit() and not any(cells[1:]):
                    if any(word in first.upper() for word in REGION_WORDS):
                        region, heading = first, None
                    else:
                        heading = first
                    continue
                if first.isdigit():
                    # the address columns sit just before EXPIRE DATE and SEC in every list
                    out.append(
                        {
                            "list": list_name,
                            "region": region,
                            "heading": heading,
                            "street": cells[-4],
                            "town": cells[-3],
                        }
                    )
    return out


# headings that use an older or informal province name
HEADING_ALIASES = {"NORTH COTABATO": "Cotabato", "WESTERN SAMAR": "Samar"}
METRO_MANILA = "Metro Manila"  # no province in PSGC; the province truth there is blank


def _province_of(heading: str | None, gaz: Gazetteer) -> str | None:
    """The PSGC province a heading names: a province ("CEBU", "CEBU PROVINCE", "PROVINCE OF
    CEBU"), a known older name, or a city or Metro Manila town (returned as its province, or
    `METRO_MANILA`). None when it can't be matched; those are listed, never guessed. A heading
    the PDF damaged ("LAS PI\ufffdAS") is tried with Ñ, which is the only letter it loses."""
    if not heading:
        return None
    name = heading.strip().upper().replace("\ufffd", "Ñ")
    if name in HEADING_ALIASES:
        return HEADING_ALIASES[name]
    provinces = {key(province): province for province in gaz.towns_by_province}
    if key(name) in provinces:  # the full name first: "MOUNTAIN PROVINCE" is a province's name
        return provinces[key(name)]
    name = re.sub(r"^PROVINCE OF\s+|\s+PROVINCE$", "", name)
    if key(name) in provinces:
        return provinces[key(name)]
    bare = re.sub(r"^CITY OF\s+|\s+CITY$", "", name)
    towns = [
        t
        for t in gaz.towns.values()
        if not t.is_manila_district and key(bare) in {key(t.base), key(t.name)}
    ]
    if name == "CITY OF MANILA":
        return METRO_MANILA
    worded = name != bare
    if worded:
        towns = [t for t in towns if t.is_city]
    found = {t.province or METRO_MANILA for t in towns}
    return found.pop() if len(found) == 1 else None


def _personal(street: str) -> str | None:
    if _EMAIL.search(street):
        return "email in the street text"
    if _PHONE.search(street):
        return "phone number in the street text"
    if _PERSONAL_TITLE.search(street):
        return "personal title in the street text"
    return None


def extract(paths: list[Path], gaz: Gazetteer) -> Extracted:
    names = [entry["name"] for entry in manifest()["files"]]  # type: ignore[attr-defined]
    frame = pd.DataFrame(
        [row for path, name in zip(paths, names, strict=True) for row in _rows(path, name)]
    )
    dropped: dict[str, int] = {}
    reasons = frame["street"].map(_personal)
    for reason, count in reasons.value_counts().items():
        dropped[str(reason)] = int(count)
    frame = frame[reasons.isna()]
    frame["province"] = frame["heading"].map(lambda h: _province_of(h, gaz))
    unmatched = sorted({h for h in frame.loc[frame["province"].isna(), "heading"] if h})
    before = len(frame)
    frame = frame.drop_duplicates(["street", "town", "province"])
    dropped["duplicate of another row"] = before - len(frame)
    # half by province, from a hash, so the split never depends on row order or on the data
    frame["half"] = (
        frame["province"]
        .fillna(frame["heading"].fillna(""))
        .map(
            lambda p: (
                "calibration"
                if int(hashlib.sha256(str(p).encode()).hexdigest(), 16) % 2
                else "scoring"
            )
        )
    )
    columns = ["list", "region", "heading", "province", "street", "town", "half"]
    return Extracted(frame[columns].reset_index(drop=True), dropped, unmatched)


def write(extracted: Extracted, out_dir: Path) -> Path:
    """addresses.parquet plus extract.json with counts and a checksum of the table."""
    out_dir.mkdir(parents=True, exist_ok=True)
    table = out_dir / "addresses.parquet"
    extracted.rows.to_parquet(table, index=False)
    summary = {
        "rows": len(extracted.rows),
        "by_half": extracted.rows["half"].value_counts().sort_index().to_dict(),
        "dropped": extracted.dropped,
        "unmatched_headings": extracted.unmatched_headings,
        "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
        "files": manifest()["files"],
    }
    (out_dir / "extract.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return out_dir
