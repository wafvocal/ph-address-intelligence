# 6. Use plotnine for static charts, Altair for interactive ones, great_tables for tables

- Status: superseded by [ADR 0007](0007-plotly-for-report-figures.md) · Date: 2026-12-14

## Context
Reports and the README need charts that render on GitHub, look consistent, and carry their own
message. Matplotlib, plotnine, Altair and Plotly were compared by drawing the same chart from
the benchmark data in each. xarray and astropy were also considered.

Findings:
- GitHub shows stored images in notebooks but doesn't run JavaScript, so live Altair and
  Plotly charts appear blank there.
- plotnine gave the most consistent styling from a single theme object, worked directly on tidy
  data, and saved PNGs without a browser.
- Altair produced small interactive HTML files and could export PNGs through vl-convert without
  a browser.
- Plotly needed a Chrome-type browser for static export and more tuning for the same result.
- matplotlib gave full control but needed the most code.
- xarray suits multi-dimensional sweep results but its default plots zoom each axis and
  exaggerate small changes.
- astropy's charting targets sky images; its Wilson interval matched ours exactly at 95%.

## Decision
- plotnine, with one house theme, for every static chart.
- Altair, with a matching theme, for interactive companions in HTML reports.
- great_tables for results tables, saved as PNG where styling would be stripped.
- xarray to hold sweep results; plots go through plotnine.
- SciPy's Wilson interval as an independent check in the tests.
- Plotly isn't used for now; it may be reconsidered for a demo app.

## Consequences
One style across all figures, set in `ph_address/viz/theme.py` and described in
`docs/VISUAL_STYLE.md`. The `report` extra gets heavier (plotnine, Altair, vl-convert,
great_tables, xarray), but the core package doesn't depend on any of them.
