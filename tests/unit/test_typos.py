"""The generator's spelling mistakes stay small, keep the first letter, and are reproducible."""

import random

from ph_address.synth.compose import typo


def _distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (left != right))
            )
        previous = current
    return previous[-1]


def test_a_typo_is_at_most_a_few_edits_and_keeps_the_first_letter() -> None:
    changed = 0
    for seed in range(500):
        for word in ("PHILIPPINES", "CAVINTI", "BUENAVISTA", "ZAMBOANGA"):
            typed = typo(word, random.Random(seed))
            assert typed[0] == word[0]
            assert _distance(word, typed) <= 4
            changed += typed != word
    assert changed > 1800


def test_short_words_are_never_misspelled() -> None:
    assert typo("LIPA", random.Random(1)) == "LIPA"


def test_typos_are_reproducible() -> None:
    assert typo("BUENAVISTA", random.Random(9)) == typo("BUENAVISTA", random.Random(9))
