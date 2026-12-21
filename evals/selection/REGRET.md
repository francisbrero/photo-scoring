# Can model disagreement help select a complete opening?

## Plan before evaluation · 21 December 2026

The [ensemble](ENSEMBLE.md) reached 685 of 1,420 strongest choices in five slots. That test measured disagreement on individual photos. A model that doubts one shot might strongly favor a different one in the same set. A penalty on both would miss this tradeoff. Measure the uncertainty of the total utility of the five instead.

Use all nine [previously checked families](ENSEMBLE.md#membership), with equal weight per family. For each of the 430 training and development trips, keep predictions from the models that omitted the trip's whole regional fold. Amsterdam remains excluded from training. Retain all thirty photos and the [exhaustive search](FIVE.md#development-plan--21-december-2026), including the exact pair costs and prohibition on new similar pairs. Exclude all test and private albums. The identities of the two edits have no role in the calculation.

For each family use the existing alternative opening with its standardized output contributing half the score and the two linear predictors a quarter each. Evaluate all valid sets of five within the 30. Each family's utility is the sum of those five scores less the ten pair costs. Compare four decisions.

- Maximize mean utility as a control.
- Maximize mean utility minus its population standard deviation over families. This is the primary comparison. Also verify the calculation using the full covariance matrix.
- Minimize the maximum regret. Each family's regret is its utility for its own best feasible five minus its utility for the proposed five.
- Minimize the average of the three largest regrets to reduce sensitivity to one dissenting model.

Run the same four decisions with the network component averaged equally between each family and the released network. Use no other weights. Break ties in file digest order. Preserve the relative order of selected and remaining photos from the sequential [alternative opening](ALTERNATIVES.md) using the mean family utility per photo in that condition. These decisions cannot rescue a miss at 30.

Check brute force on small problems and recompute each winner's utility directly. Report both edits, the number of near pairs, performance on the 288 training trips separately, and changes relative to the released model and the previous exhaustive comparison. Apply the [same decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) to every proposal. Exploratory differences of one or two choices are not evidence of improvement on new trips. If any qualify, freeze one candidate for an independent test before drawing a conclusion.

## Results

The primary decision matched **677 of 1,420** choices in five slots. That is 20 more matches than the release and four fewer than taking the simple mean across the same families. Relative to the [earlier exhaustive opening](FIVE.md), it found 13 choices and displaced 20. On the other 288 trips it picked up eight net matches. The direction of that difference changes across the two samples.

| Five-photo decision | First of 710 | Repeat of 710 | Both of 1,420 | At ten of 2,840 | Other trips at five of 2,880 |
|---|---:|---:|---:|---:|---:|
| Released | 329 | 328 | 657 | 1,419 | 1,267 |
| Earlier exhaustive opening | 343 | 341 | 684 | 1,433 | 1,300 |
| Mean | 343 | 338 | 681 | 1,433 | 1,309 |
| Mean minus deviation | 341 | 336 | 677 | 1,430 | 1,308 |
| Lowest maximum regret | 341 | 334 | 675 | 1,430 | 1,315 |
| Lowest mean of worst three | 344 | 336 | 680 | 1,431 | 1,316 |
| Mean, blended | 344 | 340 | 684 | 1,431 | 1,302 |
| Mean minus deviation, blended | 343 | 340 | 683 | 1,431 | 1,306 |
| Lowest maximum regret, blended | 342 | 339 | 681 | 1,431 | 1,307 |
| Lowest mean of worst three, blended | 342 | 340 | 682 | 1,431 | 1,305 |

Each of the eight proposals kept 16 out of the 21 previously flagged similar pairs and introduced none. All retained the 2,410 matches at 30. Even the blended mean, which tied the earlier exhaustive opening, changed only nine slots relative to it and traded seven exact choices for seven others. No proposal reached 686.

### Checks

The [independent small examples](../../tests/test_editor_regret.py) include a case in which two photos exactly offset each other's uncertainty. A separate computation with an incidence matrix, explicit pair costs, covariance and sorted regrets verified all **3,440** winning sets and their resulting orders over the 430 trips. The maximum absolute difference in the two calculations of variance was below 7 × 10⁻¹⁶.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/regret-orders.json
uv run --offline --frozen pytest -q tests/test_editor_regret.py
```
