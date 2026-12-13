# Synthetic address generator: logic and structure

The generator makes Philippine addresses whose correct answers are known, so the resolver can
be measured without real customer data. The labels come from the facts written into each
address, not from the resolver's rules. They aren't fully independent of it, though: the
oracle uses the same name keys as the resolver (`ph_address.text`), and it knows which written
part is the town, province or barangay, which a resolver has to work out. The limits section
says what that means for the scores.

## 1. Pipeline per case

```
            ┌─────────────┐   ┌──────────┐   ┌────────┐   ┌───────────────┐
 seed,i ──► │ GoldSampler │─► │ compose  │─► │ render │─► │ surface noise │──► text
            └─────────────┘   └──────────┘   └────────┘   └───────────────┘
                  │ Truth           │ Written       │ clean_text + spans
                  ▼                 ▼
            ┌──────────────────────────────┐   ┌─────────────────┐
            │ Oracle: fill/either/abstain  │─► │ StaffSimulator  │──► staff_* , expected_action
            └──────────────────────────────┘   └─────────────────┘
```

| Step | Module | Input → output | What it does |
|---|---|---|---|
| 1. Sample truth | `synth/sampler.py` | seed → `Truth` | Draws a barangay weighted by population (the PSA census figures in the PSGC data), so Metro Manila and CALABARZON come up about as often as they would in a customer base. `population_power: 0` makes the draw uniform. The site details (unit, building, street, block/lot, purok, sitio) follow a commercial, residential or rural profile picked from the barangay's urban/rural class. |
| 2. Compose | `synth/compose.py` | `Truth` → `Written` | Chooses what gets written and how: the layout style (formal, form export, minimal), which admin parts appear, the town form (`CITY OF X`, `X CITY`, `X`), barangay labels, numerals (`II` as `2`, or the OCR misreading `11`), `STA.`, reduplicated spellings, typos, a dropped town or province, and a wrongly added `METRO MANILA`. `Written` keeps a record of each fact that made it into the text. |
| 3. Render | `synth/render.py` | `Written` → `clean_text`, `spans` | Joins the parts. In form-export style, empty slots are filled with `N/A`, `-` or `.`. The spans give the character range of each part, which can later serve as gold segmentation for a sequence tagger. |
| 4. Surface noise | `synth/render.py` | `clean_text` → `text` | Changes formatting only: case, dropped commas, newlines, underscores, extra spaces, trailing commas, mojibake (`Ã‘`), `?` in place of `Ñ`, landmark text, fake contact lines with placeholder phone numbers, map links and survey notes. The intent is that the address says the same thing afterwards; dropped commas and mojibake can still change how a parser splits it, which a metamorphic test has yet to check. |
| 5. Oracle | `synth/expectations.py` | `Truth`, `Written` → expectation per field | See §2. |
| 6. Staff values | `synth/staff.py` | `Truth`, expectation → `staff_*` | See §3. |

Each case gets its own random stream, seeded from the generator version, seed, suite and case
index. Because of that, the first 10 cases of a 10,000-case run are identical to a 10-case run,
and generation can be split across processes. `GENERATOR_VERSION` goes up whenever a change
would make the same seed produce different cases.

## 2. Expectations: what a resolver that never guesses can know

Scoring against the truth alone would reward guessing. Given only `PUROK 2, SAN ISIDRO`, a
resolver that picks one of the San Isidros will sometimes be right by luck. The oracle works
from the written facts alone and finds the towns that fit everything written:

1. Start with the towns whose name matches the written town. `CITY OF X` keeps only cities.
2. Keep the ones in the written province, or in Metro Manila when `NCR` is written.
3. Narrow by a written ZIP if that ZIP belongs to a single town.
4. Narrow by the written barangay if only some candidates have a barangay of that name.
5. If no town is written, a barangay name that exists in only one town in the country still
   identifies the town.

| Field | `fill` | `either` | `abstain` |
|---|---|---|---|
| town | written exactly, one candidate left | typo in the name, or implied by a unique barangay | several candidates, or nothing written |
| barangay | written exactly, unique in a settled town | typo or OCR numeral, or the town has one barangay | not written, or the town is unsettled |
| province | written, or follows from a settled town | follows from an inferred town | candidates span several provinces |

In scoring (`eval/metrics.py`), a filled value where the oracle expected `abstain` counts as a
lucky guess. A blank where it expected `either` is acceptable. Metro Manila has no province,
so the correct province there is a blank.

