"""Separate what isn't the address from an address cell.

People type more than the address into an address field: a contact person and phone number,
a map link, a note to the field team, a landmark, an old address. This module pulls those
out, so the rest of the pipeline reads only the address, and keeps them, so nothing is lost.

Every pattern stops at the next comma, separator or line break, or before a word that starts
an address part (BRGY, PUROK, BLK, ...), so a note in the middle of a cell never takes the rest
of the address with it. A span that is itself a PSGC place name ("BEHIND THE CLOUDS", a
barangay in Bohol) is never removed. Short labels that are also street names (CP for C.P.
Garcia Avenue, TEL for Tel Aviv Street) count as contacts only when a number follows.

The patterns come from how such cells are written, in English, Tagalog and Taglish, not from
the synthetic generator's word lists; tests/unit/test_extract_normalize.py keeps a hand-written
set of examples, separate from the generator's noise, and reports recall on it. They were
written by the same author as the generator, so they're a check, not independent evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache

# where a removed span must end: a separator, or a word that starts an address part
_STOP = r"(?=\s*(?:[,|\n]|\b(?:BRGY|BGY|BARANGAY|PUROK|PRK|SITIO|ZONE|BLK|BLOCK|LOT)\b|$))"
_LINK = re.compile(
    # a link runs to a space, or to a comma glued to a following word ("...,LIPA"); commas
    # inside it, as in coordinates ("?q=13.9,121.1"), are kept
    r"\b(?:https?://|www\.)\S+?(?=,[A-Za-z]|\s|$)"
    r"|\b[^\s/,]+\.(?:com|ph|net|org|gl|ly|link|app)/[^\s,]*"
    r"|\b[23456789CFGHJMPQRVWX]{4,8}\+[23456789CFGHJMPQRVWX]{2,3}\b"  # a Plus Code
    r"|-?\b\d{1,2}\.\d{3,}\s*,\s*-?\d{2,3}\.\d{3,}\b",  # a latitude, longitude pair
    re.IGNORECASE,
)
# a phone number's own shapes, so a house number after it is never taken along
_NUMBER = (
    r"(?:\+?63[\s.-]?|0)9\d{2}[\s.-]?\d{3}[\s.-]?\d{4}"  # mobile
    r"|(?:\(?0\d{1,2}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{4}"  # landline, with or without area code
)
_PHONE = re.compile(
    r"(?<!\w)(?:\+?63[\s.-]?|0)9\d{2}[\s.-]?\d{3}[\s.-]?\d{4}\b"  # a mobile number
    r"|(?<!\w)\(?02\)?[\s.-]?8\d{3}[\s.-]?\d{4}\b"  # a Manila landline with its area code
    r"|(?<!\w)\(0\d{2,3}\)\s?\d{3}[\s.-]\d{4}\b",  # a provincial landline, "(032) 234-5678"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# account and customer numbers typed with a label: private, and never part of the address
_ACCOUNT = re.compile(
    r"\b(?:ACCT|ACCOUNT|CUSTOMER|CUST|SUBSCRIBER)\.?\s*(?:NO|NUMBER|#)?\.?\s*[:#]?\s*\d[\d-]{3,}"
    r"|\b(?:CID|EID)\s*[:#]\s*\d+",
    re.IGNORECASE,
)
# error values a spreadsheet writes when a formula breaks on export
_SHEET_ERROR = re.compile(r"#(?:NAME\?|REF!|VALUE!|N/A|DIV/0!|NULL!|NUM!)", re.IGNORECASE)
_UNIT_WORD = re.compile(r"\b(?:LOT|BLK|BLOCK|UNIT|RM|ROOM|DOOR|STALL|BLDG)\s*$", re.IGNORECASE)
# contact labels that are never place names: a name may follow without a number
_CONTACT_NAMED = re.compile(
    # with a number the contact ends after it; without one, at the next separator
    # (CONTACT needs PERSON, NO or a colon after it: "CONTACT CENTER BLDG" is a building)
    rf"\bCONTACT(?:\s+PERSON|\s+NO\.?)?\s*[:#](?:\s*[A-Z.\s]*?(?:{_NUMBER})|[^,|\n]*?{_STOP})"
    rf"|\bCONTACT\s+(?:PERSON|NO\.?)\s+[A-Z.\s]*?(?:(?:{_NUMBER})|{_STOP})",
    re.IGNORECASE,
)
# short labels that are also street or place names: only with a number after them
_CONTACT_NUMBERED = re.compile(
    rf"\b(?:TEL(?:\s*NO)?|CP|CELL?|MOBILE|MOB|LANDLINE|PHONE|C/O|ATTN)(?![-\w])\.?\s*(?:NO\.?)?\s*[:#]?"
    rf"[^,|\n\d]{{0,40}}?(?:{_NUMBER})",
    re.IGNORECASE,
)
_OLD = re.compile(
    r"\(\s*(?:OLD|PREV(?:IOUS)?\.?)(?:\s+ADDRESS)?\s*:[^)]*\)"
    # unbracketed: up to a following new-address label, else to the next separator
    r"|\b(?:OLD|PREVIOUS)\s+ADDRESS\s*:\s*"
    r"(?:[^|\n;]*?(?=\b(?:NEW|CURRENT|PRESENT)(?:\s+ADDRESS)?\s*:)|[^,;|\n]*)",
    re.IGNORECASE,
)
_LANDMARK_WORDS = (
    r"NEAR|NR\.|BESIDE|IN\s*FRONT\s+OF|INFRONT(?:\s+OF)?|FRONTING|BEHIND|ACROSS(?:\s+THE)?"
    r"|OPPOSITE|OPP\.|AT\s+THE\s+BACK\s+OF|NEXT\s+TO|LANDMARK\s*:|LM\s*:"
    r"|MALAPIT\s+SA|TAPAT\s+NG|SA\s+TAPAT\s+NG|LIKOD\s+NG|TABI\s+NG|KATABI\s+NG|HARAP\s+NG"
    r"|GILID\s+NG"
)
# at least one word after the lead word ("NEAR BRGY HALL"), then up to a stop; not a compass
# word, which makes a place name ("NEAR EAST SUBD")
_LANDMARK = re.compile(
    rf"\b(?:{_LANDMARK_WORDS})(?!\s*(?:EAST|WEST|NORTH|SOUTH)\b)\s*[^\s,|]+[^,|\n]*?{_STOP}",
    re.IGNORECASE,
)
_PLACE_ENDING = re.compile(r"\b(?:ST|STREET|RD|ROAD|AVE|AVENUE|SUBD|BLDG|VILLAGE|HOMES)\.?$", re.I)
_NOTE_WORDS = r"SURVEY|RECOMMEND\w*|SERVICEABLE|CHECK|VERIFY|FOLLOW\s+UP|CALL|PLS|PLEASE"
_NOTE = re.compile(
    # the note word must come first after the dash: "BGY. 66 - BANQUEROHAN" is a name
    rf"\s-\s+(?=(?:{_NOTE_WORDS})\b)[^,|\n]*?{_STOP}"
    rf"|\b(?:NOTE|NOTES|REMARKS?)\s*:\s*[^,|\n]*?{_STOP}"
    rf"|\b(?:FOR\s+(?:SITE\s+)?SURVEY|RECOMMENDED\s+FOR\s+\w+|SERVICEABLE\b)[^,|\n]*?{_STOP}",
    re.IGNORECASE,
)


@dataclass(slots=True)
class Parts:
    address: str
    contacts: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    landmarks: list[str] = field(default_factory=list)
    old_addresses: list[str] = field(default_factory=list)


@cache
def _place_names() -> frozenset[str]:
    """Comparison keys of every PSGC barangay, town and province name."""
    from ph_address.reference.gazetteer import load_gazetteer
    from ph_address.text import key

    gaz = load_gazetteer()
    names = [b.name for b in gaz.barangays.values()] + [t.name for t in gaz.towns.values()]
    return frozenset(key(name) for name in [*names, *gaz.towns_by_province])


def _is_place(text: str) -> bool:
    from ph_address.text import key

    return key(text.strip(" ,.-")) in _place_names()


def _take(pattern: re.Pattern[str], text: str, into: list[str]) -> str:
    """Move every match of `pattern` from the text into the list, unless it's a place name or a
    unit number that only looks like a phone."""

    def keep(match: re.Match[str]) -> str:
        found = match.group(0).strip(" ,|-")
        if not found or _is_place(found):
            return match.group(0)
        if pattern is _LANDMARK and _PLACE_ENDING.search(found):  # "ACROSS THE RIVER ST"
            return match.group(0)
        if pattern is _PHONE and _UNIT_WORD.search(text[: match.start()]):
            return match.group(0)
        into.append(found)
        return " "

    return pattern.sub(keep, text)


MAX_LENGTH = 2000  # longer cells are cut: no address is this long, and it bounds the work


def extract(cell: object) -> Parts:
    """Split one address cell into the address and what was typed alongside it. A missing or
    non-text cell is an empty address."""
    parts = Parts(address="")
    if not isinstance(cell, str):
        return parts
    text = re.sub(r"[ \t]+", " ", cell[:MAX_LENGTH]).replace("_", " ")
    text = _SHEET_ERROR.sub(" ", text)
    text = _take(_LINK, text, parts.links)
    text = _take(_EMAIL, text, parts.contacts)
    text = _take(_OLD, text, parts.old_addresses)
    text = _take(_NOTE, text, parts.notes)  # before contacts, which could swallow a note
    text = _take(_CONTACT_NAMED, text, parts.contacts)
    text = _take(_CONTACT_NUMBERED, text, parts.contacts)
    text = _take(_PHONE, text, parts.contacts)
    text = _take(_ACCOUNT, text, parts.contacts)
    text = _take(_LANDMARK, text, parts.landmarks)
    text = text.replace("|", ",")
    # tidy the seams the removals left: repeated or dangling separators
    text = re.sub(r"\s*,\s*(?:,\s*)+", ", ", text)
    parts.address = text.strip(" ,/\n\t")
    return parts
