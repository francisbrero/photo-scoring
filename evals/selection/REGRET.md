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
