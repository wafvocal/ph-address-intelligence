"""The resolver: from a raw address cell to a PSGC town, barangay and province, or a blank.

Steps: extract what isn't the address, normalize, parse the roles from the end, then find the
towns each part could name. A value is filled only when the evidence leaves exactly one place;
otherwise the field stays blank, because a wrong value costs far more than a blank. Each answer
carries the evidence it rests on:

* `named`: a part names the town (within the written province, if any);
* `named+zip`: several towns share the name and the written ZIP chooses one;
* `named+barangay`: several towns share the name and only one has the written barangay;
* `zip`: nothing else settles the town, and the written ZIP names one that the province
  and town parts don't contradict;
* `barangay`: no town is written, and the barangay exists in exactly one town (of the
  province, if written). A numbered barangay ("BRGY 2") never chooses the town.

Once the town is settled, the barangay is the one barangay of that town the text names: as
written, after a label, glued to a site part or to the town when a comma was dropped, or
misspelled by at most two letters. A name the town's barangays share stays blank.

It uses `ph_address.text` for name keys, never the synthetic oracle's own normalizer, so the
benchmark doesn't grade the resolver with its own code. The short forms below were written by
the same author as the generator's, which is a shared blind spot to keep in mind.
"""

from __future__ import annotations

import dataclasses
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

import pandas as pd
from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

from ph_address.extract import extract
from ph_address.normalize import normalize
from ph_address.parse import GOES_ON, Parsed, foreign_country, parse
from ph_address.reference.gazetteer import Gazetteer, Town, load_gazetteer
from ph_address.reference.zips import load_zip_index
from ph_address.text import key, town_key

SHORT_FORMS = {
    "QC": "QUEZON",
    "GENSAN": "GENERALSANTOS",
    "GEN SANTOS": "GENERALSANTOS",
    "CDO": "CAGAYANDEORO",
    "SJDM": "SANJOSEDELMONTE",
}
SHORT_FORMS_COMPACT = {form.replace(" ", ""): city for form, city in SHORT_FORMS.items()}
BARANGAY_SHARE = 0.1  # see _likely_a_barangay
_CITY_WORDING = re.compile(r"^CITY OF\s|\sCITY$")
_DISTRICT_NUMBER = re.compile(r"(?:\s+[IVX0-9/]+)+$")
_TOWN_WORDING = re.compile(r"^MUNICIPALITY OF\s+")
MIN_TOWN_TYPO = 6  # the shortest written town name corrected by one letter ("PARANAQE")
ZIP_TOWN_MATCH = 85  # how close a misspelled written town must be to the ZIP's town (0-100)
_BRACKET = re.compile(r"\s*\([^)]*\)")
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
_BARANGAY_LABEL = re.compile(r"\b(?:BARANGAY|BRGY|BGY)\b\.?:?\s*(.+)$")
# words that end a site part, so a barangay written right after one without a comma can be
# split off ("PEACE STREET GUADALUPE")
# common names of Manila areas that the PSGC files under another district: San Andres (Bukid)
# is in the Santa Ana district
_DISTRICT_ALIASES = {"SANANDRESBUKID": "SANTAANA", "SANANDRES": "SANTAANA"}
_SITE_ENDINGS = frozenset(
    [
        "ST",
        "STREET",
        "AVE",
        "AVENUE",
        "RD",
        "ROAD",
        "DR",
        "DRIVE",
        "HWY",
        "HIGHWAY",
        "EXT",
        "EXTENSION",
        "BLVD",
        "VILLAGE",
        "VILL",
        "HOMES",
        "ESTATE",
        "ESTATES",
        "SUBD",
        "SUBDIVISION",
        "HEIGHTS",
        "HTS",
        "COMPOUND",
        "CMPD",
    ]
)
MAX_BARANGAY_EDITS = 2  # the most letters R1 corrects in a misspelled barangay name
MIN_FUZZY_LENGTH = 6  # shorter names are too close to each other to correct
_METRO = re.compile(r"^(?:METRO MANILA|NCR|M M|NATIONAL CAPITAL REGION)$")


def _compact(text: str) -> str:
    return key(text).replace(" ", "")


def _barangay_key(text: str, bracket: bool = False) -> str:
    """A barangay name's key: Roman numerals as digits ("BARANGAY IV" and "BARANGAY 4" are the
    same name), the bracketed part dropped unless `bracket`."""
    words = key(text if bracket else _BRACKET.sub(" ", text)).split()
    if words and words[0] in ("BARANGAY", "BRGY", "BGY"):  # "Bgy. No. 61" is "Barangay 61"
        words = ["BARANGAY", *words[2:]] if words[1:2] == ["NO"] else ["BARANGAY", *words[1:]]
    return "".join(_ROMAN.get(word, word) for word in words)


# every town has a poblacion (its seat), so a "Poblacion" written beside a town name backs none
_GENERIC_BARANGAY = re.compile(r"^(?:BARANGAY |BRGY |BGY )?(?:POBLACION|POB)\b")


def _generic(text: str | None) -> bool:
    return bool(text) and bool(_GENERIC_BARANGAY.match(key(text or "")))


