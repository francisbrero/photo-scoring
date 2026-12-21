# Which photograph matters inside the local model?

## Plan before collecting the other 398 trips · 21 December 2026

The [pilot](RIVALS.md#pilot-results--32-training-trips) separated a bad answer from useful evidence. The model chose the same photograph for opposite requests 997 times, yet a fit to its internal comparisons picked up 40 of 98 exact choices the app missed. That result alone does not establish that the estimates help the app. A set of thirty random photos would recover 29.4 of those misses on average.

Use exactly the pilot setup for the remaining trips. Keep the two random groups of opponents per photo, both directions, both questions, visible image area, local four-bit model and all attention heads fixed. Compute the four comparisons without providing filenames, existing predictions or choices to the model. Reuse the 32 verified inputs from the pilot. Verify their export path by processing one complete trip again. Seal the photo identities, model and layouts before collecting new answers and freeze all outputs before evaluating. Keep the extra seasons, previous or reserved tests and private pictures out.

### What changes when the question or opponents change?

For each question, position on the question and measurement, remove the mean of each letter in each presentation of a trip, using all ten groups. Follow each picture when the positions change. Average its two directions within each of the two opponent groups. The mean across both groups gives exactly the pilot measurement. Use no learned choice of layer, head or letter.

- Report the answer repetitions and number of keep and cut decisions pointing to the same picture. Compute the direct result from a ridge regression on all four sets of head measurements as in the pilot. Fit each training column's root mean square, clip to ±5 and give each of the 3,584 columns the same prior weight. Use the same linear kernel divided by the number of columns and the same diagonal penalty 1. Use the first two edits only. Verify this implementation against the pilot forecasts on all 32 pilot trips using only the other pilot folds.
- Try each of the four pilot feature groups and their concatenation as additions to the current predictions. Separately try the mean over the two questions and the difference between them. Also try the absolute difference between the two opponent groups and the mean absolute forward versus reverse difference over groups. The last two measure sensitivity to opponents and order. Compare combining both sensitivities with the mean, for a total of ten inputs.
- For each input subtract each column’s mean within the trip and divide by its root mean square with a floor of `1e-5`. Clip to ±5. Center again within each trip and scale the rows to unit root mean square length. In the combined measurement give the three parts equal weight. No album, photo identifier, position or earlier editor decision is a feature.
- Run the same [one-step corrections](CAPTIONS.md#does-this-recover-the-right-pictures) with all three target combinations, penalty 1.5, 13 conjugate gradient iterations, and two weights of 0.06 and 0.16. Use the five regional folds including the pilot trips in their original folds. Exclude Amsterdam from every fit. A validation trip never contributes to its own model. The correction for the short edit keeps the 30 photos and the comparison at thirty keeps the first fifteen. Compare both reference edits on the same 142 development trips. Report separately the other 288 training trips, with the corresponding region excluded. These include the pilot.
- Measure both opening budgets, total matches at thirty, changes from the current app, passing edits, trips reaching nine twice and [recurring misses](PERSISTENT-MISSES.md). Report every method family. A new method must satisfy the [existing requirements](ALTERNATIVES.md#how-to-check-a-candidate) to justify a prospective comparison. A pilot result, per-head correlation, diagnostic on training trips or pooled hit rate alone cannot pass the product goal.

### Verification on the original pilot

All 43,000 file digests are distinct. We fixed the two opponent groups and their reversed presentations for all 430 trips, and verified that the 32 pilot trips had exactly the original layouts. On those 32 trips, the [per-photo means](evidence.py) matched the original calculation exactly. [Tests](../../tests/test_editor_evidence.py) follow each photo through both reversals and changes in opponents, add artificial preferences for letters, exchange presentation orders and check the response to identical questions and nearly constant columns.

The larger direct fit can solve a system with 3,584 rows using one block of a hundred photos at a time. On the pilot the largest absolute prediction difference against the original dual fit was below `8e-15`. All 3,200 positions matched and no answer labels entered the calculation of the features.

## Results · 21 December 2026

**No setting qualified.** On the 142 development trips, the direct model picked up 120 choices the app missed and gave up 635 that it had right. Adding a small correction was less disruptive. The best setting at 30 gained 18 and lost 22. Leave the app unchanged.

### Reversing the same group

On the first 100 pilot photos a second run reproduced all saved head measurements, letter logits and probability normalizers exactly. The completed study covered 430 trips, including the 32 from the pilot. Each of the 8,600 groups appeared twice. The preferred keep and the preferred cut pointed to the same photograph in **12,970 of 17,200** presentations. The counts below take the largest logit among the ten offered letters. On reversal, the same letter always refers to a different picture.

| Question | Same photo after reversal | Same letter after reversal | Chose H, I or J across both orders |
| --- | ---: | ---: | ---: |
| Keep | 136 / 8,600 | 2,904 / 8,600 | 16,155 / 17,200 |
| Cut | 107 / 8,600 | 3,183 / 8,600 | 16,482 / 17,200 |

### Direct predictions

We rebuilt the input order by digest, checked the per-fold training scales and recomputed every prediction with a separate sum over heads. The largest relative residual in the five linear solves was below `1.4e-14`. We counted exact picks against both edits, giving each trip the same budget.

| Budget | Development matches | First + repeat | Gained / lost vs app | Other 288 trips |
| --- | ---: | ---: | ---: | ---: |
| Five | 453 / 1,420 | 216 + 237 | 128 / 332 | 829 / 2,880 |
| Ten | 980 / 2,840 | 485 + 495 | 247 / 686 | 2,068 / 5,760 |
| Thirty | 1,895 / 2,840 | 945 + 950 | 120 / 635 | 3,995 / 5,760 |

At 30 the direct prediction recovered 41 of the 206 [recurring misses](PERSISTENT-MISSES.md). Only 22 of 284 edits reached nine, and only three trips did so twice. On the other 288 trips, 70 edits reached nine and 13 trips did so twice.

### Small changes to the existing scores

The opening comparison reorders the same 30 photos and counts exact matches at five and ten. Its unmodified [control](ALTERNATIVES.md) has 678 of 1,420 at five and 1,431 of 2,840 at ten. The coverage comparison keeps the first fifteen fixed. Its control is [the release](COVERAGE.md), with 2,410 of 2,840, 155 edits reaching nine and 53 trips reaching nine on both edits.

Each row shows the setting with the most matches at five and separately the setting with the most at 30. The columns from “Thirty” on describe that second setting. The last two columns check it on the other 288 training trips, with the corresponding region withheld. Those trips have 5,760 reference choices and 576 edits. The setting names give the input, the [target combination](CONTACT.md#results--21-december-2026) and the weight.

| Measurements | Opening setting | Five / ten | Coverage setting | Thirty (first + repeat) | Gained / lost | Edits at nine | Trips twice | Other trips at 30 | Other edits at nine |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole question | `question-value-tall-0.06` | 666 / 1,428 | `question-value-short-0.16` | 2,402 (1,205 + 1,197) | 49 / 57 | 147 | 47 | 4,879 | 322 |
| Final token | `last-value-tall-0.06` | 663 / 1,427 | `last-value-short-0.06` | 2,400 (1,210 + 1,190) | 16 / 26 | 150 | 47 | 4,875 | 306 |
| All four measurements | `all-focus-0.06` | 653 / 1,423 | `all-short-0.06` | 2,406 (1,213 + 1,193) | 18 / 22 | 146 | 45 | 4,895 | 314 |
| Shared or different across questions | `contrast-tall-0.06` | 657 / 1,431 | `common-short-0.06` | 2,404 (1,212 + 1,192) | 18 / 24 | 146 | 45 | 4,894 | 314 |
| Opponent or direction sensitivity | `opponents-tall-0.06` | 670 / 1,420 | `direction-tall-0.06` | 2,402 (1,212 + 1,190) | 21 / 29 | 147 | 46 | 4,894 | 316 |
| All three sources | `joint-focus-0.06` | 659 / 1,421 | `joint-tall-0.06` | 2,398 (1,206 + 1,192) | 16 / 28 | 144 | 47 | 4,886 | 309 |

Across all 60 settings, the number found at 30 ranged from 2,362 to 2,406. Their union recovered ten of the 206 recurring misses, including eight originally ranked below the first 40. It recovered none of the six recurring misses that all four reviewers picked. At five the union recovered 34 of the 519 recurring misses. Each union combines multiple experimental shortlists.

No ranking improved on the unmodified alternative at five. The best setting there recovered 335 choices for each editor. The training sample and the development trips sometimes favored different corrections. For example, `last-attention-tall-0.16` led the training sample with 4,911, compared to 4,879 for the release. On development it found 2,391 of 2,840. We did not open a new test set.

Run the exact development comparisons from the saved decisions without downloading photos or a model.

```sh
uv run python -m evals.selection.validation_screen evals/selection/evidence-direct.json
uv run python -m evals.selection.validation_screen --paired evals/selection/evidence-orders.json
```
