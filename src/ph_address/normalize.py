"""Normalize the address text left after extraction, without changing what it says.

Repairs the damage that files and forms do to text (UTF-8 read as Windows-1252, a lost Ñ,
underscores and line breaks as separators, words glued together), drops form-template labels
and filler parts such as "N/A", and puts the text in upper case with ", " between parts.
Place names themselves are never rewritten.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from functools import cache

# UTF-8 read as Windows-1252 (or Latin-1, or twice): Ñ, ñ and the accented vowels Filipino
# names use; the longest forms first
_MOJIBAKE = {
    "\u00c3\u0192\u00e2\u20ac\u02dc": "Ñ",  # read as Windows-1252 twice
    "\u00c3\u0083\u00c2\u0091": "Ñ",
    "\u00c3\u0091": "Ñ",  # read as Latin-1
    "\u00c3\u00b1": "ñ",
    "\u00c3\u2018": "Ñ",
    "\u00c3\u00a9": "é",
    "\u00c3\u00a1": "á",
    "\u00c3\u00ad": "í",
    "\u00c3\u00b3": "ó",
    "\u00c3\u00ba": "ú",
}
# a lost letter between two letters: in Philippine place names almost always Ñ, but a lost
# apostrophe looks the same ("IBA O?ESTE"), so names with an apostrophe are checked first
# "?" only between vowels, where almost every Ñ in PSGC names sits (441 of 456); the
# replacement character anywhere between letters, since nothing else produces it
_LOST_LETTER = re.compile(r"(?<=[AEIOUaeiou])\?(?=[AEIOUaeiou])|(?<=[A-Za-z])\ufffd(?=[A-Za-z])")
_WORD_WITH_LOSS = re.compile(r"[A-Za-z]+[?\ufffd][A-Za-z]+")
# labels a form template puts before a part; the barangay label is kept, since it says what
# the part is
# labels a form template puts before a part. These are never part of a name, so they're
# dropped anywhere (also where a lost comma merged two parts); a bare "CITY:" only at a part's
# start, since "QUEZON CITY: ..." is a name followed by a colon
_TEMPLATE_LABEL = re.compile(
    r"\b(?:CITY\s*/\s*MUN|MUNICIPALITY|PROVINCE|PROV|ZIP(?:\s+CODE)?|REGION"
    r"|(?:NEW|CURRENT|PRESENT)\s+ADDRESS)\s*:\s*"
    r"|(?P<before>\b[\w.]+\s+)?CITY\s*:\s*",
    re.IGNORECASE,
)
_BARANGAY_LABEL = re.compile(r"\b(BRGY|BGY|BARANGAY)\b\.?\s*:?\s*", re.IGNORECASE)
_BARE_LABELS = {"BRGY", "BGY", "BARANGAY"}  # a label left with no value ("BRGY. N/A")
_FILLER = {"N/A", "NA", "-", "NONE", ".", "NULL", "NIL", "TBA", "TBD"}
# only fillers that are never part of a place name are stripped when fused to a neighbor:
# "NA" is a linker in many barangay names ("MATAAS NA KAHOY")
_FILLER_WORD = r"(?:N/A|NONE|NULL|-|\.)"
# a filler fused to a neighboring part when a comma was dropped ("N/A DEL PILAR ST.")
_LEADING_FILLER = re.compile(rf"^(?:{_FILLER_WORD}(?:\s+|$))+")
_TRAILING_FILLER = re.compile(rf"(?:\s+{_FILLER_WORD})+$")


@cache
def _apostrophe_words() -> frozenset[str]:
    """Upper-case words with an apostrophe in PSGC names (O'DONNELL, IBA O'ESTE, T'BOLOK)."""
    from ph_address.reference.gazetteer import load_gazetteer

    gaz = load_gazetteer()
    names = [b.name for b in gaz.barangays.values()] + [t.name for t in gaz.towns.values()]
    return frozenset(word.upper() for name in names for word in name.split() if "'" in word)


@cache
def _enye_words() -> frozenset[str]:
    """Upper-case words with an Ñ in PSGC names, for an Ñ lost to "?" next to a consonant
    (SAG?AY), which the vowel rule below leaves alone."""
    from ph_address.reference.gazetteer import load_gazetteer

    gaz = load_gazetteer()
    names = [b.name for b in gaz.barangays.values()] + [t.name for t in gaz.towns.values()]
    return frozenset(
        word.upper() for name in names for word in name.split() if "Ñ" in word.upper()
    )


_ANY_LOST = re.compile(r"(?<=[A-Za-z])\?(?=[A-Za-z])")


def _restore(match: re.Match[str]) -> str:
    word = match.group(0)
    as_apostrophe = _LOST_LETTER.sub("'", word)
    if "?" in word and as_apostrophe.upper() in _apostrophe_words():
        return as_apostrophe
    as_enye = _ANY_LOST.sub("Ñ", word)
    if "?" in word and as_enye.upper() in _enye_words():
        return _ANY_LOST.sub(lambda m: "ñ" if word[m.end() : m.end() + 1].islower() else "Ñ", word)
    return _LOST_LETTER.sub(lambda m: "ñ" if word[m.end() : m.end() + 1].islower() else "Ñ", word)


def repair(text: str) -> str:
    """Undo encoding damage: mojibake, and a letter lost to "?" or the replacement character
    (an apostrophe when that spells a PSGC name with one, else Ñ)."""
    # compatibility forms (fullwidth letters, NFD) folded; invisible format characters dropped
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    if "\u00c3" in text:
        with contextlib.suppress(UnicodeEncodeError, UnicodeDecodeError):
            text = text.encode("cp1252").decode("utf-8")  # all of it UTF-8 read as cp1252
    for broken, fixed in _MOJIBAKE.items():
        text = text.replace(broken, fixed)
    return _WORD_WITH_LOSS.sub(_restore, text)


@cache
def _city_names() -> frozenset[str]:
    """Upper-case names of cities written "X CITY" (QUEZON CITY), to tell "QUEZON CITY:" from
    a "CITY:" label."""
    from ph_address.reference.gazetteer import load_gazetteer

    return frozenset(
        f"{town.base.upper()} CITY" for town in load_gazetteer().towns.values() if town.is_city
    )


def _drop_label(match: re.Match[str]) -> str:
    before = match.group("before")
    if before is None:  # a label that's never part of a name
        return ""
    if f"{before.strip()} CITY".upper() in _city_names():
        return match.group(0)  # "QUEZON CITY:" is a name followed by a colon
    return before  # "PUROK 6 CITY: SJDM": keep the word, drop the label


def normalize(text: object) -> str:
    """Upper-case address text with ", " between its parts, damage repaired, labels dropped."""
    if not isinstance(text, str):
        return ""
    text = repair(text[:2000])
    text = text.replace("_", " ").replace("\t", " ")
    text = re.sub(r"\s*[\r\n]+\s*", ", ", text)
    text = _TEMPLATE_LABEL.sub(_drop_label, text)
    # "BRGY.SAN" -> "BRGY SAN"
    text = _BARANGAY_LABEL.sub(lambda m: f"{m.group(1).upper()} ", text)
    text = re.sub(r"\s*,\s*", ", ", text)  # "SAN JOSE,BATANGAS" -> "SAN JOSE, BATANGAS"
    text = re.sub(r"\s+", " ", text).upper()
    # a period glued between words: "ST.ERMITA", "BULACAN.3022", "1.BARANGAY"; initials keep
    # theirs ("J.P. RIZAL"), and so do decimals
    text = re.sub(r"(?<=[A-Z]{2})\.(?=[A-Z]{2}|\d)|(?<=\d)\.(?=[A-Z]{2})", ". ", text)
    parts = (
        _TRAILING_FILLER.sub("", _LEADING_FILLER.sub("", part.strip())).strip()
        for part in text.split(",")
    )
    return ", ".join(
        part
        for part in parts
        if part and part.strip(".") and part not in _FILLER and part not in _BARE_LABELS
    )
