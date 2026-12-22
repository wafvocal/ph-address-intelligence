"""Orchestration: n cases -> a DataFrame plus a manifest that makes the run reproducible.

Every case has its own random stream, seeded from (seed, suite, index), so no case depends
on the ones before it. A run of 10 and a run of 10,000 start with the same 10 cases, and the
work can be split across processes.
"""

from __future__ import annotations

import bisect
import json
import random
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address import __version__
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.reference.homonyms import load_homonym_index
from ph_address.reference.zips import load_zip_index
from ph_address.synth import vocab
from ph_address.synth.compose import Written, compose
from ph_address.synth.config import Suite, SynthConfig
from ph_address.synth.expectations import ORACLE_VERSION, Expectation, Oracle
from ph_address.synth.render import Rendered, add_surface_noise, render
from ph_address.synth.sampler import GoldSampler, Truth
from ph_address.synth.staff import StaffSimulator, StaffValues

GENERATOR_VERSION = "15"  # bump when the same seed would produce different cases


def _code_state() -> dict[str, Any]:
    """The git commit the data was generated from, and whether the tree had local changes.

    Only this project's own checkout counts: an installed package sits inside some other
    folder, which may be another repository. On CI the commit comes from GITHUB_SHA.
    """
    import os
    import subprocess

    if os.environ.get("GITHUB_SHA"):
        return {"git_commit": os.environ["GITHUB_SHA"], "git_dirty": False}
    root = Path(__file__).resolve().parents[3]
    if not (root / "src" / "ph_address" / "__init__.py").exists():
        return {"git_commit": None, "git_dirty": None}
    try:
        toplevel = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout.strip()
        if Path(toplevel).resolve() != root:
            return {"git_commit": None, "git_dirty": None}
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {"git_commit": None, "git_dirty": None}
    return {"git_commit": commit, "git_dirty": bool(status.strip())}


OLD_ADDRESS_ATTEMPTS = 5
WRONG_ZIP_REACH = 5  # a wrong ZIP is one of the five on either side of the true one
Built = tuple[Truth, Written, Rendered, Expectation, StaffValues]  # every stage of one case


def case_rng(seed: int, suite: str, index: int, stage: str = "") -> random.Random:
    """The random stream of one stage of one case. Each stage has its own stream, so changing
    the noise in one stage (a sweep, say) leaves the draws of the others as they were."""
    key = f"{GENERATOR_VERSION}:{seed}:{suite}:{index}"
    return random.Random(f"{key}:{stage}" if stage else key)


