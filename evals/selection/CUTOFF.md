# Which photograph should cross the review cutoff?

## Plan before fitting · 21 December 2026

[Training directly on the probability of nine matches](NINE.md) made the score scale matter even when the ranking stayed fixed. Here we will hold that scale fixed. For a missed choice we can also identify the exact frame that would have to move out to make room. Use those differences to learn when a swap is worthwhile.

### Competing sets

The general idea of [training from the top of a ranking](https://proceedings.mlr.press/v37/kar15.html) motivates the comparison. Our target permits one miss and more review slots than reference photos. Consider one actual ten-photo edit at a time. For a trial set of 30 let `score` be the sum of its photo scores and `shortfall` the number of matches it needs to reach nine, or zero when it has enough. Compare two sets.

- Find the set with the highest score among those with zero shortfall.
- Find the set with the highest score **plus** 0.20 times the shortfall. Including a penalty with a positive sign in this maximization makes a losing set a tougher competitor. The model has to give the first set enough extra score to outweigh the penalty.

Use the second maximum minus the first, divided by 50, as an extra training loss. This loss cannot be negative. If two sets differ by one swap, only the incoming and outgoing photos have a direct derivative. With a fixed subset of slots, count the fixed matches and optimize the remaining slots. For each feasible number of matches take the highest-scoring reference and non-reference photographs separately. Search over those counts. Where equal, prefer the larger match count and break photo ties by content order. This exactly solves both training comparisons for additive scores. The training loss is piecewise linear in those scores. There is no claim of convexity or of finding a global optimum in the network.

### Six comparisons

Standardize each of the three outputs across the trip, average them, then standardize that average again. Backpropagate through both normalizations. Use the existing [network training inputs, exclusions, optimizer, three seeds and five geographic folds](NINE.md). Keep the three original losses active. Do not fit on Amsterdam or use any test, additional season or private trip. No future app labels or personal selections enter training.

1. **Normalized probability.** Use the [exact probability loss](nine.py) on the standardized scores at temperature 0.35. This gives a reference for the effect of normalizing a soft objective.
2. **Nine.** Use the competing sets above.
3. **Ten.** Require ten in place of nine.
4. **Event.** Give every failing set the same 0.20 advantage, independent of how many choices it missed.
5. **Fixed opening.** Hold the first fifteen slots fixed and use the nine-match rule on the remaining slots. Use the mean of the standardized network score and the separately fitted linear estimate. Approximate the opening by the top fifteen [nested opening scores](SET-PROBABILITY.md) and use the mean of the two nested coverage readouts as the linear estimate. Exclude both the training trip's own region and the outer evaluation fold from these inputs. Never supply the actual reference as the opening.
6. **With repetition cost.** Use the same fixed opening. Subtract the [production cost](../../photo_score/triage/coverage.py) against those fifteen photographs, at the strength applicable at rank 30. Hold the cost fixed during training. During evaluation always use the real opening and update the costs after every choice as the app does.

Verify both maxima and gradients by enumeration on small examples, including fixed choices, ties and sets that already pass. Verify positive-scale, shift and order invariance where the outputs are nonconstant and the optimum unique. Recompute the released control and check the held-out predictions independently. Report the same [sequential and joint opening tests](NINE.md), 30-slot coverage, both editors, passing trips and recurring misses, at full weight and blended equally with the original. Apply the [same independent thresholds](ALTERNATIVES.md#how-to-check-a-candidate) to every result. Neither metric nor training regime can be selected using prior test trips.

## Verification before scoring

[The fixed-budget loss](cutoff.py) sorts the remaining reference photos and the remaining other photos separately. For any proposed number of matches, the two prefixes give the highest scoring eligible set. Compare the best passing choice with the highest score after adding the specified loss. This handles fixed photos on either side of the distinction. The derivative is the difference of the two membership vectors away from ties.

[Direct enumeration](../../tests/test_editor_cutoff.py) checked both objectives, the selected counts and the derivative on small sets. Ties prefer more matches, then earlier positions within each group. All 1,377 ten-photo edits outside Amsterdam reproduced the originals’ training counts. On a numerical check of the six objectives, directional derivatives agreed within 0.000000002. Rerunning the unmodified training control on the first fold with seed 12 reproduced the original weights and every held-out prediction exactly.
