"""Check a whole address file: what is in it, what R1 makes of it, which settings suit it, and
what to do next. Used by `notebooks/01_check_your_dataset.ipynb`. Everything runs locally.

    >>> from ph_address import dataset
    >>> table, notes = dataset.preview("my_addresses.xlsx")
    >>> data = dataset.load("my_addresses.xlsx", column="Address", join=["City"])
    >>> dataset.profile(data)
    >>> results = dataset.run(data)
    >>> dataset.advice(data, results)

Every threshold that turns a number into advice is a named constant below and is listed in
docs/NUMBERS.md. The advice is a starting point: R1 can't tell how often it is wrong on your
data without a hand-checked sample, which `spot_check` draws and `score_spot_check` scores.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import pandas as pd

from ph_address.eval.intervals import Interval, wilson
from ph_address.extract import extract
from ph_address.io import Ingested, read_addresses, read_table, record_ids
from ph_address.normalize import normalize
from ph_address.parse import parse
from ph_address.reference.gazetteer import Gazetteer, load_gazetteer
from ph_address.reference.zips import load_zip_index
from ph_address.resolve import Resolver
from ph_address.street import street
from ph_address.text import key, town_base
from ph_address.validate import check_rows

# --- thresholds that turn a measurement into advice (docs/NUMBERS.md, "Checking a dataset") ---
COLUMN_MATCH = 0.6  # a column is a town / province / ZIP column when this share of it matches
ADDRESS_CUES = 0.3  # a column reads as free-text addresses at this mean cue score (0 to 1)
ZIP_BREAK_EVEN = (0.013, 0.03)  # the strict ZIP rule lowers cost from 1.3% to 3% wrong ZIPs
MIN_ZIP_ROWS = 30  # fewer rows where a ZIP can be checked against a town: too few to advise on
SPOT_CHECK = 50  # filled rows to check by hand; 0 wrong of 50 gives an upper bound of 7.1%
ADOPTION_BAR = 0.98  # precision lower bound at which a 49:1 cost model favors filling
NOTICE = 0.01  # a problem shown in the advice once it touches this share of rows
COMPARE_ROWS = 5_000  # comparisons (settings, joins) run on a random sample this large

# Written for this module, separately from the generator's list, so the check isn't the
# generator grading itself. Matched against the whole cell, folded.
NOT_AN_ADDRESS = re.compile(
    r"^(N/?A|NA|NONE|NIL|NULL|-+|\.+|X+|TBA|TBD|TO FOLLOW|SAME|SAME AS (ABOVE|BILLING|HOME)\b.*"
    r"|NO ADDRESS|NOT APPLICABLE|UNKNOWN|WALA|\?+|0+)$"
)
# a cell that starts like a formula runs as one when the CSV is opened in a spreadsheet
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def formula_safe(frame: pd.DataFrame) -> pd.DataFrame:
    """The frame with every text cell that starts like a formula prefixed with an apostrophe, the
    usual defense against formula injection through CSV files ("=HYPERLINK(...)" stays text)."""
    out = frame.copy()
    for column in out.columns:
        if pd.api.types.is_object_dtype(out[column]) or pd.api.types.is_string_dtype(out[column]):
            out[column] = out[column].map(
                lambda v: f"'{v}" if isinstance(v, str) and v.startswith(_FORMULA_START) else v
            )
    return out


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_DAMAGED = re.compile(r"Ã|�|\w\?\w")
_ZIP = re.compile(r"\b\d{4}\b")
_CUE = re.compile(
    r"\b(BRGY|BGY|BARANGAY|PUROK|PRK|SITIO|ZONE|BLK|LOT|ST|STREET|AVE|ROAD|RD|CITY|PROVINCE|"
    r"SUBD|VILLAGE|POBLACION|POB)\b\.?|,",
    re.IGNORECASE,
)


@dataclass(slots=True)
class Dataset:
    """A file read for checking: one row per kept record, with the text R1 will read."""

    rows: pd.DataFrame  # record_id, row_number, address, text, then the file's other columns
    quarantine: pd.DataFrame  # rows that can't be an address, with the reason
    column: str
    joined: list[str] = field(default_factory=list)  # columns appended to the address
    warnings: list[str] = field(default_factory=list)
    source: dict[str, object] = field(default_factory=dict)


# ----------------------------------------------------------------------------- reading


def preview(
    path: str | Path, sheet: str | None = None, rows: int = 3
) -> tuple[pd.DataFrame, list[str]]:
    """The file's columns with how full they are, a few values, and what each looks like
    (address, town, province, ZIP, barangay or other), best address candidate first."""
    frame, notes = read_table(path, sheet=sheet)
    if frame.empty:
        return pd.DataFrame(), [*notes, "the file has no rows"]
    kinds = column_kinds(frame)
    table = pd.DataFrame(
        {
            "column": frame.columns,
            "filled": [f"{(frame[c].str.strip() != '').mean():.0%}" for c in frame.columns],
            "looks like": [kinds[c][0] for c in frame.columns],
            "score": [kinds[c][1] for c in frame.columns],
            "examples": [
                " | ".join(v[:60] for v in frame[c][frame[c].str.strip() != ""].head(rows))
                for c in frame.columns
            ],
        }
    )
    order = table["looks like"].eq("address").map({True: 0, False: 1})
    table = table.assign(_o=order).sort_values(["_o", "score"], ascending=[True, False])
    table = table.drop(columns="_o").reset_index(drop=True)
    table["score"] = table["score"].map(lambda v: f"{v:.0%}")
    return table, notes


@cache
def _names() -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    gaz = load_gazetteer()
    towns = {key(t.name) for t in gaz.towns.values()} | {
        key(town_base(t.name)) for t in gaz.towns.values()
    }
    provinces = {key(p) for p in gaz.towns_by_province} | {"METRO MANILA", "NCR"}
    barangays = {key(b.name) for b in gaz.barangays.values()}
    return frozenset(towns), frozenset(provinces), frozenset(barangays)


def column_kinds(frame: pd.DataFrame, sample: int = 500) -> dict[str, tuple[str, float]]:
    """For each column, what it most looks like and the share of its values that fit. Province
    is checked before town (many towns share a province's name), barangay last."""
    towns, provinces, barangays = _names()
    out: dict[str, tuple[str, float]] = {}
    for column in frame.columns:
        values = frame[column][frame[column].str.strip() != ""].head(sample)
        if values.empty:
            out[column] = ("empty", 0.0)
            continue
        keys = values.map(lambda v: key(v.strip()))
        scores = {
            "province": keys.isin(provinces).mean(),
            "town": keys.isin(towns).mean(),
            "ZIP": values.str.fullmatch(r"\s*\d{4}(\.0)?\s*").mean(),
            "barangay": keys.isin(barangays).mean(),
        }
        cues = values.map(lambda v: min(len(_CUE.findall(v)), 3) / 3 * min(len(v) / 25, 1))
        scores["address"] = cues.mean()
        best = max(scores, key=lambda k: float(scores[k]))
        score = float(scores[best])
        threshold = ADDRESS_CUES if best == "address" else COLUMN_MATCH
        out[column] = (best if score >= threshold else "other", score)
    return out


def load(
    path: str | Path,
    column: str,
    join: Sequence[str] = (),
    sheet: str | None = None,
    encoding: str | None = None,
) -> Dataset:
    """Read the file, keep `column` as the address and append the `join` columns (a separate
    town, province or ZIP column) to it, in order, the way R1 reads a written address."""
    ingested: Ingested = read_addresses(path, column=column, encoding=encoding, sheet=sheet)
    rows = ingested.records.copy()
    missing = [name for name in join if name not in rows.columns]
    if missing:
        raise ValueError(f"no column {', '.join(missing)}; the columns are {list(rows.columns)}")
    quarantine = ingested.quarantine
    if join and len(quarantine):
        # a blank address cell whose joined columns name a place is still an address
        frame, _ = read_table(path, encoding=encoding, sheet=sheet)
        numbers = frame.attrs.get("row_numbers")  # JSON Lines: each record's own line
        if numbers:
            index = {number: i for i, number in enumerate(numbers)}
            position = quarantine["row_number"].map(index)
        else:
            offset = 1 if Path(path).suffix.lower() in {".txt", ".json", ".jsonl"} else 2
            position = quarantine["row_number"] - offset
        blank = quarantine["reason"].eq("blank address").to_numpy()
        filled = (
            frame.loc[position, list(join)]
            .apply(lambda r: any(v.strip() for v in r), axis=1)
            .to_numpy()
        )
        rescue = blank & filled
        if rescue.any():
            back = frame.loc[position[rescue]].reset_index(drop=True)
            back.insert(0, "row_number", quarantine.loc[rescue, "row_number"].to_numpy())
            back = back.rename(columns={column: "address"})
            back.insert(0, "record_id", [f"{i}-joined" for i in record_ids(back)])
            rows = (
                pd.concat([rows, back[rows.columns]], ignore_index=True)
                .sort_values("row_number")
                .reset_index(drop=True)
            )
            quarantine = quarantine[~rescue].reset_index(drop=True)
    if join:
        rows["text"] = rows[["address", *join]].apply(
            lambda r: ", ".join(v.strip() for v in r if v and v.strip()), axis=1
        )
    else:
        rows["text"] = rows["address"]
    first = ["record_id", "row_number", "address", "text"]
    rows = rows[first + [c for c in rows.columns if c not in first]]
    return Dataset(
        rows=rows,
        quarantine=quarantine,
        column=column,
        joined=list(join),
        warnings=ingested.warnings,
        source={**ingested.source, "path": str(path), "sheet": sheet},
    )


# ----------------------------------------------------------------------------- profile


def _features(text: str) -> dict[str, bool]:
    parts = extract(text)
    clean = normalize(parts.address)
    parsed = parse(clean)
    folded = key(text.strip())
    return {
        "not an address": bool(NOT_AN_ADDRESS.match(folded)) or not clean.strip(),
        "a ZIP": parsed.zip_code is not None,
        "a province or Metro Manila": parsed.province is not None or parsed.region is not None,
        "a town or city": parsed.town is not None,
        "a barangay": parsed.barangay is not None,
        "a barangay label (BRGY ...)": parsed.barangay_labeled,
        "a phone number or email": bool(parts.contacts) or bool(_EMAIL.search(text)),
        "a link or map code": bool(parts.links),
        "a note, landmark or old address": bool(
            parts.notes or parts.landmarks or parts.old_addresses
        ),
        "damaged letters (Ã, �, ?)": bool(_DAMAGED.search(text)),
        "no town, province or ZIP": parsed.town is None
        and parsed.province is None
        and parsed.zip_code is None,
    }


MEANING = {
    "not an address": "placeholders such as N/A or SAME AS ABOVE: nothing to resolve",
    "a ZIP": "the strict ZIP switch matters only for these rows",
    "a province or Metro Manila": "a province backs a lone town name and settles shared names",
    "a town or city": "the strongest evidence; few towns means more blanks",
    "a barangay": "lets R1 fill the barangay, and sometimes the town",
    "a barangay label (BRGY ...)": "a labeled barangay is read with more confidence",
    "a phone number or email": "personal data: R1 sets it aside, but the file still holds it",
    "a link or map code": "set aside; a map link can't be resolved here",
    "a note, landmark or old address": "set aside so it isn't read as part of the address",
    "damaged letters (Ã, �, ?)": "an encoding problem; re-export the file as UTF-8 if you can",
    "no town, province or ZIP": "R1 can only use a barangay here, so most stay blank",
}


def profile(data: Dataset) -> pd.DataFrame:
    """The share of rows that write each part of an address, or carry something else, with a
    95% Wilson interval and what it means for R1. Duplicates are counted once more at the end."""
    feats = pd.DataFrame([_features(t) for t in data.rows["text"]])
    n = len(feats)
    rows = [
        {
            "rows with": name,
            "rows": f"{int(feats[name].sum()):,}",
            "share": str(wilson(int(feats[name].sum()), n)),
            "what it means": MEANING[name],
        }
        for name in feats.columns
    ]
    repeated = int(data.rows["text"].map(key).duplicated().sum())
    rows.append(
        {
            "rows with": "the same text as an earlier row",
            "rows": f"{repeated:,}",
            "share": str(wilson(repeated, n)),
            "what it means": "checked once: a decision on one settles all its copies",
        }
    )
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- resolving


@cache
def _resolver(cautious: bool, strict_zip: bool) -> Resolver:
    return Resolver(cautious=cautious, strict_zip=strict_zip)


def _resolve_unique(texts: Iterable[str], cautious: bool, strict_zip: bool) -> pd.DataFrame:
    unique = pd.Series(sorted(set(texts)), dtype=str)
    resolver = _resolver(cautious, strict_zip)
    found = [resolver.resolve(t) for t in unique]
    return pd.DataFrame(
        {
            "text": unique,
            "street": [
                street(t, f, resolver=resolver).street for t, f in zip(unique, found, strict=True)
            ],
            "town_code": [f.town_code for f in found],
            "barangay_code": [f.barangay_code for f in found],
            "province_written": [f.province for f in found],
            "evidence": [f.evidence for f in found],
            "review_town_code": [f.review_town_code for f in found],
            "country_written": [f.country for f in found],
        }
    )


def _label(gaz: Gazetteer, code: object) -> str:
    if not isinstance(code, str) or not code:
        return ""
    town = gaz.towns[code]
    return f"{town.name}, {town.province or 'Metro Manila'}"


def run(data: Dataset, cautious: bool = True, strict_zip: bool = False) -> pd.DataFrame:
    """R1 on every row (each distinct text resolved once). One row per record: the street line
    once the settled places are taken out (`street.street`), the names and PSGC codes found,
    the evidence, a town for review, a status (filled, for review or blank) and row checks."""
    gaz = load_gazetteer()
    found = _resolve_unique(data.rows["text"], cautious, strict_zip)
    out = data.rows[["record_id", "row_number", "address", "text"]].merge(
        found, on="text", how="left"
    )
    towns = out["town_code"].map(lambda c: gaz.towns[c] if isinstance(c, str) else None)
    out["barangay"] = out["barangay_code"].map(
        lambda c: gaz.barangays[c].name if isinstance(c, str) else ""
    )
    out["town or city"] = towns.map(lambda t: t.name if t else "")
    out["province"] = [
        (t.province or "Metro Manila") if t else (p or "")
        for t, p in zip(towns, out["province_written"], strict=True)
    ]
    out["region"] = towns.map(lambda t: gaz.regions.get(t.region_code, "") if t else "")
    out["country"] = [  # a foreign country written, else the Philippines for a settled town
        abroad if isinstance(abroad, str) and abroad else "Philippines" if t else ""
        for t, abroad in zip(towns, out["country_written"], strict=True)
    ]
    out["for review"] = out["review_town_code"].map(lambda c: _label(gaz, c))
    out["status"] = [
        "filled" if isinstance(t, str) else "for review" if isinstance(r, str) else "blank"
        for t, r in zip(out["town_code"], out["review_town_code"], strict=True)
    ]
    out["row checks"] = check_rows(
        out, town="town_code", barangay="barangay_code", province="province"
    )
    columns = [
        "record_id", "row_number", "address", "text", "street", "status", "barangay",
        "town or city", "province", "region", "country", "evidence", "for review", "barangay_code",
        "town_code", "review_town_code", "row checks",
    ]  # fmt: skip
    return out[columns]


EVIDENCE = {
    "named": "filled: the town's name is written",
    "named+zip": "filled: a shared town name, the ZIP picks one",
    "named+barangay": "filled: a shared town name, the barangay picks one",
    "barangay": "filled: the barangay's name is in only one town",
    "zip": "filled: the ZIP alone (the weakest kind)",
    "review": "for review: a town is suggested, but nothing backs it",
    "none": "blank: nothing in the text leaves one town",
}


def outcomes(results: pd.DataFrame) -> pd.DataFrame:
    """How the towns were settled, and how many rows each covers."""
    kind = results["evidence"].where(results["status"] != "for review", "review")
    counts = kind.value_counts()
    n = len(results)
    return pd.DataFrame(
        [
            {
                "outcome": EVIDENCE[k],
                "rows": f"{int(counts[k]):,}",
                "share": f"{counts[k] / n:.1%}",
            }
            for k in EVIDENCE
            if k in counts
        ]
    )


def by_region(results: pd.DataFrame) -> pd.DataFrame:
    """Filled towns by region and province: a quick check that the places look like the ones
    your data should cover. A region you don't serve is worth a look."""
    filled = results[results["status"] == "filled"]
    table = (
        filled.groupby(["region", "province"]).size().rename("rows").reset_index()
        .sort_values("rows", ascending=False)
    )  # fmt: skip
    table["share of filled"] = (table["rows"] / max(len(filled), 1)).map(lambda v: f"{v:.1%}")
    return table.reset_index(drop=True)


def why_not_filled(text: str, status: str, exact: bool = True) -> str:
    """A short reason a row has no town, from what its text writes. `exact=False` groups the
    number of towns sharing a barangay's name into a few bands, for counting."""
    if status == "for review":
        return "a lone town name with nothing to back it"
    parsed = parse(normalize(extract(text).address))
    towns = _names()[0]
    town_known = parsed.town is not None and key(parsed.town) in towns
    if not town_known and parsed.province is None and parsed.zip_code is None:
        if parsed.barangay is None:
            if parsed.town is not None:
                return "the last part isn't a PSGC town (a street, a misspelling?)"
            return "no town, province, ZIP or barangay written"
        found = load_gazetteer().barangays_by_key.get(key(parsed.barangay), [])
        shared = len({b.town_code for b in found})
        if shared == 0:
            return "only a barangay, and it isn't in PSGC under that spelling"
        if exact:
            return f"only a barangay, and {shared:,} towns have one by that name"
        band = "2 to 5" if shared <= 5 else "6 to 50" if shared <= 50 else "more than 50"
        return f"only a barangay, and {band} towns have one by that name"
    if town_known:
        return "the town written is shared by several, or disagrees with another part"
    return "a province or ZIP, but nothing that picks one town in it"


def blanks(results: pd.DataFrame, n: int = 10, seed: int = 0) -> pd.DataFrame:
    """A random few of the rows without a town (blank or for review), with the reason."""
    rest = results[results["status"] != "filled"]
    take = rest.sample(min(n, len(rest)), random_state=seed) if len(rest) else rest
    take = take.assign(
        why=[why_not_filled(t, st) for t, st in zip(take["text"], take["status"], strict=True)]
    )
    return take[["row_number", "address", "status", "why", "for review"]].reset_index(drop=True)


def reasons(results: pd.DataFrame) -> pd.DataFrame:
    """Why rows have no town, counted over every such row."""
    rest = results[results["status"] != "filled"]
    why = pd.Series(
        [
            why_not_filled(t, st, exact=False)
            for t, st in zip(rest["text"], rest["status"], strict=True)
        ],
        dtype=str,
    )
    counts = why.value_counts()
    return pd.DataFrame(
        {
            "why no town": counts.index,
            "rows": [f"{v:,}" for v in counts],
            "share of all rows": [f"{v / max(len(results), 1):.1%}" for v in counts],
        }
    )


# ----------------------------------------------------------------------------- settings


def sample(data: Dataset, rows: int = COMPARE_ROWS, seed: int = 0) -> Dataset:
    """A simple random sample of the rows, for comparisons that would take minutes on a large
    file (the check resolves about 750 rows a second). The whole file if it is smaller."""
    if len(data.rows) <= rows:
        return data
    picked = data.rows.sample(rows, random_state=seed).sort_index().reset_index(drop=True)
    return Dataset(picked, data.quarantine, data.column, data.joined, data.warnings, data.source)


def switch_effects(data: Dataset, rows: int = COMPARE_ROWS) -> pd.DataFrame:
    """What each switch would change on *your* rows (a random sample of up to `rows`): how many
    towns each setting fills, sends to review, or changes from the default's answer. It shows
    what changes, not whether the change is right; a spot-check says that."""
    part = sample(data, rows)
    default = run(part)
    out = []
    for name, kw in {
        "default (cautious, ZIP counts)": {},
        "cautious off": {"cautious": False},
        "strict ZIP on": {"strict_zip": True},
        "both changed": {"cautious": False, "strict_zip": True},
    }.items():
        other = default if not kw else run(part, **kw)
        changed = (other["town_code"].fillna("") != default["town_code"].fillna("")).sum()
        out.append(
            {
                "setting": name,
                "filled": f"{(other['status'] == 'filled').sum():,}",
                "for review": f"{(other['status'] == 'for review').sum():,}",
                "blank": f"{(other['status'] == 'blank').sum():,}",
                "towns changed from the default": f"{int(changed):,}",
            }
        )
    table = pd.DataFrame(out)
    table.attrs["rows compared"] = len(part.rows)
    return table


def join_gain(
    data: Dataset, path: str | Path, columns: Sequence[str], rows: int = COMPARE_ROWS
) -> tuple[float, float]:
    """The share of rows with a town before and after appending `columns` to the address, on
    the same random sample. Columns the data already joins stay joined in both."""
    joined = load(path, data.column, join=[*data.joined, *columns], sheet=_sheet(data))
    keep = sample(data, rows).rows["record_id"]
    before = run(
        Dataset(data.rows[data.rows["record_id"].isin(keep)], data.quarantine, data.column)
    )
    after = run(
        Dataset(joined.rows[joined.rows["record_id"].isin(keep)], data.quarantine, data.column)
    )
    return float((before["status"] == "filled").mean()), float(
        (after["status"] == "filled").mean()
    )


def _sheet(data: Dataset) -> str | None:
    value = data.source.get("sheet")
    return value if isinstance(value, str) else None


@dataclass(slots=True)
class ZipCheck:
    checked: int  # rows with a ZIP in the index and a town settled by its written name
    disagree: int  # of those, rows whose ZIP is another town's
    share: Interval
    examples: list[str]


def zip_check(results: pd.DataFrame) -> ZipCheck:
    """How often a written ZIP belongs to another town than the one the address names.

    Only rows whose town was settled by its written name and whose ZIP is in the ZIP index can
    be checked. A disagreement is a wrong ZIP or a wrong town; R1 can't tell which, and a ZIP
    with no town written can't be checked at all. So the share is a rough guide to your
    wrong-ZIP rate, not a measurement, and the advice says so."""
    gaz, index = load_gazetteer(), load_zip_index()
    resolver = _resolver(True, False)
    checked = disagree = 0
    examples: list[str] = []
    for text, town, evidence in zip(
        results["text"], results["town_code"], results["evidence"], strict=True
    ):
        if evidence not in {"named", "named+barangay"} or not isinstance(town, str):
            continue
        zip_code = parse(normalize(extract(text).address)).zip_code
        if zip_code is None or zip_code not in index.towns_by_zip:
            continue
        checked += 1
        zip_town = resolver.city(gaz.towns[index.towns_by_zip[zip_code]])
        if zip_town.code != town:
            disagree += 1
            if len(examples) < 5:
                examples.append(text)
    return ZipCheck(checked, disagree, wilson(disagree, checked), examples)


# ----------------------------------------------------------------------------- advice


def advice(data: Dataset, results: pd.DataFrame) -> list[str]:
    """What to do next, most useful first, each tied to a number from your file."""
    n = len(results)
    out: list[str] = []
    feats = pd.DataFrame([_features(t) for t in data.rows["text"]])

    def share(name: str) -> float:
        return float(feats[name].mean()) if n else 0.0

    filled = int((results["status"] == "filled").sum())
    review = int((results["status"] == "for review").sum())
    out.append(
        f"**Result.** {filled:,} of {n:,} rows ({filled / max(n, 1):.0%}) have a town; "
        f"{review:,} are for review; {n - filled - review:,} are blank."
    )
    if len(data.quarantine):
        out.append(
            f"**Rows set aside.** {len(data.quarantine):,} rows can't be an address (blank, "
            "only a number, a date Excel made). They're in `quarantine.csv`."
        )
    if share("not an address") >= NOTICE:
        out.append(
            f"**Placeholders.** {share('not an address'):.1%} of rows are N/A, SAME AS ABOVE "
            "and the like. Fix them at the source; R1 can't."
        )
    kinds = column_kinds(data.rows.drop(columns=["record_id", "row_number", "address", "text"]))
    unused = [
        c for c, (kind, _) in kinds.items() if kind in {"town", "province", "ZIP"}
        and c not in data.joined
    ]  # fmt: skip
    path = data.source.get("path")
    gain = join_gain(data, str(path), unused) if unused and path else None
    if gain and gain[1] - gain[0] >= NOTICE:
        suggested = [*data.joined, *unused]  # keep the columns already joined
        out.append(
            f"**Join a column.** The file has columns that look like a town, province or ZIP: "
            f"{', '.join(map(repr, unused))}. Appending them to the address raises the rows with "
            f"a town from {gain[0]:.0%} to {gain[1]:.0%}. Reload with `join={suggested!r}`, or "
            "leave out any you don't trust: a separate town column is often filled by hand."
        )
    elif share("no town, province or ZIP") >= 0.2:
        out.append(
            f"**Many rows give no town.** {share('no town, province or ZIP'):.0%} of rows "
            "write no town, province or ZIP, so they stay blank unless their barangay is in "
            "one town only. A town column, if your system has one, is the biggest fix."
        )
    if review:
        unique = results.loc[results["status"] == "for review", "text"].map(key).nunique()
        out.append(
            f"**Review.** {review:,} rows ({unique:,} distinct texts) have a suggested town "
            "that nothing backs. Check `review.csv`, sorted so the most repeated texts come "
            "first. If you know every entry in this file ends with its town, `cautious=False` "
            "fills them (see the settings table for how many)."
        )
    zips = zip_check(results)
    checked, interval = zips.checked, zips.share
    low, high = ZIP_BREAK_EVEN
    if share("a ZIP") < NOTICE:
        out.append("**ZIP switch.** Almost no rows have a ZIP, so the switch makes no difference.")
    elif checked < MIN_ZIP_ROWS:
        out.append(
            f"**ZIP switch.** Only {checked} rows have both a ZIP and a written town to compare, "
            "too few to say. Keep the default unless you know your ZIPs are careless."
        )
    else:
        verdict = (
            "Turn the strict ZIP rule on: the disagreement is above the break-even."
            if interval.estimate > high
            else "Keep the default: the disagreement is below the break-even"
            + (", though its interval reaches it." if interval.high >= low else ".")
            if interval.estimate < low
            else "It's close: try both, and spot-check the towns filled from a ZIP alone."
        )
        out.append(
            f"**ZIP switch.** In {checked:,} rows with a ZIP and a written town, the ZIP is "
            f"another town's in {zips.disagree:,} ({interval}). The strict rule pays from "
            f"about {low:.0%} to {high:.0%}. {verdict} Disagreement is a rough guide: it "
            "counts wrong towns too, and can't see ZIPs written without a town."
        )
    if share("a phone number or email") >= NOTICE / 10:
        out.append(
            f"**Personal data.** {share('a phone number or email'):.1%} of rows hold a phone "
            "number or email. R1 ignores them, but the exports keep the original address, so "
            "treat them as personal data (Data Privacy Act, RA 10173)."
        )
    if share("damaged letters (Ã, �, ?)") >= NOTICE:
        out.append(
            f"**Damaged letters.** {share('damaged letters (Ã, �, ?)'):.1%} of rows have "
            "letters like Ñ damaged by an encoding change. R1 reads most, but re-exporting "
            "as UTF-8 is safer."
        )
    out.extend(f"**File.** {w}" for w in data.warnings)
    out.append(
        f"**Check it yourself.** Our error rates come from synthetic and business addresses, "
        f"not yours. Fill in `spot_check.csv` ({SPOT_CHECK} filled rows, drawn at random) and "
        "run `score_spot_check`. With no errors in 50 the upper bound is 7.1%; it takes about "
        "190 with none wrong to show 98% precision."
    )
    out.append(
        f"**Reference.** Places are matched to PSGC {load_gazetteer().edition}. Barangays or "
        "towns created or renamed later (such as the 2024 Special Geographic Area towns of "
        "BARMM) may be missing or under an older town."
    )
    return out


# ----------------------------------------------------------------------------- exports


def spot_check(results: pd.DataFrame, n: int = SPOT_CHECK, seed: int = 7) -> pd.DataFrame:
    """A simple random sample of filled rows, with empty columns to mark each town right or
    wrong. Keep it random: a hand-picked sample doesn't estimate anything."""
    filled = results[results["status"] == "filled"].reset_index(drop=True)
    picks = sorted(random.Random(seed).sample(range(len(filled)), min(n, len(filled))))
    sample = filled.loc[picks, ["row_number", "address", "barangay", "town or city", "province"]]
    sample = sample.assign(**{"town right? (yes/no)": "", "correct town if wrong": ""})
    return sample.reset_index(drop=True)


def score_spot_check(path: str | Path) -> dict[str, object]:
    """Read a filled-in spot check: the share of towns marked right, with a 95% interval, and
    whether its lower bound clears the 98% bar."""
    try:
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:  # re-saved by Excel as "CSV (Comma delimited)": Windows-1252
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="cp1252")
    answers = table["town right? (yes/no)"].str.strip().str.lower()
    marked = answers[answers.isin({"yes", "y", "no", "n"})]
    right = int(marked.isin({"yes", "y"}).sum())
    interval = wilson(right, len(marked))
    return {
        "marked": len(marked),
        "unmarked": len(answers) - len(marked),
        "right": right,
        "precision": interval,
        "clears 98%": bool(len(marked) and interval.low >= ADOPTION_BAR),
    }


def export(
    data: Dataset, results: pd.DataFrame, folder: str | Path, xlsx: bool = False
) -> list[Path]:
    """results.csv (every row), review.csv (most repeated texts first), spot_check.csv and
    quarantine.csv, as UTF-8 with a byte-order mark so Excel shows Ñ correctly. With `xlsx`,
    also results.xlsx with the same four tables as sheets (`workbook.write_xlsx`)."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    review = results[results["status"] == "for review"].copy()
    review["copies"] = review.groupby(review["text"].map(key))["text"].transform("size")
    review = review.sort_values(["copies", "row_number"], ascending=[False, True])
    review = review.assign(**{"confirmed town": ""})
    files = {
        "results.csv": results,
        "review.csv": review,
        "spot_check.csv": spot_check(results),
        "quarantine.csv": data.quarantine,
    }
    written = []
    for name, frame in files.items():
        path = out / name
        formula_safe(frame).to_csv(path, index=False, encoding="utf-8-sig")
        written.append(path)
    if xlsx:
        from ph_address.workbook import write_xlsx

        sheets = {
            name.removesuffix(".csv").replace("_", " "): frame for name, frame in files.items()
        }
        written += write_xlsx(sheets, out / "results.xlsx")
    return written
