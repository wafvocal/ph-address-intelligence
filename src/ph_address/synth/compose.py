"""Step 2: decide what gets written, and in which form. Content noise is applied here.

The result is a list of components plus `Written`, a record of which facts made it into the
text. Expectations are computed from that record instead of the final string, so the labels
can't depend on how a particular parser reads the string.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from ph_address.synth import oracle_keys, vocab
from ph_address.synth.config import Suite, SynthConfig
from ph_address.synth.sampler import Truth

STYLE_ADMIN = {  # probability that each admin part is written, by layout style
    "formal": {
        "barangay": 0.92,
        "town": 1.0,
        "zip": 0.4,
        "province": 0.9,
        "ncr": 0.7,
        "country": 0.6,
    },
    "form_export": {
        "barangay": 0.85,
        "town": 0.98,
        "zip": 0.5,
        "province": 0.9,
        "ncr": 0.5,
        "country": 0.8,
    },
    "reversed": {  # same parts as formal, written province first
        "barangay": 0.92,
        "town": 1.0,
        "zip": 0.3,
        "province": 0.95,
        "ncr": 0.6,
        "country": 0.4,
    },
    "minimal": {
        "barangay": 0.5,
        "town": 0.85,
        "zip": 0.1,
        "province": 0.35,
        "ncr": 0.3,
        "country": 0.1,
    },
}
SITE_ORDER = [
    "unit",
    "floor",
    "building",
    "establishment",
    "street",
    "block_lot",
    "phase",
    "subdivision",
    "purok",
    "sitio",
]
_ROMAN_TOKEN = re.compile(r"\b(VIII|VII|VI|IV|IX|V|III|II|I)\b")
_PAREN = re.compile(r"\s*\([^)]*\)")


@dataclass(slots=True)
class Written:
    """What the text says, as facts (not as characters)."""

    style: str
    components: list[tuple[str, str]] = field(default_factory=list)  # (slot, text), in order
    town_status: str = "none"  # exact | typo | none
    town_text: str = ""  # the town as written ("CITY OF STA. ROSA"); "MANILA" for its districts
    town_city_form: bool = False
    town_municipality_form: bool = False  # "MUNICIPALITY OF BAUAN": never a city
    barangay_status: str = "none"  # exact | typo | none
    barangay_labeled: bool = False  # "BRGY SAN ROQUE": the part can only be a barangay
    barangay_text: str = ""  # the barangay as written, without its label
    province: str | None = None
    ncr_written: bool = False
    zip_code: str | None = None
    wrong_metro_manila: bool = False
    ops: list[str] = field(default_factory=list)


TYPO_ATTEMPTS = 5


# spellings that sound alike in Filipino usage
PHONETIC = [("PH", "F"), ("F", "PH"), ("V", "B"), ("B", "V"), ("C", "K"), ("Z", "S"), ("J", "H")]


def typo(word: str, rng: random.Random, edits: int = 1) -> str:
    """A spelling mistake in a word of 6+ letters, never in the first letter of any word: a
    dropped, doubled or swapped letter, a sound-alike spelling (PH -> F, V -> B), or two
    mistakes at once."""
    letters = [
        idx
        for idx, char in enumerate(word)
        if char.isalpha() and idx > 0 and word[idx - 1].isalpha()
    ]
    if len(word) < 6 or not letters:
        return word
    kind = rng.choice(["drop", "double", "swap", "swap", "phonetic", "two"])
    if kind == "two" and edits == 1:
        return typo(typo(word, rng, edits=2), rng, edits=2)
    if kind == "phonetic":
        options = [
            (at, old, new)
            for old, new in PHONETIC
            for at in range(1, len(word))
            if word.startswith(old, at) and word[at - 1].isalpha()
        ]
        if options:
            at, old, new = rng.choice(options)
            return word[:at] + new + word[at + len(old) :]
        kind = "swap"
    idx = rng.choice(letters)
    if kind == "drop":
        return word[:idx] + word[idx + 1 :]
    if kind == "double":
        return word[:idx] + word[idx] + word[idx:]
    vowels = [vowel for vowel in "AEIOU" if vowel != word[idx].upper()]
    return word[:idx] + rng.choice(vowels) + word[idx + 1 :]


def _typo_not_a_place(text: str, rng: random.Random, is_place: Callable[[str], bool]) -> str:
    """A typo that doesn't happen to spell a real place; the text unchanged if none is found."""
    for _ in range(TYPO_ATTEMPTS):
        typed = typo(text, rng)
        if typed != text and not is_place(typed):
            return typed
    return text


