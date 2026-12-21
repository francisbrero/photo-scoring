# Which frames differ from what the rest of the trip would predict?

## Before fitting · 21 December 2026

Of the [181 missed choices](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026) outside all the recorded development shortlists, the median original position was 56. This diagnostic uses both original votes per trip and counts a shared choice twice. The single SigLIP quality rating put 55 of these choices in its first 30. It also suggested 1,709 photos from outside the union to recover those 55 votes. Treat these numbers only as a diagnosis. No information about the missed choices or the union enters fitting or selection.

Test whether disagreements between **existing measurements** can identify a stronger frame among visually similar ones. For instance, the surroundings can be predictable given the subject while the lighting or moment is unusual. The [earlier contrast study](CONTRAST.md) changed the representation fed into a network. Here the saved scores, network outputs, similarities and answers stay fixed. No photos, inference or further editorial decisions are needed.

1. Reuse the 430 public development and training albums and [five regional folds](TRAIN-COVERAGE.md). Exclude Amsterdam from fitting. The [held-out scores](NESTED.md#splits) for training omit both the album's fold and the evaluation fold. Recheck the membership and the complete released ranking, including order after 30, before evaluating new decisions. Keep all test trips, personal photos and extra votes outside this experiment.
2. On each trip make three similarity matrices. The first averages SigLIP, Vision, FGAesQ and style. The second averages the two Qwen views, PE-Core and relative topics. The third uses all six visual views. Center each component and scale it by its mean squared length. Remove any negative eigenvalues introduced by half precision. Within each matrix predict each photo from the other 99 using ridge regression with an intercept and penalty 0.25. Exclude the photo itself from the fit. Check the calculation against explicitly dropping one observation at a time.
3. **Geometry** uses measures of the spread of the prediction weights and of the prediction errors on all ten representations. **Scores** uses signed errors in the saved SigLIP rating, four visual estimates and three nested logits, including comparisons relative to the spread of nearby alternatives. **Together** concatenates these two groups. Inputs are standardized within each album. No fit uses photo order, filenames, hashes or a model of the editor's identity.
4. Fit a correction to the original nested ten-choice log odds using the same fractional ballots as Scene coverage and a separate intercept per album so expected selections sum to ten. Compare L2 penalties 200 and 1,600. Convert the correction back to the original score scale using the training fold's positive calibration slope. Apply either half or all of it to the frozen coverage estimate. The primary comparison uses **Together, 1,600, full**. Keep the first fifteen and the existing subject and repetition penalties for all twelve comparisons.
5. Apply the [unchanged screen](ALTERNATIVES.md#how-to-check-a-candidate) to both original edits of all 142 development trips. Report counts at 30, gains, losses and the number reaching nine. Check the other 288 using their own held-out predictions. Count the 181 previous misses only after freezing new orders. Even a qualifying result here would require a new independent test.

## Result · 21 December 2026

**Keep the current ranking.** The primary change recovered 18 choices but lost 25. It reduced the number of edits reaching nine from 155 to 149. All twelve trials fell short on the development trips. None placed a single new photo beyond those already covered by the [680 saved comparisons](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026). This rules out these particular adjustments for the 181 misses. It leaves open whether the actual details in the scene can separate alternatives.

The first totals count exact matches out of 2,840. *Nine* counts edits reaching nine out of 284. *Both* counts trips where both edits reached nine out of 142. Swaps count photos, while gains and losses count choices, including both votes on shared picks. The last column counts matches out of 5,760 on the other 288 trips. No trial changed the first five or ten.

| Inputs | Penalty | Weight | Matches | Nine | Both | Swaps | Won / lost | Other 288 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Scene coverage | — | — | 2410 | 155 | 53 | 0 | 0 / 0 | 4879 |
| Together | 1600 | 1.0 | 2403 | 149 | 50 | 129 | +18 / −25 | 4886 |
| Together | 1600 | 0.5 | 2400 | 148 | 49 | 63 | +7 / −17 | 4879 |
| Together | 200 | 1.0 | 2403 | 147 | 48 | 150 | +21 / −28 | 4885 |
| Together | 200 | 0.5 | 2399 | 145 | 47 | 81 | +12 / −23 | 4876 |
| Geometry | 1600 | 1.0 | 2400 | 148 | 48 | 119 | +15 / −25 | 4882 |
| Geometry | 1600 | 0.5 | 2402 | 149 | 49 | 68 | +11 / −19 | 4887 |
| Geometry | 200 | 1.0 | 2398 | 147 | 48 | 137 | +18 / −30 | 4885 |
| Geometry | 200 | 0.5 | 2402 | 149 | 49 | 72 | +11 / −19 | 4879 |
| Scores | 1600 | 1.0 | 2400 | 151 | 52 | 66 | +7 / −17 | 4882 |
| Scores | 1600 | 0.5 | 2405 | 152 | 51 | 33 | +4 / −9 | 4872 |
| Scores | 200 | 1.0 | 2399 | 149 | 51 | 82 | +9 / −20 | 4882 |
| Scores | 200 | 0.5 | 2404 | 151 | 51 | 39 | +4 / −10 | 4876 |

All 43,000 original positions matched before comparison. The prediction archive was locked before counting choices. An independent check solved the album intercepts by bisection, checked the gradients and regional exclusions for all 30 fits, and verified the 559,000 positions including the control. Counts agreed with the existing validation screen. This used only previously stored numbers. The app, answer keys and previous rankings are unchanged.

The local archive of seven input tables has manifest SHA-256 `af09b7b7b5c74d37a1ea03382503dac1849c1bac5a7749b1e8c2aed4e2fb59ba`. The trial archive manifest has SHA-256 `748e5b178daef7bb7add443b8525c00be7057a410770d805506ecda5142d3150`.

## Follow-up before fitting · What changed between similar frames?

The first study summarized **how much** a photo differed and compared a few existing scalar estimates. Two photos can differ by similar amounts for very different reasons. Check whether learning **which differences matter** helps. Use only the same frozen numbers and five regional splits. All 103 test trips, personal photos and extra votes stay out.

* Use the six existing blocks of image measurements, in the order SigLIP, Vision, two Qwen summaries, PE-Core and FGAesQ. Center each block across the trip and scale to unit root mean square row length. Concatenate with equal weights, dividing by the square root of six. This gives the control.
* Use the same three leave-one-out weight matrices as in the first experiment. Subtract the estimate from other frames from each complete 7,808-dimensional vector. Either scale the differences within the trip as a whole, or normalize each row separately to retain just its direction. Leave constant rows at zero. This yields six alternative representations.
* For each held region use the calibrated ten-choice logits that exclude that region and each training trip's own region. Shift each album to ten expected choices. Fit a single penalized logistic regression step, accounting for the changing intercept on each trip. Use the existing fractional ten-choice targets. The two penalties are 1.5 and 15. Require a relative linear system residual below 0.0001 or report a failure at 120 iterations. Check against direct solutions on synthetic albums and independent multiplication on the real numbers.
* Convert the change in log odds to the existing coverage scale using the held fold’s fitted positive slope. Apply half or all of it. Keep the first 15 and the existing penalties for subject and visual repetition. The primary proposal uses **subject neighbors, direction only, penalty 15, full change**. Lock all 28 rankings before counting. Check exact matches, passes, gains, losses and the 181 prior misses using the [same decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) as before.

### Direction results

The specified variant lost seven choices. Four of the 28 trials improved on the current method in the development sample, by two to five choices. Even the best result falls 52 short of the 2,467 required to advance. The table includes the highest development count in each family, so those rows are optimistic.

| Difference | Penalty | Fraction | In 30 / 2,840 | Edits ≥9 / 284 | Both / 142 | Swaps | Choices gained / lost | Other 288 / 5,760 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Current | — | — | 2410 | 155 | 53 | 0 | 0 / 0 | 4879 |
| Subject, unit length (specified) | 15 | 1 | 2403 | 150 | 50 | 87 | +15 / −22 | 4873 |
| Control | 1.5 | 1 | 2408 | 153 | 52 | 206 | +34 / −36 | 4878 |
| Subject | 15 | 0.5 | 2405 | 149 | 50 | 44 | +8 / −13 | 4870 |
| Subject, unit length | 15 | 0.5 | 2410 | 151 | 51 | 47 | +11 / −11 | 4871 |
| Style | 15 | 0.5 | 2414 | 155 | 52 | 36 | +11 / −7 | 4881 |
| Style, unit length | 15 | 0.5 | 2412 | 155 | 52 | 35 | +8 / −6 | 4880 |
| All | 15 | 0.5 | 2412 | 152 | 51 | 39 | +11 / −9 | 4877 |
| All, unit length | 15 | 0.5 | 2415 | 156 | 53 | 41 | +12 / −7 | 4878 |

At most 59 trips reached nine on both edits (all, unit length, penalty 1.5, full change). That version lost nine choices overall. Across all versions only five distinct photos entered a shortlist from outside the union of 680 earlier trials. One of those photos matched one of the 181 previously unreachable choices. It had originally ranked 45th.

All 70 fits met the requested tolerance by iteration 29. An independent calculation verified the linear equations (largest relative residual 0.000055), estimated corrections (maximum discrepancy under 0.000005) and all 1,204,000 positions in the locked rankings. The SHA-256 of the ranking manifest was `eb8c2863157f11ac25489cc6f6f17540f7c2b9e7ecadbcae870b1f661480fa75`. No change to the app or the held-out benchmark.