# words after which a town name is part of a longer name ("SAN PABLO" for Pablo, "NEW
# WASHINGTON ST"): the project owner's rule for a town written right before its province
_GOES_ON = GOES_ON
# words that label the next name as a barangay ("BRGY SAN NICOLAS"): it is not a town
_BARANGAY_LABELS = {"BRGY", "BGY", "BRG", "BARANGAY"}
_LABELED = re.compile(r"^(?:BRGY|BGY|BARANGAY)\b\.?\s*")
# a province word followed by these is a road or another city ("BALAYAN-BATANGAS ROAD",
# "MAUBAN QUEZON CITY"), not the province
_NOT_PROVINCE_AFTER = re.compile(
    r"\s*(?:\|\s*)?(?:CITY|ROAD|RD|HIGHWAY|HWY|ST|STREET|AVE|AVENUE|BLVD|DR|DRIVE|EXT|BRIDGE|"
    r"PROVINCIAL|NATIONAL|DIVERSION|CIRCUMFERENTIAL)\b"
)
# a barangay too common to tell towns apart, or not a name at all
_NOT_A_RARE_NAME = re.compile(r"^(?:PUROK|SITIO|ZONE|POBLACION|POB|BARANGAY|DISTRICT)\b")


def _numbered(text: str) -> bool:
    """A numbered barangay ("BRGY 2", "ZONE 4-A" aside): outside Manila such numbers are often
    informal, so they never choose the town, only the barangay of a town already settled."""
    return bool(re.match(r"^(?:BARANGAY)?\d", _barangay_key(text)))


def _barangay_keys(text: str, labeled: bool = False) -> set[str]:
    """Every key the written barangay may be filed under: with and without its bracket, and,
    when a barangay label was written, with the word BARANGAY that numbered names carry ("BRGY
    7" is "Barangay 7"; a bare "384" is a house number)."""
    keys = {_barangay_key(text), _barangay_key(text, bracket=True)}
    if labeled:
        keys |= {f"BARANGAY{k}" for k in keys if not k.startswith("BARANGAY")}
    return keys


@dataclass(frozen=True, slots=True)
class Resolution:
    town_code: str | None
    barangay_code: str | None
    province: str | None
    evidence: str  # how the town was settled, or "none"
    # a town that a lone name points to but that was withheld (cautious mode, or a name that is
    # also a common barangay's): for a reviewer to confirm, never a fill
    review_town_code: str | None = None
    country: str | None = None  # a foreign country the address ends with; no town is filled


