# Critique of the report charts, 25 December 2026

Three independent reviews graded the twelve figures in `reports/figures/` (reports 01 and 02)
before the charts were rebuilt for the technical report (`main.ipynb`). Each reviewer took one
professional lens:

- **Visual design**, as a publication graphics desk would grade it (Datawrapper, the Financial
  Times, *The Economist*). Grade for the set: **4 out of 10**.
- **Storytelling for a general reader**: can a newcomer get the point in five seconds?
  (Knaflic, 2015; Cairo, 2019). Three of the twelve charts passed; seven passed only in part.
- **Statistical honesty and encoding**, as a journal referee would check it (Cleveland &
  McGill, 1984; Krause et al., 2024).

The findings below were merged across the three reviews. Each claim that a chart showed wrong
data was checked against the code before it was recorded. One claim was rejected and is noted.

## What failed, figure by figure

| Figure | What fails | Why it fails |
|---|---|---|
| `b0_results_table` | The title is a label ("B0 baseline results"). Its 36 cells hold 108 numbers. Red fills three whole columns. The rule for red is never stated. | A title should state the finding. Emphasis works only when it is scarce. A table of three numbers per cell is a spreadsheet, not a figure. |
| `b0_outcome_mix` | Saturated blue marks the correct fills, and the error is the smallest red segment. The "5%" in the title cannot be read from the bars. Wrong answers and lucky guesses share one color. | The eye goes to the loudest color, so the chart stresses the wrong outcome. A number in the title must be visible on the chart. A lucky guess has the correct value and is not an error. |
| `b0_town_metrics_by_suite` | "Higher is better" and "lower is better" metrics share one axis. The subtitle claims interval widths that are not drawn. Dots overlap. "Precision on fill cases" is undefined. | The reader cannot tell which direction is good. A chart must never claim what it does not draw. |
| `b0_false_fill_by_name_kind` | The title claims a share of all errors ("most wrong towns"), but the bars show rates within each group. The highlight singles out one of two bars with overlapping intervals. The group sizes are missing. | A rate and a share are different quantities: a group can have a high rate and still cause few errors. A highlight implies a tested difference. |
| `b0_recall_by_noise` | The title names the two worst noise types, yet every bar is gray. "No noise" is drawn as a bar instead of a reference line. Labels are internal terms ("II written as 2"). | The accent must fall on the title's subject. A baseline belongs on a reference line, not among the bars it is compared with. |
| `r1_error_rates` | The panels have different scales (0 to 20% and 0 to 10%). The winner's dots sit on the zero line under colliding labels. "1 in 574" appears nowhere on the chart. B0 and B0′ are two near-identical grays with no explanation. Red marks the target. Fuzzy matching and the learned model are left out. | The most important result was the hardest mark to see. Side-by-side panels invite comparison, so they need one scale. Red already means error. Leaving out the strongest rivals overstates the gap. |
| `r1_tradeoff` | Two labels print over each other. The y-axis starts at 50%, which hides the trivial resolver that fills nothing. Membership in the target zone is judged on point estimates, although the report's criteria use interval bounds. | This was the strongest idea in the set, spoiled at its key point. The chart and the text must apply one criterion. |
| `r1_recall_by_region` | The title is a double negative with an exception. Blue marks a region that is *better*, while on other charts blue means worse or means R1. Eighteen rows carry a null result. | Each color needs one meaning across the report. A null result is a sentence, not a chart. |
| `r1_wrong_by_region` | **The data are wrong.** The rate counts lucky guesses as wrong fills (`report02_data.py`, `miss = outcome != "right"`), unlike the report's own definition. The subtitle mentions a blue highlight that is absent. The whiskers dwarf the dots. Two decimals on rates of 0 to 5 events per region suggest false precision. | Verified in the code. A test with about five events per group has almost no power, so "no group differs" cannot be read as "every group is safe". |
| `r1_recall_by_noise` | The subtitle is cut off at the right edge. Blue marks rows that differ in both directions. Six noise types with fewer than 200 rows are dropped without a note. The axis starts at 80%, which magnifies a 5-point gap. | Clipping is the first defect a reader sees. A silent filter is a hidden choice. A truncated axis must be disclosed. |
| `r1_recall_by_profile` | A one-point difference is the headline, drawn on an 86-to-98% axis. The title starts in lowercase. | The scale exaggerates the effect, and the chart should have been one sentence. |
| `r1_evidence` | The title presents 98.7% as a finding, but it restates the generator's own 1.3% wrong-ZIP rate. "100.0% (n=684)" suggests false precision. The axis starts at 95% and hides a 13-fold difference in errors. The "so what" (accept or review) is missing. | A model input is not a result. Rates near 100% read better as errors per 1,000. |

