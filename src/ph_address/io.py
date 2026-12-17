"""Reading address files: CSV, XLSX and Parquet, always as text.

Real address columns arrive in whatever an office tool produced. Excel turns codes into
numbers (dropping leading zeros) and some values into dates; CSVs come in UTF-8 or Windows-1252.
This module reads every cell as text, records which encoding was used, gives each row an ID
derived from its content, and sets aside rows that can't be an address in a quarantine table
with the reason, instead of failing the run or dropping them silently.

The output is deterministic: reading the same file twice gives byte-identical files.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

READERS = (".csv", ".xlsx", ".parquet")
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


def _read_csv(path: Path) -> tuple[pd.DataFrame, str]:
    """CSV as text. UTF-8 (with or without a byte-order mark) first, then Windows-1252, which
    is what Excel on Windows writes; the encoding used is recorded."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError:
            continue
        return frame, "utf-8" if encoding == "utf-8-sig" else encoding
    raise IngestError(f"{path} is neither UTF-8 nor Windows-1252 text")


def _read(path: Path) -> tuple[pd.DataFrame, str | None]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv(path)
    if suffix == ".xlsx":
        try:
            frame = pd.read_excel(path, dtype=str, keep_default_na=False)
        except ImportError as error:
            raise IngestError("reading XLSX needs openpyxl: install the `io` extra") from error
        return frame, None
    if suffix == ".parquet":
        frame = pd.read_parquet(path)
        return frame.astype(object).where(frame.notna(), "").astype(str), None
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


def _column_warnings(frame: pd.DataFrame, address: str) -> list[str]:
    """Signs that Excel changed a column before it reached us."""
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


def read_addresses(path: str | Path, column: str = "address") -> Ingested:
    """Read an address table; `column` names the free-text address column."""
    source = Path(path)
    if not source.exists():
        raise IngestError(f"{source} doesn't exist")
    frame, encoding = _read(source)
    if column not in frame.columns:
        raise IngestError(
            f"{source} has no column {column!r}; its columns are "
            f"{', '.join(map(str, frame.columns))}"
        )
    frame = frame.astype(str).reset_index(drop=True)
    frame.columns = [str(name) for name in frame.columns]
    reasons = frame[column].map(_quarantine_reason)
    rows = pd.Series(range(2, len(frame) + 2), name="row_number")  # as a spreadsheet shows it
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
        source={"file": source.name, "sha256": _sha256(source), "encoding": encoding},
        warnings=_column_warnings(frame, column),
    )


def write_ingested(ingested: Ingested, out_dir: str | Path) -> Path:
    """records.parquet, quarantine.csv and ingest.json. No timestamps go in, so writing the
    same input twice gives byte-identical files."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    ingested.records.to_parquet(folder / "records.parquet", index=False)
    ingested.quarantine.to_csv(folder / "quarantine.csv", index=False, lineterminator="\n")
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
