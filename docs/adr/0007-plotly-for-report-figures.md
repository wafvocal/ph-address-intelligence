# 7. Use Plotly for the report's figures

- Status: accepted · Date: 2026-12-25 · Supersedes [ADR 0006](0006-chart-libraries.md)

## Context
Three independent reviews graded the plotnine and Altair charts of reports 01 and 02 at 4 out of
10 (`docs/reviews/2026-12-25-chart-critique.md`). Their faults were of design, not of library:
jargon on the charts, colors with several meanings, undisclosed truncated axes, overflowing and
colliding text. The rebuild also needed interactive versions of every figure for `main.html` and
static images for GitHub, from one figure definition. ADR 0006 had set Plotly aside because
static export needed a Chrome-type browser; Kaleido 1.x now drives an installed Chrome, and the
GitHub runners provide one.

## Decision
- Plotly draws every figure of the technical report and its appendices, through one house style
  (`ph_address.viz.plotly_theme`) and one function per figure (`ph_address.viz.story`).
- Each figure is written as a PNG at twice its size, which GitHub shows, and as interactive HTML.
- Tables are Markdown tables in the reports, readable on GitHub and by screen readers.
- The reports are written as Markdown manuscripts and built into notebooks by
  `ph_address.viz.manuscript`, so their prose is edited as text and every number comes from data.
- plotnine, Altair, vl-convert, great_tables and xarray are removed from the `report` extra.

## Consequences
- Rendering a PNG needs Chrome; machines without it can still build the HTML figures.
- The twelve rules of `docs/VISUAL_STYLE.md` apply to every figure, and `plotly_theme.check_text`
  refuses titles that would overflow.
