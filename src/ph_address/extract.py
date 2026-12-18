"""Separate what isn't the address from an address cell.

People type more than the address into an address field: a contact person and phone number,
a map link, a note to the field team, a landmark, an old address. This module pulls those
out, so the rest of the pipeline reads only the address, and keeps them, so nothing is lost.

The patterns are general ones from how such cells are written, not the synthetic generator's
own word lists: the benchmark would otherwise reward recognizing its own vocabulary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_LINK = re.compile(r"\b(?:https?://|www\.)\S+|\b\S+\.(?:com|ph|net|org)/\S*", re.IGNORECASE)
_PHONE = re.compile(
    r"(?:\+?63|\b0)9\d{2}[\s.-]?\d{3}[\s.-]?\d{4}\b"  # mobile
    r"|\b(?:\(?02\)?[\s.-]?)?8\d{3}[\s.-]\d{4}\b",  # Manila landline
)
# a contact line: a label, then text up to the end of the line or a separator
_CONTACT = re.compile(
    r"(?:\bCONTACT(?:\s+PERSON|\s+NO)?\b|\bC/O\b|\bATTN\b|\bTEL(?:\s*NO)?\b|\bCP\b|\bCELL?\b)"
    r"\s*[:#.]?\s*[^|\n,]*",  # up to a comma: names and numbers don't contain one
    re.IGNORECASE,
)
_OLD = re.compile(
    r"\(\s*(?:OLD|PREV(?:IOUS)?\.?)(?:\s+ADDRESS)?\s*:[^)]*\)"
    r"|\b(?:OLD|PREVIOUS)\s+ADDRESS\s*:[^|\n]*",
    re.IGNORECASE,
)
_LANDMARK = re.compile(
    r"\b(?:NEAR|BESIDE|IN\s+FRONT\s+OF|BEHIND|ACROSS(?:\s+THE)?|OPPOSITE|AT\s+THE\s+BACK\s+OF"
    r"|LANDMARK\s*:)\s+[^,|\n]*",
    re.IGNORECASE,
)
# a note for the field team: "- RECOMMENDED FOR SURVEY", "FOR SITE SURVEY", "SERVICEABLE ..."
_NOTE = re.compile(
    r"\s-\s+(?=[A-Z ]*\b(?:SURVEY|RECOMMEND|SERVICEABLE|CHECK|VERIFY|FOLLOW)\b)[^|\n]*$"
    r"|\b(?:FOR\s+(?:SITE\s+)?SURVEY|RECOMMENDED\s+FOR\s+\w+|SERVICEABLE\b)[^,|\n]*",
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


def _take(pattern: re.Pattern[str], text: str, into: list[str]) -> str:
    """Move every match of `pattern` from the text into the list."""

    def keep(match: re.Match[str]) -> str:
        found = match.group(0).strip(" ,|-")
        if found:
            into.append(found)
        return " "

    return pattern.sub(keep, text)


def extract(cell: str) -> Parts:
    """Split one address cell into the address and what was typed alongside it."""
    parts = Parts(address="")
    text = cell.replace("_", " ")  # underscores as spaces, so the patterns see words
    text = _take(_LINK, text, parts.links)
    text = _take(_OLD, text, parts.old_addresses)
    text = _take(_CONTACT, text, parts.contacts)
    text = _take(_PHONE, text, parts.contacts)
    text = _take(_NOTE, text, parts.notes)
    text = _take(_LANDMARK, text, parts.landmarks)
    text = text.replace("|", ",")
    # tidy the seams the removals left: repeated or dangling separators
    text = re.sub(r"\s*,\s*(?:,\s*)+", ", ", text)
    parts.address = text.strip(" ,\n\t")
    return parts
