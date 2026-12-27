# Visual style

Every figure in the technical report (`main.ipynb`) follows one house style, set in
`src/ph_address/viz/plotly_theme.py` and drawn by the functions in
`src/ph_address/viz/story.py`. The style replaced the plotnine charts of reports 01 and 02
after three expert reviews graded those charts 4 out of 10
([docs/reviews/2026-12-25-chart-critique.md](reviews/2026-12-25-chart-critique.md)). The
rules below come from those reviews.

## Rules

1. **One message per figure.** The title states it in plain words, in sentence case, in at most
   72 characters, and carries a number visible on the figure. A result that says "nothing
   differs" belongs in a sentence of the text.
2. **Plain names on the figure.** Exact match, Exact match corrected, Resolver R1, Fuzzy match,
   psgc parser, Learned model. The technical labels (B0, B0′, R1, B1, B2, M1) are defined once
   in the text.
3. **One meaning per color, across the whole report.** Blue marks the subject of the title.
   Red marks wrong answers and nothing else. Gray carries the context. Targets and averages are
   dark-gray lines, labeled on the line.
4. **Small rates as counts per 1,000.** A rate under 1% is shown per 1,000, with the number of
   events and the denominator nearby.
5. **Honest scales.** Bars start at zero. A dot plot that does not start at zero says so in its
   subtitle or axis title. A logarithmic axis says so in its axis title. Gaps from a reference
   are drawn as differences centered on zero.
6. **Uncertainty drawn one way.** A thin, light bar behind the estimate, with the method and
   level named in the caption. Claims about towns use the town-clustered bound.
7. **The title matches the plotted quantity** (a rate is not a share), and a claim in the title
   follows the same criterion as the text, which uses interval bounds.
8. **Every rival the text discusses appears in the figure**, or the title names the
   restriction.
9. **A short source line** naming the data and its size. Seeds and versions stay in the text.
10. **A numbered caption in the report:** what is plotted, a "how to read it" line, and the
    finding with its number. The text cites every figure by number.
11. **Varied forms in story order:** problem, cause, fix, cost, limits, trust.
12. **Look before committing.** Every PNG is opened and checked for overflow, collisions and
    clipping. `plotly_theme.check_text` refuses titles that would run off a full-width figure.

The rules draw on Knaflic's *Storytelling with Data* (action titles, gray plus one accent),
Cairo's *How Charts Lie* (honest scales, rate versus share), Cleveland and McGill (1984) on
graphical perception, the Royal Statistical Society's guide (Krause, Rennie & Tarran, 2024),
Datawrapper's guidance on text and color, and Gigerenzer and Hoffrage (1995) on natural
frequencies for small probabilities.

## Color

| Role | Color |
|---|---|
| Subject of the title (usually Resolver R1) | `#1f5fa6`; its interval `#a9c4e6` |
| Wrong answers only | `#c8363a` |
| Context | `#b8b8b8`, darker `#8a8a8a`, lighter `#dcdcdc` |
| Reference lines | `#4a4a4a`, dashed |
| Text | `#191919`; muted `#5f5f5f` |
| Gridlines | `#ececec` on white |
| Categorical order (identity only) | `#1f5fa6` `#e8743b` `#16a08a` `#f2a600` `#ee7fac` `#008a17` `#6a4ce2` `#ec4647` |
| Sequential | one blue ramp, `#f4f8fd` to `#0e3d7e` |

The categorical order is the author's house palette across projects. It passed the
color-vision validator on white (worst adjacent protan distance 10.1, normal vision 20.5, both
above the targets of 8 and 15). Yellow and pink fall below 3:1 contrast on white, so marks in
those colors always carry a direct label.

## Type and output

- Inter, falling back to Segoe UI, Helvetica Neue and Arial. Three sizes: title 19 px, text
  13 px, small 11 px; two weights.
- Figures are 900 px wide and written at twice that size as PNG (`plotly_theme.save`), which
  GitHub shows in the notebook and in Markdown. Each figure is also written as interactive HTML
  in `figures/`, with hover labels giving the exact counts.
- Tables are Markdown tables in the report, so they stay readable on GitHub and in screen
  readers.

## Figure catalog

| # | Message | Form |
|---|---|---|
| 1 | Six steps turn an address into codes; the fifth decides each field | Pipeline diagram |
| 2 | Every source records the town; province and ZIP often missing | Shaded table |
| 3 | R1 fills 1 to 2 wrong towns per 1,000; exact matching up to 191 | Bars in three panels on one axis |
| 4 | One confusion causes most errors of exact matching | Ranked bars, the cause in red |
| 5 | R1 alone meets the error and coverage targets | Scatter on a log axis with the target region |
| 6 | An omitted province costs R1 the most coverage | Dots of the change from a reference |
| 7 | Most of R1's wrong towns had no town written or another town's ZIP | Ranked bars |
| 8 | On real addresses R1 had the lowest share of wrong towns | Dots with intervals and counts |
| 9 | The strict ZIP rule lowers cost above 1.3% to 3% wrong ZIPs | Line of the cost difference |

Appendices A and B (`reports/01_baseline_benchmark.ipynb`, `reports/02_resolver_r1.ipynb`) add
three figures in the same style: exact matching's errors by field (A1), its coverage under each
kind of damage (A2), and each method's errors by field (B1). The decision to use Plotly is
recorded in [ADR 0007](adr/0007-plotly-for-report-figures.md).
