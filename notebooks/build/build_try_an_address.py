"""Build and run notebooks/02_try_an_address.ipynb.

uv run python notebooks/build/build_try_an_address.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent.parent  # notebooks/
OUT = HERE / "02_try_an_address.ipynb"


def md(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(text.strip())


def code(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(text.strip())


cells = [
    md("""
# Try an address

Type a Philippine address and see how R1 reads it: each part, what it resolves to in PSGC
(the official list of regions, provinces, towns and barangays), its PSGC code, and how it was
settled. Run the cells from the top. On your own computer nothing is sent anywhere; in Colab
it runs on Google's servers.

[Open in Colab](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/02_try_an_address.ipynb)
to try it without installing anything. To check a whole file of addresses, use
[01_check_your_dataset.ipynb](01_check_your_dataset.ipynb).
"""),
    code("""
import sys

if "google.colab" in sys.modules:  # in Colab: install the package first (about a minute)
    !pip install -q git+https://github.com/wafvocal/ph-address-intelligence
"""),
    code("""
import pandas as pd

from ph_address.explain import look_up, look_up_many
from ph_address.reference.gazetteer import load_gazetteer

pd.set_option("display.max_colwidth", 120)
print("PSGC edition:", load_gazetteer().edition)
"""),
    md("""
## Your address

Replace the text between the quotes and run the cell.
"""),
    code("""
ADDRESS = "Purok 2, Brgy. Cristo Rey, Capas, Tarlac 2315"

look_up(ADDRESS)
"""),
    md("""
**Reading the table.** *read as* is how the parser first split the text; *resolved to* is R1's
answer, blank when the text doesn't leave one place; *how* says what settled it or why it was
left blank.
"""),
    md("""
## Some harder ones

A lone town name goes to the review column; a barangay of Manila resolves to the
City of Manila (`look_up` also names its district); a barangay name shared by many towns
settles nothing.
"""),
    code("""
look_up_many(
    [
        "Lot 4, Mabini St, San Pedro",
        "Blk 3 Lot 7, Brgy 123, Tondo, Manila",
        "Zone 4, Poblacion, Cebu",
        "Unit 5B, 123 Rizal St., Brgy. San Antonio, Quezon City 1105",
        "Sitio Ilaya, Brgy. Bagong Silang, Calamba, Laguna",
    ]
)
"""),
    md("""
"123 Rizal St, Capas" names a town and nothing backs it, so by default it goes to review. To
fill such a name anyway (for a source known to end with its town), pass `cautious=False`. A name
that is also a common barangay, like San Pedro, stays blank either way.
"""),
    code("""
look_up("123 Rizal St, Capas", cautious=False)
"""),
    md("""
## Choose the settings

The defaults of R1's two switches suit most data, and you change one when you know something
about your source that R1 can't see. Set them in the next cell and run the cells below it: one
shows what changes for a few addresses, the others what each setting did on 60,000 synthetic
addresses with known answers.
"""),
    code("""
from ph_address.explain import SWITCHES, compare_switches, switch_effects, zip_break_even

CAUTIOUS = True  # default True
STRICT_ZIP = False  # default False

for name, what in SWITCHES.items():
    print(f"{name}: {what}\\n")
"""),
    md("""
**What changes for these addresses.** Add your own to the list. *changed* marks a town that is
different from the default's answer; a town moved to *for review* is blank in the output and
waits for a person.
"""),
    code("""
compare_switches(
    [
        ADDRESS,
        "123 Rizal St, Capas",
        "Blk 2 Lot 9, Mabini St, 3320",
        "Purok 1, San Juan, 2309",
    ],
    cautious=CAUTIOUS,
    strict_zip=STRICT_ZIP,
)
"""),
    md("""
At the default settings nothing changes, by definition. Here are the same addresses with both
switches flipped: the lone "Capas" is filled, and the ZIP-only Roxas waits for review.
"""),
    code("""
