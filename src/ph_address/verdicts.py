"""Value checking: a verdict on a town typed by hand, set against what the address says.

A data team usually has a town column typed by staff next to the free-text address. Each row
gets one verdict on that column:

- `keep`: the typed town is the one the address settles (address-backed), or the address
  settles no town and the typed town is a real town it doesn't contradict (not contradicted);
- `respell`: as keep, but written another way than PSGC writes it;
- `fill`: nothing was typed, and the address settles the town (address-backed);
- `correct`: the address settles a different town than the one typed (address-backed);
- `flag`: nothing settles it: nothing typed and no town in the address, a typed value that is
  no town or names several, or one the address contradicts without settling another.

"Not contradicted" means R1 left the town blank and the typed town is consistent with what was
written: its province, if one was read, and R1's review candidate, if there is one. Such a keep
rests on the typist alone, which `basis` says, so triage can treat it apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.resolve import Resolution, Resolver
from ph_address.text import key

VERDICTS = ("keep", "respell", "fill", "correct", "flag")
ADDRESS_BACKED, NOT_CONTRADICTED, NO_BASIS = "address-backed", "not contradicted", "none"
_CITY_WORDS = re.compile(r"^CITY OF\s+|\s+CITY$")


@dataclass(frozen=True, slots=True)
class Verdict:
    verdict: str
    basis: str
    town_code: str | None  # the town to write after the verdict (None for a flag)


class TownChecker:
    """Checks a typed town column against the addresses, with R1 reading the addresses."""

    def __init__(self, resolver: Resolver | None = None) -> None:
        self.resolver = resolver or Resolver()
        self.gaz: Gazetteer = self.resolver.gaz
        # every way PSGC writes a town, folded -> the city-level towns it names; and each
        # city's exact names (Manila's include its districts')
        self.by_name: dict[str, list[Town]] = {}
        self.exact_names: dict[str, set[str]] = {}
        for town in self.gaz.towns.values():
            city = self.resolver.city(town)
            for name in {key(town.name), _CITY_WORDS.sub("", key(town.name)), key(town.base)}:
                found = self.by_name.setdefault(name, [])
                if city not in found:
                    found.append(city)
            self.exact_names.setdefault(city.code, set()).add(town.name.upper())

    def _typed_towns(self, typed: str) -> list[Town]:
        """The city-level towns a typed value can name (several for a shared name)."""
        return self.by_name.get(_CITY_WORDS.sub("", key(typed)), []) or self.by_name.get(
            key(typed), []
        )

    def _exact(self, typed: str, town: Town) -> bool:
        """Written exactly as PSGC names it, or one of its districts (case aside)."""
        return typed.strip().upper() in self.exact_names.get(town.code, set())

    def check(self, address: object, typed: object) -> Verdict:
        found = self.resolver.resolve(address)
        typed_text = typed.strip() if isinstance(typed, str) else ""
        return self.judge(found, typed_text)

    def judge(self, found: Resolution, typed: str) -> Verdict:
        settled = self.gaz.towns[found.town_code] if found.town_code else None
        if not typed:
            if settled:
                return Verdict("fill", ADDRESS_BACKED, settled.code)
            return Verdict("flag", NO_BASIS, None)
        candidates = self._typed_towns(typed)
        if settled:
            if settled in candidates:
                verdict = "keep" if self._exact(typed, settled) else "respell"
                return Verdict(verdict, ADDRESS_BACKED, settled.code)
            return Verdict("correct", ADDRESS_BACKED, settled.code)
        if len(candidates) != 1:
            return Verdict("flag", NO_BASIS, None)  # no town, or a name several towns share
        only = candidates[0]
        contradicted = (found.province is not None and only.province != found.province) or (
            found.review_town_code is not None and found.review_town_code != only.code
        )
        if contradicted:
            return Verdict("flag", NO_BASIS, None)
        verdict = "keep" if self._exact(typed, only) else "respell"
        return Verdict(verdict, NOT_CONTRADICTED, only.code)

    def check_frame(
        self, frame: pd.DataFrame, address: str = "text", typed: str = "staff_town"
    ) -> pd.DataFrame:
        rows = []
        for record_id, text, value in zip(frame.index, frame[address], frame[typed], strict=True):
            v = self.check(text, value)
            rows.append(
                {
                    "row": record_id,
                    "verdict": v.verdict,
                    "basis": v.basis,
                    "town_code": v.town_code,
                }
            )
        return pd.DataFrame(rows).set_index("row")
