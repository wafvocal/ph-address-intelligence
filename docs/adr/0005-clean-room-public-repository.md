# 5. Use only synthetic and public data in the repository

- Status: accepted · Date: 2026-12-14

## Context
Real address files contain personal data protected under RA 10173 (the Philippine Data Privacy
Act), and a set of them describes a company's customer base. A public repository can't hold
them, but the project still needs realistic test data.

## Decision
The repository holds only synthetic addresses and public reference data. Test fixtures are
synthetic or use public landmarks. Patterns specific to one organization, such as internal
codes and product names, will live in private configuration that the code loads as a plug-in.

## Consequences
Every benchmark number in this repository is on synthetic data, and each report says so.
Real-world accuracy needs a separate, authorised, blind-labelled sample.