compare_switches(
    [ADDRESS, "123 Rizal St, Capas", "Blk 2 Lot 9, Mabini St, 3320"],
    cautious=False,
    strict_zip=True,
)
"""),
    md("""
**What each setting did on synthetic addresses** (seed 3, 20,000 per suite). *Realistic* imitates
business listings; *adversarial* leaves out the province on half the cases to make ambiguity;
*shifted* doubles the noise. The cost counts a wrong town as 49 blanks, because a reviewer fixes
a blank in about two minutes and nobody catches a wrong town until a visit fails. A lower cost is
better.
"""),
    code("""
switch_effects()
"""),
    md("""
**Why permissive isn't the default when it costs less here.** The synthetic generator rarely
writes the case cautious mode exists for: an entry that ends at a barangay sharing a town's
name. Real labels have it. Of the 26 towns cautious mode held back in gold kit 2 (real business
addresses, checked by hand), 5 were wrong, about 19%; filling such towns pays only when fewer
than 2% are wrong. So keep `CAUTIOUS = True` unless every entry in your data ends with its town.
"""),
    md("""
**When the strict ZIP rule pays.** The answer depends on how often a ZIP in your data belongs to
another town, which R1 can't see. The table raises that share in the synthetic data and compares
the cost with the rule off and on.
"""),
    code("""
zip_break_even()
"""),
    md("""
**Reading it.** The rule adds about 40 to 110 blanks per 20,000 addresses. It lowers the total
cost when it prevents one to three wrong towns, which occurs when **1.3% to 3% of your ZIPs**
belong to another town. On real PhilHealth entries 1.3% did (3 of 228; 95% interval 0.4% to
3.8%). At that rate the rule adds more cost than it removes, so it is off by default.
Turn it on if your source is known for careless ZIPs: copied from a template, typed from memory,
or filled in by the customer. The differences in wrong towns are small counts (0 to 24 on
development seed 3, generator 17), so take the break-even as a range.
"""),
    md("""
## Limits to know

- **No district.** PSGC has regions, provinces, towns and cities, and barangays. Legislative
  districts aren't part of it, and the districts of cities other than Manila aren't official
  units, so there is nothing official to resolve them to. Manila's districts (Tondo, Sampaloc
  and the rest) are in PSGC, so for a Manila barangay the table names the district PSGC files it
  under. Adding districts would take an official list that maps barangays to districts.
- **Metro Manila has no province.** A blank province there is the right answer.
- **Blanks are deliberate.** R1 fills a part only when the text leaves one place. A lone town
  name with nothing to back it (no province, ZIP, barangay of that town, or "City") goes to
  review, because real entries often end at a barangay that shares a town's name.
- **The barangay is looked up only inside the resolved town.** A numbered barangay ("Brgy 2")
  plays no part in choosing the town, and spelling slips of up to two letters are corrected.
- **House, street and building are split off unchecked.** There are no coordinates.
- **ZIPs are the weakest evidence.** A ZIP alone fills a town only for the 1,313 of 1,783
  PHLPost ZIPs matched by their own name, and a written ZIP is sometimes a neighboring town's.
- **How often it's wrong.** On held-out synthetic addresses, 0.07% to 0.19% of the towns R1
  fills are wrong (v1.3.1 hold-out, seed 7, 50,000 synthetic addresses per suite). On 200
  hand-checked real business addresses, 5 of the 116 towns it filled were wrong, and the 95%
  upper bound is 5.1%. Addresses people type for themselves are
  messier than business listings, so expect more blanks and more errors on them.
- **The reference is pinned** to the PSGC edition printed above; towns or barangays created or
  renamed after it are unknown.

More in the [README](../README.md) and the [technical report](../main.ipynb).
"""),
]

notebook = nbf.v4.new_notebook(cells=cells)
notebook.metadata["kernelspec"] = {
    "name": "python3",
    "display_name": "Python 3",
    "language": "python",
}
NotebookClient(notebook, timeout=600, kernel_name="python3").execute(cwd=str(HERE))
nbf.write(notebook, OUT)
print(f"wrote {OUT}")
