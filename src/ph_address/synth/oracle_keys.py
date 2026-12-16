"""The oracle's own name normalizer, written separately from `ph_address.text`.

The resolver will use `ph_address.text` to compare names. If the oracle used the same code, a
wrong equivalence there (folding two different names together) would be shared by the labels
and the system and could never show up as an error. This module is deliberately small and
literal; `tests/unit/test_oracle_keys.py` checks that both agree on every PSGC name.
"""

from __future__ import annotations

import re
import unicodedata

_SAINTS = {"STA": "SANTA", "STO": "SANTO"}
# the oracle's own list of short forms that name exactly one city
_SHORT_FORMS = {
    "QC": "QUEZON",
    "GENSAN": "GENERALSANTOS",
    "GENSANTOS": "GENERALSANTOS",
    "CDO": "CAGAYANDEORO",
    "SJDM": "SANJOSEDELMONTE",
}
_CITY_WORDS = re.compile(r"^(?:CITY OF|MUNICIPALITY OF)\s+|\s+CITY$")
_BRACKETS = re.compile(r"\([^)]*\)")
_ROMAN = {
    "I": "1",
    "II": "2",
    "III": "3",
    "IV": "4",
    "V": "5",
    "VI": "6",
    "VII": "7",
    "VIII": "8",
    "IX": "9",
    "X": "10",
}


def plain(text: str) -> str:
    """Upper case, accents dropped, anything that isn't a letter or digit becomes a space."""
    without_accents = "".join(
        char
        for char in unicodedata.normalize("NFKD", text.upper())
        if unicodedata.category(char) != "Mn"
    )
    words = re.findall(r"[A-Z0-9]+", without_accents)
    return " ".join(_SAINTS.get(word, word) for word in words)


def town(text: str) -> str:
    """Comparison key of a written or official town name: city wording dropped, no spaces, and
    a well-known short form ("QC", "GENSAN") read as the city it names."""
    key = _CITY_WORDS.sub("", plain(text)).replace(" ", "")
    return _SHORT_FORMS.get(key, key)


def barangay(text: str) -> str:
    """Comparison key of a barangay name: bracketed part dropped, Roman numerals as digits
    ("Bucandala III" and "BUCANDALA 3" are the same barangay), no spaces."""
    words = plain(_BRACKETS.sub(" ", text)).split()
    return "".join(_ROMAN.get(word, word) for word in words)


def province(text: str) -> str:
    """Comparison key of a province name, with an optional 'PROVINCE OF' dropped."""
    return re.sub(r"^PROVINCEOF", "", plain(text).replace(" ", ""))


def barangay_with_bracket(text: str) -> str:
    """Like `barangay`, but a bracketed part is kept ("SAN JOSE (JARO)" and "SAN JOSE (AREVALO)"
    stay apart): within one town, the bracket is what tells some barangays apart."""
    words = plain(text).split()
    return "".join(_ROMAN.get(word, word) for word in words)
