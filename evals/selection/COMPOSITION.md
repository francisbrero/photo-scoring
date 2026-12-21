# Which compositions stand out at preview size?

## Plan before collecting measurements · 21 December 2026

The [overhead tables](SUBJECTS.md#a-picture-that-came-back) illustrate a limitation of naming a subject. A repeated pattern can be the reason to pick a picture. [Leading lines](https://www.mdpi.com/2313-433x/10/1/5) are another way a visually simple frame can invite attention. Test whether a small set of spatial measurements adds information to the current ranking. Measure both the intact frame and a control which preserves local texture while scrambling its position.

### Measurements

Use the [same public development and training albums](NESTED.md#splits) and the existing 43,000 image identities. Keep all test, private and additional season images out of this comparison. Use the upright RGB frame, with its original proportions. Resize independently into 384 × 384 and 196 × 166 using Lanczos without enlargement. The latter approximates the space available on a contact sheet. No sheet position, text, file ordering or image metadata enters the estimates.

1. For each of 16 × 16 cells, compute luminance gradient energy and direction, local coherence, and prominence based on color and edge contrast with the surrounding area. Summarize edge strength, coherence, axis alignment, diagonal energy, parallelism, contrast and concentration of the prominence map.
2. Compare corresponding edges across 17 axes for each direction of reflection and measure repeated patterns by offset correlations. Ask how much support each focal cell receives from nonadjacent lines pointing toward it. Reduce the score for votes with parallel directions to measure convergence separately. Account for the original aspect ratio. Measure peak support and convergence and the support and convergence in prominent areas.
3. Keep the 20 measurements on each scale. Measure the persistence across sizes with their elementwise minima and differences, plus alignment of the corresponding edge, prominence, support and convergence maps. Separately redistribute the small-view cells with one fixed permutation of the 256 locations, seed 20261221. Keep the same edge and prominence values together. Recompute the 13 spatial features. Verify that the seven global quantities remain identical. Keep the shuffled measurements and the spatial differences as separate comparisons.

### Fitting and decision

For each group standardize columns within a trip with SD floor `1e-5`, clip to ±5, center and scale to unit root mean square row length. Use seven representations. Test large, small, persistence, shuffled and small minus shuffled separately. Combine the two scales with persistence as a sixth, giving the three groups equal weight. For the primary representation combine persistence and the small minus shuffled differences equally. Scale each concatenation to unit root mean square row length.

Use the [earlier one-step adjustments](EVIDENCE.md) with the same five exclusion folds, 13 conjugate gradient iterations, penalty 1.5, three target combinations and weights of 0.06 and 0.16. Exclude Amsterdam from fitting. Evaluate the opening separately from the 30-photo shortlist. At five and ten restrict changes to within the original 30. For the main comparison keep the released first fifteen and let the prediction change which other fifteen to include. The primary comparison uses the combination favoring ten and thirty, weight 0.06.

Report hits and losses, both reference counts, trips reaching nine twice, [recurring misses](PERSISTENT-MISSES.md) and checks on the other 288 trips with their fold left out. A change still needs to pass the [same development screen](ALTERNATIVES.md#how-to-check-a-candidate). Distinguish the effect of spatial arrangement from the seven shared measurements using the shuffled control.

## Results · 21 December 2026

**No adjustment improved recall at 30.** The primary comparison gained 13 exact choices and lost 21. On the first and repeat edits it found 1,212 and 1,190. It reached nine on 149 edits and on both edits of 51 trips. The best setting at 30 used the small preview alone and found 2,406 choices. It fell short of the release by four, and of the requirement for a new test by 61. The best short edit matched 663 at five, below the required 686.

The small preview had some value relative to its shuffled control. With the primary target combination and weight it found 2,402 compared with 2,386 after shuffling the cells. Both were worse than leaving the scores alone. Across all 42 adjustments, seven of the [206 recurring misses](PERSISTENT-MISSES.md) were recovered by at least one, six originally below rank 40. None brought back a recurring choice shared by all four editors.

The opening comparison reorders the same 30 photos and counts exact matches at five and ten. Its unmodified [control](ALTERNATIVES.md) has 678 of 1,420 at five and 1,431 of 2,840 at ten. The coverage comparison keeps the first fifteen fixed. Its control is [the release](COVERAGE.md), with 2,410 of 2,840, 155 edits reaching nine and 53 trips reaching nine on both edits.

Each row shows the setting with the most matches at five and separately the setting with the most at 30. The columns from “Thirty” on describe that second setting. The last two columns check it on the other 288 training trips, with the corresponding region withheld. Those trips have 5,760 reference choices and 576 edits. The setting names give the input, the [target combination](CONTACT.md#results--21-december-2026) and the weight.

| Measurements | Opening setting | Five / ten | Coverage setting | Thirty (first + repeat) | Gained / lost | Edits at nine | Trips twice | Other trips at 30 | Other edits at nine |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Large | `large-focus-0.06` | 659 / 1,426 | `large-short-0.06` | 2,405 (1,214 + 1,191) | 17 / 22 | 145 | 49 | 4,863 | 303 |
| Small | `small-focus-0.06` | 663 / 1,429 | `small-focus-0.06` | 2,406 (1,214 + 1,192) | 18 / 22 | 153 | 52 | 4,873 | 313 |
| Persistence | `survival-short-0.06` | 658 / 1,423 | `survival-tall-0.16` | 2,405 (1,213 + 1,192) | 48 / 53 | 146 | 50 | 4,860 | 310 |
| Shuffled | `shuffled-tall-0.06` | 659 / 1,428 | `shuffled-short-0.06` | 2,392 (1,204 + 1,188) | 18 / 36 | 146 | 48 | 4,885 | 311 |
| Small minus shuffled | `excess-tall-0.06` | 658 / 1,426 | `excess-short-0.06` | 2,402 (1,213 + 1,189) | 15 / 23 | 148 | 51 | 4,862 | 306 |
| Both sizes and persistence | `both-short-0.06` | 658 / 1,423 | `both-tall-0.16` | 2,402 (1,214 + 1,188) | 47 / 55 | 150 | 52 | 4,856 | 303 |
| Persistence and difference | `strong-focus-0.06` | 653 / 1,423 | `strong-tall-0.06` | 2,402 (1,212 + 1,190) | 13 / 21 | 149 | 51 | 4,876 | 313 |

### Checks

All 43,000 identities matched the original sample. The first seven small and shuffled features matched exactly. Recomputing two 100-photo training albums from the source files reproduced all five measurements in full. CPU extraction including verification took 367 seconds, peaking at 112 MiB in that process. The [synthetic tests](../../tests/test_editor_composition.py) cover geometry and the two sizes. An independent calculation reproduced five-, ten- and thirty-slot totals for all 42 settings.

Replay the [stored selections](composition-orders.json), including the primary method, the intact and shuffled comparison, and the leading settings in the table.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/composition-orders.json
```
