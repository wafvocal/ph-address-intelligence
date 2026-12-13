# 1. Record architecture decisions

- Status: accepted · Date: 2026-12-14

## Context
Most choices in this project are trade-offs measured on data: which evidence is enough to fill
a value, which thresholds to use, what to leave blank. If the reasons aren't written down, they
get lost and the same questions come up again.

## Decision
Keep short decision records (Context, Decision, Consequences) in `docs/adr/`, numbered and never
deleted. When a decision is reversed, a new record supersedes the old one.

## Consequences
A pull request that changes behaviour links its decision record, so a reviewer can check a
threshold against the evidence behind it.
