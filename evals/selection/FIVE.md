# Selecting the first five together

## Development plan · 21 December 2026

The [repetition test](STORIES.md#repetition-in-the-first-five--21-december-2026) found a real problem in the opening. The extra penalty used there made almost no difference on five-photo edits. A close visual substitute is only one possible kind of repetition. The original selection also locks in the first photograph before estimating its effect on the four that follow.

Use the same [alternative opening estimate](ALTERNATIVES.md) for all 430 development and training trips. Restrict changes to the first 30. Use the same two independent edits, five folds, original [quality checks](ALTERNATIVES.md#how-to-check-a-candidate) and [training-only pair estimates](STORIES.md#fitting-details--21-december-2026). No development repetition grade goes into the selection rule or training. Keep private photos, new test data and the other studies’ additional images out.

- Compare two candidate pools, the first ten of the opening alternative or all 30. Enumerate all 252 or 142,506 sets of five for each trip. Forbid pairs with the existing similarity above 0.8 unless both pictures were already in the released five. Report the actual number of such pairs and whether any new ones were introduced. Check the result against a separate brute-force calculation on a small example.
- Maximize the sum of the five opening estimates less the sum of all ten pair costs. The base cost uses the original 0.25 weight on the two-thirds power of the combined visual and subject cost for that pair. The visual weight is 0.8. Retain the previous penalties on visual similarity above 0.86 and joint similarity above 0.85. For equal utilities take the lexicographically first tuple in file digest order.
- Compare the base calculation with an additional cost proportional to the predicted probability of **any** repeated story, and separately to its square root. Use the mean of the logistic and boosted estimates before thresholding. Test weights 0.125, 0.25, 0.5 and 1.0. As a control, choose one photo at a time with the same pair costs in the full pool, also summing the costs to all previous picks.
- For each winning five, retain the order from the opening alternative within the five and among the remaining 25 photographs. Verify exact 30-frame membership and, for the restricted search, exact ten-frame membership. Report the number of matches at five and ten and the number of visually similar pairs. Keep the tests separate from general recall at 30. No change to the app or new test sample without the existing qualification criteria.

## Results

The exhaustive search of all 30 found **684 of 1,420** strongest choices in five slots. That falls two short of the threshold. On the primary edit it improved from 329 to 343, and on the repeat from 328 to 341. It kept the 30 intact. It recovered 1,433 of 2,840 exact choices at ten, up from 1,419. The 16 pairs above 0.8 were all present in the released five. These are similarity flags, a different measure from [blind judgments of repetition](STORIES.md).

The new opening gained 90 and displaced 63 choices across 141 changed slots at five. There were 39 trips with more matches, 73 ties and 30 with fewer. The five fold changes were −5, +17, +7, +6 and +2. The 95% interval for the observed gain of 27 was +1 to +54 matches from 20,000 paired trip resamples with seed 20261221. This interval does not account for searching many alternatives. The six additional matches over the 678-match opening came from just **two trips**. On the other 288 training trips, with the appropriate fold excluded, exhaustive selection recovered 1,300 versus 1,309 for that alternative and 1,267 for the released five.

No setting passed. Counting possible repeats more heavily removed some visual neighbors but displaced more of the editors’ strongest choices. The table gives hits in five, hits in ten and similarity flags for each selection method. Each result in thirty was 2,410/2,840. The optimizer agreed with a separate enumeration in all 270 small verification problems.

| Pair cost | From 10 in 5 | In 10 | Flags | From 30 in 5 | In 10 | Flags | One at a time in 5 | In 10 | Flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base | 682 | 1,431 | 16 | 684 | 1,433 | 16 | 679 | 1,431 | 15 |
| linear-0.125 | 674 | 1,431 | 14 | 676 | 1,434 | 13 | 670 | 1,431 | 12 |
| linear-0.25 | 668 | 1,431 | 9 | 670 | 1,434 | 8 | 669 | 1,431 | 8 |
| linear-0.5 | 658 | 1,431 | 8 | 657 | 1,431 | 8 | 660 | 1,428 | 8 |
| linear-1.0 | 638 | 1,431 | 5 | 641 | 1,436 | 5 | 643 | 1,432 | 6 |
| root-0.125 | 670 | 1,431 | 12 | 672 | 1,434 | 11 | 671 | 1,431 | 11 |
| root-0.25 | 664 | 1,431 | 10 | 662 | 1,431 | 8 | 663 | 1,428 | 8 |
| root-0.5 | 648 | 1,431 | 8 | 642 | 1,435 | 8 | 646 | 1,432 | 8 |
| root-1.0 | 627 | 1,431 | 6 | 625 | 1,439 | 6 | 633 | 1,432 | 5 |

The [three stored openings](five-orders.json) use the base cost. Recalculate both exact-frame decisions, including the unchanged second fifteen.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/five-orders.json
```
