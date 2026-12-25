"""Generator settings. Defaults live in `config/synth.yaml`; every rate is a probability.

Set the rates of real-world noise (mojibake, PII in the address, a wrongly appended "Metro
Manila") from a data-quality profile of the data you care about. Copy the rates only, never the
data. The defaults are reasonable starting values; nobody measured them.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Probability = Annotated[float, Field(ge=0, le=1)]
# choices between two ways of writing the same thing, not noise: a sweep leaves them alone
STYLE_CHOICES = frozenset(
    {"numeral_style", "saint_abbreviation", "reduplication_variant", "town_short_form"}
)
Suite = Literal["realistic", "adversarial", "shifted"]
SUITES: tuple[Suite, ...] = ("realistic", "adversarial", "shifted")
HOLDOUT_SEED = 7  # published numbers only; development uses other seeds


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SamplingConfig(_Strict):
    # 1.0 = barangays drawn in proportion to population (like a customer base); 0 = uniform
    population_power: float = Field(default=1.0, ge=0, le=2)


class StyleConfig(_Strict):
    """How the address is laid out. Weights need not sum to 1."""

    weights: dict[str, float] = Field(
        default_factory=lambda: {"formal": 0.55, "form_export": 0.2, "minimal": 0.25}
    )


class SiteDetail(_Strict):
    """How much detail below the barangay a case carries, by profile. Not noise: the facts of the
    address. The defaults are the generator's first rates divided by the rate ratios measured
    against Overture's typed lines outside Metro Manila (docs/decisions.md, 21 and 22 December;
    docs/NUMBERS.md); `DETAILED_SITE` keeps the first rates for the shifted suite."""

    commercial_house_no: Probability = 0.33  # first rate 0.7; house numbers 2.1x too common
    residential_block_lot: Probability = 0.10  # first rate 0.5; blocks and lots 4.8x
    # when there's no block and lot; first rate 1.0. Solved with the line above so that a number
    # (block and lot, or house) appears 1/2.1 as often: 0.10 + 0.90 x = 0.476, x = 0.42
    residential_house_no: Probability = 0.42
    residential_subdivision: Probability = 0.15  # first rate 0.6; subdivisions 4.1x
    # puroks, sitios and zones were 2.4x; each draw is divided by 2.4, which cuts their union
    # (0.79 to 0.38) by only 2.1x, so a ratio of about 1.2 is left, as gate 0 shows
    rural_purok: Probability = 0.29  # first rate 0.7
    rural_sitio: Probability = 0.125  # first rate 0.3


DETAILED_SITE = {  # the generator's first rates, about 2 to 5 times real site detail
    "commercial_house_no": 0.7,
    "residential_block_lot": 0.5,
    "residential_house_no": 1.0,
    "residential_subdivision": 0.6,
    "rural_purok": 0.7,
    "rural_sitio": 0.3,
}


class ContentNoise(_Strict):
    """Changes to *what* is written. These can make a field unrecoverable."""

    typo_town: Probability = 0.03
    typo_barangay: Probability = 0.05
    drop_town: Probability = 0.04
    drop_province: Probability = 0.10
    numeral_style: Probability = 0.5  # "II" <-> "2" <-> OCR "11" in barangay names
    saint_abbreviation: Probability = 0.5  # SANTA -> STA.
    reduplication_variant: Probability = 0.5  # LAPU-LAPU -> LAPU LAPU / LAPULAPU
    wrong_metro_manila: Probability = 0.01  # "..., METRO MANILA" on a provincial address
    placeholder: Probability = 0.01  # the whole entry is "N/A", "TO FOLLOW", "SAME AS ABOVE"...
    town_short_form: Probability = 0.3  # QUEZON CITY -> QC, GENERAL SANTOS -> GENSAN
    repeated_part: Probability = 0.02  # the town written twice: "..., LIPA CITY, BATANGAS, LIPA"
    old_address: Probability = 0.01  # a labeled previous address: "(OLD ADDRESS: LIPA, BATANGAS)"
    # a written ZIP that is another town's: 3 of 228 ZIPs ending real PhilHealth entries name
    # another town than the listed one, 1.3% (95% interval 0.4% to 3.8%; scripts/measure_real.py)
    wrong_zip: Probability = 0.013


class SurfaceNoise(_Strict):
    """Changes to *how* it is written. A correct resolver's output must not change."""

    upper: Probability = 0.6  # upper, lower and title case are a choice of one of three
    lower: Probability = 0.05
    drop_comma: Probability = 0.15
    extra_spaces: Probability = 0.10
    newline_separator: Probability = 0.05
    underscore_separator: Probability = 0.02
    trailing_comma: Probability = 0.10
    leading_null: Probability = 0.05
    # damage to Ñ, given the text has one; together about half of such texts, which matches the
    # 1.5% of PhilHealth calibration entries with damaged letters (gate 0, docs/decisions.md)
    mojibake: Probability = 0.2
    question_mark_loss: Probability = 0.1
    replacement_char: Probability = 0.2  # Ñ shown as the replacement character, as in PDFs
    landmark: Probability = 0.06
    pii_contact: Probability = 0.004
    url: Probability = 0.003
    feasibility_note: Probability = 0.002
    form_labels: Probability = 0.03  # typed into a template: "BRGY: ..., CITY/MUN: ..."

    @model_validator(mode="after")
    def _case_mix_fits(self) -> Self:
        if self.upper + self.lower > 1:
            raise ValueError("upper + lower can't exceed 1: the rest is title case")
        return self

    glued_words: Probability = 0.05  # "SAN JOSE,BATANGAS" or "BRGY.SAN JOSE"
    zip_joined: Probability = 0.1  # Google-style "..., 4027 LAGUNA" when the ZIP comes first


