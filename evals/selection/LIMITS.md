# Can different weights recover 90% of the exact picks?

**No weighted average of the seven tested ranks can meet the review budget on any of the ten shoots below.** This remains true if we let each photographer pick the best weights for their own shoot after seeing the answers. Adding the grouped versions as seven extra inputs rules out nine shoots. The result on Dense A with grouping is inconclusive.

A weighted average gives one fixed, nonnegative weight to each method, with at least one positive weight. We combine **positions** in the full order, including the usual content-based tie break. Each method uses one vote per photo. This rules out a particular family of rankings. Different features, nonlinear combinations, weights that depend on the photo and feedback during review remain open questions.

We also tested every integer setting of the Local Estimate slider, both with and without grouping. The slider changes the mix of the underlying aesthetic and technical scores. It does not average positions. No setting met the goal on any of these projects.

## Results

These are previously studied sets of [submitted photographs](FEEDBACK.md#by-collection). No weights were fitted. A lower bound tells us how many reviews are unavoidable. A real ranking might require substantially more. When a bound fits the budget, the test cannot say whether an order that succeeds exists.

Each row uses floor(30% × photos) slots and requires ceil(90% × picks) exact hits. The last two columns report the best number of exact picks among all 101 slider settings at that fixed budget. These hindsight maxima cannot predict performance on another collection.

| Shoot | Photos | Budget | Needed / picks | Minimum required by bound, 7 ranks | Bound with 14 ranks | Best slider hits | Best grouped slider hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense A | 261 | 78 | 7 / 7 | 89 | 60 | 2 | 2 |
| Dense B | 389 | 116 | 7 / 7 | 288 | 260 | 4 | 4 |
| Dense C | 155 | 46 | 11 / 12 | 89 | 83 | 5 | 5 |
| Dense D | 197 | 59 | 11 / 12 | 65 | 65 | 9 | 9 |
| Caldwell | 43 | 12 | 9 / 10 | 16 | 16 | 5 | 6 |
| Davis | 201 | 60 | 6 / 6 | 92 | 85 | 3 | 3 |
| Ballot | 96 | 28 | 9 / 10 | 51 | 46 | 2 | 2 |
| Shadow | 94 | 28 | 6 / 6 | 74 | 64 | 3 | 3 |
| Studio | 33 | 9 | 8 / 8 | 22 | 17 | 0 | 1 |
| Town | 54 | 16 | 9 / 10 | 24 | 23 | 5 | 5 |

The seven orders are Apple Vision, Travel highlights, Curator, Apple Vision + Curator, Quick Portfolio, Quick Standout and Technical quality. The 14-order comparison also includes the same seven after **Show one per burst first**. Model revisions and camera-time handling follow Photo Scorer 0.5.6 on macOS 26.7.3 arm64. The prepared public inputs have no capture times.

## Counting unavoidable reviews

Imagine two keepers with ranks (1, 4) and (4, 1) across two methods. A rejected frame ranked (2, 2) outranks their midpoint (2.5, 2.5) on both methods. This stays true for any nonnegative weighted average of the methods. The rejected frame has to appear before at least one keeper, so recovering both requires at least three reviews.

The [diagnostic](limits.py) applies that idea twice.

1. Choose any subset of the photographer’s picks large enough to pass, using exactly the required number. Count each non-keeper that strictly outranks some weighted average of two chosen keepers in every method. A keeper can be used twice. Take the union so each mandatory frame costs one slot.
2. Remove those mandatory frames from consideration. Among the remaining non-keepers, find disjoint pairs whose own weighted average strictly outranks a chosen keeper in every method. At least one member of each pair costs a further slot. Use the first available partner in ascending content order. A different pairing could strengthen the bound.
3. Add the required number of keepers, mandatory non-keepers and disjoint pairs. Repeat for **every** subset of the required size. Use the smallest total. Any successful shortlist must contain one of those subsets. Extra keepers can only occupy more slots.

For each pair the code intersects the inequalities `t × a + (1 − t) × b < target` across all coordinates with `0 ≤ t ≤ 1`. Each witness can use its own `t`. It is independent of the unknown method weights. Exact rational arithmetic and strict inequalities leave all ties available to the photographer. The [tests](../../tests/test_selection_limits.py) cover every two-method blend of four photos with any two picks, including endpoints, crossings and intervening orders. A second calculation using two-coordinate determinants reproduced both bounds on all ten projects.

## Reproduce

Use the verified [Dense](NEIGHBORS.md#confirmation-with-four-new-photographers), [Later](HISTORY.md) and [Profile](PROFILE.md) collections and an installed [Curator](../../README.md#run-a-vision-model-locally) model on a compatible Mac. Keep the work directory outside the repository. Only the preparation step uses the network once the dependencies and model are available.

```sh
work="$(mktemp -d)"
for study in dense later profile; do
  uv run --frozen --extra curator python -m evals.shoots.projects "$work/$study" --study "$study"
  uv run --frozen --offline --extra curator python -m evals.selection.limits "$work/$study" --study "$study" --score
done
```

Omit `--score` to reuse complete offline caches. The output contains aggregate counts only. The diagnostic enumerates small sets of choices and produces no deployable weights or photo order.
