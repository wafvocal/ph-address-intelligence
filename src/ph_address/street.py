"""The Street column: what is left of an address once its settled places are taken out.

Many tables want the street line apart from the place columns: "Unit 2 (Ground Floor), 12
Mabini St." rather than the whole cell. `street` rebuilds it from the cell and R1's reading.

- Only settled places come out: the town R1 settled (any way it is written, its short forms, and
  for the City of Manila its districts), its province, Metro Manila or region words of a Metro
  Manila town, the country, the barangay R1 settled (with its label), and a ZIP of the town.
  An unsettled name stays ("..., SAN ISIDRO" keeps "SAN ISIDRO").
- They come off the end of each comma part, between words only ("CITIMART-BAUAN" stays whole),
  and a labeled barangay also off the start of a part.
- A name stays after a word that makes it part of a longer one ("SAN PABLO"), after an initial
  ("J. LUNA"), or after a barangay label when it is not the barangay settled ("Brgy. Rizal,
  Rizal, Laguna" keeps "Brgy. Rizal").
- Filler fields ("N/A", "NONE", "NULL") are dropped. Notes, landmarks, old addresses and
  links the cell carried go to the end. Contacts (phones,
  emails, account numbers) never enter the Street column.
- Nothing is lost: the words of the address equal the words of the Street column plus the
  places taken out, which `lost` checks (abbreviations folded).
- Unambiguous street words are abbreviated in the case they were typed: STREET -> ST.,
  Avenue -> Ave., purok -> prk. A lone "ST" (Saint or Street) and "DR" (Doctor or Drive) stay.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cache

from ph_address.extract import MAX_LENGTH, extract
from ph_address.parse import GOES_ON
from ph_address.reference.gazetteer import Town
from ph_address.reference.zips import load_zip_index
from ph_address.resolve import SHORT_FORMS, Resolution, Resolver, _barangay_keys, _compact
from ph_address.text import key, town_key

_COUNTRY = {
    "PHILIPPINES",
    "PHILS",
    "PHIL",
    "PH",
    "PHL",
    "PILIPINAS",
    "REPUBLIC OF THE PHILIPPINES",
}
_METRO = {"METRO MANILA", "NCR", "M M", "MM", "NATIONAL CAPITAL REGION"}
_BARANGAY_LABELS = {"BRGY", "BGY", "BRG", "BARANGAY", "BO", "BARRIO"}
_NUMBER_LABELS = {"LOT", "LT", "BLK", "BLOCK", "UNIT", "KM", "NO", "RM", "ROOM", "DOOR", "STALL"}
# a place name at the start of a part followed by one of these is a site ("QUEZON CITY HALL")
_NOT_A_PLACE = {"HALL", "HOSPITAL", "SCHOOL", "COLLEGE", "CHURCH", "PLAZA", "MARKET", "TERMINAL"}
_ABBREVIATIONS = {
    "STREET": "St.", "AVENUE": "Ave.", "AVE": "Ave.", "ROAD": "Rd.", "RD": "Rd.",
    "BOULEVARD": "Blvd.", "BLVD": "Blvd.", "HIGHWAY": "Hwy.", "HI-WAY": "Hwy.",
    "HIWAY": "Hwy.", "H-WAY": "Hwy.", "HWY": "Hwy.", "EXTENSION": "Ext.", "EXTN": "Ext.",
    "EXT": "Ext.", "BLOCK": "Blk.", "BLK": "Blk.", "PHASE": "Phs.", "PUROK": "Prk.",
    "PRK": "Prk.", "BUILDING": "Bldg.", "BLDG": "Bldg.",
}  # fmt: skip
# folded spellings that count as the same word in the lossless check
_SAME_WORD = {k: _ABBREVIATIONS[k].rstrip(".").upper() for k in _ABBREVIATIONS} | {
    "ST": "ST",
    "STREET": "ST",
}
_SPLIT = re.compile(r"\s*[,;|\n]+\s*")


@dataclass(frozen=True, slots=True)
class Street:
    street: str  # the Street column
    removed: list[str] = field(default_factory=list)  # the places taken out, as written
    extras: list[str] = field(default_factory=list)  # notes, landmarks, links, old addresses
    dropped: list[str] = field(default_factory=list)  # filler fields ("N/A", "NONE")
    lost: list[str] = field(default_factory=list)  # words of the address found nowhere (a bug)


@cache
def _resolver() -> Resolver:
    return Resolver()


def _initial(word: str) -> bool:
    return len(word.rstrip(".")) == 1 and word.rstrip(".").isalpha()


def _town_names(town: Town, resolver: Resolver) -> set[str]:
    """Folded ways of writing the town: "LIPA", "LIPA CITY", "CITY OF LIPA", its short forms,
    "MUNICIPALITY OF X", and Manila's districts for the City of Manila."""
    gaz = resolver.gaz
    base = key(town_key(town.name))
    names = {key(town.name), base, f"{base} CITY", f"CITY OF {base}", f"MUNICIPALITY OF {base}"}
    names |= {f"TOWN OF {base}", f"{base} MUNICIPALITY"}
    names |= {form for form, city in SHORT_FORMS.items() if city == _compact(base)}
    names |= {form.replace(" ", "") for form in list(names) if " " in form}  # "MAKATICITY"
    if town is resolver.manila:
        for district in gaz.towns.values():
            if district.is_manila_district:
                name = key(district.name)
                names |= {name, re.sub(r"(?:\s+[IVX0-9/]+)+$", "", name)}
    return names


def _province_names(town: Town) -> set[str]:
    if town.province is None:
        return set(_METRO)
    name = key(town.province)
    return {name, f"PROVINCE OF {name}", f"{name} PROVINCE"}