def _saint(name: str, rng: random.Random, config: SynthConfig, ops: list[str]) -> str:
    if re.search(r"\bSANT[AO]\b", name) and rng.random() < config.content.saint_abbreviation:
        ops.append("saint_abbreviation")
        return re.sub(r"\bSANTA\b", "STA.", re.sub(r"\bSANTO\b", "STO.", name))
    return name


def _reduplication(name: str, rng: random.Random, config: SynthConfig, ops: list[str]) -> str:
    match = re.search(r"\b([A-Z]+)-\1\b", name)
    if match and rng.random() < config.content.reduplication_variant:
        ops.append("reduplication_variant")
        joiner = rng.choice([" ", ""])
        return name.replace(match.group(0), f"{match.group(1)}{joiner}{match.group(1)}")
    return name


def _town_form(
    truth: Truth, rng: random.Random, config: SynthConfig, written: Written
) -> tuple[str, str]:
    """The town's wording, as a template with `{b}` where the name goes, and the name. Content
    noise (typos, STA.) then changes the name only, never words like CITY OF."""
    town = truth.town
    base = town.base.upper()
    short = vocab.TOWN_SHORT_FORMS.get(town.name)
    if short and rng.random() < config.content.town_short_form:
        written.ops.append("town_short_form")
        written.town_city_form = True  # a short form names the city, never a namesake
        return "{b}", rng.choice(short)
    if town.is_manila_district:
        form = rng.choice(["{b}, MANILA", "{b}, CITY OF MANILA", "MANILA", "CITY OF MANILA"])
        return form, base
    if town.is_city:
        form = rng.choice(["CITY OF {b}", "{b} CITY", "{b}"])
        written.town_city_form = form != "{b}"
    else:
        form = "MUNICIPALITY OF {b}" if rng.random() < 0.05 else "{b}"
        written.town_municipality_form = form != "{b}"
    return form, base


def _barangay_text(
    truth: Truth,
    rng: random.Random,
    config: SynthConfig,
    written: Written,
    is_place: Callable[[str], bool],
) -> str:
    name = truth.barangay.name.upper()
    if rng.random() < 0.5:
        name = _PAREN.sub("", name)  # "(POB.)" is often left out
    written.barangay_status = "exact"
    if _ROMAN_TOKEN.search(name) and rng.random() < config.content.numeral_style:
        if rng.random() < 0.8:  # II -> 2 : same barangay, other style
            name = _ROMAN_TOKEN.sub(lambda m: str(vocab.ROMAN[m.group(1)]), name)
            written.ops.append("numeral_digits")
        else:  # II -> 11 : an OCR-style misreading
            misread = _ROMAN_TOKEN.sub(lambda m: m.group(1).replace("I", "1"), name)
            # "I" -> "1" still names the same barangay, and "V" doesn't change at all: only a
            # misreading that changes the name is a typo
            if oracle_keys.barangay(misread) != oracle_keys.barangay(name):
                written.ops.append("numeral_ocr")
                written.barangay_status = "typo"
            name = misread
    name = _saint(name, rng, config, written.ops)
    name = _reduplication(name, rng, config, written.ops)
    if rng.random() < config.content.typo_barangay:
        typed = _typo_not_a_place(name, rng, is_place)
        if typed != name:
            name, written.barangay_status = typed, "typo"
            written.ops.append("typo_barangay")
    written.barangay_text = name
    if name.startswith(("BARANGAY", "BRGY", "BGY")):
        written.barangay_labeled = True  # the label is part of the name ("BARANGAY 76")
    elif rng.random() < 0.35:
        name = f"{rng.choice(vocab.BARANGAY_LABELS)} {name}"
        written.barangay_labeled = True
    return name