class StaffConfig(_Strict):
    """Error mix of the simulated hand-filled columns (for verdict evaluation)."""

    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "correct": 0.55,
            "correct_variant": 0.12,
            "blank": 0.12,
            "copy_paste": 0.05,
            "nearby_wrong": 0.06,
            "typo": 0.04,
            "homonym_wrong": 0.03,
            "stale_region": 0.03,
        }
    )


class SynthConfig(_Strict):
    sampling: SamplingConfig = SamplingConfig()
    style: StyleConfig = StyleConfig()
    site: SiteDetail = SiteDetail()
    content: ContentNoise = ContentNoise()
    surface: SurfaceNoise = SurfaceNoise()
    staff: StaffConfig = StaffConfig()
    # adversarial suite: share of cases that leave the province out, to create real ambiguity
    adversarial_drop_province: Probability = 0.5

    @classmethod
    def from_yaml(cls, path: str | Path) -> SynthConfig:
        with Path(path).open(encoding="utf-8") as handle:
            return cls.model_validate(yaml.safe_load(handle) or {})

    def scaled(self, factor: float) -> SynthConfig:
        """Every content and surface noise rate multiplied by `factor`, capped at 1. The case
        mix and the style choices (`STYLE_CHOICES`) aren't noise, so they stay as they are."""
        if not math.isfinite(factor) or factor < 0:
            raise ValueError("the noise scale must be a finite number, 0 or more")
        fixed = STYLE_CHOICES | {"upper", "lower"}
        data = self.model_dump()
        for name in ("content", "surface"):
            data[name] = {
                key: (
                    min(1.0, factor * value)
                    if isinstance(value, float) and key not in fixed
                    else value
                )
                for key, value in data[name].items()
            }
        return self.model_validate(data)

    def shifted(self) -> SynthConfig:
        """The distribution-shift variant: every noise rate doubled (capped at 1), a different
        case mix, more minimal entries, a layout with the province first, and the generator's
        first, heavier site detail (`DETAILED_SITE`), which replaces any `site:` given in the
        configuration."""
        data = self.scaled(2).model_dump()
        data["site"] = dict(DETAILED_SITE)
        data["surface"].update(upper=0.35, lower=0.15)
        data["style"] = {
            "weights": {"formal": 0.35, "form_export": 0.15, "minimal": 0.3, "reversed": 0.2}
        }
        return self.model_validate(data)

    def fingerprint(self) -> str:
        payload = json.dumps(self.model_dump(), sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()[:16]
