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
| 1. Sample truth | `synth/sampler.py` | seed → `Truth` | Draws a barangay weighted by population (the PSA census figures in the PSGC data), so Metro Manila and CALABARZON come up about as often as they would in a customer base. `population_power: 0` makes the draw uniform. The site details (unit, building, street, block/lot, purok, sitio) follow a commercial, residential or rural profile picked from the barangay's urban/rural class, at the rates in `site:` of `config/synth.yaml`, which are calibrated to real typed addresses (since generator version 14; the shifted suite keeps the earlier, heavier rates; see [NUMBERS.md](NUMBERS.md)). |
| 2. Compose | `synth/compose.py` | `Truth` → `Written` | Chooses what gets written and how: the layout style (formal, form export, minimal), which admin parts appear, the town form (`CITY OF X`, `X CITY`, `X`, or a short form such as `QC`, `GENSAN`, `CDO` or `SJDM`), barangay labels, numerals (`II` as `2`, or the OCR misreading `11`), `STA.`, reduplicated spellings, typos (a dropped, doubled or swapped letter, a sound-alike spelling such as `PH` for `F` or `V` for `B`, or two mistakes at once), a dropped town or province, a town written twice, a wrongly added `METRO MANILA`, and a labeled previous address left in the same cell (`(OLD ADDRESS: LIPA, BATANGAS)`), which names another real place but doesn't change the labels, and a wrong ZIP: 1.3% of written ZIPs (the rate measured on real entries) are replaced by a code up to five places away that belongs to another town, as a stale or misremembered ZIP would be. About 1% of entries are only a placeholder (`N/A`, `TO FOLLOW`, `SAME AS ABOVE`) and say nothing about the place. `Written` keeps a record of each fact that made it into the text. |
| 3. Render | `synth/render.py` | `Written` → `clean_text`, `spans` | Joins the parts. In form-export style, empty slots are filled with `N/A`, `-` or `.`. Some entries were typed into a template, so each part carries its label (`BRGY:`, `CITY/MUN:`, `PROVINCE:`); the spans cover the values, not the labels. The spans give the character range of each part, which can later serve as gold segmentation for a sequence tagger. |
| 4. Surface noise | `synth/render.py` | `clean_text` → `text` | Changes formatting only: case, dropped commas, glued words (`SAN JOSE,BATANGAS`, `BRGY.SAN JOSE`), a ZIP joined to the province the way map apps write it (`4027 LAGUNA`), newlines, underscores, extra spaces, trailing commas, mojibake (`Ã‘`), `?` in place of `Ñ`, landmark text, fake contact lines with placeholder phone numbers, map links and survey notes. The intent is that the address says the same thing afterwards; dropped commas and mojibake can still change how a parser splits it, which a metamorphic test has yet to check. |
| 5. Oracle | `synth/expectations.py` | `Truth`, `Written` → expectation per field | See §2. |
| 6. Staff values | `synth/staff.py` | `Truth`, expectation → `staff_*` | See §3. |

Each case gets its own random stream, seeded from the generator version, seed, suite and case
index. Because of that, the first 10 cases of a 10,000-case run are identical to a 10-case run,
and generation can be split across processes. `GENERATOR_VERSION` goes up whenever a change
would make the same seed produce different cases.

## 2. Expectations: what a resolver that never guesses can know

Scoring a resolver against the true place alone would reward guessing, because given only
`PUROK 2, SAN ISIDRO` a resolver that picks one of the San Isidros will sometimes be right by
luck. The oracle reads
the written parts the way a resolver must, without being told which part is the town, the
province or the barangay:

1. A part's role comes from its position, never from what it really is: the last place part
   is the province if it's a province name, the part before it is the town, and earlier parts
   are barangays (a province-first layout is read in reverse). A lone province name is the
   province, so `…, ILOILO` settles no town by itself; with city wording (`ILOILO CITY`) it
   can only be the city. A town is a candidate when
   every written part has a consistent reading under it: the part is the town's name, its
   province's name, or one of its barangays.
