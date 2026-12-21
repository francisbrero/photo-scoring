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

## Result

**The decision to choose one frame at a time explains very little of the shortfall at thirty.** On the two original edits, the primary rule replaced 46 of the released second-fifteen slots, recovered 12 missed choices and displaced 14. It cost three passing edits. Neither it nor either comparison recovered any of the 206 choices missing from [all the earlier proposals](PERSISTENT-MISSES.md). These findings apply to these scores and penalties. They do not rule out a better score for a group of photos.

For the first five, the search using the average over orders found three more choices than the [sequential alternative](ALTERNATIVES.md) but three fewer than the [simpler pair sum](FIVE.md). Each new opening has 16 similar pairs, all previously present. No rule meets the [criteria for a new test](ALTERNATIVES.md#how-to-check-a-candidate). Keep the app unchanged.

At five the target is each edit’s strongest five, 1,420 choices. At ten and thirty it is all ten, 2,840 choices. The two searches change different parts of the order and are evaluated separately. The last two columns repeat the measurements on the 288 additional training trips, with 2,880 and 5,760 choices respectively.

| Rule | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Found / lost at 30 | Edits at nine | Twice | Other in 5 | Other in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released | 657 | 329 + 328 | 1,419 | 2,410 | 1,216 + 1,194 | — | 155 | 53 | 1,267 | 4,879 |
| Pairs | 684 | 343 + 341 | 1,433 | 2,407 | 1,210 + 1,197 | 9 / 12 | 153 | 53 | 1,300 | 4,880 |
| Power of mean | 684 | 344 + 340 | 1,433 | 2,408 | 1,212 + 1,196 | 12 / 14 | 152 | 53 | 1,297 | 4,879 |
| Mean of powers | 681 | 342 + 339 | 1,431 | 2,408 | 1,214 + 1,194 | 12 / 14 | 152 | 52 | 1,302 | 4,880 |

### How the search was verified

[The optimizer](order_average.py) bounds the remaining gains using a lower bound on each pair’s cost. For a given number of predecessors, the sum of the largest available overlaps bounds any possible total. Between the fixed prefix and that limit, a chord lies below the concave power. Charge for the overlap on that chord, weighted by the probability of seeing that partner earlier. For a maximum, the smallest possible contribution of a partner follows from its lowest possible position among the selected improvements. Ignore the remaining costs between unchosen photos. A branch can be skipped only when even that optimistic total is worse than a known solution.

[Small problems](../../tests/test_editor_order_average.py) enumerate actual orders, check every bound and compare the optimum with enumeration. The paired opening control matched all 430 previous winning sets. A separate verifier split candidates into included and excluded branches. It bounded the overlap conditional on one particular partner already being among the predecessors. For each competitive set it enumerated subsets of nonzero overlaps by size and counted the ways each partner could provide the maximum. All 2,580 winners were unique and matched the original calculation within `10⁻⁹`. No trips were truncated.

Replay the [three pairs of decisions](order-average-orders.json) with no photos or model downloads.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/order-average-orders.json
```
