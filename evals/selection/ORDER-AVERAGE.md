# Does committing to one photo at a time cost keepers?

## Plan before optimizing any sets · 21 December 2026

The [earlier five-photo search](FIVE.md) charged every pair for its similarity in isolation. That differs from the app. When a new photograph overlaps with three earlier picks, the app takes a power of the **sum** of their overlaps. For very close matches it checks the maximum. Neither of those is the sum of three separate penalties. The app also commits to a new photo without asking what it may displace later.

Choose a whole set to maximize the **mean of the app's selection utility over all orders of that set**. This changes neither the available inputs nor the review budget. No new learning, test, reference votes or personal photos. Use the same frozen rankings, regions and two edits as [FIVE](FIVE.md) and [Scene coverage](COVERAGE.md). Evaluate only the fixed results of these two separate searches.

- For the opening choose five of the same thirty. Use the [alternative opening estimate](ALTERNATIVES.md#what-the-alternative-model-measures) and the original restriction against introducing a pair with similarity above 0.8. Compare against both the sequential opening and the pair sum. Within the winning five and among the remaining 25 retain the order of the sequential alternative.
- For coverage keep the first fifteen of the released ranking unchanged. Choose **fifteen of the remaining 85** using the original Scene coverage estimates and no further pair prohibition. Retain the original relative order in each group. The metric counts exact positions in the thirty as a set. No credit for the 31st frame or a related photo of the same subject.

### Utility

The merit of each frame is fixed within a trip. In a particular order deduct the same two costs as for the original next choice. In the opening there is also a third cost. Let `v` be the app's visual similarity, `j` the mean of visual and semantic image similarities, and `t` the subject similarity used in the opening alternative. Use the stored values and roundoff of the controls. Define `clip` on [0,1].

1. For each already selected frame take `0.8 max(0,(j−0.70)/0.30)^(3/2) + 0.2 clip((t−0.60)/0.40)^(3/2)`. Add these values including those from any fixed prefix. Deduct one quarter of this sum raised to the power 2/3.
2. Take the largest `clip((v−0.86)/0.10)` over all predecessors, or zero. Multiply by `6 min(1,(5/r)²)` at overall one-based rank `r`.
3. At five only, deduct six times the largest `clip(max(j−0.85,v−0.86)/0.075)` over predecessors, or zero.

For a candidate with `q` nonzero interactions among other members of the set, each possible number of those interactions before it is equally likely. Given that number, every subset of that size is equally likely. This gives the first expected cost directly. For a maximum, sort improvements over the fixed prefix in decreasing order. Conditional on rank, the probability of seeing at least one of the first `m` partners earlier is one minus the proportion of subsets of predecessor slots that avoid all `m`. Weight that probability by the actual rank multiplier before averaging. This respects the dependence between rank and number of possible earlier matches.

### Comparisons and checks

The primary decision uses these order averages. Check a second decision using the power of the mean overlap in place of its mean power, retaining the exact expected maxima. This upper estimate of cost follows from concavity. Include an additive comparison in which each pair gets charged for its expected effect in the absence of all other variable pairs. It must reproduce the published five-photo set search.

For a partial set, adding a photograph cannot decrease the expected penalty of any member when the unfilled slots in a uniform ordering are treated as empty. A bound on the best completion can therefore ignore some future charges. Use an exact search, pruning only with valid bounds, and resolve utility ties in ascending file digest order. Do not silently truncate to the highest-ranked candidates. Report any unresolved trips separately and withhold a result that is missing a trip.

Check expected costs by enumerating actual orders on small examples, including exact ties and overlap with a fixed prefix. Verify the bounds, winners and controls independently. Report all candidates, gains and losses and [recurring misses](PERSISTENT-MISSES.md) on 142 trips. Check the original two votes on the 288 additional training trips separately. Use the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) to decide whether to test an opening or a full selection on new trips.
