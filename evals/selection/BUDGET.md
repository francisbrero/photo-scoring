# Does training for the review budget help?

## Plan before fitting · 20 December 2026

[Scene coverage](TRAIN-COVERAGE.md#what-is-learned) estimates how likely an editor is to include a photograph in an edit of five, ten or thirty. The 30-slot assessment asks where the **first ten** land. It does not award credit for recovering alternatives 11 to 30. A choice just below the review limit is worth the same as a first choice once the app finds it. A small change in order across the limit can matter more than a large change in confidence elsewhere.

Use the same 430 development and training trips, five held-out folds, inputs, three seeds, 22 epochs and original targets. Exclude Amsterdam from fitting. Leave the 91 test trips, their regions, the new folder sizes, extra edits, longer windows and all personal photographs out. Give each trip the same weight. Use the [existing decision](ALTERNATIVES.md#how-to-check-a-candidate) with the two original reference edits on 142 trips. Compare performance separately on the other 288 trips. Keep all comparisons offline.

1. Reproduce the three existing networks with their original loss. Also fit a control that normalizes the relative attractiveness of choices within each album. For each edit length, use the cross entropy between its normalized votes and the softmax of all 100 logits.
2. Fit a correction to the original loss that rewards placing a choice inside a fixed number of slots. Use the five-photo output against five-photo choices in five slots. Use the average of all three outputs against ten-photo choices in 30 slots, and compare with targeting the ten-photo output alone. Keep the original three inclusion losses active. Compare each change separately, then combine the five-slot and 30-slot changes.
3. For each set of scores, solve for a common cutoff that makes the sum of sigmoid inclusion probabilities equal to the budget. Use a fixed temperature of 0.6 in logit units. Differentiate through the common cutoff. Check cardinality, invariance to adding a constant, permutation symmetry, and the gradient against finite differences before fitting. Only training votes enter this objective. At evaluation always count exact frames in the actual discrete shortlist.
4. Compare the resulting predictions at full weight and averaged with those of the released networks. Keep the [same two linear estimates](ALTERNATIVES.md#what-the-alternative-model-measures) for the opening and the existing coverage inputs for the next fifteen choices. For a change to the opening preserve the exact set of 30. For the coverage comparison preserve the first fifteen and measure gains and losses at 30.
5. Check both editors separately, the count of edits reaching nine, the number of trips passing twice and log loss for individual inclusion in the first ten. The decision criteria remain unchanged. No new test trip or change to the product without a qualifying comparison.

The [implementation](fit_budget.py) adds a term to the [original training loop](fit_coverage_network.py). The within-album term uses half the original task weights and scales each cross entropy by the fraction selected. Each budget term subtracts the mean vote times the probability of inclusion, averaged over all photographs. With 100 frames this gives the five-slot term weight 0.05 and the 30-slot term weight 0.10 when expressed as fractions of the possible matches. The combined experiment uses the five-photo output and the mean of all three outputs for 30. The default training loop retains its original loss.

## Results

None of the ten changes reached the [development thresholds](ALTERNATIVES.md#how-to-check-a-candidate). Directly optimizing both limits recovered **663** of the 1,420 strongest choices in five slots and **2,391** of 2,840 choices in 30. The original networks recovered 678 and 2,410 under the same conditions. The best new totals at five and at 30 were 674 and 2,404, from different settings.

The first row uses the original networks with the **experimental** opening. The released opening itself recovers 657 at five and 1,419 at ten. Opening and coverage are separate tests. The last two columns check the same changes on the other 288 trips, out of 2,880 and 5,760 choices respectively. “+ control” averages the standardized outputs with the original networks before ranking.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original loss | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Within-album | 663 | 334 + 329 | 1,429 | 2,393 | 1,206 + 1,187 | 143 | 49 | 1,303 | 4,884 |
| Within-album + control | 666 | 337 + 329 | 1,429 | 2,404 | 1,212 + 1,192 | 151 | 52 | 1,313 | 4,893 |
| Five slots | 653 | 329 + 324 | 1,427 | 2,404 | 1,210 + 1,194 | 155 | 54 | 1,319 | 4,890 |
| Five slots + control | 670 | 339 + 331 | 1,429 | 2,403 | 1,211 + 1,192 | 154 | 54 | 1,318 | 4,885 |
| 30 slots using ten | 664 | 329 + 335 | 1,427 | 2,396 | 1,205 + 1,191 | 142 | 50 | 1,306 | 4,877 |
| 30 slots using ten + control | 674 | 337 + 337 | 1,426 | 2,395 | 1,205 + 1,190 | 142 | 48 | 1,304 | 4,889 |
| 30 slots using all three | 669 | 335 + 334 | 1,430 | 2,398 | 1,209 + 1,189 | 151 | 55 | 1,315 | 4,877 |
| 30 slots using all three + control | 674 | 339 + 335 | 1,429 | 2,393 | 1,207 + 1,186 | 145 | 51 | 1,309 | 4,887 |
| Both budgets | 663 | 336 + 327 | 1,426 | 2,391 | 1,205 + 1,186 | 143 | 49 | 1,313 | 4,876 |
| Both budgets + control | 668 | 336 + 332 | 1,428 | 2,390 | 1,206 + 1,184 | 145 | 50 | 1,323 | 4,876 |

The within-album loss improved the estimated probabilities on both samples. With the new estimates alone the shortlists missed 17 more picks on the 142 trips and gained five on the other 288 trips. Optimizing for 30 slots raised the prediction error in all three cases. These losses use the same [ten-photo calculation](VOTES.md#is-there-a-signal-in-a-second-vote) as the vote study. Lower is better.

| Training loss | Log loss on 142 | Log loss on 288 |
| --- | ---: | ---: |
| Original loss | 0.239583 | 0.235076 |
| Within-album | 0.235461 | 0.231174 |
| Five slots | 0.238061 | 0.233072 |
| 30 slots using ten | 0.250818 | 0.244979 |
| 30 slots using all three | 0.244464 | 0.239711 |
| Both budgets | 0.241337 | 0.237663 |

The training loop with no extra objective reproduced every weight and held-fold prediction of the first control fit. For the 75 new fits we checked the digest of the training votes against the expected fold exclusion. A separate calculation using the two editors’ exact positions reproduced every trip’s log loss. Recheck the [saved rankings](budget-orders.json) on the 142 trips offline without images or models.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/budget-orders.json
```
