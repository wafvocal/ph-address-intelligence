"""Step 5: what an ideal *no-guess* resolver can know from the written facts.

Each field gets one expectation:

* ``fill``    - the text settles it; the resolver should output the true value.
* ``either``  - recoverable only with inference (a typo, a town implied by a unique
                barangay); the true value or a blank are both acceptable.
* ``abstain`` - the text does not settle it (a shared town name with no province); the only
                correct output is a blank. Filling it, even correctly, is a lucky guess.

With these, the benchmark gives credit for leaving a field blank when the address is
ambiguous. A plain accuracy score against the true place would count that blank as a miss.

The oracle reads the written parts the way a resolver must: without being told which part is
the town (see `Oracle`).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from rapidfuzz import process
from rapidfuzz.distance import Levenshtein

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.reference.zips import ZipIndex
from ph_address.synth import oracle_keys
from ph_address.synth.compose import Written
from ph_address.synth.sampler import Truth

# The labeling rules' version, apart from GENERATOR_VERSION (which also seeds the texts, so
# bumping it would change every address). Bump it whenever the same text gets a different label.
# 1: generator version 12 as first released; 2: a misspelled barangay that points to one town;
# 3: a ZIP the written province agrees with names the town; 4: a misspelled barangay is
# corrected to the nearest barangay name the other parts allow, never to the true one, and
# "MUNICIPALITY OF" names a municipality only; 5: a misspelled town is corrected the same way,
# to the nearest town name, never to the true one, and the barangay is known only in the town
# the reader lands on; 6: a lone province name is doubted only when a town of that name lies in
# another province; 7: a part read as the province that isn't the true province doesn't settle it
# (it was the town); 8: labels follow the corrected NCR ZIP index (generator 17).
ORACLE_VERSION = "8"
# the most letters a careful reader corrects in a misspelled town or barangay name
MAX_BARANGAY_EDITS = 2

FILL, EITHER, ABSTAIN = "fill", "either", "abstain"
LABELED = "barangay_fixed"  # role of a part written with a barangay label: only a barangay
ADMIN_FACTS = ("barangay", "town", "province")
Part = tuple[str, str, str]  # (role read from its position, comparison key, town wording)
CITY, MUNICIPALITY = "city", "municipality"  # wording that says which kind of town is named


@dataclass(frozen=True, slots=True)
class Expectation:
    town: str
    barangay: str
    province: str
    town_candidates: int


class Oracle:
    """Finds the towns a careful reader could conclude from the written parts alone.

    The reader isn't told which part is the town, the province or the barangay. Every part
    written exactly may be read as any place type, and a town is a candidate when every
    written part has a consistent reading under it: the part is the town's name, its
    province's name, or one of its barangays. A ZIP narrows the candidates only when it
    agrees with every town named in the text; when it contradicts a named town, the address
    is treated as conflicting, not settled by the ZIP.
    """

    def __init__(self, gaz: Gazetteer, zips: ZipIndex, manila_code: str) -> None:
        self.gaz, self.zips, self.manila_code = gaz, zips, manila_code
        self.name_key: dict[str, str] = {}
        self.province_key: dict[str, str] = {}
        self.is_city: dict[str, bool] = {}
        self.is_ncr: dict[str, bool] = {}
        self.cities_by_name: dict[str, set[str]] = defaultdict(set)
        for town in gaz.towns.values():
            if town.is_manila_district:
                continue
            code = town.code
            self.name_key[code] = oracle_keys.town(town.name)
            self.province_key[code] = oracle_keys.province(town.province) if town.province else ""
            self.is_city[code], self.is_ncr[code] = town.is_city, town.is_ncr
            self.cities_by_name[self.name_key[code]].add(code)
        # city-level code -> barangay key -> how many barangays of that city share the key
        self.bgy_keys: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.cities_by_barangay: dict[str, set[str]] = defaultdict(set)
        for bgy in gaz.barangays.values():
            city, bkey = self.city(gaz.towns[bgy.town_code]), oracle_keys.barangay(bgy.name)
            self.bgy_keys[city][bkey] += 1
            self.cities_by_barangay[bkey].add(city)
        self.bgy_count = {code: sum(keys.values()) for code, keys in self.bgy_keys.items()}
        # the same, keeping a bracketed part such as "(JARO)" that tells shared names apart
        self.bgy_full_keys: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for bgy in gaz.barangays.values():
            city = self.city(gaz.towns[bgy.town_code])
            self.bgy_full_keys[city][oracle_keys.barangay_with_bracket(bgy.name)] += 1
        self.province_names = {key for key in self.province_key.values() if key}
        self.town_keys_by_province: dict[str, set[str]] = defaultdict(set)
        for city, name in self.name_key.items():
            self.town_keys_by_province[self.province_key[city]].add(name)
        self.all_town_keys = set(self.name_key.values())
        self.bgy_keys_by_province: dict[str, set[str]] = defaultdict(set)
        for city, keys in self.bgy_keys.items():
            self.bgy_keys_by_province[self.province_key.get(city, "")].update(keys)

    def city(self, town: Town) -> str:
        return self.manila_code if town.is_manila_district else town.code

    def _parts(
        self,
        written: Written,
        town_key: str | None = None,
        positional: bool = True,
        barangay_key: str | None = None,
    ) -> list[Part]:
        """(role, key, town wording) of each admin part a reader can read, with the role taken
        from the part's position, never from what the part really is: by convention the last
        place part is the province if it's a province name, the part before it is the town, and
        earlier parts are barangays. A misspelled part keeps its position but can't be read;
        `town_key` reads a misspelled town as its corrected name."""
        facts: list[str] = []
        for slot, _text in written.components:
            if slot in ADMIN_FACTS and slot not in facts:  # a repeated town is read once
                facts.append(slot)
        if written.style == "reversed":
            facts.reverse()  # the layout puts the province first; read it in the usual order
        if not facts:  # facts given directly, without a layout: the usual order
            present = {
                "barangay": written.barangay_status != "none",
                "town": written.town_status != "none",
                "province": bool(written.province),
            }
            facts = [fact for fact in ADMIN_FACTS if present[fact]]
        keys = {
            "barangay": oracle_keys.barangay(written.barangay_text)
            if written.barangay_status == "exact"
            else barangay_key,
            "town": oracle_keys.town(written.town_text)
            if written.town_status == "exact"
            else town_key,
            "province": oracle_keys.province(written.province) if written.province else None,
        }
        wording = (
            CITY
            if written.town_city_form
            else MUNICIPALITY
            if written.town_municipality_form
            else ""
        )
        labeled = {"barangay"} if written.barangay_labeled else set()
        open_facts = [fact for fact in facts if fact not in labeled]  # not yet given a role
        roles = dict.fromkeys(labeled, LABELED)
        roles.update(dict.fromkeys(open_facts, "barangay"))  # "barangay" reads as anything
        if positional and open_facts:
            # a part with town wording ("ILOILO CITY") names the town, never the province
            last = open_facts[-1]
            worded = last == "town" and bool(wording)
            if keys[last] in self.province_names and not worded:
                # a lone province name ("..., ILOILO") is the province: no town by itself
                roles[last] = "province"
                if len(open_facts) >= 2:
                    roles[open_facts[-2]] = "town"
            else:
                roles[last] = "town"
        return [
            (roles[fact], key, wording if fact == "town" else "")
            for fact in facts
            if (key := keys[fact]) is not None
        ]

    def candidates(self, written: Written, parts: list[Part] | None = None) -> set[str]:
        """City-level codes for which every written part has a consistent reading.

        Three rules a careful reader applies, in order:

        1. A part written with city wording ("QUEZON CITY") can only be a city's name, and one
           with "MUNICIPALITY OF" only a municipality's.
        2. By convention the last place part before the province is the town; if some
           consistent town is named by that part, only those towns remain.
        3. A ZIP may choose among the towns named in the text, or narrow an unnamed reading,
           but never overrides a named town.
        4. The part after the town is the province (or, for a tautonym, the town's own name),
           never a barangay.
        5. "Metro Manila" written keeps the Metro Manila readings. When none fits, the other
           parts are read without it, and `metro_conflict` reports the contradiction.

        If no town fits every part, the barangay part is dropped (it may be one the reader
        can't place) and the rest is read again.
        """
        parts = self._parts(written) if parts is None else parts
        found = self._consistent(written, parts)
        if not found and any(role == "barangay" for role, _, _ in parts):
            found = self._consistent(written, [p for p in parts if p[0] != "barangay"])
        return found

    def _consistent(self, written: Written, parts: list[Part]) -> set[str]:
        zip_city = self._zip_city(written.zip_code)
        if not any(role != "province" for role, _, _ in parts):
            return {zip_city} if zip_city else set()
        town_key = next((k for role, k, _ in parts if role == "town"), None)
        pool: set[str] = set()
        for role, part_key, wording in parts:
            if role == "province":
                continue
            if role != LABELED:
                pool |= self.cities_by_name.get(part_key, set())
            if not wording:
                pool |= self.cities_by_barangay.get(part_key, set())
        found = {
            city
            for city in pool
            if all(
                self._explains(city, part_key, role, wording) for role, part_key, wording in parts
            )
        }
        if self._metro_written(written) and any(self.is_ncr.get(city) for city in found):
            found = {city for city in found if self.is_ncr.get(city)}
        if any(role in ("town", "province") for role, _, _ in parts):  # a positional reading
            position_key = town_key or next(
                (k for role, k, _ in parts if role == "barangay"), None
            )
            by_position = {city for city in found if self.name_key.get(city) == position_key}
            if by_position:
                found = by_position
        named = {city for city in found if self.name_key.get(city) in {k for _, k, _ in parts}}
        if zip_city in found and (not named or zip_city in named):
            found = {zip_city}
        return found

    def metro_conflict(self, written: Written, codes: set[str]) -> bool:
        """Metro Manila is written but none of the readings is in Metro Manila."""
        return self._metro_written(written) and not any(self.is_ncr.get(c) for c in codes)

    @staticmethod
    def _metro_written(written: Written) -> bool:
        """Metro Manila is written, whether it belongs there or was wrongly appended."""
        return written.ncr_written or written.wrong_metro_manila

    def _explains(self, city: str, part_key: str, role: str, wording: str = "") -> bool:
        """Whether the city explains the part. A part with town wording is only a name, and only
        of that kind of town: a city for city wording, a municipality for MUNICIPALITY OF."""
        if role == LABELED:
            return part_key in self.bgy_keys[city]
        kind_fits = not wording or bool(self.is_city.get(city)) == (wording == CITY)
        if part_key == self.name_key.get(city) and kind_fits:
            return True
        if wording:
            return False
        if part_key == self.province_key.get(city):
            return True
        return role != "province" and part_key in self.bgy_keys[city]

    def is_place(self, text: str) -> bool:
        """True if the text reads as a real town, barangay or province name."""
        return (
            oracle_keys.town(text) in self.cities_by_name
            or oracle_keys.barangay(text) in self.cities_by_barangay
            or oracle_keys.province(text) in self.province_names
        )

    def _zip_city(self, zip_code: str | None) -> str | None:
        if not zip_code or zip_code not in self.zips.towns_by_zip:
            return None
        return self.city(self.gaz.towns[self.zips.towns_by_zip[zip_code]])

    def readings(
        self, written: Written, town_key: str | None = None, barangay_key: str | None = None
    ) -> tuple[set[str], set[str]]:
        """(role-free readings, positional readings). Role-free: any part may be any place type
        (a labeled barangay only a barangay, town wording only that kind of town), with no
        convention about order. Positional: the usual convention that the last place part is the
        province and the one before it the town."""
        free = self.candidates(
            written, self._parts(written, town_key, positional=False, barangay_key=barangay_key)
        )
        positional = self.candidates(
            written, self._parts(written, town_key, barangay_key=barangay_key)
        )
        return free, positional

    def _town_label(self, truth: Truth, written: Written) -> tuple[str, set[str], str | None]:
        """The town's label, from the text alone (the same text gets the same label whatever
        place produced it):

        * the text settles the town without any convention: `fill` (`either` if it took
          fixing a typo or comes from a barangay alone);
        * only the order convention singles a town out: `either`. Filling the town the
          convention picks is reasonable, and so is a blank; when the convention picks the
          wrong town, that fill is a false fill;
        * otherwise: `abstain`.
        """
        town_key = None
        if written.town_status == "typo":
            # recoverable only if the corrected name would settle the town. The correction is
            # the nearest town name in the written province (or anywhere, with none written),
            # never the true one; "" (unreadable) when none is near enough or two are as near
            town_key = self.nearest_town(written) or ""
        free, positional = self.readings(written, town_key)
        settled_label = FILL if written.town_status == "exact" else EITHER
        landed: str | None = None  # the town a reader who fills it would land on
        if free == {truth.city_code}:
            town, landed = settled_label, truth.city_code
            if town == FILL and self.metro_conflict(written, free):
                # the other parts settle the town but "Metro Manila" contradicts them
                town = EITHER
        elif truth.city_code in free and len(positional) == 1:
            town, landed = EITHER, next(iter(positional))  # maybe not the true town
        else:
            town = ABSTAIN
        if town == ABSTAIN and written.barangay_status == "typo":
            # a misspelled barangay that, once corrected, points to one town: a careful reader
            # infers the town, as with a misspelled town (found by the blind label review). The
            # correction is the nearest name the other parts allow, which may not be the true
            # one: then the town it points to is wrong, and the label stays `abstain`
            corrected = self.nearest_barangay(
                written.barangay_text, self._barangay_pool(written, free)
            )
            if corrected:
                fixed, _ = self.readings(written, town_key, barangay_key=corrected)
                if fixed == {truth.city_code}:
                    town, landed = EITHER, truth.city_code
        zip_city = self._zip_city(written.zip_code)
        if town == ABSTAIN and zip_city:
            # a ZIP names its town (signed off after the blind review: a reader who knows the
            # ZIP infers it; a lookup, so `either`, not `fill`) when the written province
            # agrees, which also settles a province name that is a town's too ("1900, RIZAL"),
            # or, with no province, when the parts allow it
            zip_province = self.gaz.towns[zip_city].province
            if (written.province and zip_province == written.province) or (
                not written.province and (not free or zip_city in free)
            ):
                town, landed = EITHER, zip_city  # a wrong ZIP lands elsewhere
        return town, free, landed

    def nearest_town(self, written: Written) -> str | None:
        """The one town name nearest to a misspelled town, within `MAX_BARANGAY_EDITS`, among
        the towns of the written province (every town, with none written)."""
        province = oracle_keys.province(written.province) if written.province else None
        pool = self.town_keys_by_province.get(province, set()) if province else self.all_town_keys
        typed = oracle_keys.town(written.town_text)
        best = process.extract(
            typed, pool, scorer=Levenshtein.distance, score_cutoff=MAX_BARANGAY_EDITS, limit=2
        )
        if not best or (len(best) == 2 and best[0][1] == best[1][1]):
            return None
        return str(best[0][0])

    def _barangay_pool(self, written: Written, free: set[str]) -> set[str] | list[str]:
        """The barangay names a reader would try a misspelling against: those of the towns the
        other parts allow and of the written province ("..., BATANGAS" may be Batangas City or
        any town of the province), else every barangay name."""
        pool = {key for city in free for key in self.bgy_keys[city]}
        if written.province:
            pool |= self.bgy_keys_by_province[oracle_keys.province(written.province)]
        return pool or list(self.cities_by_barangay)

    @staticmethod
    def nearest_barangay(text: str, pool: set[str] | list[str]) -> str | None:
        """The one barangay key in `pool` nearest to the written text, within
        `MAX_BARANGAY_EDITS`; None when there is none or two are equally near."""
        typed = oracle_keys.barangay(text)
        best = process.extract(
            typed, pool, scorer=Levenshtein.distance, score_cutoff=MAX_BARANGAY_EDITS, limit=2
        )
        if not best or (len(best) == 2 and best[0][1] == best[1][1]):
            return None
        return str(best[0][0])

    def _barangay_unique(self, truth: Truth, written: Written) -> bool:
        """The written barangay names one barangay of the true town: by its name, or, when the
        name is shared, by a bracket that was written and tells them apart ("SAN JOSE (JARO)")."""
        keys = self.bgy_keys[truth.city_code]
        if keys.get(oracle_keys.barangay(written.barangay_text)) == 1:
            return True
        full = oracle_keys.barangay_with_bracket(written.barangay_text)
        return "(" in written.barangay_text and self.bgy_full_keys[truth.city_code].get(full) == 1

    def _stated_province(self, written: Written) -> tuple[str | None, bool]:
        """The key of the part read as the province by position, whatever slot wrote it, and
        whether it stands alone (no part read as the town before it)."""
        parts = self._parts(written)
        stated = next((k for role, k, _ in parts if role == "province"), None)
        return stated, not any(role == "town" for role, _, _ in parts)

    def expect(self, truth: Truth, written: Written) -> Expectation:
        town, codes, landed = self._town_label(truth, written)
        # the barangay is known only in the town a reader lands on, if that is the true one
        known = town in (FILL, EITHER) and landed == truth.city_code

        if written.barangay_status == "exact" and known and self._barangay_unique(truth, written):
            barangay = FILL if town == FILL else EITHER
        elif written.barangay_status == "typo" and known:
            # recoverable only if the nearest name in the town is the true one, and no other
            # barangay of the town shares it
            keys = self.bgy_keys[truth.city_code]
            corrected = self.nearest_barangay(written.barangay_text, set(keys))
            true_key = oracle_keys.barangay(truth.barangay.name)
            barangay = EITHER if corrected == true_key and keys[true_key] == 1 else ABSTAIN
        elif written.barangay_status == "exact" and known:
            barangay = ABSTAIN  # the name is shared by several barangays of the town
        elif self.bgy_count.get(truth.city_code) == 1 and known:
            barangay = EITHER  # the town has a single barangay
        else:
            barangay = ABSTAIN

        # The province follows from the text, never from the truth: the provinces of every
        # reading (None for Metro Manila, where a blank is the answer) must agree.
        provinces = {self.gaz.towns[code].province for code in codes}
        stated, alone = self._stated_province(written)
        true_province = oracle_keys.province(truth.province) if truth.province else ""
        if stated is not None and stated != true_province:
            # the part read as the province names another province: it was the town ("DARUBBA,
            # QUEZON" is Quezon in Isabela), so the province follows from the town's readings
            stated = None
        if stated is not None:
            # the part read as the province: plain, unless it stands alone and is also the name
            # of a town in another province ("..., ISABELA" may be the City of Isabela, in
            # Basilan; "..., BULACAN" is Bulacan province either way), or Metro Manila
            # contradicts it
            named_like_town = alone and any(
                self.province_key.get(city) != stated
                for city in self.cities_by_name.get(stated, set())
            )
            province = EITHER if self._metro_written(written) or named_like_town else FILL
        elif town == FILL:
            province = FILL
        elif town == EITHER:
            province = EITHER
        elif codes and provinces == {truth.province}:
            metro_settles = truth.province is None and self._metro_written(written)
            province = FILL if metro_settles else EITHER
        else:
            province = ABSTAIN
        return Expectation(
            town=town,
            barangay=barangay,
            province=province,
            town_candidates=len(codes),
        )
