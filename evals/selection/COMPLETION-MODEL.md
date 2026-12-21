# Which photograph would complete an edit?

## Plan before fitting · 21 December 2026

A strong photograph may bring in a scene missing from an otherwise complete set. Can an offline model learn to choose that last frame? The [earlier sequential experiment](CONTEXT.md#what-changes-when-the-model-chooses-a-set) predicted a next choice in a given order. Here every chosen frame takes a turn being the missing one. Model both a cost for repeating a scene and a benefit for representing something in the album that no other choice represents.

Use the same [nested folds](NESTED.md#splits) and frozen first-stage outputs. Train from the two original edits per album with five choices and separately with ten. Never train on Amsterdam. Exclude all private and test albums, new votes and the longer time windows. Keep the existing [decision rules](ALTERNATIVES.md#how-to-check-a-candidate) including exact identities, both independent edits on 142 albums, fixed slots and no new similar pairs at five. Give results on the 288 other training albums separately, using a fit excluding each album's whole fold. These are exploratory tests. The 91 earlier test albums cannot qualify any change.

### Conditional fit

1. Give each frame the [alternative opening estimate](ALTERNATIVES.md#what-the-alternative-model-measures) for five. For ten, equally average the standardized mean of the three network outputs and the mean of the two linear estimates as in the [nested comparison](NESTED.md). Each estimate used for training excludes its own fold as well as the evaluation fold.
2. Use two similarities already available. Map the average of the two visual similarities above 0.70 linearly to [0, 1], and likewise the subject similarity above 0.60. For each of these channels use a cost equal to the sum over unordered pairs within the edit. Also compute a benefit by taking, for each of the 100 album images, its maximum similarity to **any** frame in the edit. Include each frame itself with similarity one. Sum the maxima. To test the influence of a long series of similar photographs, repeat with each album image weighted by the reciprocal of its total similarity to the album including itself. The reciprocal is computed separately per channel.
3. Compare a quality-only fit, a fit including both pair costs, and two fits also including both representation benefits (plain and weighted). Constrain coefficients to be nonnegative and subtract the costs. For each edit remove each member in turn. Use a softmax over all possible completions with the other four or nine fixed. Minimize the sum of the negative log probabilities plus half the squared length of the coefficient vector. Verify this comparison by recomputing complete set values and checking the gradient.
4. Predict on a held album without any access to its choices. All similarities are symmetric and exclude file order. Check that the coefficient for the quality score is positive. Report conditional loss with the other reference choices revealed **only** as a diagnostic after fixing predictions. These choices must never enter a ranking.

### Evaluation from the images alone

- For five slots find the highest value admissible set among the existing 30. Keep the hard protection against new close pairs from the [exhaustive search](FIVE.md), and retain the alternative order among the chosen and remaining photos. Also try blending the learned objective, divided by its quality coefficient, equally with the previous exhaustive objective. Check an independent enumeration on small examples.
- For coverage, estimate the marginal probabilities of selection in a ten-photo edit of the full 100 by repeatedly resampling one frame given the other nine. Use 16 independent chains, each initialized with the ten largest quality scores perturbed by independent standard Gumbel noise after multiplication by their fitted coefficient. Update all ten positions in random order each sweep. Discard four sweeps and average over twelve more. For each replacement, average the indicator for the nine fixed members plus the entire distribution of the new member, to reduce simulation noise. Each final vector must sum to ten. Fix seed 20261221 and use the same draws across designs. Check the calculation against explicit probabilities on small albums, repeat with a second seed for any qualifying result, and require that it still qualifies.
- Keep the released first fifteen in order. Rank the remainder by estimated inclusion, breaking ties by file digest. Separately average the within-album standardized log odds (clip probabilities to [0.00001, 0.99999]) with the existing scene score and apply half the usual scene penalties. The two comparisons are separate from reordering the first five. Use no other settings. A new prospective trial would still be needed before changing the product.

## Results

Knowing the rest of an edit helped the model predict a missing choice. **That gain disappeared when it had to choose from the album alone.** With nine choices revealed, including both the pair costs and the representation benefit reduced the average logged loss from 3.233 to 3.049. With no choices revealed, the corresponding 30-photo shortlist found 59 choices the released set had missed but displaced 91. None of the eight comparisons qualified.

Here is the conditional log loss per missing frame. Lower is better. These figures require the other four or nine reference choices and cannot measure shortlist recall. The first two columns with numbers use all 142 development albums. The last two use only the other 288 training albums, with the appropriate held folds.

| Inputs | Four given | Nine given | Four given on other trips | Nine given on other trips |
| --- | ---: | ---: | ---: | ---: |
| Quality | 2.904 | 3.233 | 2.948 | 3.232 |
| Pair costs | 2.843 | 3.136 | 2.859 | 3.121 |
| Representation | 2.798 | 3.049 | 2.827 | 3.052 |
| Weighted representation | 2.844 | 3.104 | 2.859 | 3.106 |

The following counts require only the images to make the prediction. The opening reorders the same 30, measured against 1,420 strongest choices in five slots and 2,840 full choices in ten. The coverage comparison holds the released first fifteen constant. At thirty the release found 2,410 of 2,840, reached nine on 155 edits and passed both edits on 53 trips. For the other trips the denominators are 2,880 and 5,760.

| Fitted terms | In five | First + repeat | Close pairs | In ten | In thirty | Reached nine | Twice | Other trips in five | Other trips in thirty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Quality | 670 | 338 + 332 | 19 | 1,430 | 2,382 | 141 | 49 | 1,309 | 4,840 |
| Quality at half weight | 676 | 341 + 335 | 18 | 1,432 | 2,396 | 154 | 54 | 1,307 | 4,881 |
| Pair costs | 671 | 334 + 337 | 11 | 1,433 | 2,394 | 147 | 48 | 1,293 | 4,848 |
| Pair costs at half weight | 671 | 335 + 336 | 13 | 1,434 | 2,395 | 147 | 49 | 1,304 | 4,882 |
| Representation | 649 | 326 + 323 | 11 | 1,431 | 2,378 | 148 | 52 | 1,287 | 4,841 |
| Representation at half weight | 660 | 333 + 327 | 11 | 1,429 | 2,393 | 150 | 54 | 1,298 | 4,877 |
| Weighted representation | 667 | 332 + 335 | 11 | 1,431 | 2,377 | 145 | 49 | 1,293 | 4,849 |
| Weighted representation at half weight | 672 | 336 + 336 | 13 | 1,434 | 2,393 | 148 | 50 | 1,303 | 4,875 |

All 40 fits had positive quality coefficients. Directly evaluating every possible completion on six small examples agreed with the incremental utilities. The gradients matched centered finite differences. A separate enumeration confirmed 48 optimal decisions, including ties. On twelve small problems the simulation matched a separate calculation with the same draws. With 512 chains the largest absolute difference from exact probabilities was 0.00862 or less. All 1,720 full-size probability vectors from the 16-chain runs summed to ten within 0.000000001. The reported counts use the prespecified single seed. Simulation adds uncertainty.

To check the first ten positions, the independent changes to the last fifteen and both decisions, run the replay with the frozen anonymous orders.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/completion-orders.json
```
