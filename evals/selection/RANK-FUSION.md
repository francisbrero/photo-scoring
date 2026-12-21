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
