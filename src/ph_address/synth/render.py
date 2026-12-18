"""Steps 3-4: render components to text (with character spans), then add surface noise.

Surface noise changes formatting only. The facts in `Written` stay true, so a correct resolver
gives the same answer with or without it, and the metamorphic tests check exactly that.
"""

from __future__ import annotations

import itertools
import random
import re
from collections.abc import Callable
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


_ALREADY_LABELED = ("BRGY", "BGY", "BARANGAY")


def render(
    written: Written, rng: random.Random, label_rate: float = 0.0, zip_join_rate: float = 0.0
) -> Rendered:
    """Join the components with ", ". With probability `label_rate` the entry was typed into a
    form template, and each admin part gets its label ("PROVINCE: ..."); spans still cover
    the value only. When the ZIP comes right before the province, `zip_join_rate` is the
    chance it's joined to it the way map apps write it ("4027 LAGUNA")."""
    components = written.components
    labeled = label_rate > 0 and rng.random() < label_rate
    placeholder = "placeholder" in written.ops  # the whole cell, never laid out as a form
    if written.style == "form_export" and not placeholder:  # fixed slots, blanks as fillers
        by_slot = dict(components)
        # the region slot is optional on forms: kept only when something is written in it
        merged = [
            (slot, by_slot.get(slot, ""))
            for slot in FORM_SLOTS
            if slot != "region" or slot in by_slot
        ]
        extra = [(s, t) for s, t in components if s not in FORM_SLOTS and s != "old_address"]
        old = [(s, t) for s, t in components if s == "old_address"]  # always last
        components = [
            item if item[1] else (item[0], rng.choice(vocab.NULL_FILLERS)) for item in merged
        ]
        components = extra + components + old
    # a form keeps every slot, so only parts with a real value count as adjacent
    slots = [slot if text and text not in vocab.NULL_FILLERS else "" for slot, text in components]
    eligible = any(a == "zip" and b == "province" for a, b in itertools.pairwise(slots))
    # map-app style never meets a labeled form template ("2428 PROVINCE: ...")
    zip_joined = eligible and not labeled and zip_join_rate > 0 and rng.random() < zip_join_rate
    pieces: list[str] = []
    spans: list[tuple[int, int, str]] = []
    ops: list[str] = []
    cursor = 0
    previous: str | None = None
    for slot, text in components:
        if pieces:
            separator = " " if zip_joined and (previous, slot) == ("zip", "province") else ", "
            pieces.append(separator)
            cursor += len(separator)
        previous = slot
        has_value = bool(text) and text not in vocab.NULL_FILLERS
        already = slot == "barangay" and text.startswith(_ALREADY_LABELED)
        if labeled and has_value and slot in vocab.FORM_LABELS and not already:
            label = f"{rng.choice(vocab.FORM_LABELS[slot])} "
            pieces.append(label)
            cursor += len(label)
            if slot == "barangay":
                written.barangay_labeled = True  # "BRGY: ..." says what the part is
            if "form_labels" not in ops:
                ops.append("form_labels")
        pieces.append(text)
        if has_value and slot != "placeholder":
            spans.append((cursor, cursor + len(text), slot))
        cursor += len(text)
    clean = "".join(pieces)
    if zip_joined:
        ops.append("zip_joined")
    return Rendered(clean_text=clean, spans=spans, text=clean, surface_ops=ops)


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

    def apply(name: str, change: Callable[[str], str]) -> None:
        """Draw the operator; tag it only if it actually changed the text."""
        nonlocal text
        if rng.random() < float(getattr(noise, name)):
            changed = change(text)
            if changed != text:
                ops.append(name)
                text = changed

    def glue(value: str) -> str:
        if rng.random() < 0.5:
            return value.replace(", ", ",")
        # only a dotted label glues on ("BRGY.SAN JOSE"); "BARANGAY 76" is part of a name
        return re.sub(r"\b(BRGY\.|BGY\.)\s+", r"\1", value, flags=re.IGNORECASE)

    apply("glued_words", glue)
    apply("drop_comma", lambda value: _sep_replace(value, rng, " "))
    apply("newline_separator", lambda value: _sep_replace(value, rng, "\n"))
    apply("underscore_separator", lambda value: value.replace(" ", "_"))
    apply("extra_spaces", lambda value: value.replace(" ", "  ", 2))
    if chance("trailing_comma"):
        text = f"{text},"
    if "Ñ" in text.upper() and chance("mojibake"):
        text = text.replace("Ñ", MOJIBAKE["Ñ"]).replace("ñ", MOJIBAKE["ñ"])
    elif re.search("[Ñ']", text, re.IGNORECASE) and chance("question_mark_loss"):
        text = re.sub("[Ññ']", "?", text)
    elif "Ñ" in text.upper() and chance("replacement_char"):
        text = text.replace("Ñ", "\ufffd").replace("ñ", "\ufffd")
    rendered.text = text
    return rendered
