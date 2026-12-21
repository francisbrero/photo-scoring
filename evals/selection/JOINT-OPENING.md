# Choosing the first five together

## Implementation plan · 21 December 2026

The [median ranking](RANK-FUSION.md#development-results--21-december-2026) qualified for a new short-edit test on development data. Only the opening qualified. Every run starts with the unchanged ungrouped [Scene coverage](COVERAGE.md) ranking. Permute only the first 30 photos or the first 30% rounded down, whichever is smaller. Skip the change if fewer than six are eligible. Compare the same two fixed references at the same five, ten and thirty slots as before. No budget or answer key enters the ranking.

### Scoring

- Use every [family](ENSEMBLE.md#membership), 31 variants with three fits each. Each fit estimates support at five on every photo. Standardize the scores across the album before averaging seeds, standardize again before averaging variants within a family, then standardize each family. Combine the nine orders by median rank. A tie occupies its mean rank. Give the resulting places the release family's score distribution, averaging scores over tied positions. Standardize that result. This component supplies half of each photo’s merit.
- Give one quarter to a [five-choice fit](fit_joint.py) with per-trip centering, 453 columns and regularization 6,400. Give one quarter to a second fit using the same fields rounded to single precision and 255 more measurements from intermediate representations of the two installed scene models. Standardize those 255 within the trip and clip to ±4. Fit the five original targets together with regularization 1,600. Average the standardized predictions for five, ten and the original two editors' ten. Standardize this average and the first fit separately.
- Evaluate [every set of five](FIVE.md) in the pool. Use the same costs for subject overlap, close frames and repeated scenes as in development. Disallow new pairs above 0.80 in the first five. Use the accompanying sequential ranking through position ten to order the winning set and the remaining places. Keep later photos in release order. At 100 photos there are 142,506 sets to check. The release five always supply a feasible set.
- Repeat on the same five regional folds. For the final fit train on 429 albums using their out-of-fold inputs. Never fit Amsterdam or use previous test regions, personal photos or seasonal extensions. No inference-time votes. Keep this method separate from the existing model until verified.

### Numerical and product decisions before testing

First replay the search on stored numbers, then the whole pipeline on cached album features. Check the original three fits against the released weights. Try storing the other 90 image projection matrices as per-column signed 16-bit differences from the corresponding release seed. Use the largest absolute difference in each column divided by 32,767 as its step and round to nearest. Keep the smaller parameters at their original precision. Check full precision and this representation against each other on all 430 trips. Use the smaller files only if they keep **every set of five and ten** and do not change the development decision. Otherwise retain full precision. Neither path may change membership at any budget from 30 onwards on any trial trip. Report score and position changes even for a passing implementation.

Recheck the [development requirements](../../docs/plans/keeper-recall.md#what-remains-after-067) on the implemented method. A fresh comparison requires a frozen implementation, model, sampling plan and decision before opening new trips. Do not select settings using those trips. Count exact matches of the strongest five at five, ten at ten, and all ten at 30. A short-edit gain cannot satisfy the main goal of at least nine exact matches per trip in 30.

## Robustness checks before a decision

Run two checks on the frozen winner, with no change to its formula. Neither check supplies new training labels or a way to choose a different winner.

1. Repeat the nine families with the [other five initializations](MARGINALS.md), seeds 1801, 2971, 6172, 3031 and 7221, plus 171 times the held-out fold in each fit. Reuse earlier predictions where checked. Also combine all eight starts within each variant. Keep the 0.6.14 ranking, linear terms and costs fixed. Report both editors' exact counts at five, ten and thirty, each fold, the other 288 trips separately and the number of close pairs. A reversal on another initialization is evidence of sensitivity. Do not select a seed or change the prospective method after seeing these numbers.
2. **Blind comparison of the edits that changed.** The sets of five differ on 104 development and 208 training-only trips. Two additional AI reviewers per trip see the same two five-frame edits as anonymous sets. Hide model identities, scores, positions, individual answers and previous grades. Balance presentation side and exchange sides between reviewers. Shuffle frame positions within each row independently. Ask which set they would publish for a five-picture travel story, allowing a tie. Identify any pair where the second image contributes little, particularly close substitutes. Report independent preferences, agreements, ties, conflicting preferences and repeated stories separately on the two sets of trips. Include the number of unchanged sets. A set preference cannot replace an exact-frame match for recall.

To bound memory on larger folders, use every photo for the original ranking and measurements. Limit only the additional network and stage comparisons to 512 photos, always including the eligible first 30 and one photo from the middle of each of 482 equal spans of the remaining order. For up to 512 photos every image participates. This choice covers both the 100-photo trials and 168-photo size check without sampling.

## Implementation checks

Using the saved merits and original estimates, the [offline search](../../photo_score/triage/joint_opening.py) reproduced all 43,000 positions on 430 trips. Recalculating the estimates for positions six to ten with the app’s actual cached vectors also preserved every position. The largest differences in the two underlying estimates were 0.002833 and 0.000286.

The [offline ensemble](../../photo_score/triage/opening_ensemble.py) with uncompressed parameters reproduced every position in all 3,870 family orders from the training feature store. The largest absolute score difference was below `5.30e-7`. [Compressing](pack_joint.py) the 90 additional image matrices reduced uncompressed numeric data from 102,878,304 to 53,700,504 bytes. Six of those family orders exchanged two positions each. Both versions gave **identical final median scores for all 43,000 photographs**. This compares the network term alone. Deployment also requires checking the complete ranking including both linear terms and the app’s native measurements.

## Which five would the reviewers publish?

**On 104 changed development trips, both independent AI reviewers preferred the new selection on 45 and the released five on 36. They split on 23.** The other 38 development trips kept the same five. Agreement about repetitions also favored the candidate, though it still included a near substitute.

Twelve independent AI reviewers in six pairs each saw 52 anonymous comparisons from the 312 changed trips. Each comparison showed two rows of five photographs from the same trip. The second reviewer saw the reverse row order and a different shuffle inside each row. Neither saw the exact-frame answer keys or knew which ranking produced a row. A reviewer could prefer either edit or give a tie. Independently of preference, reviewers marked at most one pair per row that told much the same story, including a separate grade for near substitutes.

| Trips | Same five | Changed | Both prefer released | Both prefer trial | Split | Both tied |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 38 | 104 | 36 | 45 | 23 | 0 |
| Other training trips with each region held out | 80 | 208 | 70 | 91 | 46 | 1 |

On development trips the individual votes were 46 and 49 for the released five and 58 and 55 for the trial. The two rows received 103 and 105 votes by presentation order. On the other trips the released five received 92 and 94 votes and the trial received 115 and 113. Each reviewer group registered one tie on the same trip. No exact frame was added or removed from the reference edits by this comparison.

| Changed sets with a repeat | Released | Trial |
| --- | ---: | ---: |
| Development, either reviewer | 14 | 12 |
| Development, both | 12 | 6 |
| Development, both graded a near substitute | 1 | 1 |
| Other training trips, either reviewer | 38 | 29 |
| Other training trips, both | 24 | 18 |
| Other training trips, both graded a near substitute | 0 | 0 |

When both reviewers reported repetition they named the same exact pair in all 18 development cases and 38 of the 42 other cases. This is a set-level check on **changed openings only**. It measures neither all possible pairs nor the prevalence of repeats across all trips. The [full record](joint-review.json) stores both openings in ranking order using photo IDs numbered by ascending file digest. Reviews encode preference (0 released, 1 trial, −1 tie), each opening’s grade with frame IDs when flagged, and which edit appeared first. Unchanged sets have no reviews. Check the [replay](joint_review.py) without any photos or models.

```sh
uv run --offline --frozen python -m evals.selection.joint_review
```

## Full replay and decision before opening new trips

The shared offline ranker at `d0aa34e` reproduced **all 43,000 positions** of the chosen method on each of two runs. For each of five regional splits we loaded its three fitted models and used actual cached photo vectors, the previously measured 255 stage fields and the corresponding held-out weights. Both runs computed the unchanged Scene coverage order from those vectors before searching. Neither saw the reference edits. On every trip all positions from 31 through 100 matched the release. All 30 members were identical.

The largest absolute merit change on the 12,900 eligible photos was `6.944e-5` against the earlier research calculation. The two storage formats gave identical merits across all 43,000 photos. Median ranking times for 100 photos on this Mac with the features available in memory were 0.180 s at full precision and 0.208 s compact. This excludes photo encoding, feature loading and stage summaries. The complete result stayed at 689 / 1,435 / 2,410 on the 142 development trips at five / ten / thirty. There were 16 close pairs at five and zero added. The other 288 trips stayed at 1,309 / 2,961 / 4,879.

Use the compact format. Train on all 429 eligible albums with their out-of-fold inputs. The 3 original networks match the released model exactly. The final archive contains the 90 additional fits and both linear terms, 23 arrays and 52,223,494 bytes. With sorted keys, saving twice reproduced its SHA-256 `cd83b2278113e9d276c8b9cfae18c39af4428d4bff747a3807af16eb55f6a49e`. Reading it back preserved each tensor exactly. Use this file with the existing [Scene coverage](COVERAGE.md#protocol-frozen-before-collecting-the-test-photos) model `2f97e90f28013035eeb9500210939f843997f1795061297d5e72dce7798cf054`. Before scoring, check stage extraction on the installed scene weights against the earlier measurements. Freeze this choice regardless of the initialization sensitivity check.

### Prospective test · 21 December 2026

1. **Sample.** Apply the [same 90-day rules](SCALE.md#sampling-and-assumptions) to the unused reserve contributors. Exclude every previous contributor, including the initial 378, the longer seasons, and unsuccessful short-edit acquisitions. This leaves 39 in eight previously tested reserve regions. These regions remain wholly outside training. Take up to two passes, one new contributor per region per pass where possible, in the existing SHA-256 order of `travel-v3/{owner}`. This gives 12 candidates. The SHA-256 of their ordered (zero-based pass, zero-based position in the 301-candidate list) pairs serialized with Python `json.dumps` is `4057b6dcf1df4ba4bbff766b52626de6f9d14831067deada2ab8b15ef3233a71`. Apply the same license, availability, placeholder and duplicate checks, including the 2,040 additional folder-size images. Keep every complete trip of 100. Start at z084. No substitutions based on content or results. These are new contributors and images, with some geography shared with earlier tests.
2. **Answer keys.** Commit photo set digests and source rows before viewing. Use the [same brief](EDITOR.md#protocol-fixed-before-reviewing-photos) on two anonymous numbered sheets of 50 in file digest order. I choose ten, strongest five first. Only these ten decide the primary numbers. Two independent AI editors do the same, one on the same ordering and one using the [fixed shuffle](EDITOR-EXPANSION.md#additional-development-trips--19-december-2026). Lock each editor’s first ten before asking for 20 additional choices. These alternatives are for comparison only. Keep all filenames, rankings, metadata and other votes hidden. Freeze all choices before either ranking. Exclude these trips from future training and tuning.
3. **Product decision.** Compare against 0.6.14 Scene coverage with grouping off. Require strictly more primary matches of the strongest five at five, no fewer matches of ten at ten, equal membership on every trip at every budget from 30 through 100, zero unscored frames and no increase in total close pairs at five. A close pair exceeds 0.80 in the Vision cosine or its mean with the pooled SigLIP cosine. The search may introduce no new such pair within five. Keep all failures in the denominator. Only offer the new ranking as an option if these checks pass and CLI and desktop results agree. Leave the default alone.
4. **Main result.** At 30 slots require **at least nine of my ten exact choices on every trip**, independently of the short-edit decision. Report each trip and each repeat separately, the first budget reaching nine and the five- and ten-slot changes with descriptive 95% intervals from 20,000 paired whole-trip resamples using seed 20261221. Regions can repeat. The two rankings must have the same recall at 30.

## Independent AI edits before scoring

All twelve contributors yielded 100 photographs. The [manifest](joint-trips.json) contains eight reserve regions. Four have two contributors and four have one. Six trips use CC BY and six CC BY-SA. None of the 1,200 file or 48-pixel thumbnail digests occurred among the 76,740 previously checked photos. We verified all 48 original and reordered sheets against the sample. The [primary ten](joint-edits.json) and each [repeat editor's ten](joint-repeats.json) were sealed before asking the other editors to extend their selections to 30. Every shuffled number was mapped back into file digest order and checked against the sealed tens.

| Independent AI editor | Strongest five in five | Ten in ten | Strongest five in 30 | Primary ten in 30 | Trips at nine |
| --- | ---: | ---: | ---: | ---: | ---: |
| Same order | 38 / 60 | 73 / 120 | 57 / 60 | 108 / 120 | 8 / 12 |
| Shuffled order | 37 / 60 | 83 / 120 | 56 / 60 | 107 / 120 | 7 / 12 |

The same-order editor reached exactly 90% pooled. Four individual trips each fell one choice short. The shuffled editor reached 89.2% pooled. All three top tens shared 61 frames. This is a comparison of independent edits, with no use of either ranking. It illustrates the difficulty of the per-trip goal. The app still has to find the original ten on its own.

## Twelve new trips · 21 December 2026

**The app found 102 of my 120 exact choices (85%) in 30 slots per trip. Eight trips reached nine.** Both methods kept the same 30 on every trip. Neither met the 90% requirement. The car show on trip 87 was the hardest, with six matches. A uniform budget of 36 would reach 90% pooled. It would take 48 on every trip to pass all twelve.

| Offline method | Strongest five in five | Ten in ten | Ten in 30 | Trips at nine |
| --- | ---: | ---: | ---: | ---: |
| Apple Vision | 5 / 60 | 24 / 120 | 47 / 120 | 0 / 12 |
| SigLIP | 29 / 60 | 62 / 120 | 98 / 120 | 7 / 12 |
| SigLIP + Qwen | 29 / 60 | 61 / 120 | 99 / 120 | 7 / 12 |
| Scene coverage | 29 / 60 | 61 / 120 | 102 / 120 | 8 / 12 |
| Five together | 30 / 60 | 62 / 120 | 102 / 120 | 8 / 12 |

Each arrow goes from Scene coverage to Five together. The final two columns give matches in 30 and the rank of the ninth match against that editor's own ten. Both methods have identical counts and ninth ranks in these columns.

| Trip | Five | Ten | Primary in 30 | Ninth rank | Same order | Shuffled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 84 | 3 → 4 | 7 → 7 | 9 | 15 | 9 / 24 | 9 / 24 |
| 85 | 3 → 3 | 6 → 6 | 9 | 25 | 8 / 44 | 9 / 25 |
| 86 | 1 → 1 | 4 → 3 | 9 | 30 | 7 / 37 | 7 / 45 |
| 87 | 2 → 2 | 3 → 3 | 6 | 46 | 6 / 54 | 6 / 41 |
| 88 | 4 → 4 | 7 → 8 | 10 | 16 | 9 / 20 | 9 / 20 |
| 89 | 2 → 1 | 3 → 3 | 10 | 20 | 9 / 17 | 10 / 20 |
| 90 | 2 → 2 | 5 → 5 | 9 | 26 | 9 / 29 | 9 / 26 |
| 91 | 2 → 2 | 6 → 6 | 8 | 38 | 8 / 40 | 8 / 38 |
| 92 | 3 → 2 | 7 → 6 | 9 | 19 | 9 / 19 | 10 / 16 |
| 93 | 3 → 4 | 7 → 7 | 9 | 16 | 9 / 22 | 9 / 24 |
| 94 | 2 → 2 | 2 → 4 | 7 | 40 | 8 / 32 | 6 / 47 |
| 95 | 2 → 3 | 4 → 4 | 7 | 48 | 9 / 30 | 8 / 36 |

- At five, three trips improved, seven tied and two declined. The change was +1.67 percentage points (paired 95% interval −5.00 to +8.33). At ten the counts were two, eight and two, +0.83 points (−3.33 to +5.00). The intervals include zero. Among **all ten** choices, the first five contained 37 instead of 38. The slight gain depends on counting the strongest five as specified in advance.
- Within 30, both found 57/60 of my strongest five and 45/60 of the others. They missed five of the 61 unanimous choices. Trip 86 photo 75 ranked 54th. Trip 87 photos 60 and 14 ranked 41st and 54th. Trip 90 photo 66 ranked 53rd and trip 95 photo 4 ranked 36th. The only close pair at five under the predeclared rule, trip 95 photos 17 and 87, remained in both. The optional **Compare similar picks** tool uses a [different test](REPEATS.md).
- Against the second editor the opening changed from 30 to 30 and ten from 63 to 67. Against the shuffled editor those counts changed from 26 to 28 and 53 to 59. Each had 100/120 at 30 and seven passing trips. Neither replaces the target.
- We checked all 2,400 [ranking positions](joint-orders.json), every budget from 30 to 100, all 720 reference ranks across both methods and all three editors, and 240 pairs. No image was unscored. The [other three orders](joint-controls.json) are separate controls. Five together passed the short-edit criteria. It is optional in 0.6.15. Scene coverage remains the sample default.

### Verify without scoring

The first command verifies the [frozen records](frozen.sha256) using only Python's standard library. The second runs the paired comparison from the saved IDs and ranks with the project dependencies. Neither opens photos, creates new choices or runs an image model.

```sh
python3 -m evals.selection.frozen_inputs
uv run --offline --frozen python -m evals.selection.joint_audit
```

The CLI and the Mac app from the 0.6.15 ZIP each used a separate copy of the same cache with no installed models in the test profile. We ran nine configurations on twelve trips. Both scene methods ran with 5, 10 and 30 slots. The other three ran with 30. All 2,160 exported links matched desktop membership. All desktop positions matched the frozen orders. The 127 flagged pairs matched by position, photo and independent recalculation. All 7,200 inference records, including timestamps and row IDs, stayed byte-for-byte identical. The initial local measurements were made once for each required model output per file. No API calls were made.

To create the offline visual comparison or a portable desktop test with photos, use the local source albums and an unused output path. The tools copy or render the photos and read the same fixed answers and orders.

```sh
uv run --offline --frozen python -m evals.selection.joint_gallery --out five-together.html
uv run --offline --frozen python -m evals.selection.joint_replay --out twelve-trips
```

Open `START.html` to see frozen counts for any editor and method. To run the desktop engine, choose **Check my picks → All three AI edits → Open test folder** and open `Trips 84-95`. Select **Travel editor · Five together** with grouping off. **Use saved reviews** requires complete measurements. A new profile can obtain missing measurements locally with **Start Triage**. The first run with older Scene coverage data needs extra scene details for eligible albums. Existing scores and the three reference lists remain unchanged.
