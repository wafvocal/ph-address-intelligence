"""Build and run notebooks/01_check_your_dataset.ipynb (on the synthetic sample file).

uv run python notebooks/build/build_check_your_dataset.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent.parent  # notebooks/
OUT = HERE / "01_check_your_dataset.ipynb"


def md(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(text.strip())


def code(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(text.strip())


cells = [
    md("""
# Check your dataset

[Open in Colab](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/01_check_your_dataset.ipynb)

Point this notebook at a file of Philippine addresses and it tells you what is in it, what R1
makes of it, which settings suit it, and what to do next. It ends with files to review and a
small sample to check by hand, which is the only way to learn how often R1 is wrong on *your*
data.

When the notebook runs on your own computer, your file stays there; in Colab it is uploaded to
Google's servers, so use Colab only for files you are allowed to share. It starts on
`sample_addresses.csv`, 1,500 made-up addresses from the project's generator laid out like a
typical export (most rows keep the town in a separate column). Replace the path to use your own.

To try one address at a time, or to see what each setting did on 60,000 synthetic addresses
with known answers, open [02_try_an_address.ipynb](02_try_an_address.ipynb).
"""),
    code("""
import sys

if "google.colab" in sys.modules:  # in Colab: install the package and fetch the sample file
    !pip install -q git+https://github.com/wafvocal/ph-address-intelligence
    !wget -q https://raw.githubusercontent.com/wafvocal/ph-address-intelligence/main/notebooks/sample_addresses.csv
"""),
    code("""
import pandas as pd
from IPython.display import Markdown, display

from ph_address import dataset

pd.set_option("display.max_colwidth", 90)
"""),
    md("""
## 1. Your file

CSV, TSV, Excel (`.xlsx`), Parquet, JSON, JSON Lines, or plain text with one address per line.
For Excel, `SHEET` picks the sheet (the first if `None`). In Colab, upload the file with the
folder icon on the left, then put its name here.

The table lists the columns, best address candidate first, with what each looks like: a
column of town, province or ZIP values can be added to the address in step 2.
"""),
    code("""
PATH = "sample_addresses.csv"
SHEET = None

columns, notes = dataset.preview(PATH, sheet=SHEET)
for note in notes:
    print("note:", note)
columns
"""),
    md("""
## 2. Choose the columns

`ADDRESS_COLUMN` is the free-text address. `JOIN` lists columns to add after it, in order, the
way the address would be written: a separate town column, then province, then ZIP. Start
without a join; step 6 measures what joining would add.
"""),
    code("""
ADDRESS_COLUMN = "address"
JOIN = []

data = dataset.load(PATH, ADDRESS_COLUMN, join=JOIN, sheet=SHEET)
print(f"{len(data.rows):,} rows to read; {len(data.quarantine):,} set aside (not an address)")
for warning in data.warnings:
    print("warning:", warning)
data.rows[["row_number", "text"]].head()
"""),
    md("""
## 3. What's in your data

The share of rows that write each part of an address, or carry something that isn't one, with
a 95% interval. It explains most of what R1 can and can't do with the file before it runs.
"""),
    code("""
dataset.profile(data)
"""),
    md("""
## 4. What R1 makes of it

Each distinct text is resolved once, at about 750 rows a second on a recent laptop. *Filled*
rows have a town; *for review* rows have a suggested town that nothing in the text backs;
*blank* rows leave no single town.
"""),
    code("""
CAUTIOUS = True  # default True: see step 5
STRICT_ZIP = False  # default False: see step 5

results = dataset.run(data, cautious=CAUTIOUS, strict_zip=STRICT_ZIP)
dataset.outcomes(results)
"""),
    md("""
**Why rows have no town.** Most blanks are deliberate: the text doesn't settle one place. A
large *isn't a PSGC town* or *no town written* share usually means the town lives in another
column (step 2).
"""),
    code("""
dataset.reasons(results)
"""),
    code("""
dataset.blanks(results, n=8)
"""),
    md("""
**Where the filled towns are.** A quick check that they look like the places your data covers.
A region you don't serve is worth a look.
"""),
    code("""
dataset.by_region(results).head(10)
"""),
    md("""
## 5. Choose the settings

R1 has two switches, each for something about your source that R1 can't see:

- **`cautious`** (on by default) holds back a lone town name with nothing to back it, because
  real entries often end at a barangay that shares a town's name. Turn it off only if every
  entry in your file ends with its town.
