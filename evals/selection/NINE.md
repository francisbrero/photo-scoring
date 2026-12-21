# Training for at least nine matches

## Plan before fitting · 21 December 2026

The [earlier budget experiment](BUDGET.md) encouraged expected recall using one inclusion probability per frame. The actual goal applies to an entire trip. It matters whether a single edit achieves nine exact matches. Two recovered photos can bring two different trips up from eight, or both can be spent on one trip that was already passing. Test a training objective that scores the event itself.

### Distribution over sets

Let `z` be a vector of 100 scores. Assign each **set of exactly 30 different photos** a probability proportional to the exponential of its sum of scores divided by temperature. The distribution is used only while fitting. At evaluation the app must produce one deterministic, ordered shortlist using images alone, with each region held out. There is no random retry.

For an observed ten-frame edit, split the photographs into the ten choices and ninety alternatives. Compute the probability of each possible number of matches with the following recurrence. Adding the next photo updates the total weight of sets of size k by adding the previous weight for k−1 multiplied by the photo’s weight. Initially only the empty set has weight one. For each match count h, multiply the first group’s weight for h by the second group’s weight for 30−h. Divide by the sum of these products over h. A shared shift to all scores and division of each photo’s two branch weights by their sum preserve these probabilities. Reverse the recurrence for gradients. Check the probabilities, expected count and derivatives against direct enumeration on small sets, finite differences and an independent calculation on 100 frames. Include the equal-score case, invariance to a common shift and permutation checks.

### Separate each edit

Use the original [430 albums and five regional folds](TRAIN-COVERAGE.md). The additional loss uses the individual ten-photo ballots whose mean gives each original training target. Weight all original ballots for one trip equally and all trips equally. Check this reconstruction at all three edit lengths. Mask the entire held-out region and Amsterdam. Exclude new finalists’ judgments, extra votes outside the original target, the 91 test trips and all personal photographs.

Retain the original network, three seeds, 22 epochs, optimizer, masking, dropout and three original inclusion losses. Start from the release setup. For the extra term take the mean of the three raw logits at each frame and use temperature 0.6, unless specified. Compare six separate changes. The scaling by 100 places a set-level log loss on the same per-frame scale as the original loss.

| Name | Term added per edit |
| --- | --- |
| Nine | Negative log probability of at least nine matches divided by 100 |
| Ten | Negative log probability of all ten divided by 100 |
| Hits | Negative expected number of matches divided by 100 |
| Chance | Negative probability of at least nine divided by 10 |
| Warm | Nine with temperature 1 |
| Middle | Nine using the ten-photo output alone |

Verify the unchanged control against the original weights and predictions. Freeze the fits before scoring. Check each update at full strength and in an equal blend with the original predictions. Preserve the [opening comparison](ALTERNATIVES.md) within the same 30, the [joint five-photo search](FIVE.md) as a separate check, and the original first fifteen for [coverage](COVERAGE.md). Report matches, edits reaching nine, trips passing twice, gained and lost choices and recurring misses. Recompute the held-out predictions independently. Use the existing criteria for any fresh trip or change to the app. A softer training objective cannot relax the exact-frame goal.

## Numerical checks

The [recurrence](nine.py) and [tests](../../tests/test_editor_nine.py) run on CPU with NumPy. We compared them with every subset on small problems and with direct numerical derivatives. Equal logits gave the expected hypergeometric distribution. Shifting every score by the same amount, permuting photos and reversing the ten choices preserved the result. Large score separations which make the requested event numerically impossible raise an error.

A separate full-sized implementation formed the coefficient polynomials directly. For each of the 100 photographs it formed them again with that photograph forced into the set. This gives another calculation of the derivative using inclusion probabilities. On 30 examples of 100 photographs the largest absolute differences in losses, gradients and count probabilities were below 0.000000000000001.

Reconstructing all three training targets from the individual edits yielded 1,377 ten-photo ballots. The original targets contain two each on 192 trips, three each on 96 and five each on 141 trips. Amsterdam is excluded. We checked equal weighting of trips by duplicating ballots up to a common group size. The loss supplied to the training network matched the independent direction checks within 0.000004, including the use of an average of three scores.

## Results

