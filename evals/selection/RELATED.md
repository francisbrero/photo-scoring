# Can reactions to similar photos improve the next pick?

A second photograph of a subject could be valuable to a photographer who wants several views of it. Someone else might want just one. This offline experiment tests whether decisions early in a review help us tell the difference.

## Rules fixed before the repeat

Use the [previous 30 criteria and three keeper rates](FEEDBACK.md) to predict each photo’s probability of a keep. Update their weights after each decision exactly as before. Independently track the strongest resemblance to a previous pass and to a previous keep. For each, use the cosine between normalized Apple Vision scene vectors, subtract 0.70, divide by 0.30 and clip to [0, 1]. An empty history gives zero.

For every candidate, adjust the current log odds with nine pairs of coefficients. The coefficient on resemblance to a pass is −1, 0 or +1. The coefficient on resemblance to a keep is −2, 0 or +2. Start with one third of the weight on ignoring both and one twelfth on each other pair. Choose the unseen frame with the highest weighted mean probability. Break ties in ascending content order.

**Charge a review before asking about that frame.** Multiply each pair’s weight by its probability of the observed outcome, then normalize. The policy never receives a count of the reference selections or a decision on an unseen photograph. Every trial starts from scratch. Use the same prefix at 5%, 10%, 20% and 30%, rounding down per collection. A separate complete replay measures the reviews required for 90% exact recall. Its initial 30% must match the budgeted run.

## Development

We screened 108 settings on 16 public student projects and seven owner-rated albums. We tried Apple and Curator cosine similarities and their mean, similarity floors of 0.70, 0.80 and 0.90, absolute keep/pass coefficients of 2/1, 4/2 and 2/2, likelihood exponents of ½ and 1, and updates to the global criterion weights on or off.

To qualify, a setting needed 90 submissions and 147 five-star choices or more, fewer reviews to 90% than either the fixed or adaptive mixture in both groups, and more improved than regressed collections relative to the adaptive mixture in each group. Three settings qualified. We chose the largest sum of pooled recalls across the two groups, breaking ties by lower total reviews then preset order. The selected setting uses Apple similarity and both updates at their full specified rates. These results include model selection and are optimistic.

| Group | Prior feedback | With similarity | Prior reviews to 90% | With similarity | Collections reaching goal |
|---|---:|---:|---:|---:|---:|
| 16 projects, 869 slots | 85/153 | 90/153 | 2,186 | 1,964 | 1/16 |
| 7 albums, 410 slots | 145/205 | 147/205 | 763 | 728 | 2/7 |

## Repeat criteria

We fixed the [policy](related.py) and [input digests](related-inputs.json) for the same ten public projects and seven reserve albums as the prior study. They have been studied before. This repeat can disqualify an approach. Independent validation requires new collections.

Compare against Apple Vision + Curator, the fixed mixture and the earlier feedback policy. To warrant prospective testing, require at least five more exact submissions than the strongest control, no decline in five-star hits, no increase in total reviews needed to reach 90% in either group and more improved than regressed collections. Also require both groups to beat the 95th percentile of 999 repeats with decisions shuffled separately within each collection. Each permutation drives the choices while the true selections determine the result. A simulated interactive review cannot validate a fixed shortlist.

## Reproduce

Use the same [verified collections, text weights and Python environment](FEEDBACK.md#reproduce). Add `--score` once on a compatible Mac to fill any missing offline scores and scene vectors.

```sh
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.selection.related \
  "$work/dense" --study dense --weights "$weights" --freeze
```

Repeat for `later`, `profile` and `holdout`, using the REAL-CUR root for `holdout`. The digest covers content IDs in ascending order, the score matrix and the Apple scene matrix as little-endian 64-bit floats. Without `--freeze` the script checks the digests before opening the selections. Changes to model versions or the operating system may affect those inputs. Sum each group’s `shuffled` arrays elementwise before taking the 95th percentile.
