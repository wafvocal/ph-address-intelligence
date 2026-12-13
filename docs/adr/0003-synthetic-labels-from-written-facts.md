# 3. Derive synthetic labels from the written facts

- Status: accepted · Date: 2026-12-14

## Context
If a benchmark computes its expected answers by re-implementing the parser's rules, it can't
catch the parser's mistakes. Scoring against the true place alone has a second problem: it
rewards a lucky guess on an ambiguous address.

## Decision
Generate the true place first, from PSGC. Record which facts end up in the text (`Written`).
An oracle, written separately from the resolver, turns those facts into an expectation for
each field: `fill`, `either` or `abstain`. Surface noise is meant to change formatting only,
which metamorphic tests have to confirm.

## Consequences
The benchmark can mark a fill as a guess. The surface-noise operators also work as metamorphic
tests. The oracle needs its own tests (property tests), and it's kept simple on purpose so
those tests can cover it. Because the oracle sees roles that a resolver must infer, its labels
are optimistic where a part can be read two ways; see the design review of 14 December 2026.