def _never_a_place(_text: str) -> bool:
    return False


def compose(
    truth: Truth,
    rng: random.Random,
    config: SynthConfig,
    suite: Suite,
    is_place: Callable[[str], bool] = _never_a_place,
) -> Written:
    """Decide what is written. `is_place` rejects typos that spell a real place name."""
    weights = config.style.weights
    style = rng.choices(list(weights), weights=list(weights.values()))[0]
    probs = STYLE_ADMIN[style]
    written = Written(style=style)
    parts = written.components
    if rng.random() < config.content.placeholder:
        # nothing about the place is written, so every field is left to abstain
        written.ops.append("placeholder")
        parts.append(("placeholder", rng.choice(vocab.PLACEHOLDERS)))
        return written

    site = {slot: getattr(truth, slot) for slot in SITE_ORDER}
    if site["street"] and truth.house_no:
        site["street"] = f"{truth.house_no} {site['street']}"
    elif truth.house_no:
        parts.append(("house_no", truth.house_no))
    parts.extend((slot, text) for slot, text in site.items() if text)

    if rng.random() < probs["barangay"]:
        parts.append(("barangay", _barangay_text(truth, rng, config, written, is_place)))

    drop_town = rng.random() < config.content.drop_town
    if drop_town:
        written.ops.append("drop_town")
    elif rng.random() < probs["town"]:
        form, name = _town_form(truth, rng, config, written)
        name = _reduplication(_saint(name, rng, config, written.ops), rng, config, written.ops)
        written.town_status = "exact"
        if rng.random() < config.content.typo_town and not truth.town.is_manila_district:
            typed = _typo_not_a_place(name, rng, is_place)
            if typed != name:
                name, written.town_status = typed, "typo"
                written.ops.append("typo_town")
        text = form.format(b=name)
        written.town_text = "MANILA" if truth.town.is_manila_district else text
        parts.append(("town", text))

    tail: list[tuple[str, str]] = []
    if truth.zip_code and rng.random() < probs["zip"]:
        written.zip_code = truth.zip_code
        tail.append(("zip", truth.zip_code))
    drop_province = rng.random() < (
        config.adversarial_drop_province
        if suite == "adversarial"
        else config.content.drop_province
    )
    if truth.province and not drop_province and rng.random() < probs["province"]:
        province = truth.province.upper()
        if rng.random() < 0.03:
            province = f"PROVINCE OF {province}"
        written.province = truth.province
        tail.append(("province", province))
    elif truth.province and drop_province:
        written.ops.append("drop_province")
    if truth.town.is_ncr and rng.random() < probs["ncr"]:
        written.ncr_written = True
        tail.append(("region", rng.choice(vocab.NCR_FORMS)))
    elif not truth.town.is_ncr and rng.random() < config.content.wrong_metro_manila:
        written.wrong_metro_manila = True
        written.ops.append("wrong_metro_manila")
        tail.append(("region", "METRO MANILA"))
    if rng.random() < 0.5:  # zip before or after the province: both are common
        tail.sort(key=lambda item: item[0] != "zip")
    parts.extend(tail)
    if rng.random() < probs["country"]:
        parts.append(("country", rng.choice(vocab.COUNTRY_FORMS)))
    if style == "reversed":
        parts.reverse()
    town_parts = [item for item in parts if item[0] == "town"]
    # the same town again at the end: the facts don't change, the text gets longer (a form
    # export has one slot per part, so it can't repeat one)
    if town_parts and style != "form_export" and rng.random() < config.content.repeated_part:
        written.ops.append("repeated_part")
        parts.append(town_parts[0])
    return written
