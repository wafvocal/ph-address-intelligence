"""Text keys shared by every module. Keys are for comparing names and never appear in output."""

from __future__ import annotations

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^A-Z0-9]+")
_CITY_OF = re.compile(r"^CITY OF\s+|\s+CITY$")
_SAINT = {"STA": "SANTA", "STO": "SANTO", "SN": "SAN"}


def fold(text: str) -> str:
    """Upper case, accents removed (Ñ -> N), punctuation collapsed to single spaces."""
    decomposed = unicodedata.normalize("NFKD", text.upper())
    ascii_only = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _NON_ALNUM.sub(" ", ascii_only).strip()


def key(text: str) -> str:
    """Comparison key: folded, saint abbreviations expanded ("STA." -> SANTA)."""
    return " ".join(_SAINT.get(word, word) for word in fold(text).split())


def town_base(name: str) -> str:
    """'City of Makati' -> 'Makati'; 'Tarlac City' -> 'Tarlac'; 'Adams' -> 'Adams'."""
    stripped = re.sub(r"^City of\s+|\s+City$", "", name.strip(), flags=re.IGNORECASE)
    return stripped or name


def town_key(name: str) -> str:
    """Comparison key of a town's base name ("CITY OF X" and "X CITY" both give X)."""
    return key(_CITY_OF.sub("", fold(name)))
