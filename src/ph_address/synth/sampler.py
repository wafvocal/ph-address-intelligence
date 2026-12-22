"""Step 1: sample the true place and the site details. Every label traces back to this step."""

from __future__ import annotations

import bisect
import itertools
import random
from dataclasses import dataclass

from ph_address.reference.gazetteer import Barangay, Gazetteer, Town
from ph_address.reference.homonyms import HomonymIndex
from ph_address.reference.zips import ZipIndex
from ph_address.synth import vocab
from ph_address.synth.config import Suite, SynthConfig

PROFILES_URBAN = {"commercial": 0.35, "residential": 0.55, "rural": 0.10}
PROFILES_RURAL = {"commercial": 0.10, "residential": 0.30, "rural": 0.60}


@dataclass(frozen=True, slots=True)
class Truth:
    """The real place behind one synthetic address (the gold record)."""

    town: Town
    city_code: str  # Manila districts roll up to the City of Manila
    barangay: Barangay
    region: str
    province: str | None  # geographic province; None in Metro Manila
    zip_code: str | None
    profile: str
    unit: str | None = None
    floor: str | None = None
    building: str | None = None
    establishment: str | None = None
    house_no: str | None = None
    street: str | None = None
    block_lot: str | None = None
    phase: str | None = None
    subdivision: str | None = None
    purok: str | None = None
    sitio: str | None = None


def _pick(rng: random.Random, options: list[tuple[list[str], str]]) -> str:
    written, _canonical = rng.choice(options)
    return rng.choice(written)


def _weighted(rng: random.Random, weights: dict[str, float]) -> str:
    names = list(weights)
    return rng.choices(names, weights=[weights[name] for name in names])[0]


class GoldSampler:
    """Draws barangays (population-weighted by default) and fictional site details."""

    def __init__(
        self,
        gaz: Gazetteer,
        zips: ZipIndex,
        homonyms: HomonymIndex,
        config: SynthConfig,
        suite: Suite,
    ) -> None:
        self.gaz, self.zips, self.config = gaz, zips, config
        manila = [town for town in gaz.towns.values() if town.name == "City of Manila"]
        self.manila_code = manila[0].code if manila else ""
        pool = sorted(gaz.barangays.values(), key=lambda bgy: bgy.code)
        if suite == "adversarial":
            risky_towns, risky_bgys = homonyms.risky_towns(), homonyms.risky_barangays()
            pool = [bgy for bgy in pool if bgy.town_code in risky_towns or bgy.code in risky_bgys]
        power = 0.0 if suite == "adversarial" else config.sampling.population_power
        self.pool = pool
        self.cum_weights = list(
            itertools.accumulate(max(bgy.population, 1) ** power for bgy in pool)
        )

    def city_code(self, town: Town) -> str:
        return self.manila_code if town.is_manila_district else town.code

    def sample(self, rng: random.Random) -> Truth:
        draw = rng.random() * self.cum_weights[-1]
        bgy = self.pool[bisect.bisect_right(self.cum_weights, draw)]
        town = self.gaz.towns[bgy.town_code]
        zips = self.zips.zips_for(town.code)
        profile = _weighted(rng, PROFILES_URBAN if bgy.urban else PROFILES_RURAL)
        details = self._site(rng, profile)
        return Truth(
            town=town,
            city_code=self.city_code(town),
            barangay=bgy,
            region=self.gaz.region_of(town),
            province=town.province,
            zip_code=rng.choice(zips) if zips else None,
            profile=profile,
            **details,
        )

    def _site(self, rng: random.Random, profile: str) -> dict[str, str | None]:
        site: dict[str, str | None] = {}
        rates = self.config.site
        street_name = rng.choice(vocab.STREET_NAMES)
        if profile == "commercial":
            if rng.random() < 0.6:
                site["unit"] = rng.choice(vocab.UNIT_FORMS).format(n=rng.randint(1, 2500))
            if rng.random() < 0.4:
                floor = rng.randint(1, 30)
                site["floor"] = rng.choice(vocab.FLOOR_FORMS).format(
                    n=floor, o=vocab.ORDINALS.get(floor, f"{floor}TH")
                )
            if rng.random() < 0.6:
                name = rng.choice(vocab.VIRTUES + vocab.TREES_FLOWERS)
                site["building"] = f"{name} {_pick(rng, vocab.BUILDING_TYPES)}"
            elif rng.random() < 0.5:
                site["establishment"] = (
                    f"{rng.choice(vocab.ESTABLISHMENT_NAMES)} "
                    f"{rng.choice(vocab.ESTABLISHMENT_TYPES)}"
                )
            if rng.random() < rates.commercial_house_no:
                site["house_no"] = str(rng.randint(1, 9999))
            site["street"] = f"{street_name} {_pick(rng, vocab.STREET_TYPES)}"
        elif profile == "residential":
            if rng.random() < rates.residential_block_lot:
                site["block_lot"] = rng.choice(vocab.BLOCK_LOT_FORMS).format(
                    b=rng.randint(1, 40), lot=rng.randint(1, 60)
                )
                if rng.random() < 0.4:
                    site["phase"] = rng.choice(vocab.PHASE_FORMS).format(n=rng.randint(1, 5))
            elif rng.random() < rates.residential_house_no:
                site["house_no"] = str(rng.randint(1, 999))
            if rng.random() < rates.residential_subdivision:
                name = rng.choice(vocab.VIRTUES + vocab.TREES_FLOWERS)
                site["subdivision"] = f"{name} {_pick(rng, vocab.SUBDIVISION_TYPES)}"
            if rng.random() < 0.8:
                site["street"] = f"{street_name} {_pick(rng, vocab.STREET_TYPES)}"
        else:  # rural
            if rng.random() < rates.rural_purok:
                site["purok"] = rng.choice(vocab.PUROK_FORMS).format(n=rng.randint(1, 9))
            if rng.random() < rates.rural_sitio:
                site["sitio"] = rng.choice(vocab.SITIO_FORMS).format(
                    name=rng.choice(vocab.TREES_FLOWERS)
                )
            if rng.random() < 0.3:
                site["street"] = f"{street_name} {_pick(rng, vocab.STREET_TYPES)}"
        return site
