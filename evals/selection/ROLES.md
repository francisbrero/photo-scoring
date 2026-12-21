# Do editors make room for different kinds of photographs?

## Plan before fitting · 21 December 2026

A travel essay might include both a sense of place and a particular moment. The [comparisons of whole edits](SET-PROBABILITY.md) used similarity as a reason two frames might compete. Here use two kinds of places in an edit and let the existing choices tell us which photographs compete for which places. One photo can fill at most one place. We have no labels for these roles, and the method must learn from sets, without assuming that order reveals a role.

### Probability of an edit

For each frame let `q` be the saved log odds for ten, plus a learned linear adjustment. Let `h` be a second linear function. Split ten places into groups of `a` and `b`. For an assignment of distinct frames to the groups, multiply `exp(q + h)` for each in the first group and `exp(q − h)` for each in the second. Sum over every assignment of the observed ten. Divide by the sum over all assignments from 100 frames. This gives credit to all possible assignments, even when they disagree on a particular photo.

Find the denominator from the coefficient of `xᵃyᵇ` in the product of `1 + x exp(q + h) + y exp(q − h)` over all 100 photos. Use the same calculation on only the observed ten for the numerator. The derivatives with respect to the two scores are the probabilities of occupying each group. Check them against full enumeration, finite differences and the known totals. The sum of both probabilities gives each frame’s chance of appearing in an edit.

### Inputs and decisions

- Use the 430 public trips and the [same five regional exclusions](NESTED.md#splits). Each prior and learned projection of a training photo excludes both its own and the evaluation folds. Only training trips outside the evaluation fold provide outcomes. Exclude Amsterdam, all test collections, further seasons and private folders from fitting. Keep the four [existing ten-photo choices](SUPPORT.md) on each eligible trip. Never reopen the photos or request more votes.
- Use the three prior log odds, five visual ratings, 24 stored subject and style strengths and 18 [subject-specific differences](LANGUAGE.md). Standardize each input within its trip and clip to ±4. Fit both functions using these 50 columns. Initialize the adjustment to zero. Initialize `h` with weights +0.25 for people and gestures and −0.25 for buildings and wild landscapes. The weights can change sign.
- Test five places for each group and one versus nine. Compare a model with no distinction between groups and one using the prior alone. Minimize summed negative log likelihood with equal weight on the four edits of a trip, plus half the sum of squared learned parameters times 30 or 300. Check the gradient of every fit. None of the observed reference choices goes into the evaluation ranking.
- Protect app positions 1–15. Try the remaining frames in order of inclusion probability, then separately adjust the app scores by the change in log odds from the prior-only model, divided by the saved ten-choice calibration slope. For the adjustment keep both original sequential penalties. The main comparison uses five and five, penalty 30 and the adjustment. For the app control require zero adjustment to reproduce the original order.
- Lock orders before counting matches. Check hits in the first 30, including exchanges, the two original edits and the other 288 trips. Compare likelihoods separately. Apply the [unchanged development criteria](ALTERNATIVES.md#how-to-check-a-candidate).

## Results

The main comparison recovered **35 picks and displaced 44** in 217 changed slots. It found 1,214 and 1,187 choices, a total of 2,401 out of 2,840. Sixteen trips improved, 104 tied and 22 worsened. The changes by region were −6, −3, −1, +1 and 0. No new method reached the app’s 2,410.

Allowing two roles and using a stronger penalty improved the likelihood of an unseen set in both groups. That did not translate into better shortlists. None of the changes recovered one of the [181 choices missed by every earlier comparison](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026).

Each loss is the average negative log probability of a whole ten-photo edit. Lower is better. Direct and adjusted count matches out of 2,840. Both nine columns refer to the adjusted method. The final three columns use the additional 288 trips with 5,760 choices. Applying a zero adjustment gives the app control.

| Roles and penalty | Loss | Direct | Adjusted | Edits at nine | Both at nine | Other loss | Other direct | Other adjusted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Prior only | 20.037 | 2,378 | 2,410 | 155 | 53 | 19.901 | 4,870 | 4,879 |
| One role, 30 | 20.002 | 2,389 | 2,402 | 150 | 51 | 19.853 | 4,891 | 4,886 |
| One role, 300 | 20.008 | 2,387 | 2,405 | 153 | 52 | 19.854 | 4,877 | 4,884 |
| 5 + 5, 30 | 20.017 | 2,382 | 2,401 | 145 | 48 | 19.858 | 4,873 | 4,887 |
| 5 + 5, 300 | 19.994 | 2,377 | 2,399 | 148 | 50 | 19.805 | 4,889 | 4,879 |
| 1 + 9, 30 | 20.015 | 2,386 | 2,393 | 142 | 46 | 19.881 | 4,868 | 4,883 |
| 1 + 9, 300 | 19.995 | 2,390 | 2,408 | 150 | 51 | 19.848 | 4,875 | 4,870 |

### Checks

The [calculation](roles.py) agrees with [direct enumeration and numerical differentiation](../../tests/test_editor_roles.py) on small examples, including zero quotas and interchanging the roles. An independent calculation using forward and reverse products verified all 30 fits and the prior. It agreed on the probabilities within 2 × 10⁻¹⁵ and on the training derivatives within 8 × 10⁻¹¹. The largest absolute gradient component at termination was below 0.002. The local manifest was frozen before counting at SHA-256 `d2f33a0e26b8c340ec9413a6bf27c56533a1e8d1eaee2feaea396e6734b0cd47`. We verified 602,000 positions and 120,400 comparisons with the original choices.
