"""The real-world entry errors: each operator does what it says and labels follow the text."""

from __future__ import annotations

import json
from typing import Any

import pytest

from ph_address.synth import vocab
from ph_address.synth.config import SynthConfig
from ph_address.synth.generator import Generator

pytestmark = pytest.mark.slow


def forced(**groups: dict[str, Any]) -> SynthConfig:
    """The default configuration with some rates overridden, e.g. content={"placeholder": 1}."""
    base = SynthConfig().model_dump()
    for group, values in groups.items():
        base[group].update(values)
    return SynthConfig.model_validate(base)


def cases(config: SynthConfig, n: int = 60) -> list[dict[str, Any]]:
    generator = Generator(seed=3, config=config)
    return [generator.case(index) for index in range(n)]


def test_a_placeholder_entry_says_nothing_so_every_field_abstains() -> None:
    for case in cases(forced(content={"placeholder": 1.0})):
        assert case["clean_text"] in vocab.PLACEHOLDERS
        assert json.loads(case["spans"]) == []
        assert (case["expect_town"], case["expect_barangay"], case["expect_province"]) == (
            "abstain",
            "abstain",
            "abstain",
        )


def test_form_labels_come_before_the_parts_and_stay_out_of_the_spans() -> None:
    labels = {label for options in vocab.FORM_LABELS.values() for label in options}
    labeled = 0
    for case in cases(forced(surface={"form_labels": 1.0})):
        clean = case["clean_text"]
        tagged = "form_labels" in case["surface_noise"]
        # tagged exactly when a label was written
        assert tagged == any(label in clean for label in labels)
        labeled += tagged
        for start, end, slot in json.loads(case["spans"]):
            if slot != "old_address":  # its own label is part of the distractor
                assert ":" not in clean[start:end]
    assert labeled > 40


def test_form_labels_change_the_labels_only_by_naming_the_barangay() -> None:
    """A form label is formatting, except that "BRGY: BAGUIO" tells a reader the part is a
    barangay, not Baguio City; only cases where it did that may change labels."""
    fields = ("expect_town", "expect_barangay", "expect_province")
    plain = Generator(seed=3, config=forced(surface={"form_labels": 0.0}))
    labeled = Generator(seed=3, config=forced(surface={"form_labels": 1.0}))
    compared = 0
    for index in range(60):
        before, after = plain.build(index), labeled.build(index)
        if before[1].barangay_labeled != after[1].barangay_labeled:
            continue  # the label told the reader which part is the barangay
        assert [getattr(before[3], f.removeprefix("expect_")) for f in fields] == [
            getattr(after[3], f.removeprefix("expect_")) for f in fields
        ]
        compared += 1
    assert compared > 20


def test_glued_words_and_a_repeated_town_never_change_the_labels() -> None:
    fields = ("expect_town", "expect_barangay", "expect_province")
    plain = cases(forced(content={"repeated_part": 0.0}, surface={"glued_words": 0.0}))
    noisy = cases(forced(content={"repeated_part": 1.0}, surface={"glued_words": 1.0}))
    assert [[c[f] for f in fields] for c in plain] == [[c[f] for f in fields] for c in noisy]
    assert any("glued_words" in case["surface_noise"] for case in noisy)


def test_a_short_form_is_read_as_its_city() -> None:
    config = forced(content={"town_short_form": 1.0, "typo_town": 0.0, "drop_town": 0.0})
    generator = Generator(seed=5, config=config)
    found = [generator.case(index) for index in range(4000)]
    short = [case for case in found if "town_short_form" in case["content_noise"]]
    assert short, "Quezon City is common enough to appear"
    # nothing else about the place is lost, so the town is settled
    plain = [c for c in short if c["content_noise"] == "town_short_form"]
    assert plain
    assert all(case["expect_town"] == "fill" for case in plain)


def test_measured_rates_match_the_configured_ones() -> None:
    """For operators that apply to every case, the share of cases that got the operator must
    match its configured rate within four standard errors."""
    config = SynthConfig()
    generator = Generator(seed=4, config=config)
    found = [generator.case(index) for index in range(4000)]
    checked = {
        "content_noise": ["placeholder", "drop_town"],
        "surface_noise": ["landmark", "leading_null"],
    }
    group = {"content_noise": config.content, "surface_noise": config.surface}
    for column, operators in checked.items():
        for operator in operators:
            rate = float(getattr(group[column], operator))
            share = sum(operator in case[column].split("|") for case in found) / len(found)
            bound = 4 * (rate * (1 - rate) / len(found)) ** 0.5 + 0.002
            assert abs(share - rate) <= bound, (operator, share, rate)