class _Peeler:
    """Takes settled places off the parts of one address."""

    def __init__(self, found: Resolution, resolver: Resolver) -> None:
        self.resolver = resolver
        gaz = resolver.gaz
        town = gaz.towns[found.town_code] if found.town_code else None
        self.places: set[str] = set(_COUNTRY)
        self.zips: set[str] = set()
        self.barangay_keys: set[str] = set()
        if town is not None:
            self.places |= _town_names(town, resolver) | _province_names(town)
            if town.province is None:
                self.places |= _METRO
            self.zips = set(load_zip_index().zips_for(town.code))
            for district in gaz.towns.values():  # Manila's ZIPs are filed under its districts
                if town is resolver.manila and district.is_manila_district:
                    self.zips |= set(load_zip_index().zips_for(district.code))
            index = resolver.barangays.get(town.code, {})
            if found.barangay_code:
                self.barangay_keys = {
                    k for k, codes in index.items() if found.barangay_code in codes
                }
        self.longest = max((len(name.split()) for name in self.places), default=1)

    def _barangay(self, words: list[str]) -> bool:
        text = " ".join(words)
        return bool(self.barangay_keys) and bool(_barangay_keys(text) & self.barangay_keys)

    def _place(self, words: list[str]) -> bool:
        return key(" ".join(words)) in self.places

    def peel(self, part: str) -> tuple[str, list[str]]:
        """The part with its settled places taken off the end (and a labeled barangay off the
        start), and the places taken, as written."""
        words = part.split()
        removed: list[str] = []
        while words:
            folded = [key(w) for w in words]
            taken = 0
            last = re.sub(r"\D", "", words[-1])
            before = folded[-2] if len(folded) > 1 else ""
            if words[-1].isdigit() and last in self.zips and before not in _NUMBER_LABELS:
                taken = 1
            else:
                for size in range(min(len(words), self.longest + 2), 0, -1):
                    tail = words[-size:]
                    if not (self._place(tail) or self._barangay(tail)):
                        continue
                    prior = folded[-size - 1] if len(words) > size else ""
                    if prior in GOES_ON or (len(words) > size and _initial(words[-size - 1])):
                        break  # "SAN PABLO", "J. LUNA": part of a longer name
                    label = prior in _BARANGAY_LABELS
                    if label and not self._barangay(tail):
                        break  # "Brgy. Rizal": a barangay named like the town, not settled
                    taken = size + 1 if label else size  # the label goes with its barangay
                    break
            if not taken:
                break
            removed.insert(0, " ".join(words[-taken:]))
            del words[-taken:]
        if len(words) > 1 and key(words[0]) in _BARANGAY_LABELS:  # "Brgy. Santol Purok 2"
            for size in range(len(words) - 1, 1, -1):
                head = words[1:size]
                rest = [key(w) for w in words[size:]]
                if self._barangay(head) and not (rest and rest[0] in _NOT_A_PLACE):
                    removed.insert(0, " ".join(words[:size]))
                    del words[:size]
                    break
        return " ".join(words), removed


def _abbreviate(word: str) -> str:
    bare = word.rstrip(".,")
    short = _ABBREVIATIONS.get(bare.upper())
    if short is None:
        return word
    if bare.isupper():
        return short.upper()
    if bare.islower():
        return short.lower()
    return short


_BARE_LABEL = re.compile(r"^[A-Za-z][A-Za-z /.]*:$")
_HIGHWAY = re.compile(r"\b(?:HI|H)-?WAY\b", re.IGNORECASE)
_FILLER = {"NONE", "NA", "N A", "NULL", "NIL", "", "N/A"}


def _canonical(texts: list[str]) -> Counter[str]:
    words: Counter[str] = Counter()
    for text in texts:
        for word in key(_HIGHWAY.sub("HWY", text).replace("-", " ")).split():
            words[_SAME_WORD.get(word, word)] += 1
    return words


def street(
    cell: object,
    found: Resolution | None = None,
    *,
    resolver: Resolver | None = None,
    abbreviate: bool = True,
) -> Street:
    """The Street column of one address cell, given R1's reading of it (read here if omitted)."""
    resolver = resolver or _resolver()
    parts = extract(cell)
    found = found if found is not None else resolver.resolve(cell)
    text = re.sub(r"(?<=[A-Za-z]{2})\.(?=[A-Za-z]{2})", ". ", parts.address)  # "ST.ERMITA"
    peeler = _Peeler(found, resolver)
    kept, removed, dropped = [], [], []
    for part in _SPLIT.split(text):
        if not part.strip(" .-"):
            continue
        if key(part) in _FILLER or part.strip().upper() in _FILLER:
            dropped.append(part.strip())
            continue
        rest, taken = peeler.peel(part.strip())
        removed += taken
        if taken and _BARE_LABEL.match(rest):  # "PROVINCE:" left once "LAGUNA" came off
            dropped.append(rest)
            continue
        if rest.strip(" .-"):
            kept.append(rest)
    if abbreviate:
        kept = [" ".join(_abbreviate(w) for w in part.split()) for part in kept]
    extras = parts.notes + parts.landmarks + parts.old_addresses + parts.links
    lost = _canonical([text]) - _canonical(kept + removed + dropped)
    if isinstance(cell, str) and len(cell) > MAX_LENGTH:  # the cut tail is reported as lost
        lost += _canonical([cell[MAX_LENGTH:]])
    line = ", ".join(kept + extras)
    return Street(
        street=line, removed=removed, extras=extras, dropped=dropped, lost=sorted(lost.elements())
    )