class Resolver:
    name = "R1"

    def __init__(
        self, gaz: Gazetteer | None = None, cautious: bool = True, strict_zip: bool = False
    ) -> None:
        """`cautious` (the default) withholds a town named by a lone part with nothing to back
        it: no province, Metro Manila, ZIP, barangay of that town, or city wording. Real entries
        often end at the barangay and leave the town out, and such a part is then a barangay or
        a district, not the town (docs/decisions.md, 22 December). The withheld town goes to
        `review_town_code`. Turn it off when every entry is known to end with its town."""
        self.gaz = gaz or load_gazetteer()
        self.cautious = cautious
        # the project owner's ZIP rule (a ZIP alone fills nothing unless backed), independent of
        # `cautious`. Off by default: it lowers the cost once more than 1.3% to 3% of a source's
        # ZIPs are another town's (seed 3), and 1.3% of PhilHealth's were (docs/decisions.md)
        self.strict_zip = strict_zip
        self.correct_towns = True  # one-letter town misspellings (_misspelled_town); measured
        self.manila = next(
            (t for t in self.gaz.towns.values() if t.name == "City of Manila"), None
        )
        index = load_zip_index()
        self.zip_town = index.towns_by_zip
        # a ZIP alone fills a town only where PHLPost's own area name matched it: the entries
        # recovered from the city or a close spelling added more wrong fills than right ones
        # (development seed 3), and ZIP-only fills are already below the adoption bar (gate 3)
        self.zip_only_town = {z: c for z, c in index.towns_by_zip.items() if z in index.exact_zips}

    def city(self, town: Town) -> Town:
        """Manila's districts are scored as the City of Manila."""
        return self.manila if town.is_manila_district and self.manila else town

    @cached_property
    def towns_by_name(self) -> dict[str, list[Town]]:
        index: dict[str, list[Town]] = defaultdict(list)
        for town in self.gaz.towns.values():
            city = self.city(town)
            for name in {_compact(town_key(town.name)), _compact(town.name)}:
                if city not in index[name]:
                    index[name].append(city)
        return dict(index)

    @cached_property
    def cities_by_name(self) -> dict[str, list[Town]]:
        """Names of the towns that are cities themselves: "X CITY" never names a Manila
        district ("SAN MIGUEL CITY" is no city, though San Miguel is a Manila district)."""
        index: dict[str, list[Town]] = defaultdict(list)
        for town in self.gaz.towns.values():
            if town.is_city:
                for name in {_compact(town_key(town.name)), _compact(town.name)}:
                    if town not in index[name]:
                        index[name].append(town)
        return dict(index)

    @cached_property
    def barangay_names(self) -> dict[str | None, list[str]]:
        """Barangay names, compact, by province (None: Metro Manila) and under "" for the whole
        country, for the misspelled-town check."""
        index: dict[str | None, set[str]] = defaultdict(set)
        for bgy in self.gaz.barangays.values():
            name = _compact(bgy.name)
            index[self.gaz.towns[bgy.town_code].province].add(name)
            index[""].add(name)
        return {province: sorted(names) for province, names in index.items()}

    @cached_property
    def provinces(self) -> dict[str, str]:
        names = {_compact(p): p for p in self.gaz.towns_by_province}
        names.update({_compact(f"PROVINCE OF {p}"): p for p in self.gaz.towns_by_province})
        return names

    @cached_property
    def barangays(self) -> dict[str, dict[str, list[str]]]:
        """City-level town code -> barangay name key -> barangay codes."""
        index: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        for bgy in self.gaz.barangays.values():
            city = self.city(self.gaz.towns[bgy.town_code])
            names = {_barangay_key(bgy.name), _barangay_key(bgy.name, bracket=True)}
            if "," in bgy.name:  # "Bgy. No. 61, Cataban" is also written "BRGY 61" or "CATABAN"
                number, _, place = bgy.name.partition(",")
                names |= {_barangay_key(number), _barangay_key(place)}
            for name in names:
                index[city.code][name].append(bgy.code)
        return index

    def _towns_named(self, text: str) -> list[Town]:
        text = re.sub(r"\s*\([^)]*\)", "", text).strip()  # "DARAGA (LOCSIN)": the old name
        municipality = bool(_TOWN_WORDING.search(text))  # "MUNICIPALITY OF BAUAN"
        text = _TOWN_WORDING.sub("", text)
        worded = bool(_CITY_WORDING.search(text))
        name = _compact(re.sub(r"^CITY OF\s+|\s+CITY$", "", text))
        short = SHORT_FORMS_COMPACT.get(_compact(text))
        if short:  # "QC", "Q.C.", "GEN. SANTOS": the city, never a namesake town
            name, worded = short, True
        if worded:
            return list(self.cities_by_name.get(name, []))
        found = self.towns_by_name.get(name, [])
        return [t for t in found if not t.is_city] if municipality else list(found)

    def _misspelled_town(
        self, text: str, province: str | None = None, metro: bool = False
    ) -> list[Town]:
        """The towns a misspelled single-word name may be ("PARANAQE"): a name of at least
        MIN_TOWN_TYPO letters, one letter from a town's name and no closer than three letters to
        any other town the written province or Metro Manila allows, and at least two letters from
        every province name and every barangay name there (the slip may be theirs: "SORSOGOM",
        "TAMBOGON, CEBU"); the project owner's rule. A written ZIP must name the corrected town.
        The caller's checks (province, barangay, cautious mode) pick one or none. On seed 3 it
        filled 383 more right towns, no wrong one, and one the benchmark calls a guess."""
        name = _compact(re.sub(r"^CITY OF\s+|\s+CITY$", "", _TOWN_WORDING.sub("", text)))
        if " " in key(text).replace(" CITY", "").replace("CITY OF ", "") or not name.isalpha():
            return []
        if len(name) < MIN_TOWN_TYPO or _barangay_key(text) in self.barangay_towns:
            return []
        if process.extract(
            name, list(self.provinces), scorer=Levenshtein.distance, score_cutoff=1
        ):
            return []  # a province's name or one letter from it ("SORSOGOM")
        barangays = self.barangay_names.get(None if metro else (province or ""), [])
        if process.extract(name, barangays, scorer=Levenshtein.distance, score_cutoff=1):
            return []  # one letter from a barangay's name there: the slip may be the barangay's
        near = process.extract(
            name, list(self.towns_by_name), scorer=Levenshtein.distance, score_cutoff=2, limit=None
        )
        towns = [
            (self.city(t), distance)
            for found, distance, _ in near
            for t in self.towns_by_name[found]
            # only towns the written province or Metro Manila allows can compete
            if (province is None or t.province == province) and (not metro or t.province is None)
        ]
        if not towns or any(distance == 2 for _, distance in towns):
            return []  # another town two letters away: the slip could be either
        # every town one letter away; the province, ZIP or barangay then settles one, as for a
        # name several towns share ("TANAUN, BATANGAS")
        return list(dict.fromkeys(town for town, _ in towns))

    def _zip_vetoes(self, town: Town, parsed: Parsed) -> bool:
        """A town named like its own province, with the name written twice ("LANTIC, CAVITE,
        4116 CAVITE"), is read as town and province only when the written ZIP doesn't belong to
        another town of that province: there the second copy is the province alone, and the
        town was left out, unless a written barangay of the town backs it (the project owner's
        rule)."""
        if not (parsed.town and parsed.province and parsed.zip_code):
            return False
        if key(parsed.town) != key(parsed.province):
            return False
        zip_code = self.zip_town.get(parsed.zip_code)
        if zip_code is None:
            return False
        zip_town = self.city(self.gaz.towns[zip_code])
        if zip_town == town or zip_town.province != town.province:
            return False
        # a written barangay of the town outweighs the ZIP ("CALAHUNAN, ILOILO, 5005, ILOILO")
        return not (
            self._part_of(town, parsed.barangay)
            or self._find_barangay(town, parsed, correct=False)
        )

    def _agrees_with_zip(self, written: str, zip_town: Town) -> bool:
        """A written part that names no known town agrees with the ZIP's town unless it is
        plainly a town ("CITY OF CGAYAN DE ORO", "MUNICIPALITY OF ...") that isn't the ZIP's,
        misspelled or not. A plain name is often a barangay or a district, and real ZIPs are
        mostly right, so it doesn't veto."""
        if not (_CITY_WORDING.search(written) or _TOWN_WORDING.search(written)):
            return True
        if self._part_of(zip_town, written):
            return True
        name = _compact(re.sub(r"^CITY OF\s+|\s+CITY$", "", _TOWN_WORDING.sub("", written)))
        return fuzz.ratio(name, _compact(town_key(zip_town.name))) >= ZIP_TOWN_MATCH

    @cached_property
    def barangay_population(self) -> dict[str, int]:
        """Barangay name key -> combined population of every barangay with that name."""
        totals: dict[str, int] = defaultdict(int)
        for bgy in self.gaz.barangays.values():
            totals[_barangay_key(bgy.name)] += bgy.population
        return dict(totals)

    def _likely_a_barangay(self, text: str, town: Town) -> bool:
        """Whether a lone name is about as likely a barangay elsewhere as this town: their
        combined population is at least BARANGAY_SHARE of the town's ("SAN PEDRO" yes,
        "MANILA" or "PASIG" no). City wording ("LIPA CITY", "QC") always names the city."""
        if _CITY_WORDING.search(text) or SHORT_FORMS_COMPACT.get(_compact(text)):
            return False
        # the same key as the barangay index, so "POBLACION I" finds the town's own "POBLACION 1"
        name = _barangay_key(text)
        own = sum(  # the town's own barangays of that name ("POBLACION") don't count
            self.gaz.barangays[code].population
            for code in self.barangays.get(town.code, {}).get(name, [])
        )
        elsewhere = self.barangay_population.get(name, 0) - own
        # a Manila district ("ERMITA") is weighed by the district's own population, not the
        # whole city's
        size = next(
            (
                t.population
                for t in self.gaz.towns.values()
                if t.is_manila_district and _barangay_key(t.name) == name
            ),
            town.population,
        )
        return elsewhere >= BARANGAY_SHARE * max(size, 1)

    def _part_of(self, town: Town, part: str | None) -> bool:
        """A barangay of the town, or (for the City of Manila) one of its districts."""
        if not part:
            return False
        if self._with_barangay([town], part):
            return True
        return town is self.manila and bool(self.manila_districts(part))

    def manila_districts(self, part: str) -> list[Town]:
        """The Manila districts a part names: "TONDO", "TONDO I" and "TONDO 2" all name the
        district Tondo I/II, and "SAN ANDRES BUKID" names Santa Ana."""
        written = _compact(_DISTRICT_NUMBER.sub("", part))
        written = _DISTRICT_ALIASES.get(written, written)
        if not written:
            return []
        return [
            t
            for t in self.gaz.towns.values()
            if t.is_manila_district and _compact(_DISTRICT_NUMBER.sub("", t.name)) == written
        ]

    def _site_tails(self, parsed: Parsed) -> list[str]:
        """Names glued after a street word at the end of the last site part ("SAN MARCELINO
        ST. ERMITA" -> "ERMITA")."""
        if not parsed.site:
            return []
        words = key(parsed.site[-1]).split()
        return [
            " ".join(words[cut:])
            for cut in range(1, len(words))
            if words[cut - 1] in _SITE_ENDINGS
        ]

    @cached_property
    def barangay_towns(self) -> dict[str, int]:
        """Barangay name key -> how many towns have a barangay of that name."""
        counts: dict[str, int] = defaultdict(int)
        for names in self.barangays.values():
            for name in names:
                counts[name] += 1
        return dict(counts)

    def _rare_barangay(self, town: Town, parsed: Parsed) -> bool:
        """A barangay of the town written somewhere in the address whose name few towns have (3
        at most, 5 letters or more, not a purok, zone or poblacion): with the town's ZIP it
        names the town ("POLARIS ST, BEL AIR, 1209" is Bel-Air, Makati)."""
        own = self.barangays.get(town.code, {})
        for part in [*([parsed.barangay] if parsed.barangay else []), *parsed.site]:
            if _NOT_A_RARE_NAME.match(key(part)):
                continue
            for name in _barangay_keys(part, parsed.barangay_labeled):
                if len(name) >= 5 and name in own and self.barangay_towns.get(name, 0) <= 3:
                    return True
        return False

    def _town_before_province(self, text: str) -> Resolution | None:
        """The project owner's rule for a town written right before its own province with no
        comma ("SAN MANUEL TARLAC 2309"): the name, then at most "CITY", a ZIP or a comma, then
        the province. Not when the name continues a longer one (after SAN, CALLE, NEW, an
        initial ...), when the words before it and the name are a barangay's name, or when a
        road or another city follows the province. Filled only when exactly one town fits."""
        joined = " | ".join(key(part) for part in text.split(", "))
        hits: dict[str, Town] = {}
        for province in self.gaz.towns_by_province:
            pkey = key(province)
            if not re.search(rf"(?<![A-Z0-9]){re.escape(pkey)}(?![A-Z0-9])", joined):
                continue
            follows = re.compile(
                r"\s*(?:\|\s*)?(?:CITY\s*(?:\|\s*)?)?(?:\d{4}\s*(?:\|\s*)?)?"
                rf"(?:PROVINCE OF |PROV OF )?{re.escape(pkey)}(?![A-Z0-9])"
            )
            for town in self.gaz.towns_by_province[province]:
                if town.is_manila_district:
                    continue
                names = {key(town.name), town_key(town.name), key(town.base)} - {pkey, ""}
                for name in names:
                    for match in re.finditer(
                        rf"(?<![A-Z0-9]){re.escape(name)}(?![A-Z0-9])", joined
                    ):
                        before = joined[: match.start()].split("|")[-1].split()
                        if (
                            before
                            and (
                                before[-1] in _GOES_ON
                                or before[-1] in _BARANGAY_LABELS  # labeled a barangay
                                or (len(before[-1]) == 1 and before[-1].isalpha())  # an initial
                                or any(
                                    _barangay_key(" ".join([*before[-size:], name]))
                                    in self.barangay_population
                                    for size in range(1, min(3, len(before)) + 1)
                                )
                            )
                        ):
                            continue
                        after = follows.match(joined, match.end())
                        if after and not _NOT_PROVINCE_AFTER.match(joined, after.end()):
                            hits[self.city(town).code] = self.city(town)
        if len(hits) != 1:
            return None
        town = next(iter(hits.values()))
        parsed = parse(text)
        chosen, deciding = self._rival(town, parsed)  # and no other town written against it
        if chosen is None:
            return None
        if deciding is not None:
            town, parsed = chosen, dataclasses.replace(parsed, barangay=deciding)
        return Resolution(
            town_code=town.code,
            barangay_code=self._find_barangay(town, parsed),
            province=town.province,
            evidence="named",
        )

    def _backs(self, town: Town, part: str | None) -> bool:
        """A barangay of the town that backs a lone town name that is also a common barangay
        name: not a poblacion, which every town has ("POBLACION, SAN PEDRO" says nothing about
        which San Pedro, or whether San Pedro is the town at all). A unique town name next to
        its poblacion ("POBLACION, MONKAYO") is still backed by the cautious check."""
        return not _generic(part) and self._part_of(town, part)

    def _rival(self, town: Town, parsed: Parsed) -> tuple[Town | None, str | None]:
        """When another part names a different town of the same province ("MATAAS NA BAYAN,
        LEMERY, CALACA, BATANGAS"), the address names two towns. A barangay written in another
        part decides between them; failing that, no town. Returns (town, the deciding part), or
        (town, None) when no rival is written."""
        parts = [*parsed.site, *([parsed.barangay] if parsed.barangay else [])]
        rivals: dict[str, Town] = {}
        naming: set[str] = set()
        for part in parts:
            if _compact(part) in self.provinces:
                continue  # a province part ("..., CEBU, CITY OF DANAO") names no rival town
            if _LABELED.match(part) or (part == parsed.barangay and parsed.barangay_labeled):
                continue  # a part labeled a barangay ("BRGY. ROSARIO") names no rival town
            for other in self._towns_named(part):
                if (
                    other.code != town.code
                    and other.province == town.province
                    and not self._part_of(town, part)
                ):
                    rivals[other.code] = other
                    naming.add(part)
        if not rivals:
            return town, None
        candidates = [town, *rivals.values()]
        for part in parts:
            if part in naming or _generic(part) or _numbered(part):
                continue
            hits = [t for t in candidates if self._part_of(t, part)]
            if len(hits) == 1:
                return hits[0], part
        return None, None

    def _with_barangay(
        self, towns: list[Town], barangay: str | None, labeled: bool = False
    ) -> list[Town]:
        if not barangay:
            return []
        names = _barangay_keys(barangay, labeled)
        return [t for t in towns if names & self.barangays.get(t.code, {}).keys()]

    def resolve(self, cell: object) -> Resolution:
        text = normalize(extract(cell).address)
        # a part written twice ("..., LIPA CITY, BATANGAS, LIPA CITY") is read once, where it
        # first appears
        seen: set[str] = set()
        parts = []
        for part in text.split(", "):
            if _compact(part) not in seen or _compact(part) in self.provinces:
                # "BULACAN, BULACAN" is the town Bulacan in Bulacan province: keep both
                seen.add(_compact(part))
                parts.append(part)
        text = ", ".join(parts)
        abroad = foreign_country(text)
        if abroad is not None:
            return Resolution(None, None, None, "none", country=abroad)
        found = self._resolve(parse(text))
        if found.town_code is None:
            # some entries put the province first ("BATANGAS, LIPA CITY, BRGY ..."): read the
            # parts in the other order, and keep that reading only if it settles a town
            parts_in_order = text.split(", ")
            backwards = parse(", ".join(reversed(parts_in_order)))
            if backwards.zip_code is not None and backwards.zip_code == parts_in_order[0]:
                # a number that opens the entry is a unit or house number ("4213, MABINI
                # ST"), not a ZIP, even when the reversed reading puts it at the end
                backwards = dataclasses.replace(backwards, zip_code=None)
            reverse = self._resolve(backwards)
            written = {
                self.provinces[_compact(p)]
                for p in parts_in_order
                if _compact(p) in self.provinces
            }
            reverse_town = self.gaz.towns[reverse.town_code] if reverse.town_code else None
            if reverse_town is not None and (
                not written
                or reverse_town.province in written
                # a province-looking part that names the city itself ("COTABATO", "QUEZON")
                or any(
                    _compact(p) in self.provinces and reverse_town in self._towns_named(p)
                    for p in parts_in_order
                )
            ):
                # the reverse reading can lose the province ("SAN ISIDRO, SAN JOSE, NUEVA ECIJA"
                # read backwards finds San Isidro, Leyte): its town must be in a written one
                return reverse
            review: Resolution | None = None
            if found.review_town_code is None and reverse.review_town_code is not None:
                # neither reading settles a town; keep the reverse reading's candidate for review,
                # unless a part names a city outright ("QC", "LIPA CITY") that isn't it
                candidate = self.gaz.towns[reverse.review_town_code]
                named_cities = [
                    town
                    for part in parts_in_order
                    if _CITY_WORDING.search(part) or SHORT_FORMS_COMPACT.get(_compact(part))
                    for town in self._towns_named(part)
                ]
                if not named_cities or candidate in named_cities:
                    review = dataclasses.replace(found, review_town_code=reverse.review_town_code)
            # the owner's rules settle some of these ("CAINTA, RIZA"), so they come first
            cut = self._province_cut_short(text)
            if cut is not None:
                return cut
            before_province = self._town_before_province(text)
            if before_province is not None:
                return before_province
            if review is not None:
                return review
        return found

    def _province_cut_short(self, text: str) -> Resolution | None:
        """The last part as the start of a province name ("CAINTA, RIZA", "NABUA, CAMARINES"):
        4+ letters, at least 60% of the province's first word, and not itself a town or barangay
        name. Each province it could start is tried; a town is filled only when exactly one
        reading settles one. A ZIP after the cut-short name ("CAINTA, RIZA 1900") is kept."""
        parts = text.split(", ")
        zip_after = re.fullmatch(r"(.*?)\s+(\d{4})", parts[-1])
        tail = [zip_after.group(2)] if zip_after else []
        if zip_after:
            parts = [*parts[:-1], zip_after.group(1)]
        last = _compact(parts[-1])
        if (
            len(parts) < 2
            or len(last) < 4
            or last in self.provinces
            or self._towns_named(parts[-1])
        ):
            return None
        if _barangay_key(parts[-1]) in self.barangay_population:
            return None
        starts = {
            name
            for compact, name in self.provinces.items()
            if compact.startswith(last) and len(last) >= 0.6 * len(key(name).split()[0])
        }
        found = {}
        for province in sorted(starts):
            reading = self._resolve(parse(", ".join([*parts[:-1], province.upper(), *tail])))
            if reading.town_code is not None:
                found[reading.town_code] = reading
        return next(iter(found.values())) if len(found) == 1 else None

    def _resolve(self, parsed: Parsed) -> Resolution:
        province = self.provinces.get(_compact(parsed.province)) if parsed.province else None
        metro = bool(parsed.region and _METRO.match(key(parsed.region)))
        town, evidence, withheld = None, "none", None
        if parsed.town:
            named = self._towns_named(parsed.town)
            if not named and self.correct_towns:
                named = self._misspelled_town(parsed.town, province, metro)
                zip_code = self.zip_town.get(parsed.zip_code or "")
                if zip_code and self.city(self.gaz.towns[zip_code]) not in named:
                    named = []  # a corrected name needs a ZIP that agrees, or none
            if province:
                named = [t for t in named if t.province == province]
                words = parsed.town.split()
                for cut in range(1, len(words)):
                    if named:
                        break
                    # a barangay glued to the town when a comma was dropped ("ASTURIAS JOLO,
                    # SULU"): the end of the part names a town of the written province
                    tail = self._towns_named(" ".join(words[cut:]))
                    named = [t for t in tail if t.province == province]
            elif metro and any(t.province is None for t in named):
                named = [t for t in named if t.province is None]
            if len(named) == 1 and not (province or metro):
                only = named[0]
                zip_code = self.zip_town.get(parsed.zip_code or "")
                zip_says = self.city(self.gaz.towns[zip_code]) if zip_code else None
                if zip_says and zip_says.province != only.province:
                    named = []  # the ZIP is another province's ("SAN PEDRO, 4406")
                elif self._likely_a_barangay(parsed.town, only) and not (
                    zip_says == only or self._backs(only, parsed.barangay)
                ):
                    # a lone name that is also a barangay's elsewhere ("..., SAN PEDRO"): real
                    # entries often end at the barangay and leave the town out, so unless the
                    # ZIP or a barangay of that town backs it, it stays blank
                    withheld, named = only, []
                elif self.cautious and not (
                    zip_says == only
                    or self._part_of(only, parsed.barangay)
                    or any(self._part_of(only, tail) for tail in self._site_tails(parsed))
                    or self._find_barangay(only, parsed, correct=False)  # "BRGY: SIDEM, GATTARAN"
                    or _CITY_WORDING.search(parsed.town)
                    or _TOWN_WORDING.search(parsed.town)
                    or SHORT_FORMS_COMPACT.get(_compact(parsed.town))
                ):
                    # cautious: nothing backs the lone name, so it may be a barangay or district
                    # of a town left out; a reviewer confirms it
                    withheld, named = only, []
            if len(named) == 1:
                town, evidence = named[0], "named"
                chosen, deciding = self._rival(town, parsed)
                if chosen is None:
                    town, evidence = None, "none"  # two towns written, nothing picks one
                elif deciding is not None:
                    town, evidence = chosen, "named+barangay"
                    parsed = dataclasses.replace(parsed, barangay=deciding)
                if town is not None and evidence == "named" and self._zip_vetoes(town, parsed):
                    town, evidence = None, "none"
            elif len(named) > 1:
                zip_town = self.zip_town.get(parsed.zip_code or "")
                by_zip = [
                    t for t in named if zip_town and self.city(self.gaz.towns[zip_town]) == t
                ]
                with_bgy = (
                    []
                    if parsed.barangay and _numbered(parsed.barangay)
                    else self._with_barangay(named, parsed.barangay, parsed.barangay_labeled)
                )
                if len(by_zip) == 1:
                    town, evidence = by_zip[0], "named+zip"
                elif len(with_bgy) == 1:
                    town, evidence = with_bgy[0], "named+barangay"
        if town is None and not parsed.town and parsed.barangay and not _numbered(parsed.barangay):
            pool = [
                self.city(t)
                for t in self.gaz.towns.values()
                if province is None or t.province == province
            ]
            if province and parsed.province:
                # a lone province name may also be its capital's ("..., ISABELA": the City of
                # Isabela too), so a barangay of that city competes
                pool += self._towns_named(parsed.province)
            hits = self._with_barangay(
                list(dict.fromkeys(pool)), parsed.barangay, parsed.barangay_labeled
            )
            if len(hits) == 1:
                town, evidence = hits[0], "barangay"
        if town is None and parsed.zip_code in self.zip_only_town:
            # nothing else settles it: the ZIP names the town, unless the province disagrees
            zip_named = self.city(self.gaz.towns[self.zip_only_town[parsed.zip_code]])
            written_town = self._towns_named(parsed.town) if parsed.town else []
            if written_town:
                agrees = zip_named in written_town
            else:  # a written town the ZIP must agree with
                agrees = not parsed.town or self._agrees_with_zip(parsed.town, zip_named)
            if (province is None or zip_named.province == province) and agrees:
                # the project owner's rule: a ZIP alone is weak (businesses write a neighbor's
                # ZIP); it fills only with its province written, Metro Manila written for a
                # Metro Manila town, a written town it agrees with, or a rare barangay of the
                # town. Otherwise its town goes to review.
                backed = (
                    province is not None
                    or (metro and zip_named.province is None)
                    or bool(parsed.town)
                    or self._rare_barangay(zip_named, parsed)
                )
                if backed or not self.strict_zip:
                    town, evidence = zip_named, "zip"
                else:
                    withheld = zip_named
        barangay = self._find_barangay(town, parsed) if town else None
        return Resolution(
            town_code=town.code if town else None,
            barangay_code=barangay,
            province=town.province if town else province,
            evidence=evidence,
            review_town_code=withheld.code if withheld and not town else None,
        )

    def _find_barangay(self, town: Town, parsed: Parsed, correct: bool = True) -> str | None:
        """The one barangay of the town the text names, tried from the surest reading to the
        least sure: the barangay part as written; the part after a barangay label, or a barangay
        glued to the part before it or to the town ("PEACE STREET GUADALUPE", "ASTURIAS JOLO");
        then the barangay part with up to two letters corrected. A name the town's barangays
        share stops the search with a blank. `correct=False` skips the correction (as support
        for a lone town name, only a barangay written exactly counts)."""
        index = self.barangays.get(town.code, {})
        only = {code for found in index.values() for code in found}
        if len(only) == 1 and correct:
            return only.pop()  # a town with a single barangay (Adams, Kalayaan): the owner's rule

        def codes(text: str, labeled: bool) -> set[str]:
            return {code for k in _barangay_keys(text, labeled) for code in index.get(k, [])}

        readings = [(parsed.barangay, parsed.barangay_labeled)] if parsed.barangay else []
        late: list[tuple[str, bool]] = []  # tried after the written barangay's correction
        for part in [parsed.barangay, *parsed.site[-1:]]:
            if not part:
                continue
            labeled = _BARANGAY_LABEL.search(part)
            if labeled:  # "BRGY 649" before a district, "DAMA DE NOCHE HOMES BRGY: SIDEM"
                readings.append((labeled.group(1), True))
            words = key(part).split()
            for cut in range(1, len(words)):  # "HARMONY ESTATE SAN FRANCISCO"
                if words[cut - 1] in _SITE_ENDINGS:
                    readings.append((" ".join(words[cut:]), False))
                elif (
                    words[cut - 1].isdigit()
                    and len(words) - cut >= 2
                    and not _SITE_ENDINGS.intersection(words[cut:])
                ):
                    # a name of two or more words after a house or lot number ("COR 2631 STA
                    # CRUZ"); one word after a number is usually a street ("123 MABINI"); in a
                    # part before the barangay it is often the street ("45 SAN JOAQUIN,
                    # SANTOLN"), so it waits for the written barangay's correction
                    (readings if part == parsed.barangay else late).append(
                        (" ".join(words[cut:]), False)
                    )
        if parsed.town:
            words, base = key(parsed.town).split(), key(town_key(town.name)).split()
            if len(words) > len(base) and words[-len(base) :] == base:  # "ASTURIAS JOLO"
                readings.append((" ".join(words[: -len(base)]), False))
        for text, is_labeled in readings:
            found = codes(text, is_labeled)
            if found:
                return found.pop() if len(found) == 1 else None
        corrected = self._corrected_barangay(town, parsed, index) if correct else None
        if corrected is not None:
            return corrected or None
        for text, is_labeled in late:
            found = codes(text, is_labeled)
            if found:
                return found.pop() if len(found) == 1 else None
        return None

    def _corrected_barangay(
        self, town: Town, parsed: Parsed, index: dict[str, list[str]]
    ) -> str | None:
        """The written barangay with up to two letters corrected: its code, "" when the nearest
        names are several barangays (a blank), or None when nothing is near."""
        typed = _barangay_key(parsed.barangay) if parsed.barangay else ""
        if len(typed) < MIN_FUZZY_LENGTH or any(char.isdigit() for char in typed):
            return None  # numbered names differ by one digit: not corrected
        if parsed.barangay and self._names_a_place_near(town, parsed.barangay):
            return None  # a province's name, or a town of the same province ("PAMPANGA")
        near = process.extract(
            typed,
            list(index),
            scorer=Levenshtein.distance,
            score_cutoff=MAX_BARANGAY_EDITS,
            limit=None,
        )
        if not near:
            return None
        best = min(distance for _, distance, _ in near)
        # every name at the nearest distance, which may be two keys of the same barangay
        found = {code for name, distance, _ in near if distance == best for code in index[name]}
        return found.pop() if len(found) == 1 else ""

    def _names_a_place_near(self, town: Town, text: str) -> bool:
        """A province's name, or the name of a town of the town's own province (itself
        included): such a part is a place, not a misspelled barangay. A town elsewhere in the
        country with that name doesn't count ("SAN SIMON, CURRIMAO" is San Simeon)."""
        if _compact(text) in self.provinces:
            return True
        return any(t.province == town.province for t in self._towns_named(text))

    def resolve_frame(self, cases: pd.DataFrame, text_col: str = "text") -> pd.DataFrame:
        rows = []
        for case_id, text in zip(cases["case_id"], cases[text_col], strict=True):
            found = self.resolve(text)
            rows.append(
                {
                    "case_id": case_id,
                    "pred_city_code": found.town_code,
                    "pred_barangay_code": found.barangay_code,
                    "pred_province": found.province,
                    "evidence": found.evidence,
                    "review_city_code": found.review_town_code,
                }
            )
        return pd.DataFrame(rows)