def test_an_old_address_is_a_labeled_distractor_that_never_changes_the_labels() -> None:
    fields = ("expect_town", "expect_barangay", "expect_province")
    plain = cases(forced(content={"old_address": 0.0}))
    noisy = cases(forced(content={"old_address": 1.0}))
    assert [[c[f] for f in fields] for c in plain] == [[c[f] for f in fields] for c in noisy]
    for case in noisy:
        if "placeholder" in case["content_noise"]:
            continue
        slots = [slot for _start, _end, slot in json.loads(case["spans"])]
        assert "old_address" in slots
        assert any(word in case["clean_text"] for word in ("OLD", "PREV", "FORMERLY"))


def test_a_zip_joined_to_the_province_never_changes_the_labels() -> None:
    fields = ("expect_town", "expect_barangay", "expect_province")
    plain = cases(forced(surface={"zip_joined": 0.0}))
    joined = cases(forced(surface={"zip_joined": 1.0}))
    assert [[c[f] for f in fields] for c in plain] == [[c[f] for f in fields] for c in joined]
    assert any("zip_joined" in case["surface_noise"] for case in joined)


def test_a_joined_zip_is_the_written_zip_right_before_the_province() -> None:
    joined = [
        case
        for case in cases(forced(surface={"zip_joined": 1.0}), n=400)
        if "zip_joined" in case["surface_noise"]
    ]
    assert joined
    for case in joined:
        spans = {slot: (start, end) for start, end, slot in json.loads(case["spans"])}
        zip_start, zip_end = spans["zip"]
        if "wrong_zip" not in case["content_noise"]:  # else a nearby town's ZIP
            assert case["clean_text"][zip_start:zip_end] == case["truth_zip"]
        assert case["clean_text"][zip_end : spans["province"][0]] == " "


def test_rows_with_no_address_always_go_to_review() -> None:
    for case in cases(forced(content={"placeholder": 1.0})):
        assert case["expected_action"] == "flag"


def test_changing_the_surface_noise_leaves_the_other_stages_paired() -> None:
    quiet = cases(SynthConfig().scaled(0.5), n=200)
    loud = cases(SynthConfig().scaled(2), n=200)
    for a, b in zip(quiet, loud, strict=True):
        assert a["truth_barangay_code"] == b["truth_barangay_code"]
        assert a["style"] == b["style"]
        assert (a["staff_error"], a["staff_town"]) == (b["staff_error"], b["staff_town"])


def _letters(text: str) -> str:
    return "".join(char for char in text.upper() if char.isalnum())


def test_every_written_fact_can_still_be_read_in_the_final_text() -> None:
    """The formatting operators must leave what was written readable. Unlike comparing labels,
    this reads the text itself, so an operator that damaged the address would fail it."""
    noisy = (
        "drop_comma",
        "extra_spaces",
        "newline_separator",
        "underscore_separator",
        "trailing_comma",
        "leading_null",
        "landmark",
        "pii_contact",
        "url",
        "feasibility_note",
        "form_labels",
        "glued_words",
        "zip_joined",
    )
    surface = dict.fromkeys(noisy, 0.5)
    # mojibake and a lost Ñ damage letters on purpose; they're checked by their own tests
    surface.update(mojibake=0.0, question_mark_loss=0.0, replacement_char=0.0)
    config = forced(content={"repeated_part": 0.5, "old_address": 0.5}, surface=surface)
    generator = Generator(seed=6, config=config)
    for index in range(1500):
        _truth, written, rendered, _expect, _staff = generator.build(index)
        text = _letters(rendered.text)
        facts = [written.province, written.zip_code]
        facts += [written.town_text] if written.town_status != "none" else []
        facts += [written.barangay_text] if written.barangay_status != "none" else []
        for fact in filter(None, facts):
            assert _letters(fact) in text, (index, fact, rendered.text)


def test_conditional_operators_fire_at_their_rate_among_eligible_cases() -> None:
    from scipy.stats import binomtest

    config = SynthConfig()
    generator = Generator(seed=8, config=config)
    built = [generator.build(index) for index in range(6000)]
    checks = {
        "repeated_part": (
            config.content.repeated_part,
            lambda w: w.town_status != "none" and w.style != "form_export",
        ),
        "old_address": (config.content.old_address, lambda w: "placeholder" not in w.ops),
    }
    for operator, (rate, eligible) in checks.items():
        pool = [written for _t, written, *_ in built if eligible(written)]
        hits = sum(operator in written.ops for written in pool)
        # two operators, so each gets half of a 0.001 false-alarm budget
        assert binomtest(hits, len(pool), rate).pvalue > 0.0005, (operator, hits, len(pool))
