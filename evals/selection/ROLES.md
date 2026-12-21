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
