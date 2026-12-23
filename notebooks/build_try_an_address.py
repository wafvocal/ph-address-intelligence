"""Build and run notebooks/try_an_address.ipynb.

uv run python notebooks/build_try_an_address.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent
OUT = HERE / "try_an_address.ipynb"


def md(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(text.strip())


def code(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(text.strip())


cells = [
    md("""
# Try an address

Type a Philippine address and see how R1 reads it: each part, what it resolves to in PSGC
(the official list of regions, provinces, towns and barangays), its PSGC code, and how it was
settled. Run the cells from the top. Everything runs on this machine; nothing is sent anywhere.

[Open in Colab](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/try_an_address.ipynb)
to try it without installing anything.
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

A lone town name is held for review instead of filled; a barangay of Manila resolves to the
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
  never chooses the town, and spelling slips of up to two letters are corrected.
- **House, street and building are split off, not checked.** There are no coordinates.
- **ZIPs are the weakest evidence.** A ZIP alone fills a town only for the 1,316 of 1,783
  PHLPost ZIPs matched by their own name, and a written ZIP is sometimes a neighboring town's.
- **How often it's wrong.** On held-out synthetic addresses, 0.08% to 0.23% of the towns R1
  fills are wrong (v1.0.0). On 200 hand-checked real business addresses, 5 of the 116 towns it
  filled were wrong, and the 95% upper bound is 5.1%. Addresses people type for themselves are
  messier than business listings, so expect more blanks and more errors on them.
- **The reference is pinned** to the PSGC edition printed above; towns or barangays created or
  renamed after it are unknown.

More in the [README](../README.md) and [docs/WRITEUP.md](../docs/WRITEUP.md).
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
