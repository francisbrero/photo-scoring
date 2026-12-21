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

## Results

**Every new setting lost more exact choices than it found.** Training with a margin for reaching nine added 32 matches, dropped 62 and reduced the number of passing edits from 155 to 138. The closest blends, normalized probability and event, lost eleven matches each. No setting found any of the [206 recurring misses](PERSISTENT-MISSES.md). None improved on the best earlier [five-photo result](ENSEMBLE.md).

The hard nine-match comparison did improve the log loss for individual photos in ten-photo edits, from 0.239583 to 0.236034 on the first 142 trips and from 0.235076 to 0.232168 on the additional 288. This measure averages over all photos including those far from the cutoff. At the actual cutoff it lost matches on both reference edits on the first 142 trips. The fixed-opening blend passed both edits on one more trip but missed thirteen additional choices and passed six fewer edits.

The control has the [alternative opening](ALTERNATIVES.md) or its [joint choice](FIVE.md) within the same 30. The coverage comparison starts with the released first 15. Each row has 1,420 strongest choices in five slots, 2,840 at ten and thirty, 284 edits and 142 trips. The last two columns are separate checks on the other 288 albums, with 5,760 choices and 576 edits. “+ control” averages the standardized network predictions before combining with the linear estimates.

| Setting | Sequential 5 | In 10 | Joint 5 | In 10 | In 30 | First + second | Found / lost | Edits at nine | Trips twice | Other in 30 | Other at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 678 | 1,431 | 684 | 1,433 | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 | 4,879 | 313 |
| Normalized probability | 653 | 1,428 | 654 | 1,426 | 2,387 | 1,196 + 1,191 | 34 / 57 | 142 | 45 | 4,860 | 305 |
| Normalized probability + control | 664 | 1,431 | 662 | 1,431 | 2,399 | 1,205 + 1,194 | 20 / 31 | 149 | 48 | 4,879 | 310 |
| Nine | 654 | 1,430 | 662 | 1,432 | 2,380 | 1,195 + 1,185 | 32 / 62 | 138 | 46 | 4,864 | 304 |
| Nine + control | 671 | 1,428 | 676 | 1,430 | 2,398 | 1,209 + 1,189 | 15 / 27 | 148 | 52 | 4,888 | 314 |
| Ten | 658 | 1,429 | 666 | 1,431 | 2,383 | 1,198 + 1,185 | 35 / 62 | 141 | 44 | 4,858 | 307 |
| Ten + control | 677 | 1,430 | 680 | 1,432 | 2,385 | 1,199 + 1,186 | 15 / 40 | 141 | 45 | 4,880 | 315 |
| Event | 657 | 1,429 | 659 | 1,431 | 2,389 | 1,200 + 1,189 | 33 / 54 | 141 | 50 | 4,858 | 301 |
| Event + control | 672 | 1,427 | 670 | 1,429 | 2,399 | 1,208 + 1,191 | 20 / 31 | 146 | 52 | 4,881 | 310 |
| Fixed opening | 665 | 1,427 | 670 | 1,428 | 2,381 | 1,194 + 1,187 | 22 / 51 | 143 | 51 | 4,872 | 315 |
| Fixed opening + control | 662 | 1,429 | 668 | 1,431 | 2,397 | 1,205 + 1,192 | 14 / 27 | 149 | 54 | 4,879 | 314 |
| Fixed with costs | 664 | 1,422 | 664 | 1,423 | 2,391 | 1,204 + 1,187 | 23 / 42 | 148 | 51 | 4,881 | 319 |
| Fixed with costs + control | 665 | 1,427 | 670 | 1,427 | 2,394 | 1,206 + 1,188 | 15 / 31 | 150 | 52 | 4,882 | 318 |

### Verification

The 90 new fits used all six objectives, three seeds and five folds. An independent NumPy replay of the saved weights including the 15 controls agreed on every held-out prediction within 0.00001. The opening proxy and linear estimates were verified against the nested training folds. We checked both decision tables, the gains and losses and the recurring misses separately. No setting met the [requirements for a new trial](ALTERNATIVES.md#how-to-check-a-candidate).

Recalculate the comparisons without images or model weights.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/cutoff-orders.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/cutoff-sets-orders.json
```