**Training directly for nine reduced the number of edits reaching nine from 155 to 139 out of 284.** That setting recovered 19 earlier misses and displaced 53 other choices. Its unblended ranking passed both edits on 47 of 142 trips, down from 53. The other objectives and their blends also fell short. Across all changes just one of the [206 recurring misses](PERSISTENT-MISSES.md) ever came back, photo 71 on x085. It was ninth on the first ballot. Three settings found it. None recovered a recurring miss below rank 40 or one of the six with four votes.

The opening tests change only the order of the app's original 30. The coverage test keeps the first fifteen fixed. The control row repeats the previous [alternative opening](ALTERNATIVES.md) and [joint search](FIVE.md), both using the same released set of 30. The current app has 657 matches in five and 1,419 in ten. Each row for a blend uses half the new and half the original predictions. The two columns at right count the 288 extra trips separately, always excluding the current region.

| Training | Sequential 5 / 10 | Joint 5 / 10 | At 30 | Gained / lost | Edits at nine | Trips passing twice | Other trips at 30 | Other edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 678 / 1,431 | 684 / 1,433 | 2,410 | 0 / 0 | 155 | 53 | 4,879 | 313 |
| Nine | 666 / 1,431 | 672 / 1,433 | 2,376 | 19 / 53 | 139 | 47 | 4,876 | 314 |
| Nine blend | 670 / 1,430 | 678 / 1,431 | 2,382 | 8 / 36 | 143 | 49 | 4,874 | 308 |
| Ten | 664 / 1,432 | 664 / 1,434 | 2,380 | 33 / 63 | 140 | 47 | 4,865 | 311 |
| Ten blend | 672 / 1,432 | 672 / 1,434 | 2,396 | 18 / 32 | 144 | 47 | 4,876 | 313 |
| Hits | 669 / 1,430 | 670 / 1,432 | 2,397 | 33 / 46 | 151 | 55 | 4,877 | 312 |
| Hits blend | 672 / 1,428 | 679 / 1,430 | 2,392 | 12 / 30 | 145 | 51 | 4,883 | 312 |
| Chance | 667 / 1,431 | 671 / 1,431 | 2,389 | 40 / 61 | 143 | 48 | 4,846 | 300 |
| Chance blend | 673 / 1,429 | 672 / 1,429 | 2,398 | 25 / 37 | 150 | 51 | 4,873 | 310 |
| Warm | 664 / 1,431 | 666 / 1,433 | 2,378 | 23 / 55 | 140 | 49 | 4,872 | 318 |
| Warm blend | 672 / 1,430 | 679 / 1,432 | 2,388 | 13 / 35 | 145 | 50 | 4,881 | 319 |
| Middle | 657 / 1,422 | 663 / 1,424 | 2,390 | 31 / 51 | 137 | 44 | 4,867 | 315 |
| Middle blend | 672 / 1,429 | 675 / 1,431 | 2,388 | 15 / 37 | 142 | 48 | 4,878 | 310 |

### Why a better training number can mislead

We checked the raw network after the ranking comparison. This diagnostic leaves out both the other models and the repeated-scene penalties. At the training temperature of 0.6 a random 30-photo set drawn using the original network scores would reach nine on an expected 100.34 of the 284 development ballots. The Chance objective increased that to 119.60. But simply **doubling all the original scores**, with no change in any ordering, raised the same expectation to 122.44. The deterministic top 30 stayed at 2,350 exact matches with 132 passing ballots. The raw Chance network found 2,341 and passed 122. The distribution during training can become more concentrated without moving better photos into review. A follow-up should hold the score scale fixed and measure which choices actually cross the cutoff.

### Verification

The 1,377 ten-photo training ballots on 429 eligible albums reproduced the saved targets. We verified the separate five- and thirty-photo targets as well. The repeated control fit reproduced every weight and held-out prediction. The largest absolute directional derivative error for the new terms was below 0.0000035. An independent polynomial calculation agreed to within 3 × 10⁻¹⁶ on the 100-photo examples. Replaying all 90 new fits and 15 controls in NumPy gave a maximum absolute difference below 0.000016. We verified the two decision tables and the recovered and displaced choices directly. The first 15 positions and exact 30-photo membership were preserved in their respective tests.

Replay the [sequential](nine-orders.json) and [joint](nine-sets-orders.json) decisions without images, a model or network access.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/nine-orders.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/nine-sets-orders.json
```
