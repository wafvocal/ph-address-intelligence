"""Build an executed notebook from a Markdown manuscript.

A manuscript is ordinary Markdown in which every computed number is a `[[name]]` placeholder and
a line `<<code:name>>` marks where a figure's code cell goes. `build` fills the placeholders,
refuses a placeholder or marker without a value, splits the text into one cell per top-level
section, runs the notebook, formats its code cells with ruff and, if asked, exports it to HTML.
The technical report (main.ipynb) and its two appendices are built this way, so their prose is
written and reviewed as text while every number still comes from data.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

PLACEHOLDER = re.compile(r"\[\[([a-z0-9_]+)\]\]")
MARKER = re.compile(r"^<<code:([a-z0-9_]+)>>$", re.MULTILINE)


def fill(text: str, values: Mapping[str, str]) -> str:
    """Replace every [[name]]; a name without a value stops the build."""
    unknown = sorted({name for name in PLACEHOLDER.findall(text) if name not in values})
    if unknown:
        raise KeyError(f"no value for placeholders: {unknown}")
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], text)


def _markdown(chunk: str) -> list[Any]:
    import nbformat as nbf

    parts = re.split(r"(?m)^(?=## )", chunk)  # one cell per top-level section
    return [nbf.v4.new_markdown_cell(p.strip("\n")) for p in parts if p.strip()]


def cells(text: str, values: Mapping[str, str], code: Mapping[str, str]) -> list[Any]:
    """The manuscript as notebook cells, with each code cell at its marker."""
    import nbformat as nbf

    text = fill(text, values)
    used = set(MARKER.findall(text))
    if missing := used - set(code):
        raise KeyError(f"no code for markers: {sorted(missing)}")
    out: list[Any] = []
    position = 0
    for match in MARKER.finditer(text):
        out += _markdown(text[position : match.start()])
        out.append(nbf.v4.new_code_cell(code[match.group(1)].strip("\n")))
        position = match.end()
    out += _markdown(text[position:])
    return out


def build(
    manuscript: Path,
    out: Path,
    values: Mapping[str, str],
    code: Mapping[str, str],
    *,
    cwd: Path,
    html: bool = False,
) -> Path:
    """Write, execute and format the notebook; export HTML beside it when asked."""
    import nbformat as nbf
    from nbclient import NotebookClient

    notebook = nbf.v4.new_notebook(
        cells=cells(manuscript.read_text(encoding="utf-8"), values, code)
    )
    notebook.metadata["kernelspec"] = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    NotebookClient(notebook, timeout=900, kernel_name="python3").execute(cwd=str(cwd))
    nbf.write(notebook, out)
    # the code cells follow the repository's formatter, so the pre-commit hook leaves them alone
    for args in (["format", "-q"], ["check", "--fix", "-q"]):
        subprocess.run([sys.executable, "-m", "ruff", *args, str(out)], check=True, cwd=cwd)
    if html:
        subprocess.run(
            [sys.executable, "-m", "jupyter", "nbconvert", "--to", "html", "--no-input", str(out)],
            check=True,
            cwd=cwd,
        )
    return out
