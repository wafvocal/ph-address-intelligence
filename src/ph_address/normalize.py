"""Normalize the address text left after extraction, without changing what it says.

Repairs the damage that files and forms do to text (UTF-8 read as Windows-1252, a lost Ñ,
underscores and line breaks as separators, words glued together), drops form-template labels
and filler parts such as "N/A", and puts the text in upper case with ", " between parts.
Place names themselves are never rewritten.
"""

from __future__ import annotations

import re

# UTF-8 read as Windows-1252: Ñ, ñ and the accented vowels Filipino names use
_MOJIBAKE = {
    "\u00c3\u2018": "Ñ",
    "\u00c3\u00b1": "ñ",
    "\u00c3\u00a9": "é",
    "\u00c3\u00a1": "á",
    "\u00c3\u00ad": "í",
    "\u00c3\u00b3": "ó",
    "\u00c3\u00ba": "ú",
}
# a lost letter between two letters: in Philippine place names it's almost always Ñ
_LOST_LETTER = re.compile(r"(?<=[A-Za-z])[?\ufffd](?=[A-Za-z])")
# labels a form template puts before a part; the barangay label is kept, since it says what
# the part is
_TEMPLATE_LABEL = re.compile(
    r"\b(?:CITY\s*/\s*MUN|MUNICIPALITY|CITY|PROVINCE|PROV|ZIP(?:\s+CODE)?|REGION)\s*:\s*",
    re.IGNORECASE,
)
_BARANGAY_LABEL = re.compile(r"\b(BRGY|BGY|BARANGAY)\b\.?\s*:?\s*", re.IGNORECASE)
_FILLER = {"N/A", "NA", "-", "NONE", ".", "NULL", "NIL", "TBA", "TBD"}
_FILLER_WORD = r"(?:N/A|NA|NONE|NULL|NIL|TBA|TBD|-|\.)"
# a filler fused to a neighboring part when a comma was dropped ("N/A DEL PILAR ST.")
_LEADING_FILLER = re.compile(rf"^(?:{_FILLER_WORD}(?:\s+|$))+")
_TRAILING_FILLER = re.compile(rf"(?:\s+{_FILLER_WORD})+$")


def repair(text: str) -> str:
    """Undo encoding damage: mojibake, and an Ñ lost to "?" or the replacement character."""
    for broken, fixed in _MOJIBAKE.items():
        text = text.replace(broken, fixed)
    return _LOST_LETTER.sub("Ñ", text)


def normalize(text: str) -> str:
    """Upper-case address text with ", " between its parts, damage repaired, labels dropped."""
    text = repair(text)
    text = text.replace("_", " ").replace("\t", " ")
    text = re.sub(r"\s*[\r\n]+\s*", ", ", text)
    text = _TEMPLATE_LABEL.sub("", text)
    # "BRGY.SAN" -> "BRGY SAN"
    text = _BARANGAY_LABEL.sub(lambda m: f"{m.group(1).upper()} ", text)
    text = re.sub(r"\s*,\s*", ", ", text)  # "SAN JOSE,BATANGAS" -> "SAN JOSE, BATANGAS"
    text = re.sub(r"\s{2,}", " ", text).upper()
    parts = (
        _TRAILING_FILLER.sub("", _LEADING_FILLER.sub("", part.strip())).strip()
        for part in text.split(",")
    )
    return ", ".join(part for part in parts if part and part.strip(".") and part not in _FILLER)
