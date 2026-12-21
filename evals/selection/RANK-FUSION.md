# Does it help to combine positions instead of scores?

## Plan before combining the rankings · 21 December 2026

A large margin between the first and second photo in one model can cancel several smaller margins from other models. The [ensemble](ENSEMBLE.md) kept that information. Here we retain only each model’s order. The [stability check](STABILITY.md) averaged percentiles after masking inputs to the same three networks. This comparison uses families trained for different tasks.

### Inputs

Use the [same nine families](ENSEMBLE.md#membership), verified against the earlier forecasts. Keep the original three groups of families, all nine, the first six, and the five with other objectives or ballots. Keep the five withheld folds by region, Amsterdam excluded from all fits, the same references and the same 430 development and training trips. No held-out, additional season or personal trips. There is no new fitting.

A family contributes one ranking of the hundred photos by estimated strength for five slots, and another by the coverage estimate, before any similarity costs. Rank one is strongest. A tie gets the average of the positions occupied. The release provides the original network terms for the two budgets.

### Four combinations and two scales

Compare the negative mean rank, negative median rank and [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf) with two offsets. For reciprocal ranks, average `1 / (k + rank)` over the families. Use the paper's `k = 60` and separately use the number of slots for `k`, five or thirty. The latter gives more weight to high places. Compute both estimates on all hundred photos.

For each combination compare two ways to restore the scale of the network term.

- Standardize the combined values to mean zero and population standard deviation one within each trip.
- Use the combined ranking to assign the original network scores in order. A tie gets the mean of the corresponding scores. This preserves the original differences between consecutive places except at ties. Standardize again.

Compare a complete substitution and a 50–50 blend with the original component. The primary method uses all nine families, reciprocal ranks with `k = 60`, the original spacing and a half blend. Do not select weights by album. The two linear components, other scores, pair restrictions and all similarity costs remain unchanged.

### Decisions and checks

Run the [same separate comparisons](ALTERNATIVES.md#how-to-check-a-candidate) for all 48 settings. At five and ten reorder only the same 30, comparing the original sequential and [joint](FIVE.md) opening searches. For coverage leave the released first fifteen unchanged. Report gains and losses of exact frames, passing edits, trips reaching nine twice, [recurring misses](PERSISTENT-MISSES.md) and checks on the other 288 trips with their fold left out. A change still needs to pass the development screen before a prospective test.

Check ties, constant inputs, permutations, preservation under increasing transforms of each family's score and reproduction of the original estimates when the family orders agree with the release. Verify combined scores against an independent ranking calculation and check the winning sets exhaustively.

## Development results · 21 December 2026

**Five joint openings cleared the screen.** Advance the one with the most exact choices at five, `all-median-spacing-1.0`, to implementation checks. Use only its opening calculation. This was an exploratory winner among many comparisons. The primary method `all-rrf-spacing-0.5` found 679 sequentially and 684 jointly. Neither reached 686. None of the 48 settings qualified to change membership of the 30, including the primary method (2,402) and the separate coverage version of the winning opening (2,393).

The winning opening puts the 100 scores of the original network in the order of the median of nine ranks, averaging tied positions. It leaves the [other two terms of the opening estimate](ALTERNATIVES.md#what-the-alternative-model-measures) unchanged. It then searches for the best allowed five within the original 30, retaining the relative order of the [sequential opening](FIVE.md) inside and outside that five. The 30 eligible pictures remain those of Scene coverage for **every** trip.

| Joint opening | Five (first + repeat) | Ten (first + repeat) | Close pairs in five | Other trips, five / ten |
| --- | ---: | ---: | ---: | ---: |
| Released | 657 (329 + 328) | 1,419 (699 + 720) | 21 | 1,267 / 2,841 |
| `all-median-spacing-1.0` | 689 (347 + 342) | 1,435 (711 + 724) | 16 | 1,309 / 2,961 |
| `all-slots-spacing-0.5` | 686 (344 + 342) | 1,435 (711 + 724) | 16 | 1,295 / 2,955 |
| `five-median-spacing-0.5` | 686 (345 + 341) | 1,433 (710 + 723) | 16 | 1,295 / 2,958 |
| `five-median-spacing-1.0` | 686 (346 + 340) | 1,431 (709 + 722) | 17 | 1,301 / 2,963 |
| `five-rrf-spacing-1.0` | 686 (347 + 339) | 1,434 (711 + 723) | 16 | 1,300 / 2,959 |

On the 142 development trips, 139 of 710 opening slots changed. The winner gained 92 exact choices and lost 60. It helped 39 trips, tied on 77 and hurt 26. The five fold changes were **+3, +15, +7, +5 and +2**. At ten it gained 99 and lost 83 across 147 changed slots. On the other 288 trips, each with its region excluded from the fit, it gained 168 and lost 126 at five, and gained 243 and lost 123 at ten. No opening introduced a new pair over the existing similarity limit.

The descriptive 95% intervals for the change in exact choices on the 142 trips were +6 to +59 at five and −12 to +44 at ten. The corresponding intervals on the other 288 trips were +4 to +80 and +81 to +159. We took 20,000 paired resamples of whole trips, seed 20261221 for each cohort, drawing for five then ten. These intervals do not account for the many choices tried on these data. A fresh comparison is essential.

**Recall at 30 was unchanged** at 2,410 of 2,840 on development and 4,879 of 5,760 on the other trips. Reordering the 30 cannot recover a missed keeper or establish the main 90% goal.

### Comparison by group

Each row shows the best of eight settings separately for each opening at five and for coverage at 30. The numbers after the two opening settings give matches at five and ten. In the coverage comparison they give total matches, edits reaching nine, and trips reaching nine on both edits. The last column gives total matches and edits reaching nine on the other 288 trips for that coverage setting.

| Families and scale | Sequential | Five / ten | Joint | Five / ten | Coverage | Thirty / edits / trips | Other trips, hits / edits |
| --- | --- | ---: | --- | ---: | --- | ---: | ---: |
| all-standard | `all-mean-standard-0.5` | 677 / 1429 | `all-median-standard-0.5` | 685 / 1431 | `all-slots-standard-0.5` | 2403 / 154 / 53 | 4883 / 310 |
| all-spacing | `all-slots-spacing-0.5` | 680 / 1433 | `all-median-spacing-1.0` | 689 / 1435 | `all-mean-spacing-0.5` | 2404 / 152 / 52 | 4877 / 311 |
| six-standard | `six-mean-standard-0.5` | 673 / 1427 | `six-mean-standard-0.5` | 681 / 1429 | `six-slots-standard-0.5` | 2401 / 153 / 52 | 4882 / 310 |
| six-spacing | `six-rrf-spacing-0.5` | 677 / 1431 | `six-rrf-spacing-0.5` | 684 / 1433 | `six-median-spacing-0.5` | 2404 / 153 / 53 | 4879 / 312 |
| five-standard | `five-mean-standard-0.5` | 674 / 1429 | `five-median-standard-0.5` | 684 / 1429 | `five-slots-standard-1.0` | 2399 / 151 / 52 | 4890 / 318 |
| five-spacing | `five-mean-spacing-0.5` | 677 / 1431 | `five-rrf-spacing-1.0` | 686 / 1434 | `five-mean-spacing-0.5` | 2400 / 149 / 52 | 4883 / 313 |

All 465 forecasts reproduced the saved estimates of the nine families exactly. We checked 20,640 changes against a second implementation (maximum error below `3e-15`), verified each sequential decision and checked the joint winners against all 142,506 allowed and disallowed sets of five on every trip. Neither opening search nor any coverage adjustment picked up a [recurring miss](PERSISTENT-MISSES.md). [Tests](../../tests/test_editor_rank_fusion.py) cover ties, parameter choices, order, scale and repeated values.

Replay the primary method, group leaders and qualifying settings with the two original edits.

```sh
uv run python -m evals.selection.validation_screen --paired evals/selection/rank-fusion-orders.json
uv run python -m evals.selection.validation_screen --paired evals/selection/rank-fusion-sets-orders.json
```
