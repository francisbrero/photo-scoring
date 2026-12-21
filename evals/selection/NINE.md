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
