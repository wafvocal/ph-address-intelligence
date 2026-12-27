"""Reading address files: CSV, TSV, XLSX, Parquet, JSON, JSON Lines and plain text (one address
per line), always as text.

Real address columns arrive in whatever an office tool produced. Excel turns codes into
numbers (dropping leading zeros) and some values into dates; CSVs come in UTF-8 or Windows-1252.
This module reads every cell as text, records which encoding was used, gives each row an ID
derived from its content, and sets aside rows that can't be an address in a quarantine table
with the reason, instead of failing the run or dropping them silently.

The output is deterministic: reading the same file twice gives byte-identical files.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

READERS = (".csv", ".tsv", ".txt", ".xlsx", ".parquet", ".json", ".jsonl")
MAX_ADDRESS_LENGTH = 1000
_EXCEL_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}( 00:00:00)?$")
_NUMBER = re.compile(r"^\d+(\.0)?$")
_FLOAT_CODE = re.compile(r"^\d+\.0$")


class IngestError(ValueError):
    """A file that can't be read as an address table at all."""


@dataclass(slots=True)
class Ingested:
    records: pd.DataFrame  # record_id, row_number, address, then the other columns as text
    quarantine: pd.DataFrame  # row_number, reason, value
    source: dict[str, object] = field(default_factory=dict)  # file name, sha256, encoding
    warnings: list[str] = field(default_factory=list)  # column-level problems, e.g. lost zeros


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_BOMS = {b"\xff\xfe": "utf-16", b"\xfe\xff": "utf-16"}
_MOJIBAKE = "Ã"  # what UTF-8 Ñ, ñ, é... look like when read as Windows-1252


def _read_csv(
    path: Path, encoding: str | None = None, delimiter: str = ","
) -> tuple[pd.DataFrame, str, list[str]]:
    """CSV as text, blank lines kept (so row numbers match the file). A given `encoding` is
    used as is; otherwise a UTF-16 byte-order mark is honored, then UTF-8 is tried, then
    Windows-1252, which is what Excel on Windows writes. Falling back is reported, with where
    UTF-8 failed, because one stray byte switches the whole file."""
    raw = path.read_bytes()
    notes: list[str] = []
    if encoding is None:
        encoding = next((name for bom, name in _BOMS.items() if raw.startswith(bom)), None)
    if encoding is None:
        try:
            raw.decode("utf-8-sig")
            encoding = "utf-8-sig"
        except UnicodeDecodeError as error:
            line = raw[: error.start].count(b"\n") + 1
            encoding = "cp1252"
            notes.append(
                f"not valid UTF-8 (first bad byte on line {line}), so the whole file was read "
                "as Windows-1252; pass --encoding if that's wrong"
            )
    try:
        frame = _read_rows(path, encoding, delimiter)
    except (UnicodeDecodeError, LookupError) as error:
        raise IngestError(f"{path} can't be read as {encoding} ({error})") from error
    if encoding == "cp1252" and frame.apply(lambda col: col.str.contains(_MOJIBAKE)).any().any():
        notes.append(
            "some text looks like UTF-8 read as Windows-1252 (Ã...), so the file may mix encodings"
        )
    return frame, "utf-8" if encoding == "utf-8-sig" else encoding, notes


def _read_lines(path: Path, encoding: str | None) -> tuple[pd.DataFrame, str, list[str]]:
    """A plain-text file: each line is one address, in a column named `address`. Blank lines
    are kept, so row numbers match the file's lines."""
    raw = path.read_bytes()
    notes: list[str] = []
    if encoding is None:  # a UTF-16 byte-order mark first (Notepad's "Unicode"), then UTF-8
        encoding = next((name for bom, name in _BOMS.items() if raw.startswith(bom)), None)
    if encoding is None:
        try:
            raw.decode("utf-8-sig")
            encoding = "utf-8-sig"
        except UnicodeDecodeError:
            encoding = "cp1252"
            notes.append("not valid UTF-8, so the file was read as Windows-1252")
    lines = raw.decode(encoding).splitlines()
    return (
        pd.DataFrame({"address": lines}, dtype=str),
        "utf-8" if encoding == "utf-8-sig" else encoding,
        notes,
    )


