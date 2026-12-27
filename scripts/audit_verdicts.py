"""The reference audit that decides which verdicts triage may call ready.

Development seed 1, 20,000 cases per suite, pooled over the three suites. The typed town,
barangay and province of each case are checked (`verdicts.RecordChecker`), and each (part,
verdict, basis) is scored by whether the value written after it is the true one. The agreement
of the town verdict's kind with the generator's expected action is printed apart, as a guide
(those labels have known quirks: a typed name equal to PSGC's can be labeled respell). Writes
src/ph_address/data/verdict_audit.json.

    make audit-verdicts
"""

import subprocess
import sys

import pandas as pd

from ph_address.synth.expectations import ORACLE_VERSION
from ph_address.synth.generator import GENERATOR_VERSION, generate
from ph_address.triage import audit_parts, save_audit
from ph_address.verdicts import RecordChecker

SEED, N = 1, 20_000
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
checker = RecordChecker()
TRUTH = ["truth_city_code", "truth_barangay_code", "truth_province", "expected_action"]
frames = []
for suite in ("realistic", "adversarial", "shifted"):
    cases, _ = generate(N, seed=SEED, suite=suite)
    checked = checker.check_frame(
        cases, town="staff_town", barangay="staff_barangay", province="staff_province"
    )
    frames.append(cases[TRUTH].join(checked))
rows = pd.concat(frames, ignore_index=True)
table = audit_parts(
    rows,
    {
        "town": rows["truth_city_code"],
        "barangay": rows["truth_barangay_code"],
        "province": rows["truth_province"],
    },
)
print(table.round(4).to_string())
kind = rows.assign(expected=rows["expected_action"].replace({"keep_valid_psgc": "keep"}))
agree = kind.groupby(["town verdict", "town basis"])[["town verdict", "expected"]].apply(
    lambda g: (g["town verdict"] == g["expected"]).mean()
)
print("\ntown verdict kind agreeing with the generator's expected action (a guide only):")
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
