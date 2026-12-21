# Which scenes deserve a second photograph?

## Plan before fitting · 21 December 2026

A [missed action](RELIABILITY.md#inspecting-one-change) can show a different phase of the same event. A [close substitute](SUBSTITUTES.md) may add little. Instead of making each pair compete with the same penalty, estimate how many places each group of related frames should receive using a model of the editor’s entire ten. This is related to [recursive cardinality models](https://proceedings.mlr.press/r10/tarlow12a.html). Here each split of a parent count is a conditional choice. We can compute the probabilities of including individual pictures without enumerating every possible edit.

### Inputs and split

Use only the existing 430 development and training albums, the two original edits, the [nested strength estimates and verified image and text similarities](SET-PROBABILITY.md#a-model-of-a-complete-edit), and the same five folds. Fit on all eligible trips outside each fold. All feature estimates for training albums also exclude the album's own region. Never fit Amsterdam or open any earlier test, reserve, additional season or private photographs. Never use a filename, album position, user decision or choice from the evaluated trip as a predictor.

- Build a tree with one leaf per photo. Repeatedly merge the nearest two groups under average linkage. Use one minus the image cosine, one minus the text cosine and one minus their equal mean in separate comparisons. Use digest order only to break ties. Node size, within-group similarity, separation from the sibling and the distribution of image strengths describe a group.
- Start with the ten-choice diagonal model from the [earlier study](SET-PROBABILITY.md). At each leaf let the weight be the exponential of its log strength. A group’s weight for taking `j` photos is the sum of products of weights over all `j`-photo subsets. Compute the sums by convolution from the leaves upwards.
- For a group allocated `c` choices, consider each feasible division `a` and `c−a` between the two children. Give it a baseline score equal to the sum of their corresponding log weights. The unadjusted split probabilities recover the same fixed-size model in any tree. Verify this against the earlier results.
- Learn how to adjust that score from the combined child statistics. Allow a first slot to have a different effect from later ones. Include the number of possible pairs, the sum of the strongest scores for the requested slots, the log binomial coefficient, log weight and effects of load. Center features within each split. Test the group statistics alone and with eleven summary measurements from the existing 66 fields. Use rating and two people measurements, four measures summarizing quality agreement, and the strongest alternative under each of the first four similarities. Standardize the measurements per album and clip to ±4. Weight the first slot by relative strength and later slots equally.

### Fitting and decision

For training, observe each occupied node’s count and its division for each of the two ordered lists truncated to ten and treated as sets. Maximize the joint log probability, i.e. the sum of the conditional log probabilities. Compare linear adjustments with a linear term plus eight tanh hidden units, seed 12. For both use half the squared norm times 10 and 100 as penalties. Fit feature scales only on the training splits. Use L-BFGS-B with relative tolerance `1e-10` and 160 iterations initially. Report and check incomplete optimizations before comparing rankings. The primary method uses mean similarity, the extra measurements, eight hidden units and penalty 100.

At prediction time the only observed count is ten at the root. Propagate the full distribution of possible counts to each child. At a leaf the probability of one is the marginal probability that this frame is chosen. Sum of leaf probabilities must be ten. Keep the release's first fifteen fixed. Fill the other fifteen by decreasing marginal probability among the 85 remaining photos, using digest order to break ties. Report the diagonal model, the 24 adjustments, and the equal mixture of the three trees for each of the eight common fits. No changes inside the opening.

Check small cases by enumeration, reversal of branches, derivatives, exact probabilities against an independent calculation and the unchanged first fifteen. Report both reference counts at 30, changes in exact frames, passing edits, trips reaching nine twice, [recurring misses](PERSISTENT-MISSES.md), held-out log likelihood and the 288 training cases separately. Apply the [same development screen](ALTERNATIVES.md#how-to-check-a-candidate). Do not use any of the results to adjust this study or choose among settings for individual folders.

## Development results · 21 December 2026

**Modeling how many photos to take from each scene improved the probability of the two reference edits. It did not improve the shortlist.** Every fitted adjustment and every mixture assigned higher mean log probability to the held-out tens than the diagonal model, both on development and on the 288 other trips. The strongest likelihood came from `mixture-0-8-10`. Its first 30 recovered 2,394 of 2,840 exact choices. The released Scene coverage method found 2,410.

- The primary approach `both-1-8-100` gained 42 and lost 66. It found 2,386, with 142 of 284 edits at nine and 49 of 142 trips reaching nine on both edits.
- The highest count came from `image-1-0-10`. It recovered 60 choices but displaced 61. Even the highest first-editor count was 1,210, below 1,216. At most 153 edits reached nine, below 155. No setting qualified for new trips.
- Across all 33 runs, five of the 206 [recurring misses](PERSISTENT-MISSES.md) ever came back. All five ranked below 40 in the app. No run found any of the six agreed by all four editors. The first 15 positions stayed unchanged in every trial, including all 657 matches at five and 1,419 at ten.

The suffix represents extra measurements (0 or 1), hidden units (0 or 8), and penalty (100 or 10). `both` builds one tree from the mean similarity. `mixture` averages the three full distributions, hence uses the log of the mean probability for the two reference sets. The last column gives matches out of 5,760 and edits reaching nine out of 576 on the other trips. The release found 4,879 there. Each regional fit excluded all trips in the evaluated region.

| Method | Log probability | Other log probability | Exact at 30 (two edits) | Gained / lost | Edits at nine | Trips twice | Recurring recovered | Other matches / passes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `control` | -20.037 | -19.910 | 2378 (1192 + 1186) | 33 / 65 | 148 | 54 | 0 | 4870 / 301 |
| `image-0-0-100` | -19.316 | -19.277 | 2398 (1201 + 1197) | 44 / 56 | 149 | 52 | 0 | 4869 / 303 |
| `image-0-0-10` | -19.279 | -19.221 | 2401 (1202 + 1199) | 43 / 52 | 153 | 55 | 0 | 4867 / 306 |
| `image-0-8-100` | -19.314 | -19.277 | 2404 (1203 + 1201) | 48 / 54 | 151 | 53 | 0 | 4870 / 306 |
| `image-0-8-10` | -19.339 | -19.207 | 2407 (1206 + 1201) | 55 / 58 | 149 | 50 | 0 | 4860 / 304 |
| `image-1-0-100` | -19.269 | -19.250 | 2397 (1205 + 1192) | 53 / 66 | 148 | 50 | 0 | 4864 / 311 |
| `image-1-0-10` | -19.220 | -19.187 | 2409 (1210 + 1199) | 60 / 61 | 152 | 53 | 0 | 4857 / 309 |
| `image-1-8-100` | -19.265 | -19.247 | 2401 (1208 + 1193) | 55 / 64 | 150 | 52 | 0 | 4864 / 313 |
| `image-1-8-10` | -19.569 | -19.559 | 2398 (1202 + 1196) | 73 / 85 | 146 | 48 | 0 | 4853 / 296 |
| `text-0-0-100` | -19.330 | -19.440 | 2399 (1200 + 1199) | 49 / 60 | 148 | 52 | 0 | 4875 / 308 |
| `text-0-0-10` | -19.325 | -19.415 | 2387 (1196 + 1191) | 40 / 63 | 147 | 50 | 0 | 4874 / 310 |
| `text-0-8-100` | -19.317 | -19.424 | 2386 (1194 + 1192) | 43 / 67 | 146 | 50 | 0 | 4879 / 310 |
| `text-0-8-10` | -19.355 | -19.443 | 2399 (1196 + 1203) | 57 / 68 | 152 | 52 | 1 | 4867 / 306 |
| `text-1-0-100` | -19.304 | -19.429 | 2395 (1197 + 1198) | 47 / 62 | 147 | 49 | 0 | 4885 / 313 |
| `text-1-0-10` | -19.301 | -19.407 | 2393 (1198 + 1195) | 47 / 64 | 150 | 51 | 0 | 4880 / 308 |
| `text-1-8-100` | -19.303 | -19.410 | 2385 (1197 + 1188) | 47 / 72 | 143 | 48 | 0 | 4876 / 310 |
| `text-1-8-10` | -19.684 | -19.827 | 2372 (1190 + 1182) | 63 / 101 | 137 | 44 | 2 | 4847 / 303 |
| `both-0-0-100` | -19.230 | -19.360 | 2396 (1194 + 1202) | 45 / 59 | 149 | 49 | 0 | 4860 / 298 |
| `both-0-0-10` | -19.217 | -19.316 | 2401 (1198 + 1203) | 49 / 58 | 148 | 48 | 0 | 4856 / 298 |
| `both-0-8-100` | -19.212 | -19.343 | 2396 (1195 + 1201) | 45 / 59 | 150 | 49 | 0 | 4864 / 298 |
| `both-0-8-10` | -19.212 | -19.377 | 2396 (1197 + 1199) | 56 / 70 | 147 | 49 | 2 | 4880 / 311 |
| `both-1-0-100` | -19.192 | -19.332 | 2399 (1200 + 1199) | 50 / 61 | 148 | 50 | 0 | 4864 / 300 |
| `both-1-0-10` | -19.180 | -19.293 | 2400 (1196 + 1204) | 57 / 67 | 149 | 50 | 0 | 4866 / 304 |
| `both-1-8-100` | -19.186 | -19.312 | 2386 (1196 + 1190) | 42 / 66 | 142 | 49 | 0 | 4865 / 304 |
| `both-1-8-10` | -19.551 | -19.742 | 2382 (1193 + 1189) | 66 / 94 | 142 | 46 | 4 | 4857 / 304 |
| `mixture-0-0-100` | -19.192 | -19.242 | 2399 (1200 + 1199) | 42 / 53 | 151 | 52 | 0 | 4876 / 305 |
| `mixture-0-0-10` | -19.157 | -19.187 | 2398 (1199 + 1199) | 39 / 51 | 153 | 53 | 0 | 4866 / 305 |
| `mixture-0-8-100` | -19.181 | -19.231 | 2393 (1198 + 1195) | 39 / 56 | 149 | 50 | 0 | 4873 / 305 |
| `mixture-0-8-10` | -19.070 | -19.092 | 2394 (1199 + 1195) | 44 / 60 | 146 | 50 | 0 | 4875 / 315 |
| `mixture-1-0-100` | -19.148 | -19.210 | 2395 (1198 + 1197) | 40 / 55 | 148 | 49 | 0 | 4863 / 304 |
| `mixture-1-0-10` | -19.107 | -19.153 | 2390 (1195 + 1195) | 41 / 61 | 148 | 49 | 0 | 4876 / 311 |
| `mixture-1-8-100` | -19.139 | -19.195 | 2393 (1200 + 1193) | 40 / 57 | 149 | 50 | 0 | 4872 / 311 |
| `mixture-1-8-10` | -19.136 | -19.245 | 2394 (1202 + 1192) | 49 / 65 | 145 | 45 | 1 | 4894 / 320 |

### Verification

The unadjusted split probabilities reproduced the previous fixed-count model across all 2,580 trip and tree combinations. All 120 fits converged before inspecting any rankings. The initial limits of 160, 640 and 1,800 iterations were too low for the eighth fit. We raised the limit to 10,000, kept the same tolerance, retained the seven completed fits, and restarted the incomplete one from its original initialization. The final fits took 54 to 4,660 iterations on the converged attempts. Thirteen needed more than 1,800. Held-out marginal probabilities summed to ten for every trip. Independent checks of all 33 rankings matched the released first 15, every exact count, gains, losses and passing trips.

Replay the [stored selections](scene-tree-orders.json) without images or models.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/scene-tree-orders.json
```