def _json_text(value: object) -> str:
    """One JSON value as text: integers without a decimal point, nested values as JSON."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _read_json(path: Path) -> pd.DataFrame:
    """A list of records, or one record per line (`.jsonl`). Every value becomes text, parsed
    from the JSON itself so a column with a null keeps its integers ("1209", not "1209.0").
    For JSON Lines, `attrs["row_numbers"]` holds each record's line, since blank lines are
    skipped."""
    text = path.read_bytes().decode("utf-8-sig")
    records: list[object] = []
    lines: list[int] = []
    try:
        if path.suffix.lower() == ".jsonl":
            for number, line in enumerate(text.splitlines(), start=1):
                if line.strip():
                    records.append(json.loads(line))
                    lines.append(number)
        else:
            loaded = json.loads(text)
            records = loaded if isinstance(loaded, list) else [loaded]
    except json.JSONDecodeError as error:
        raise IngestError(f"{path} isn't valid JSON ({error})") from error
    if not all(isinstance(r, dict) for r in records):
        raise IngestError(f"{path} isn't a list of JSON records (objects with named fields)")
    rows = [r for r in records if isinstance(r, dict)]  # all of them, checked above
    columns = list(dict.fromkeys(str(name) for r in rows for name in r))  # first-seen order
    frame = pd.DataFrame(
        [{c: _json_text(r.get(c)) for c in columns} for r in rows], columns=columns, dtype=str
    )
    if lines:
        frame.attrs["row_numbers"] = lines
    return frame


def sheet_names(path: str | Path) -> list[str]:
    """The sheets of a workbook, in order."""
    try:
        return [str(name) for name in pd.ExcelFile(path).sheet_names]
    except ImportError as error:
        raise IngestError("reading XLSX needs openpyxl: install the `io` extra") from error


def _read(
    path: Path, encoding: str | None, sheet: str | None = None
) -> tuple[pd.DataFrame, str | None, list[str]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        return _read_csv(path, encoding, "\t" if suffix == ".tsv" else ",")
    if suffix == ".txt":
        return _read_lines(path, encoding)
    if suffix in {".json", ".jsonl"}:
        return _read_json(path), None, []
    if suffix == ".xls":
        raise IngestError(f"{path} is an old .xls workbook: save it as .xlsx or .csv first")
    if suffix == ".xlsx":
        try:
            sheets = pd.read_excel(path, dtype=str, keep_default_na=False, sheet_name=None)
        except ImportError as error:
            raise IngestError("reading XLSX needs openpyxl: install the `io` extra") from error
        names = list(sheets)
        if sheet is not None:
            if sheet not in sheets:
                raise IngestError(f"{path} has no sheet {sheet!r}; its sheets are {names}")
            return sheets[sheet], None, []
        notes = (
            [f"the workbook has {len(names)} sheets; only the first ({names[0]!r}) was read"]
            if len(names) > 1
            else []
        )
        return sheets[names[0]], None, notes
    if suffix == ".parquet":
        frame = pd.read_parquet(path)
        return frame.astype(object).where(frame.notna(), "").astype(str), None, []
    raise IngestError(f"{path} isn't one of {', '.join(READERS)}")


def _quarantine_reason(address: str) -> str | None:
    if not address.strip():
        return "blank address"
    if _EXCEL_DATE.match(address.strip()):
        return "looks like a date Excel made from the address"
    if _NUMBER.match(address.strip()):
        return "only a number"
    if len(address) > MAX_ADDRESS_LENGTH:
        return f"longer than {MAX_ADDRESS_LENGTH} characters"
    return None


_CODE_NAME = re.compile(r"zip|psgc|code|postal", re.IGNORECASE)


def _column_warnings(frame: pd.DataFrame, address: str) -> list[str]:
    """Signs that Excel changed a column before it reached us: numbers ending in ".0", dates,
    and code columns (by name) whose all-digit values vary in length, which is what codes
    look like once their leading zeros are gone."""
    warnings = []
    for column in frame.columns:
        if column == address:
            continue
        values = frame[column][frame[column] != ""]
        if len(values) and values.map(lambda v: bool(_FLOAT_CODE.match(v))).mean() > 0.5:
            warnings.append(
                f"column {column!r} holds numbers ending in .0: codes stored as numbers lose "
                "their leading zeros, so check them against the source"
            )
        if len(values) and values.map(lambda v: bool(_EXCEL_DATE.match(v))).mean() > 0.5:
            warnings.append(f"column {column!r} looks like dates Excel made from other values")
        digits = values[values.str.fullmatch(r"\d+")]
        if _CODE_NAME.search(str(column)) and len(digits) and digits.str.len().nunique() > 1:
            warnings.append(
                f"column {column!r} holds codes of different lengths: leading zeros may have "
                "been lost (Excel stores codes as numbers)"
            )
    return warnings


def record_ids(frame: pd.DataFrame) -> list[str]:
    """IDs from each row's content, so they don't depend on row order: identical rows get a
    counter (`r-1a2b...-2`)."""
    seen: dict[str, int] = {}
    ids = []
    for row in frame.itertuples(index=False, name=None):
        digest = hashlib.sha256(
            json.dumps([str(value) for value in row], ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:12]
        seen[digest] = seen.get(digest, 0) + 1
        ids.append(f"r-{digest}" if seen[digest] == 1 else f"r-{digest}-{seen[digest]}")
    return ids


RESERVED = ("record_id", "row_number", "address")


def read_table(
    path: str | Path, encoding: str | None = None, sheet: str | None = None
) -> tuple[pd.DataFrame, list[str]]:
    """Any supported file as a table of text, with notes on how it was read (encoding
    fallbacks, other sheets). For looking at the columns before choosing the address one."""
    source = Path(path)
    if not source.exists():
        raise IngestError(f"{source} doesn't exist")
    frame, _, notes = _read(source, encoding, sheet)
    numbered = frame.attrs.get("row_numbers")  # a reader that skipped lines says which are which
    frame = frame.astype(str).reset_index(drop=True)
    frame.columns = [str(name) for name in frame.columns]
    if numbered:
        frame.attrs["row_numbers"] = numbered
    return frame, notes


def read_addresses(
    path: str | Path,
    column: str = "address",
    encoding: str | None = None,
    sheet: str | None = None,
) -> Ingested:
    """Read an address table; `column` names the free-text address column (a `.txt` file's
    lines are in `address`). `sheet` picks a workbook's sheet; the first by default."""
    source = Path(path)
    if not source.exists():
        raise IngestError(f"{source} doesn't exist")
    frame, used, notes = _read(source, encoding, sheet)
    if column not in frame.columns:
        raise IngestError(
            f"{source} has no column {column!r}; its columns are "
            f"{', '.join(map(str, frame.columns))}"
        )
    clashes = [name for name in RESERVED if name in frame.columns and name != column]
    if clashes:
        raise IngestError(
            f"{source} has columns named {', '.join(clashes)}, which the output uses for its "
            "own fields; rename them first"
        )
    numbered = frame.attrs.get("row_numbers")  # a reader that skipped lines says which are which
    frame = frame.astype(str).reset_index(drop=True)
    frame.columns = [str(name) for name in frame.columns]
    reasons = frame[column].map(_quarantine_reason)
    first = 1 if source.suffix.lower() in {".txt", ".json", ".jsonl"} else 2  # no header
    rows = pd.Series(
        numbered if numbered else range(first, len(frame) + first), name="row_number"
    )  # as the file shows it
    quarantine = pd.DataFrame(
        {
            "row_number": rows[reasons.notna()],
            "reason": reasons[reasons.notna()],
            "value": frame[column][reasons.notna()],
        }
    ).reset_index(drop=True)
    kept = frame[reasons.isna()].reset_index(drop=True)
    others = [name for name in kept.columns if name != column]
    records = pd.DataFrame(
        {
            "record_id": record_ids(kept),
            "row_number": rows[reasons.isna()].to_numpy(),
            "address": kept[column].to_numpy(),
            **{name: kept[name].to_numpy() for name in others},
        }
    )
    return Ingested(
        records=records,
        quarantine=quarantine,
        source={"file": source.name, "sha256": _sha256(source), "encoding": used},
        warnings=notes + _column_warnings(frame, column),
    )


