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
import http.client
import json
import os
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer
from ph_address.text import key

MANIFEST = Path(__file__).with_name("philhealth.json")  # package data: works when installed
RAW = Path("data/raw/philhealth")
USER_AGENT = "ph-address-intelligence (research; fetches public lists)"
PAUSE_SECONDS = 3.0  # between downloads, to be polite to the server
# a mobile number (09xx..., +63 9xx...), a Manila landline (8xxx-xxxx, optionally 02 first) or
# any number after TEL/CEL/PHONE; unit and lot ranges ("UNIT 101-1023") aren't phones
_PHONE = re.compile(
    r"(\+?63|0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}"
    r"|\b(02[\s-]?)?8\d{3}[\s-]\d{4}\b"
    r"|\b(TEL|CEL|CELL|PHONE|MOBILE)\b\.?\s*(NO\.?)?\s*[:#]?\s*\d",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\S+@\S+\.\w+")
_PERSONAL_TITLE = re.compile(r"\b(DR|DRA|ATTY|ENGR)\.?\s+[A-Z]", re.IGNORECASE)
# a title followed by one of these is a place named after a person ("DR. SIXTO ANTONIO AVE.")
_PLACE_WORD = re.compile(
    r"\b(ST|STREET|AVE|AVENUE|RD|ROAD|DRIVE|BLVD|HIGHWAY|HOSPITAL|BLDG|BUILDING|EXT)\b",
    re.IGNORECASE,
)
REGION_WORDS = ("REGION", "AUTONOMOUS", "CORDILLERA", "NATIONAL CAPITAL", "MIMAROPA", "CALABARZON")


class SourceError(ValueError):
    """A download or a file that doesn't match the recorded version."""


def manifest() -> dict[str, object]:
    data: dict[str, object] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data


def _verified(path: Path, entry: dict[str, object]) -> bool:
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]


def _download(entry: dict[str, object], path: Path) -> None:
    """Download to a side file, check it, and only then put it in place, so a failed or wrong
    download never sits where a verified copy should be."""
    partial = path.with_name(path.name + ".part")
    request = urllib.request.Request(str(entry["url"]), headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            partial.write_bytes(response.read())
    except (OSError, http.client.HTTPException) as error:  # URLError is an OSError
        partial.unlink(missing_ok=True)
        raise SourceError(f"downloading {entry['url']} failed ({error})") from error
    data = partial.read_bytes()
    if not data.startswith(b"%PDF-"):
        partial.unlink()
        raise SourceError(f"{entry['url']} didn't return a PDF (an error page, perhaps)")
    if len(data) != entry["bytes"] or not _verified(partial, entry):
        partial.unlink()
        raise SourceError(
            f"{entry['url']} no longer matches the recorded version ({entry['list_date']}); "
            "PhilHealth may have republished it. Review the new file and update "
            "src/ph_address/sources/philhealth.json before using it."
        )
    os.replace(partial, path)


def fetch(raw_dir: Path = RAW) -> list[Path]:
    """Download each list unless a verified copy is already there; refuse a changed file."""
    entries = manifest()["files"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for entry in entries:  # type: ignore[attr-defined]
        path = raw_dir / f"{entry['name']}.pdf"
        if not _verified(path, entry):
            _download(entry, path)
            time.sleep(PAUSE_SECONDS)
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
                if len(cells) > 1 and cells[1] == "NAME OF HEALTH FACILITY":
                    # the column header: check the address columns are where they're read from
                    if (cells[-4], cells[-3]) != ("STREET", "MUNICIPALITY"):
                        raise SourceError(f"{path.name}: unexpected columns {cells}")
                    continue
                if not cells:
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


_CARE_OF = re.compile(
    r"\bC/O\b|\b(?:MR|MRS|MS|SIR|MAAM|MA'AM|ALING|MANG|KUYA|ATE|LOLA|LOLO)\.?\s+[A-Z]",
    re.IGNORECASE,
)
_LINK = re.compile(r"https?://|www\.|\bfacebook\.com|\bfb\.com|\bgoo\.gl", re.IGNORECASE)
_PLUS63 = re.compile(r"\+63\s?9\d{2}")


def _personal(street: str) -> str | None:
    if _EMAIL.search(street):
        return "email in the street text"
    if _LINK.search(street):
        return "link in the street text"
    if _CARE_OF.search(street):
        return "person's name or honorific in the street text"
    if _PHONE.search(street) or _PLUS63.search(street):
        return "phone number in the street text"
    title = _PERSONAL_TITLE.search(street)
    if title and not _PLACE_WORD.search(street, title.end()):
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
    # the same facility on several lists, also when only spacing, case or punctuation differ
    same = (
        frame["street"].map(key)
        + "|"
        + frame["town"].map(key)
        + "|"
        + frame["province"].fillna("")
    )
    frame = frame[~same.duplicated()]
    dropped["duplicate of another row"] = before - len(frame)
    frame["half"] = frame.apply(lambda row: half_of(split_group(row)), axis=1)
    columns = ["list", "region", "heading", "province", "street", "town", "half"]
    return Extracted(frame[columns].reset_index(drop=True), dropped, unmatched)


def split_group(row: pd.Series) -> str:
    """What the split assigns as a unit: the province, or the city for Metro Manila, which
    PSGC gives no province and which would otherwise land in one half whole."""
    if row["province"] == METRO_MANILA or pd.isna(row["province"]):
        return f"heading: {row['heading']}"
    return f"province: {row['province']}"


def half_of(group: str) -> str:
    """The group's half, from the table committed in philhealth.json. A group the table doesn't
    know is refused, so a renamed heading or a new alias can't move rows between halves."""
    halves: dict[str, str] = manifest()["halves"]  # type: ignore[assignment]
    if group not in halves:
        raise SourceError(f"{group!r} has no half in philhealth.json; assign it there")
    return halves[group]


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
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return out_dir