2. A part written with city wording (`QUEZON CITY`) can only be a city's name.
3. By convention the last place part before the province is the town. If some candidate is
   named by that part, only those candidates remain.
4. Metro Manila written keeps the Metro Manila candidates.
5. A ZIP may choose among the towns named in the text (two cities named Talisay) or narrow a
   reading with no named town, but it never overrides a named town. `…, SANTA MARIA, 2443,
   PANGASINAN` reads as the town of Santa Maria even though 2443 is Umingan's ZIP, so the true
   town (Umingan, with a barangay Santa Maria) is `abstain`.
6. The part after the town is the province, or for a tautonym the town's own name, but never a
   barangay: in `BARAS, RIZAL` the province is Rizal, even though Baras in Catanduanes has a
   barangay called Rizal.
7. "Metro Manila" written, whether it belongs there or was wrongly appended, means the town must
   be in Metro Manila. When no Metro Manila reading fits, the other parts are read without it,
   and a town they settle is `either`: filling it is reasonable, and so is leaving it blank.
8. If no town fits every part, the barangay part is dropped (it may be one the reader can't
   place) and the rest is read again.

The labels come from the text alone, so the same text gets the same label whatever place
produced it. The oracle reads the text twice: once with no convention about order (any part may
be any place type, except that a part written with a barangay label is only a barangay and city
wording only a city), and once with the usual convention above.

- If the text settles one town without the convention, the town is `fill`.
- If only the convention singles out a town, the town is `either`: filling the town the
  convention picks is reasonable, and so is a blank. `BALETE, BATANGAS` reads as the town of
  Balete by convention, but could be barangay Balete of Batangas City with the province left
  out; it's `either` whichever it really is, and a resolver that fills Balete for the barangay
  case is scored with a false fill.
- Otherwise the town is `abstain`.

A barangay name shared by several barangays of its town is `abstain`, unless a bracket that
tells them apart was written (`SAN JOSE (JARO)` in Iloilo City). A lone province name that is
also a town's (`..., ISABELA`, maybe the City of Isabela) gives the province as `either`.

An earlier version (generator versions 8 to 10) set such texts aside as `conflict` and left
them out of every rate. A review showed that hid exactly the errors a resolver following the
convention makes, so they are scored again.

The oracle compares names with its own normalizer (`synth/oracle_keys.py`), not with the
resolver's `ph_address.text`, so a wrong equivalence in either one can't hide; a differential
test checks they agree on every PSGC name. Roman numerals and digits name the same barangay
(`III` and `3`).

| Field | `fill` | `either` | `abstain` |
|---|---|---|---|
| town | written exactly, one candidate left | a typo whose corrected name leaves one candidate, or implied by a unique barangay | several candidates, nothing written, or a typo in an ambiguous name |
| barangay | written exactly, unique in a settled town | a typo or OCR numeral in a name unique in its town, or the town has one barangay | not written, the town is unsettled, or a typo in a name shared in the town |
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

These simulated values give the value checking an exact confusion matrix, and the number to watch
in it is the precision of `correct`: how often the system is right when it overrides a person.

## 4. Suites

| Suite | Sampling | Purpose |
|---|---|---|
| `realistic` | population-weighted barangays, default noise | behavior on a plausible mix of addresses |
| `adversarial` | only towns and barangays with ambiguous names (tautonyms, shared names, names of other provinces), uniform weights, province dropped half the time | test whether the resolver holds back when it should |
| `shifted` | population-weighted, every noise rate doubled, more minimal entries, a layout with the parts in reverse order (province first) | test robustness to a distribution the resolver wasn't tuned on |

`ph-address synth --noise-scale 0.5` (or `2`) multiplies every noise rate, and `make sweep`
runs B0 at 0.5×, 1× and 2× on development seed 2. Choices between two correct ways of writing
a name (`II` or `2`, `STA.` or `SANTA`, `QC` or `QUEZON CITY`) aren't noise, so they stay
fixed. Each stage of a case draws from its own random stream, so every level has the same
places, layouts and staff values, and only the noise differs.