The report text had problems too:
- Report 01's summary numbers disagree with its own table in several places.
- Report 01 lists generator 15 and oracle 6, while report 02 lists generator 16 and oracle 7 for identical B0 values.

The statistics reviewer also said report 02 wrongly calls the gold-set estimate Bayesian. That claim was rejected: the estimate is drawn from a Beta posterior (`scripts/score_gold.py`), which is Bayesian.

## Recurring mistakes

1. **Jargon on the figure.** Labels such as B0, B0′, R1, oracle, settled, either coverage, false fill, guess rate, tautonym, testable and "significantly" are never defined where they appear.
2. **One color, several meanings.** Blue meant the new resolver, "differs in either direction" and "correct fill". Red meant both error and target.
3. **The accent misses the point.** It landed on the top value, the wrong row, several rows or no row at all, instead of the title's subject.
4. **Titles that overclaim or contradict the marks.** Titles ran 90 to 120 characters, carried two claims, quoted numbers absent from the chart, and in two cases contradicted the chart.
5. **Undisclosed truncated axes** (80%, 86%, 95%) magnified gaps of one to five points.
6. **Null results drawn as full charts.** Three of the twelve charts said that nothing differed.
7. **Small rates shown as percentages** with two decimals, which most readers cannot compare (0.09% against 4.5%).
8. **Uncertainty drawn inconsistently.** Thick bars, capped whiskers or nothing; the method and level unnamed; Wilson intervals where the report itself prefers clustered ones.
9. **Layout defects shipped without inspection:** clipped subtitles, overprinted labels, dots cut at the axis.
10. **Reproducibility metadata in the picture.** Seed, oracle and generator versions belong in the text.
11. **One chart form repeated.** Five gray dot-and-whisker rankings in a row made every chart look equally important.
12. **The order followed the analysis, not the story.** Baseline metrics came first, then resolver metrics, then subgroup tests, rather than problem, cause, fix, cost, limits and trust.

## Rules for the new charts

These rules are binding for `main.ipynb` and for the rebuilt appendices. `docs/VISUAL_STYLE.md`
holds the full style.

1. **One message per chart.** The title states it in plain words, in sentence case, in at most
   72 characters, and carries a number that is visible on the chart. If the message is "nothing
   differs", write a sentence and put the table in an appendix.
2. **Plain names on the figure.** "Exact match", "Exact match, corrected", "Resolver R1",
   "Fuzzy match", "Learned model". Technical labels are defined once in the text.
3. **One meaning per color, for the whole report.** Blue marks the subject of the title. Red
   marks wrong answers and nothing else. Gray carries the context. Targets and averages are
   dark-gray dashed lines, labeled on the line.
4. **Rates under 1% are shown as counts per 1,000**, with the number of events and the
   denominator.
5. **Bars start at zero.** A dot plot that does not start at zero says so on the axis. Gaps
   from a reference are drawn as differences, centered on zero.
6. **Uncertainty is drawn the same way everywhere:** a thin light whisker behind the estimate,
   with the method and level named in the caption. Claims about towns use the town-clustered
   bound.
7. **The quantity in the title matches the quantity plotted** (a rate is not a share). A claim
   in the title follows the same criterion as the text: bounds, not point estimates.
8. **Every rival the text discusses appears on the chart**, or the title names the restriction.
9. **Short source line** (data and size). Seeds and versions stay in the text.
10. **Each figure has a numbered caption** stating what is plotted, a "how to read it" line, and
    the finding with its number. The text cites it by number.
11. **Varied forms in story order:** problem, cause, fix, cost, limits, trust.
12. **Every PNG is rendered and inspected by eye** for overflow, collisions and clipping before
    it is committed. `plotly_theme.check_text` refuses titles that would overflow.

## References

Cairo, A. (2019). *How charts lie: Getting smarter about visual information*. W. W. Norton.

Cleveland, W. S., & McGill, R. (1984). Graphical perception: Theory, experimentation, and
application to the development of graphical methods. *Journal of the American Statistical
Association, 79*(387), 531–554.

Knaflic, C. N. (2015). *Storytelling with data: A data visualization guide for business
professionals*. Wiley.

Krause, A., Rennie, N., & Tarran, B. (2024). *Best practices for data visualisation*. Royal
Statistical Society. https://royal-statistical-society.github.io/datavisguide/
