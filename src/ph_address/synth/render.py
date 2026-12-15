"""Steps 3-4: render components to text (with character spans), then add surface noise.

Surface noise changes formatting only. The facts in `Written` stay true, so a correct resolver
gives the same answer with or without it, and the metamorphic tests check exactly that.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from ph_address.synth import vocab
from ph_address.synth.compose import Written
from ph_address.synth.config import SynthConfig

# UTF-8 bytes of Ñ / ñ read as Windows-1252 (what an Excel CSV round trip does)
MOJIBAKE = {"Ñ": "\u00c3\u2018", "ñ": "\u00c3\u00b1"}
FORM_SLOTS = [
    "unit",
    "building",
    "street",
    "subdivision",
    "barangay",
    "town",
    "zip",
    "region",
    "province",
    "country",
]


@dataclass(slots=True)
class Rendered:
    clean_text: str
    spans: list[tuple[int, int, str]]  # (start, end, slot) into clean_text
    text: str = ""
    surface_ops: list[str] = field(default_factory=list)


def render(written: Written, rng: random.Random) -> Rendered:
    components = written.components
    if written.style == "form_export":  # fixed slots, blanks kept as filler values
        by_slot = dict(components)
        # the region slot is optional on forms: kept only when something is written in it
        merged = [
            (slot, by_slot.get(slot, ""))
            for slot in FORM_SLOTS
            if slot != "region" or slot in by_slot
        ]
        extra = [(slot, text) for slot, text in components if slot not in FORM_SLOTS]
        components = [
            item if item[1] else (item[0], rng.choice(vocab.NULL_FILLERS)) for item in merged
        ]
        components = extra + components
    pieces: list[str] = []
    spans: list[tuple[int, int, str]] = []
    cursor = 0
    for slot, text in components:
        if pieces:
            pieces.append(", ")
            cursor += 2
        pieces.append(text)
        if text and text not in vocab.NULL_FILLERS:
            spans.append((cursor, cursor + len(text), slot))
        cursor += len(text)
    clean = "".join(pieces)
    return Rendered(clean_text=clean, spans=spans, text=clean)


def _fake_phone(rng: random.Random) -> str:
    """Shaped like a PH mobile number but on 0900, a prefix no network assigns, so it can't
    be anyone's number."""
    return f"0900-000-{rng.randint(0, 9999):04d}"


def _sep_replace(text: str, rng: random.Random, new: str) -> str:
    positions = [match.start() for match in re.finditer(", ", text)]
    if not positions:
        return text
    at = rng.choice(positions)
    return text[:at] + new + text[at + 2 :]


def add_surface_noise(rendered: Rendered, rng: random.Random, config: SynthConfig) -> Rendered:
    noise, text, ops = config.surface, rendered.clean_text, rendered.surface_ops

    def chance(name: str) -> bool:
        hit: bool = rng.random() < float(getattr(noise, name))
        if hit:
            ops.append(name)
        return hit

    if chance("landmark"):
        text = f"{text}, {rng.choice(vocab.LANDMARKS)}"
    if chance("pii_contact"):
        contact = f"CONTACT PERSON: {rng.choice(vocab.CONTACT_NAMES)} {_fake_phone(rng)}"
        text = f"{text} | {contact}" if rng.random() < 0.7 else f"{contact}\n{text}"
    if chance("url"):
        lat, lon = rng.uniform(5, 19), rng.uniform(117, 126)
        text = f"{text} https://maps.google.com/?q={lat:.5f},{lon:.5f}"
    if chance("feasibility_note"):
        text = f"{text} - {rng.choice(vocab.FEASIBILITY_NOTES)}"
    if chance("leading_null"):
        text = f"{rng.choice(['- ', 'N/A, ', '. '])}{text}"

    case_roll = rng.random()
    if case_roll < noise.upper:
        text, case = text.upper(), "upper"
    elif case_roll < noise.upper + noise.lower:
        text, case = text.lower(), "lower"
    else:
        text, case = text.title(), "title"
    ops.append(case)

    if chance("drop_comma"):
        text = _sep_replace(text, rng, " ")
    if chance("newline_separator"):
        text = _sep_replace(text, rng, "\n")
    if chance("underscore_separator"):
        text = text.replace(" ", "_")
    if chance("extra_spaces"):
        text = text.replace(" ", "  ", 2)
    if chance("trailing_comma"):
        text = f"{text},"
    if "Ñ" in text.upper() and chance("mojibake"):
        text = text.replace("Ñ", MOJIBAKE["Ñ"]).replace("ñ", MOJIBAKE["ñ"])
    elif re.search("[Ñ']", text, re.IGNORECASE) and chance("question_mark_loss"):
        text = re.sub("[Ññ']", "?", text)
    rendered.text = text
    return rendered
