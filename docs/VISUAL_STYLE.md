# Visual style

Every chart and table in this repository follows one house style, set in
`ph_address/viz/theme.py`. Charts are built with the functions in `ph_address/viz/charts.py` and
results tables with `ph_address/viz/tables.py`, both of which need the `report` extra.

## Six rules

1. **The title states the takeaway.** "Most wrong towns come from provinces that share a
   town's name", not "False-fill rate by kind".
2. **The subtitle says what was measured**: the metric, the data, the interval.
3. **Gray for context, one accent for the point.** If everything is colored, nothing stands out.
4. **Show uncertainty and start bars at zero.** Rates carry 95% Wilson intervals. Small
   multiples share one zero-based axis, so small changes look small.
5. **Label values directly.** Use a legend only for two or more series.
6. **Every chart has a source line** naming the dataset, the seed and the size.

These come from the Financial Times' *Visual Vocabulary* (choose the chart by the
relationship you want to show), Cole Nussbaumer Knaflic's *Storytelling with Data* (action
titles, declutter, gray plus one accent), the Economist's chart style guide (one consistent
house style) and the Royal Statistical Society's data-visualization guide (show uncertainty,
label directly).

## Chart catalog

| Question | Relationship | Function |
|---|---|---|
| Which kinds of address cause the errors? | ranking | `charts.ranking_bars` |
| How does one setting compare with another? | change | `charts.dumbbell` |
| How are the outcomes of each field split? | part-to-whole | `charts.outcome_mix` |
| How robust is it to more noise? | change across a parameter | `charts.small_multiples` |
| The same ranking, explorable in a browser | ranking | `charts.interactive_ranking` (Altair) |
| What are the headline numbers? | table | `tables.results_table` |

Planned with the resolver: a risk–coverage curve (precision against the share filled, with the
2% bar marked), a reliability diagram for calibrated confidence, and a line per primary endpoint
across releases.

## Color

| Role | Color |
|---|---|
| Accent (the point of the chart) | `#1b64be` |
| Context | `#b8b8b8` |
| Two compared series | `#1b64be`, `#f47230` |
| Outcome groups | correct fill `#257de0`, correct blank `#00b894`, missed `#f2a600`, wrong or guessed `#ec4647` |
| Text | `#191919`; muted text `#666666` |
| Gridlines | `#e7e7e7` |

The categorical colors were checked for color-vision deficiency. Orange, aqua and yellow are
below 3:1 contrast on white, so charts that use them carry direct labels or come with a table.

## Output

- Static charts are plotnine, saved as PNG at 160 dpi with `charts.save`. GitHub shows these in
  notebooks and Markdown.
- Interactive charts are Altair, saved as HTML. GitHub shows interactive charts blank, so a
  report that uses one also saves a PNG.
- Tables are great_tables. GitHub strips their styling, so a table in the README or a
  GitHub-rendered report is also saved as PNG with `tables.save_png`.
- Multi-dimensional results (metric × suite × noise level × seed) are kept in xarray and
  converted to a tidy frame for plotting.
- Every chart function has a render test in `tests/unit/test_viz.py`.