## 3. Simulated staff values (for verdict evaluation)

Real files often arrive with region, province, town and barangay already typed in by staff.
Checking those values (keep, respell, fill, correct or flag) carries the most risk, because
the system overwrites what a person entered. Every case therefore also gets a staff value
with an error of a known type:

| `staff_error` | What it simulates | `expected_action` |
|---|---|---|
| `correct` | right value, reference spelling | `keep` |
| `correct_variant` | right value, other spelling (`MAKATI CITY`, upper case) | `respell` |
| `blank` | nothing typed | `fill` (only if the address settles it) |
| `copy_paste` | another row's town (fill-down) | `correct` if the address settles the true town, else `flag` |
| `nearby_wrong` | another town in the same province | same as above |
| `homonym_wrong` | another town with the same name | same as above |
| `typo` | misspelled town that isn't a real place | `correct` |
| `stale_region` | an NIR province written with its pre-2024 region | `keep_valid_psgc`; a current value should never be "corrected" back to an old one |

With these, the check-existing logic gets an exact confusion matrix. The number to watch is the
precision of `correct`: how often the system is right when it overrides a person.

## 4. Suites

| Suite | Sampling | Purpose |
|---|---|---|
| `realistic` | population-weighted barangays, default noise | behaviour on a plausible mix of addresses |
| `adversarial` | only towns and barangays with ambiguous names (tautonyms, shared names, names of other provinces), uniform weights, province dropped half the time | test whether the resolver holds back when it should |

The lists of ambiguous names are computed from PSGC (`reference/homonyms.py`), so nobody has to
maintain them by hand, and they change with the PSGC edition.

## 5. Output schema (`cases.parquet`)

| Column group | Columns |
|---|---|
| identity | `case_id`, `suite` |
| text | `text` (noisy), `clean_text`, `spans` (JSON list of `[start, end, slot]` into `clean_text`) |
| provenance | `style`, `profile`, `content_noise`, `surface_noise` (pipe-separated operator names) |
| truth | `truth_region`, `truth_province`, `truth_town_code`, `truth_town`, `truth_city_code`, `truth_barangay_code`, `truth_barangay`, `truth_zip` |
| expectations | `expect_town`, `expect_barangay`, `expect_province`, `town_candidates` |
| risk flags | `risky_town`, `risky_barangay` |
| staff | `staff_region`, `staff_province`, `staff_town`, `staff_town_code`, `staff_barangay`, `staff_error`, `expected_action` |

`manifest.json` records the generator version, package version, PSGC edition, seed, case
count, config fingerprint, how many ZIP entries matched, and the counts of styles,
expectations and staff errors.

## 6. What the tests check

`tests/property/test_generator_properties.py` uses Hypothesis to draw case indexes:

- the true barangay belongs to the true town, and the province matches the town;
- `expect_town == "fill"` only happens when exactly one candidate town is left;
- every span covers a non-empty, trimmed part of `clean_text`;
- the same index always gives the same case, a longer run starts with the shorter run's cases,
  and different seeds give different data;
- every adversarial case has an ambiguous town or barangay name, and Metro Manila cases have no
  province.

## 7. Limits

- A score on synthetic data says how the resolver behaves under controlled conditions. It isn't
  real-world accuracy, which needs a blind, human-labeled sample
  ([EVALUATION.md](EVALUATION.md)).
- Street and building names are fictional. Taking real street names from OpenStreetMap inside
  each barangay is on the roadmap.
- The default noise rates are reasonable starting values, not measurements. Set them from a
  data-quality profile of your own data, copying the rates and never the content.
- The ZIP index matches about 75% of PHLPost entries to a single town. It drops the other 25%
  instead of picking a town for them.
- In v0.1, Manila's districts are scored as the City of Manila.
- The oracle reads roles, not text. In `…, SANTA MARIA, 2443, PANGASINAN` (true town Umingan,
  no town written) it knows SANTA MARIA is the barangay and settles the town from the ZIP. But
  Santa Maria is also a town in Pangasinan, so a careful reader sees two readings. Such cases
  can be labelled `fill` or `either` when `abstain` would be fairer.
- A typo'd town is labelled `either` even when the corrected name would still be ambiguous,
  and typos aren't checked against real place names.
- The oracle and the resolver share the name keys in `ph_address.text`, so a wrong equivalence
  there would be invisible to the benchmark.
