# Can Scene coverage make a better first five?

Use only the [development folds](../../docs/plans/keeper-recall.md#what-remains-after-067). Each of the 142 trips has two fixed edits. Compare the five strongest choices with the first five suggestions and the full ten choices with the first ten and the first 30. A choice earns credit only for that exact frame. The 288 other training trips can supply examples from outside each validation fold. Amsterdam can be scored but cannot enter a fit. The 91 test trips and personal photos are excluded.

## How to check a candidate

The [screen](validation_screen.py) reconstructs the released counts from the [first fifteen](opening-orders.json) and the [changes to the remaining fifteen](context-changes.json). Within that second group, the frozen control records membership only. The first command checks those control counts. The second checks a [proposed order](alternatives-orders.json). Neither needs photographs, scores or model downloads.

```sh
uv run --frozen --offline python -m evals.selection.validation_screen
uv run --frozen --offline python -m evals.selection.validation_screen evals/selection/alternatives-orders.json
```

A new file must map every development trip key to its proposed first 30 positions, from best to last. Each number runs from 1 to 100 in ascending file digest order. Each list must contain 30 distinct numbers. Always predict each trip using a fit that excludes its whole fold. The check validates the positions and the decision criteria. It cannot verify the provenance of a model.

- To change the first five alone, recover at least 686 of 1,420 at five, more on each reference, and at least 1,419 of 2,840 at ten. Keep exactly the current 30 photographs on each trip.
- To change the 30, recover at least 2,467 of 2,840, improve both editors’ counts and retain at least 155 edits reaching nine and 53 trips reaching nine on both edits. Keep at least 657 at five and 1,419 at ten.

These are thresholds for deciding whether to test a change on new photographs. The goal still requires nine of ten on each new trip within 30 reviews.

## Results on development trips

Reordering the first 30 with extra evidence about nearby alternatives reached **678 of 1,420 at five**. The first and repeat counts rose from 329 and 328 to 342 and 336. This gained 92 picks and displaced 71 in 145 changed slots. The five fold changes were −6, +17, +2, +6 and +2. The ten-photo edit gained 97 and displaced 85, for 1,431 exact matches. Membership of the 30 never changed. The new first fives contained 15 pairs over the existing similarity threshold, down from 21. A similarity flag alone cannot tell whether two photos repeat the same story.

The change at five helped 38 trips, tied on 73 and hurt 31. Resampling paired trips 20,000 times with seed 20261220 gave a 95% interval of −7 to +50 matches at five and −17 to +41 at ten. These intervals describe this comparison. They do not account for exploring many settings.

**Why keep the release unchanged?** The 678-match result used the three networks already in 0.6.7. Repeating the same calculation with five more fits in place of those three gave 661 matches. Averaging all eight gave 664. None reached 686.

### What the alternative model measures

1. Compare photographs within a trip at several layers of PE-Core and FGAesQ. Center the normalized vectors within each layer and measure similarity to other photos. Summarize nearest similarity, concentration of attention on a few neighbors, changes of nearest neighbor and the agreement of the neighborhoods across layers.
2. Add those measurements to the existing 453 inputs. Fit regularized logistic models separately for the strongest five, the first ten and the original two editors’ first ten. Use an L2 coefficient of 1,600 and average the standardized predictions. Give this estimate a quarter of the weight, a separate five-photo fit a quarter and the average strongest-five prediction of the three album networks half.
3. Choose within the released 30. Penalize repeated scenes as in Scene coverage, using the existing protection against newly introduced similar pairs at five. For positions six to ten, give equal weight to the second opening estimate and Scene coverage. Retain the relative order of the remaining twenty.

### Other development comparisons

The columns show the **highest** observed counts in exploratory searches. The strongest setting at five may differ from the strongest at 30. The counts at five compare the strongest five choices of each edit. The counts at 30 compare all ten. The number in parentheses is the number of settings tried for that column. Repeated settings can produce the same order.

| What changed | In five, out of 1,420 | In 30, out of 2,840 |
| --- | ---: | ---: |
| Released Scene coverage | 657 | 2,410 |
| Combine existing scores in the opening | 661 (100) | Fixed |
| Train the first five with scene features | 668 (48) | Fixed |
| Learn choices between pairs, with or without extra weight on similar pairs | 663 (27) | 2,406 (27) |
| Adjust for subject, style and competition | 673 (60) | 2,408 (60) |
| Change when the scene model takes over and the penalty on repeats | — | 2,407 (55) |
| Estimate the chance another likely pick covers the scene | 670 (72) | 2,411 (72) |
| Learn corrections from image and text features | 664 (66) | 2,414 (66) |
| Compare representations across layers | 678 (64) | 2,406 (64) |
| Add posture, gesture and face capture quality | 679 (112) | 2,406 (112) |

Letting Scene coverage choose from the start with its usual penalties recovered 669 at five and 1,434 at ten, but 2,406 at 30. It replaced just 31 slots at 30, with 150 passing edits and 51 trips passing twice. The best observed change at 30, a small correction based on Perception Encoder features, gained seven choices on the first edit and lost three on the repeat. It reached nine on 154 edits and on both edits of 52 trips. That falls short on total matches, repeat hits and passing counts.

For the last row, we ran Apple Vision locally on the 16,388 public development and training images with a positive person signal. We summarized the positions of limbs, framing and clarity, without identifying or tracking people. The best opening recovered only one more match than the 678-match version. Neither the new measurements nor the alternative rankings are required by the app.
