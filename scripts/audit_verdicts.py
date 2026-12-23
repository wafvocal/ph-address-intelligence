"""The reference audit that decides which verdicts triage may call ready.

Development seed 1, 20,000 cases per suite, pooled over the three suites. Each (verdict, basis)
is scored by whether the town written after it is the true town; the agreement of the verdict's
kind with the generator's expected action is printed apart, as a guide (those labels have
known quirks: a typed name equal to PSGC's can be labeled respell). Writes
src/ph_address/data/verdict_audit.json.

    make audit-verdicts
"""

import subprocess
import sys

import pandas as pd

from ph_address.synth.expectations import ORACLE_VERSION
from ph_address.synth.generator import GENERATOR_VERSION, generate
from ph_address.triage import audit, save_audit
from ph_address.verdicts import TownChecker

SEED, N = 1, 20_000
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
checker = TownChecker()
frames = []
for suite in ("realistic", "adversarial", "shifted"):
    cases, _ = generate(N, seed=SEED, suite=suite)
    checked = checker.check_frame(cases)
    frames.append(cases[["truth_city_code", "expected_action"]].join(checked))
rows = pd.concat(frames, ignore_index=True)
table = audit(rows[["verdict", "basis", "town_code"]], rows["truth_city_code"])
print(table.round(4).to_string())
kind = rows.assign(expected=rows["expected_action"].replace({"keep_valid_psgc": "keep"}))
agree = kind.groupby(["verdict", "basis"])[["verdict", "expected"]].apply(
    lambda g: (g["verdict"] == g["expected"]).mean()
)
print("\nverdict kind agreeing with the generator's expected action (a guide only):")
print(agree.round(4).to_string())
commit = subprocess.run(
    ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
).stdout
save_audit(
    table,
    seed=SEED,
    n_per_suite=N,
    suites=3,
    generator_version=GENERATOR_VERSION,
    oracle_version=ORACLE_VERSION,
    git_commit=commit.strip(),
)
print("written src/ph_address/data/verdict_audit.json")
