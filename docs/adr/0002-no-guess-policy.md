# 2. Prefer a blank to a wrong value (no-guess policy)

- Status: accepted · Date: 2026-12-14

## Context
People act on a wrong barangay or town: a visit gets routed, a territory assigned, a report
aggregated. A blank costs one manual lookup. A bare town name is often ambiguous: dozens of
names are shared by several towns, and some provinces share their name with a town.

## Decision
Fill a field only when the written evidence settles it. Ambiguous cases stay blank, with the
reason recorded. The ratio between the cost of a wrong value and the cost of a blank sets the
adoption bar for new rules (see EVALUATION.md).

## Consequences
Fewer fields get filled, and the ones that are filled can be trusted more. Metrics have to
report abstention and false fills separately, and the benchmark has to give credit for staying
blank on ambiguous input (ADR 3).
