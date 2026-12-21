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
