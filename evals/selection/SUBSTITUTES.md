# Avoiding near substitutes in an edit of five

## Development plan · 21 December 2026

The [earlier set search](FIVE.md) allowed a similar pair to survive if it already appeared in the released five. Its extra penalties also treated two pictures of the same story as repeats even when they gave quite different views. The [pair study](STORIES.md) distinguishes similar stories from near substitutes. Some examples in the released five are strikingly close. Test a strict exclusion for the latter and measure the cost in exact choices.

Use the same [development criteria](ALTERNATIVES.md#how-to-check-a-candidate), two original edits, per-fold estimates and exhaustive search of 30 choose five. Keep positions six to thirty in the previous alternative order after moving the chosen five to the front. Always retain all 30 photos and prohibit newly introduced pairs above 0.8 on the original similarity measure. Keep test and private images outside the study. Use the existing [pair predictions](STORIES.md#withheld-predictions-on-pairs) trained only on other regions of the 288 training trips. Never train on pair grades for the development trips.

1. Compare the earlier utility maximizer with a rule that forbids **all** pairs over 0.8, including those in the released five. With the original and the stricter rule separately, exclude sets with any predicted probability of a near substitute at or above 0.5 (primary), 0.75 or 0.90. Use the average of the logistic and boosted estimates. When no five photos can satisfy the added constraints, first minimize the number of violations, then maximize the same utility.
2. As a check on threshold effects, apply a cost instead of excluding near substitutes. Take the sum of the predicted probabilities, then separately the sum of their squares, for the ten pairs. Use multipliers 0.25, 0.5 and 1.0. Keep the original similarity rule for these comparisons.
3. For each of the 14 settings report both edits, total exact matches at five and ten, the number of remaining close pairs, changes on the other 288 trips with each trip's fold excluded and any fallback cases. Repeat the comparisons with the five [other initializations](MARGINALS.md) and with all eight. Verify a separate direct calculation on small pools including infeasible constraints.
4. Only consider a fresh test if the setting meets the five-photo criteria and introduces no new close pair. Report initialization sensitivity even for a passing method. Before a change to the app, separately review repetitions on the changed openings in a new blind comparison.

## Results

**The strict rule cut the count of visually close pairs from 16 to zero and cost 15 exact choices.** It replaced 18 positions on ten development trips. Six trips lost matches across the two edits, four changed without losing or gaining, and the other 132 were unchanged. A descriptive paired interval across trips for the change in matches is −30 to −3 (20,000 draws, seed 20261221). With the other five initializations the loss was 13. With all eight it was 12. None of the 42 settings reached 686. All kept 2,410 of the original choices in 30 slots.

The two examples in the [viewer](STORIES.md#inspecting-the-first-five) show why. On x007 the strict rule broke up the portraits but kept 14 and removed 100, the frame both AI edits preferred. On x050 the bicycles remained together because their similarity was 0.791, just below the exclusion threshold. The learned probabilities of a near substitute were only 0.023 and 0.106 respectively. These examples were inspected after the rules were fixed. They were never training data for the pair classifier.

The learned rule found 202 of the 61,770 pairs among the 30 candidates above or at 0.5. None were among the 1,420 pairs in the five chosen by the original set search. Its highest estimate there was 0.106. All three thresholds produced exactly the same results as leaving the additional threshold off, under both rules and all three groups of fits. Each of the **Original** and **Strict** rows therefore covers four settings. No trip needed a fallback. Independent exhaustive calculations on small pools verified 560 decisions, including 146 with infeasible constraints.

The first three fits use the release initializations. The next five are separate fits. The last group uses all eight. The final two columns cover the 288 training trips, each with its entire region withheld. Close pairs count only the original visual threshold on the 142 development trips.

| Fits | Extra rule | In five | First + second | In ten | Close pairs | Other trips in five | Other trips in ten |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Three | Original | 684 | 343 + 341 | 1,433 | 16 | 1,300 | 2,959 |
| Three | Strict | 669 | 336 + 333 | 1,430 | 0 | 1,293 | 2,961 |
| Three | Probability × 0.25 | 684 | 343 + 341 | 1,433 | 16 | 1,298 | 2,959 |
| Three | Probability × 0.5 | 682 | 342 + 340 | 1,433 | 15 | 1,298 | 2,959 |
| Three | Probability × 1.0 | 682 | 342 + 340 | 1,433 | 15 | 1,295 | 2,959 |
| Three | Squared probability × 0.25 | 684 | 343 + 341 | 1,433 | 16 | 1,300 | 2,959 |
| Three | Squared probability × 0.5 | 684 | 343 + 341 | 1,433 | 16 | 1,300 | 2,959 |
| Three | Squared probability × 1.0 | 684 | 343 + 341 | 1,433 | 16 | 1,300 | 2,959 |
| Five | Original | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five | Strict | 651 | 330 + 321 | 1,432 | 0 | 1,300 | 2,959 |
| Five | Probability × 0.25 | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five | Probability × 0.5 | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five | Probability × 1.0 | 663 | 335 + 328 | 1,436 | 14 | 1,305 | 2,957 |
| Five | Squared probability × 0.25 | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five | Squared probability × 0.5 | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five | Squared probability × 1.0 | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Eight | Original | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| Eight | Strict | 657 | 333 + 324 | 1,428 | 0 | 1,301 | 2,957 |
| Eight | Probability × 0.25 | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| Eight | Probability × 0.5 | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| Eight | Probability × 1.0 | 667 | 337 + 330 | 1,432 | 15 | 1,309 | 2,956 |
| Eight | Squared probability × 0.25 | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| Eight | Squared probability × 0.5 | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| Eight | Squared probability × 1.0 | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |

The [ten distinct development orders](substitutes-orders.json) reproduce all 42 comparisons. Exclusion thresholds and squared penalties repeat the corresponding original or strict row. Linear penalties that match the original counts also repeat that row’s order. The short and full decisions use separate comparisons. The full decision always uses the released order.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/substitutes-orders.json
```