On generator version 11, 5,000 realistic cases per level:

| Noise | Town recall | Town false-fill rate | Wrong towns: province read as town | Wrong towns: other |
|---|---|---|---|---|
| 0.5× | 71.9% [70.5, 73.2] | 19.9% [18.7, 21.1] | 744 | 73 |
| 1× | 67.9% [66.5, 69.3] | 20.0% [18.8, 21.4] | 667 | 87 |
| 2× | 61.7% [60.1, 63.2] | 19.5% [18.1, 20.9] | 498 | 107 |

Doubling the noise from 1× costs B0 about six points of town recall. Its false-fill rate
stays flat, but only because two trends cancel: with fewer towns filled, fewer provinces get
read as towns, while errors caused by the noise itself grow from 11% to 18% of the wrong towns.
Most of B0's wrong towns are one bug in B0: reading a province whose name is also a town's
(`CANDELARIA, QUEZON` as the town of Quezon), so B0's false-fill rate mostly measures that bug.
One seed is shown, with Wilson intervals; the cases cluster by town, so the true
uncertainty is wider.

Seed 7 is the hold-out seed for published numbers: `ph-address synth` refuses it unless
`--holdout` is passed. Typos are never allowed to spell a real place name.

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

`tests/property/test_entry_operators.py` checks the real-world entry errors:

- every fact that was written (town, barangay, province, ZIP) can still be read in the final
  text, ignoring case and punctuation, with all formatting operators on at once. Comparing
  labels alone can't catch a damaged address, because the oracle reads the written facts,
  not the text; this test reads the text, and fails if the address is wiped;
- a placeholder leaves every field to abstain and always sends the row to review;
- form labels stay outside the spans; a joined ZIP is the written ZIP (the true one unless it was made wrong), right before the
  province;
- a short form is read as its city;
- operators fire at their configured rates, the conditional ones among the cases they can
  apply to (exact binomial test), and an operator is tagged only when it changed the text;
- changing the noise leaves the places, layouts and staff values of every case unchanged.

## 7. Limits

- A score on synthetic data says how the resolver behaves under controlled conditions. It isn't
  real-world accuracy, which needs a blind, human-labeled sample
  ([EVALUATION.md](EVALUATION.md)).
- Street and building names are fictional. Taking real street names from OpenStreetMap inside
  each barangay is planned.
- The city short forms are a short, hand-made list of forms that name exactly one city. Local
  shorthand beyond it (`MANDA` for Mandaluyong, `LP` for Las Piñas) isn't generated, because a
  reader outside the area might not know it.
- The default noise rates are reasonable starting values, not measurements. Set them from a
  data-quality profile of your own data, copying the rates and never the content.
- The ZIP index matches 87% of PHLPost entries (1,549 of 1,783) to a single town and drops the
  rest, so 286 towns never get a ZIP. The generator and the oracle share that index, which means a
  written ZIP always points to exactly one town here. Since generator version 13 some written
  ZIPs are another town's: 1.3% since version 15, measured on 228 real ZIPs (interval 0.4% to
  3.8%), and every wrong ZIP is a
  valid code near the true one, so ZIP typos that name no town aren't generated. The "ZIP
  written" slice is still confounded with the kind of town.
- Fake contact lines use the `0900-000-NNNN` pattern, which no Philippine network assigns.
- Manila's districts are scored as the City of Manila; a predicted district code counts as
  the city.
- Published hold-out numbers describe the generator and oracle versions they name; each
  release re-runs the hold-out with the current ones.
- The oracle assumes the usual order (barangay, town, province). For the province-first layout
  it relies on the part next to the province being the town, which holds for this generator
  but not for every real entry.
- The oracle and the resolver were written by the same author. Separate normalizers and a
  differential test reduce shared blind spots, and the hand-checked gold set (docs/GOLD_SET.md)
  is the independent check, small as it is.
