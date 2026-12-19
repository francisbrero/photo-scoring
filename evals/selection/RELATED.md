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

## Repeat results

**Keep this experiment out of the app.** The new rule found 46 of 88 submissions, six short of the required 52. Relative to the earlier feedback replay, two projects improved, three regressed and five tied. The total review cost for 90% rose by seven and exceeded the fixed mixture by 24. Real decisions gave essentially the same project result as shuffled answers. Of 999 shuffled totals, 523 reached or exceeded 46.

The seven albums told a different story. Five improved, one regressed and one tied relative to earlier feedback. Reviews to 90% fell by 19 and two albums reached the target within budget. No shuffled total matched 108. Five-star ratings are a proxy. The project results give us no reason to expect the same benefit for a photographer’s final edit.

| Group | Method | 5% | 10% | 20% | 30% | Reviews to 90% | Collections passing |
|---|---|---:|---:|---:|---:|---:|---:|
| Projects | Apple Vision + Curator | 5 | 11 | 24 | 36 | 1,207 | 0/10 |
| | Fixed mixture | 5 | 14 | 30 | 42 | 1,089 | 0/10 |
| | Earlier feedback | 7 | 14 | 31 | 47 | 1,106 | 0/10 |
| | With similarity | 8 | 13 | 31 | 46 | 1,113 | 0/10 |
| Albums | Apple Vision + Curator | 24 | 36 | 74 | 92 | 927 | 0/7 |
| | Fixed mixture | 18 | 39 | 69 | 85 | 911 | 0/7 |
| | Earlier feedback | 21 | 41 | 77 | 100 | 747 | 0/7 |
| | With similarity | 20 | 46 | 78 | 108 | 728 | 2/7 |

The median and 95th percentile of the 999 shuffled totals were 46 and 49 on projects, and 84 and 91 on albums. We verified all 17 digests against `29e0ad0` before reading the choices. A separate development implementation reproduced the complete orders with the chosen setting and every budgeted prefix.

### Results by collection

The four percentage columns count exact matches at that review cutoff. The last two columns give the allowed reviews at 30% and the total needed for 90% recall.

| Collection | Photos | Picks | 5% | 10% | 20% | 30% | Slots | To 90% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dense A | 261 | 7 | 2 | 2 | 2 | 3 | 78 | 152 |
| Dense B | 389 | 7 | 0 | 0 | 2 | 3 | 116 | 384 |
| Dense C | 155 | 12 | 2 | 3 | 4 | 6 | 46 | 99 |
| Dense D | 197 | 12 | 2 | 4 | 6 | 8 | 59 | 116 |
| Caldwell | 43 | 10 | 1 | 1 | 4 | 6 | 12 | 24 |
| Davis | 201 | 6 | 0 | 0 | 4 | 5 | 60 | 118 |
| Ballot | 96 | 10 | 1 | 1 | 2 | 4 | 28 | 67 |
| Shadow | 94 | 6 | 0 | 0 | 1 | 2 | 28 | 83 |
| Studio | 33 | 8 | 0 | 1 | 3 | 4 | 9 | 33 |
| Town | 54 | 10 | 0 | 1 | 3 | 5 | 16 | 37 |
| **Projects** | 1523 | 88 | 8 | 13 | 31 | 46 | 452 | 1113 |
| Album 02 | 200 | 11 | 4 | 4 | 5 | 11 | 60 | 52 |
| Album 04 | 200 | 22 | 1 | 5 | 9 | 17 | 60 | 79 |
| Album 08 | 214 | 15 | 2 | 6 | 12 | 14 | 64 | 62 |
| Album 10 | 222 | 23 | 4 | 11 | 15 | 16 | 66 | 108 |
| Album 11 | 217 | 22 | 4 | 11 | 16 | 17 | 65 | 157 |
| Album 12 | 213 | 27 | 3 | 5 | 9 | 14 | 63 | 177 |
| Album 14 | 200 | 23 | 2 | 4 | 12 | 19 | 60 | 93 |
| **Albums** | 1466 | 143 | 20 | 46 | 78 | 108 | 438 | 728 |

## Reproduce

Use the same [verified collections, text weights and Python environment](FEEDBACK.md#reproduce). Add `--score` once on a compatible Mac to fill any missing offline scores and scene vectors.

```sh
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.selection.related \
  "$work/dense" --study dense --weights "$weights" --freeze
```

Repeat for `later`, `profile` and `holdout`, using the REAL-CUR root for `holdout`. The digest covers content IDs in ascending order, the score matrix and the Apple scene matrix as little-endian 64-bit floats. Without `--freeze` the script checks the digests before opening the selections. Changes to model versions or the operating system may affect those inputs. Sum each group’s `shuffled` arrays elementwise before taking the 95th percentile.