class Generator:
    """Holds the loaded reference data; `case(index)` builds one case from its own seed."""

    def __init__(
        self, seed: int = 1, suite: Suite = "realistic", config: SynthConfig | None = None
    ) -> None:
        self.seed, self.suite = seed, suite
        self.config = config or SynthConfig()
        if suite == "shifted":
            self.config = self.config.shifted()
        self.gaz, self.zips, homonyms = load_gazetteer(), load_zip_index(), load_homonym_index()
        self.sampler = GoldSampler(self.gaz, self.zips, homonyms, self.config, suite)
        self.oracle = Oracle(self.gaz, self.zips, self.sampler.manila_code)
        self.staff = StaffSimulator(self.gaz, self.config.staff.weights)
        self.risky_towns, self.risky_bgys = homonyms.risky_towns(), homonyms.risky_barangays()
        self.sorted_zips = sorted(self.zips.towns_by_zip)

    def case(self, index: int) -> dict[str, Any]:
        return self._row(index, self.build(index))

    def build(self, index: int) -> Built:
        """Every stage of one case, before it's flattened into a row (tests read `Written`)."""

        def stream(stage: str = "") -> random.Random:
            return case_rng(self.seed, self.suite, index, stage)

        rng = stream()  # the true place first, then what gets written
        truth = self.sampler.sample(rng)
        written = compose(truth, rng, self.config, self.suite, self.oracle.is_place)
        self._old_address(truth, written, stream("old_address"))
        self._wrong_zip(truth, written, stream("wrong_zip"))
        surface = stream("surface")
        rendered = render(
            written, surface, self.config.surface.form_labels, self.config.surface.zip_joined
        )
        rendered = add_surface_noise(rendered, surface, self.config)
        expect = self.oracle.expect(truth, written)
        no_address = "placeholder" in written.ops
        staff = self.staff.simulate(truth, expect, stream("staff"), no_address)
        return truth, written, rendered, expect, staff

    def _row(self, index: int, built: Built) -> dict[str, Any]:
        truth, written, rendered, expect, staff = built
        return {
            "case_id": f"{self.suite[:3]}-{self.seed}-{index:06d}",
            "suite": self.suite,
            "text": rendered.text,
            "clean_text": rendered.clean_text,
            "spans": json.dumps(rendered.spans),
            "style": written.style,
            "profile": truth.profile,
            "content_noise": "|".join(written.ops),
            "surface_noise": "|".join(rendered.surface_ops),
            "truth_region": truth.region,
            "truth_province": truth.province,
            "truth_town_code": truth.town.code,
            "truth_town": truth.town.name,
            "truth_city_code": truth.city_code,
            "truth_barangay_code": truth.barangay.code,
            "truth_barangay": truth.barangay.name,
            "truth_zip": truth.zip_code,
            "expect_town": expect.town,
            "expect_barangay": expect.barangay,
            "expect_province": expect.province,
            "town_candidates": expect.town_candidates,
            "risky_town": truth.town.code in self.risky_towns,
            "risky_barangay": truth.barangay.code in self.risky_bgys,
            "staff_region": staff.region,
            "staff_province": staff.province,
            "staff_town": staff.town,
            "staff_town_code": staff.town_code,
            "staff_barangay": staff.barangay,
            "staff_error": staff.error,
            "expected_action": staff.expected_action,
        }

    def _wrong_zip(self, truth: Truth, written: Written, rng: random.Random) -> None:
        """Replace a written ZIP with a nearby one of another town, as a stale or misremembered
        ZIP would be. The labels read the written ZIP, so a ZIP-only fill can now be wrong."""
        if not written.zip_code or rng.random() >= self.config.content.wrong_zip:
            return
        at = bisect.bisect_left(self.sorted_zips, written.zip_code)
        nearby = [
            code
            for code in self.sorted_zips[max(at - WRONG_ZIP_REACH, 0) : at + WRONG_ZIP_REACH + 1]
            if self.oracle.city(self.gaz.towns[self.zips.towns_by_zip[code]]) != truth.city_code
        ]
        if not nearby:
            return
        wrong = rng.choice(nearby)
        written.zip_code = wrong
        written.components = [
            (slot, wrong if slot == "zip" else text) for slot, text in written.components
        ]
        written.ops.append("wrong_zip")

    def _old_address(self, truth: Truth, written: Written, rng: random.Random) -> None:
        """Leave a labeled previous address, another real place, in the same cell. The label
        tells a careful reader it's old, so the expectations don't change."""
        if rng.random() >= self.config.content.old_address or "placeholder" in written.ops:
            return
        for _ in range(OLD_ADDRESS_ATTEMPTS):  # a different town, not just a different code
            other = self.sampler.sample(rng).town
            if other.base != truth.town.base:
                break
        else:
            return
        place = other.base.upper() + (f", {other.province.upper()}" if other.province else "")
        written.ops.append("old_address")
        form = rng.choice(vocab.OLD_ADDRESS_FORMS)
        written.components.append(("old_address", form.format(a=place)))

    def manifest(self, cases: pd.DataFrame) -> dict[str, Any]:
        return {
            "generator_version": GENERATOR_VERSION,
            "oracle_version": ORACLE_VERSION,
            "package_version": __version__,
            **_code_state(),
            "psgc_edition": self.gaz.edition,
            "psgc_data_date": self.gaz.data_date,
            "suite": self.suite,
            "seed": self.seed,
            "n": len(cases),
            "config_fingerprint": self.config.fingerprint(),
            # the settings actually used, after any noise scale and the shifted suite's changes,
            # so a run can be rebuilt from its manifest alone
            "config": self.config.model_dump(),
            "zip_index": {"entries": self.zips.entries, "unmatched": self.zips.unmatched},
            "counts": {
                column: dict(Counter(cases[column]))
                for column in (
                    "style",
                    "profile",
                    "expect_town",
                    "expect_barangay",
                    "expect_province",
                    "staff_error",
                )
            }
            if len(cases)
            else {},
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }


def generate(
    n: int, seed: int = 1, suite: Suite = "realistic", config: SynthConfig | None = None
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Generate `n` cases. Returns (cases, manifest)."""
    generator = Generator(seed, suite, config)
    cases = pd.DataFrame([generator.case(index) for index in range(n)])
    return cases, generator.manifest(cases)


def save(cases: pd.DataFrame, manifest: dict[str, Any], out_dir: str | Path) -> Path:
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    cases.to_parquet(folder / "cases.parquet", index=False)
    (folder / "manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str), encoding="utf-8"
    )
    return folder