def write_ingested(ingested: Ingested, out_dir: str | Path) -> Path:
    """records.parquet, quarantine.csv and ingest.json. No timestamps go in, so writing the
    same input twice gives byte-identical files."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    ingested.records.to_parquet(folder / "records.parquet", index=False)
    from ph_address.dataset import formula_safe

    formula_safe(ingested.quarantine).to_csv(
        folder / "quarantine.csv", index=False, lineterminator="\n"
    )
    summary = {
        "source": ingested.source,
        "records": len(ingested.records),
        "quarantined": len(ingested.quarantine),
        "reasons": ingested.quarantine["reason"].value_counts().sort_index().to_dict(),
        "warnings": ingested.warnings,
    }
    (folder / "ingest.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return folder


def _read_rows(path: Path, encoding: str, delimiter: str = ",") -> pd.DataFrame:
    """Every field as text. Commas inside an address are often left unquoted: in a file with one
    column, a row's extra fields are joined back into the address; in a wider file a row with
    more fields than the header is refused with its line number, never cut or shifted silently.
    A quote left open, or a column name used twice, is refused too."""
    with path.open(encoding=encoding, newline="") as handle:
        reader = csv.reader(handle, strict=True, delimiter=delimiter)
        rows, lines = [], []
        try:
            for row in reader:
                rows.append(row)
                lines.append(reader.line_num)
        except csv.Error as error:
            raise IngestError(
                f"{path}, line {reader.line_num}: {error}; check for a quote left open"
            ) from error
    if not rows:
        return pd.DataFrame()
    header, body = rows[0], rows[1:]
    # trailing columns with no name and nothing in them (Excel's "address,,") are dropped
    while len(header) > 1 and not header[-1].strip():
        if any(len(row) == len(header) and row[-1].strip() for row in body):
            break
        header = header[:-1]
        body = [row[:-1] if len(row) > len(header) else row for row in body]
    repeated = sorted({name or "(blank)" for name in header if header.count(name) > 1})
    if repeated:
        raise IngestError(f"{path}: column names used more than once: {', '.join(repeated)}")
    fixed = []
    for line, row in zip(lines[1:], body, strict=True):
        if len(row) > len(header):
            if len(header) != 1:
                raise IngestError(
                    f"{path}, line {line}: {len(row)} fields for {len(header)} columns; quote "
                    "fields that contain commas"
                )
            fixed.append([", ".join(field.strip() for field in row)])
            continue
        fixed.append(row + [""] * (len(header) - len(row)))
    return pd.DataFrame(fixed, columns=header, dtype=str)