_WORKER: Resolver | None = None


def _start_worker(cautious: bool) -> None:
    global _WORKER  # noqa: PLW0603  # one resolver per worker process, built once
    _WORKER = Resolver(cautious=cautious)


def _resolve_chunk(chunk: pd.DataFrame) -> pd.DataFrame:
    assert _WORKER is not None
    return _WORKER.resolve_frame(chunk)


def resolve_parallel(
    cases: pd.DataFrame, workers: int, cautious: bool = True, chunk_size: int = 2_000
) -> pd.DataFrame:
    """`Resolver.resolve_frame` over several processes, rows in the input's order. Each worker
    starts from scratch and loads its own reference data, so it pays off only on large batches:
    on a 16-thread Windows laptop, the command line took 24 s for 20,000 rows in one process and
    14 s with 4 workers, start-up included, while 12,000 rows were slower with 3 workers than
    with one."""
    from concurrent.futures import ProcessPoolExecutor

    if workers <= 1 or len(cases) <= chunk_size:
        return Resolver(cautious=cautious).resolve_frame(cases)
    chunks = [cases.iloc[i : i + chunk_size] for i in range(0, len(cases), chunk_size)]
    with ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(cautious,)) as pool:
        return pd.concat(list(pool.map(_resolve_chunk, chunks)), ignore_index=True)
