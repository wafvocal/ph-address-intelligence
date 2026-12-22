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
  province, if written).

It uses `ph_address.text` for name keys, never the synthetic oracle's own normalizer, so the
benchmark doesn't grade the resolver with its own code. The short forms below were written by
the same author as the generator's, which is a shared blind spot to keep in mind.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

import pandas as pd
from rapidfuzz import fuzz

from ph_address.extract import extract
from ph_address.normalize import normalize
from ph_address.parse import Parsed, parse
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
_TOWN_WORDING = re.compile(r"^MUNICIPALITY OF\s+")
ZIP_TOWN_MATCH = 85  # how close a misspelled written town must be to the ZIP's town (0-100)
_METRO = re.compile(r"^(?:METRO MANILA|NCR|M M|NATIONAL CAPITAL REGION)$")


def _compact(text: str) -> str:
    return key(text).replace(" ", "")


@dataclass(frozen=True, slots=True)
class Resolution:
    town_code: str | None
    barangay_code: str | None
    province: str | None
    evidence: str  # how the town was settled, or "none"


class Resolver:
    name = "R1"

    def __init__(self, gaz: Gazetteer | None = None) -> None:
        self.gaz = gaz or load_gazetteer()
        self.manila = next(
            (t for t in self.gaz.towns.values() if t.name == "City of Manila"), None
        )
        self.zip_town = load_zip_index().towns_by_zip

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
            plain = _compact(re.sub(r"\s*\([^)]*\)", "", bgy.name))
            index[city.code][plain].append(bgy.code)
            index[city.code][_compact(bgy.name)].append(bgy.code)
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
        found = self.towns_by_name.get(name, [])
        if worded:
            return [t for t in found if t.is_city]
        return [t for t in found if not t.is_city] if municipality else list(found)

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
            totals[_compact(re.sub(r"\s*\([^)]*\)", "", bgy.name))] += bgy.population
        return dict(totals)

    def _likely_a_barangay(self, text: str, town: Town) -> bool:
        """Whether a lone name is about as likely a barangay elsewhere as this town: their
        combined population is at least BARANGAY_SHARE of the town's ("SAN PEDRO" yes,
        "MANILA" or "PASIG" no). City wording ("LIPA CITY", "QC") always names the city."""
        if _CITY_WORDING.search(text) or SHORT_FORMS_COMPACT.get(_compact(text)):
            return False
        name = _compact(re.sub(r"\s*\([^)]*\)", "", text))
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
                if t.is_manila_district and _compact(t.name) == name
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
        return town is self.manila and any(
            t.is_manila_district and _compact(t.name) == _compact(part)
            for t in self.gaz.towns.values()
        )

    def _with_barangay(self, towns: list[Town], barangay: str | None) -> list[Town]:
        if not barangay:
            return []
        name = _compact(barangay)
        return [t for t in towns if name in self.barangays.get(t.code, {})]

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
        found = self._resolve(parse(text))
        if found.town_code is None:
            # some entries put the province first ("BATANGAS, LIPA CITY, BRGY ..."): read the
            # parts in the other order, and keep that reading only if it settles a town
            reverse = self._resolve(parse(", ".join(reversed(text.split(", ")))))
            if reverse.town_code is not None:
                return reverse
        return found

    def _resolve(self, parsed: Parsed) -> Resolution:
        province = self.provinces.get(_compact(parsed.province)) if parsed.province else None
        metro = bool(parsed.region and _METRO.match(key(parsed.region)))
        town, evidence = None, "none"
        if parsed.town:
            named = self._towns_named(parsed.town)
            if province:
                named = [t for t in named if t.province == province]
            elif metro and any(t.province is None for t in named):
                named = [t for t in named if t.province is None]
            if len(named) == 1 and not (province or metro):
                only = named[0]
                zip_code = self.zip_town.get(parsed.zip_code or "")
                zip_says = self.city(self.gaz.towns[zip_code]) if zip_code else None
                if zip_says and zip_says.province != only.province:
                    named = []  # the ZIP is another province's ("SAN PEDRO, 4406")
                elif self._likely_a_barangay(parsed.town, only) and not (
                    zip_says == only or self._part_of(only, parsed.barangay)
                ):
                    # a lone name that is also a barangay's elsewhere ("..., SAN PEDRO"): real
                    # entries often end at the barangay and leave the town out, so unless the
                    # ZIP or a barangay of that town backs it, it stays blank
                    named = []
            if len(named) == 1:
                town, evidence = named[0], "named"
            elif len(named) > 1:
                zip_town = self.zip_town.get(parsed.zip_code or "")
                by_zip = [
                    t for t in named if zip_town and self.city(self.gaz.towns[zip_town]) == t
                ]
                with_bgy = self._with_barangay(named, parsed.barangay)
                if len(by_zip) == 1:
                    town, evidence = by_zip[0], "named+zip"
                elif len(with_bgy) == 1:
                    town, evidence = with_bgy[0], "named+barangay"
        if town is None and not parsed.town and parsed.barangay:
            pool = [
                self.city(t)
                for t in self.gaz.towns.values()
                if province is None or t.province == province
            ]
            hits = self._with_barangay(list(dict.fromkeys(pool)), parsed.barangay)
            if len(hits) == 1:
                town, evidence = hits[0], "barangay"
        if town is None and parsed.zip_code in self.zip_town:
            # nothing else settles it: the ZIP names the town, unless the province disagrees
            zip_named = self.city(self.gaz.towns[self.zip_town[parsed.zip_code]])
            written_town = self._towns_named(parsed.town) if parsed.town else []
            if written_town:
                agrees = zip_named in written_town
            else:  # a written town the ZIP must agree with
                agrees = not parsed.town or self._agrees_with_zip(parsed.town, zip_named)
            if (province is None or zip_named.province == province) and agrees:
                town, evidence = zip_named, "zip"
        barangay = None
        if town and parsed.barangay:
            codes = self.barangays.get(town.code, {}).get(_compact(parsed.barangay), [])
            barangay = codes[0] if len(set(codes)) == 1 else None
        return Resolution(
            town_code=town.code if town else None,
            barangay_code=barangay,
            province=town.province if town else province,
            evidence=evidence,
        )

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
                }
            )
        return pd.DataFrame(rows)