- **`strict_zip`** (off by default) stops a ZIP from filling a town on its own. It lowers the
  cost once the share of your ZIPs that belong to another town passes a break-even between
  1.3% and 3%.

The first table shows what each setting changes on your rows (up to 5,000, drawn at random).
It shows *what* changes; the spot-check in step 8 says whether each change is right.
"""),
    code("""
effects = dataset.switch_effects(data)
print(f"rows compared: {effects.attrs['rows compared']:,}")
effects
"""),
    md("""
**How often your ZIPs disagree with the town.** Only rows whose town is written and whose ZIP
R1 knows can be checked, and a disagreement may come from a wrong town as well as a wrong ZIP, so
treat it as a rough guide to your wrong-ZIP rate.
"""),
    code("""
zips = dataset.zip_check(results)
print(f"checked {zips.checked:,} rows; the ZIP is another town's in {zips.disagree:,}")
print(f"share: {zips.share}")
for example in zips.examples:
    print("  e.g.", example)
"""),
    md("""
## 6. What's next

Advice for this file, most useful first, each point tied to a number above. Change the cells in
steps 2 and 4 and run again to see it update.
"""),
    code("""
display(Markdown("\\n".join(f"- {line}" for line in dataset.advice(data, results))))
"""),
    md("""
**Taking the first piece of advice.** The sample keeps the town in its own column for most
rows, so join it and run again. With your own file, do this only for columns you trust.
"""),
    code("""
JOIN = ["city_municipality", "province"]

data = dataset.load(PATH, ADDRESS_COLUMN, join=JOIN, sheet=SHEET)
results = dataset.run(data, cautious=CAUTIOUS, strict_zip=STRICT_ZIP)
dataset.outcomes(results)
"""),
    code("""
display(Markdown("\\n".join(f"- {line}" for line in dataset.advice(data, results))))
"""),
    md("""
## 7. Export

Writes four CSV files (UTF-8, which Excel opens with Ñ intact) to `RESULTS`:

- `results.csv`: every row, with the street line, barangay, town, province, region, PSGC codes,
  evidence and row checks;
- `review.csv`: the rows for review, most repeated texts first, so one decision settles many,
  with a column for the confirmed town;
- `spot_check.csv`: 50 filled rows drawn at random, to mark right or wrong (step 8);
- `quarantine.csv`: the rows set aside, with the reason.

The exports keep the original address. If it holds names or phone numbers, treat the files as
personal data.
"""),
    code("""
RESULTS = "my_results"

for path in dataset.export(data, results, RESULTS):
    print(path)
"""),
    md("""
## 8. Check it yourself

Open `spot_check.csv`, mark each town *yes* or *no* in the *town right?* column (put the right
town in the next column if it's wrong), save it, and run the cell. With no errors in 50 rows the
95% upper bound on errors is 7.1%; showing 98% precision takes about 190 rows with none wrong.
If you find errors, the *correct town* column tells you where R1 goes wrong on your data, which
is worth more than any number in this project's reports.
"""),
    code("""
SPOT_CHECK = f"{RESULTS}/spot_check.csv"

check = dataset.score_spot_check(SPOT_CHECK)
if check["marked"]:
    print(f"marked {check['marked']}: {check['right']} right, precision {check['precision']}")
    print("clears the 98% bar" if check["clears 98%"] else "doesn't show 98% yet")
else:
    print("nothing marked yet: fill in the town right? column and run this cell again")
"""),
    md("""
## Limits to know

- **R1 doesn't know your error rate.** Everything above describes your file and what R1 did
  with it; only the spot-check says how often it is right.
- **Towns and barangays, without districts.** PSGC has regions, provinces, towns and
  barangays. Legislative districts are outside it (Manila's districts are in it, and appear as
  the City of Manila).
- **House, street and building are set aside unchecked,** and there are no coordinates.
- **The reference is pinned** to one PSGC edition; places created or renamed later may be
  missing or filed under an older town.
- **A joined column is trusted like written text.** A town column filled by hand carries
  its own errors, and R1 can only catch one that contradicts the rest of the address.

More in the [README](../README.md) and the [technical report](../main.ipynb).
"""),
]

notebook = nbf.v4.new_notebook(cells=cells)
notebook.metadata["kernelspec"] = {
    "name": "python3",
    "display_name": "Python 3",
    "language": "python",
}
NotebookClient(notebook, timeout=900, kernel_name="python3").execute(cwd=str(HERE))
nbf.write(notebook, OUT)
print(f"wrote {OUT}")
