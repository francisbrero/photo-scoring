# Which part of a photograph distinguishes it from the next one?

## Plan before collecting the spatial inputs · 21 December 2026

A bird feeding a chick can share most of its appearance with a plain portrait of the same bird. The [album network](TRAIN-COVERAGE.md#what-is-learned) compares summaries of whole frames. [Weighting unmatched areas](DETAIL.md) by visual novelty did little. An important area can be very similar to the same part of another frame. Here the network can compare those two areas while learning what makes a picture stand out.

Use the same 430 public albums and five regional folds. Keep Amsterdam out of fitting. Exclude all later votes, additional seasons, enlarged albums, reserved tests and private photographs. Use the same evidence at training and inference. No photo positions on a sheet, votes, file names or metadata enter the scores.

### Measurements

- Use the existing [Qwen visual encoder](../../photo_score/inference/local/_qwen_image.py) with its normal 288-pixel preprocessing. Take the final merged tokens before pooling. Treat each as covering an equal rectangle of the image. Pool them into four rows of four cells using the actual area shared with each token. Keep the entire upright frame, including areas that straddle a cell boundary.
- Normalize each cell to unit length. For storage divide each successive group of 64 channels by its largest absolute value divided by 127. Round to signed integers and save the scales at half precision. Use zero codes for a zero group. Read back in single precision and normalize each cell again.
- For each photo, choose its four nearest *other* photos by the mean of the four existing image similarities. Break ties in file digest order. For each of its 16 cells find a soft match among all 64 cells in those four photos. Subtract the trip mean cell from every cell and normalize the differences for this comparison only. Apply softmax to cosines divided by 0.08. Store the coefficients and maximum cosines at half precision and renormalize the coefficients on use.

### Comparisons

Use a learned projection to 16 coordinates per cell with shared channel dropout within the trip. Remove 80% of the trip mean before projection. Provide each cell's row and column coordinates and the distances to the central axes. Use four heads to pool information into an additional contribution to the initial 35 values in the album network. The idea of learning relative weights in a set is related to [attention-based multiple instance learning](https://proceedings.mlr.press/v80/ilse18a.html).

1. **Mean.** Pool all 16 cells equally, without seeing neighboring photos.
2. **Focus.** Learn which of the 16 cells to emphasize, using only the cells of this photo after centering.
3. **Neighbors.** Also give the model the difference and elementwise product between each cell and the average of all 64 neighboring cells.
4. **Matched regions.** Use the soft match for each cell in place of that average. Supply the maximum matching cosine. This is the primary proposal.

Keep existing image vectors, similarities, hints, trip batches, loss and optimizer. Use the original three seeds for 22 passes, preserving the original draws for all shared parameters and masks. Check numerical behavior and resource use on training photos before the full run. Freeze the exact architecture before the comparisons. Verify spatial pooling against direct area overlap, matching against separately computed cosines, row permutation, compression and model output against independent calculations. Reproduce the training control.

### Decisions

For each method use all three seeds. Compare its estimates on their own and equally averaged with the existing networks. Keep the readouts and penalties. Measure the [alternative opening](ALTERNATIVES.md) within the same 30 with both sequential and [joint selection](FIVE.md). For the separate coverage decision hold the first fifteen fixed. Report both original edits of the 142 trips, gains and losses, [recurring misses](PERSISTENT-MISSES.md), edits at nine and trips reaching nine twice. Check the original two votes of the other 288 trips separately. Use the existing [criteria](ALTERNATIVES.md#how-to-check-a-candidate) to decide whether to test a change on new photographs.

### Network fixed before training

Each group of 16 neighboring cells in memory represents one photograph. Use an extra random stream for the spatial input, with the run's seed plus 813,000. Apply the same 42% channel dropout to every cell of a trip. Use a 2,048 by 16 linear projection with independent zero-mean normal weights of standard deviation 0.6. Scale retained channels by 1/0.58. Centering, masking and the linear map commute. Use full precision after the storage boundary.

Concatenate the 16 projected values, their squares, their differences from the corresponding neighbor values, their products with those neighbor values, the largest matching cosine, row and column coordinates and their absolute values. Coordinates run from −1 to 1 in steps of 2/3. Use zeros for absent comparisons. Only the matched version uses the cosine.

Map those 69 inputs to 24 hidden values with bias and the same approximate GELU as in the main network. Four linear readouts of those hidden values supply the attention logits over 16 cells, with equal weights for the mean control. For each head average both the 16 projections and the 24 hidden values. Flatten the result and subtract its mean over the 100 photos. Map the 160 values to 35 initial fields with a single matrix, starting at zero. Add them before the usual nonlinearities and album attention. Use independent normal weights with standard deviations 1/√69 and 1/√24 for the two hidden and attention maps. All additional biases start at zero. Keep the existing optimization settings throughout.

## Results · 21 December 2026

**Learning to match details did not recover more keeper choices.** In 30 slots, the primary rule gained 23 choices and displaced 35. The two strongest mixtures each recovered 2,403, seven fewer than the release. All eight scored below the current method on both original edits. No new method reached the [development thresholds](ALTERNATIVES.md#how-to-check-a-candidate). No test trips were opened.

### Exact frames recovered in 30 slots

The main comparison has 2,840 choices across 284 edits, grouped in 142 trips. “Twice” counts trips reaching nine on both edits. The last three columns use the 288 additional training trips with each trip’s fold excluded, giving 5,760 choices across 576 edits. Gains and losses compare the 142 trips to the existing networks. “+ existing” means averaging equally with those networks.

| Method | Hits | First + repeat | Gained / lost | Edits at nine | Twice | Other hits | Other edits at nine | Other twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing networks | 2410 | 1216 + 1194 | 0 / 0 | 155 | 53 | 4879 | 313 | 107 |
| Mean | 2395 | 1207 + 1188 | 19 / 34 | 143 | 48 | 4865 | 311 | 110 |
| Mean + existing | 2401 | 1210 + 1191 | 12 / 21 | 148 | 51 | 4875 | 314 | 110 |
| Focus | 2398 | 1208 + 1190 | 20 / 32 | 146 | 50 | 4870 | 312 | 111 |
| Focus + existing | 2403 | 1211 + 1192 | 12 / 19 | 151 | 52 | 4872 | 312 | 109 |
| Neighbors | 2398 | 1210 + 1188 | 18 / 30 | 144 | 47 | 4877 | 313 | 113 |
| Neighbors + existing | 2403 | 1212 + 1191 | 7 / 14 | 152 | 51 | 4878 | 313 | 110 |
| Matched | 2398 | 1208 + 1190 | 23 / 35 | 145 | 50 | 4875 | 307 | 108 |
| Matched + existing | 2398 | 1207 + 1191 | 9 / 21 | 148 | 50 | 4878 | 311 | 108 |

No version retrieved any of the [206 recurring misses](PERSISTENT-MISSES.md). Log loss for membership in the first ten rose on both sets of trips. On the main trips the existing networks scored 0.23958, compared with 0.23990 for mean, 0.24012 for focus, 0.24041 for neighbors and 0.24030 for matched regions.

### Opening within the existing 30

The first row uses the current networks in the [alternative opening](ALTERNATIVES.md), including the [joint five-photo search](FIVE.md). The actual released ordering scored 657 of 1,420 at five and 1,419 of 2,840 at ten, with 21 close pairs. Each column headed “Five / ten” reports the two budgets separately. Numbers separated by + give the two editors at five. The last column gives the two searches at five on the other 288 trips. No new close pair was introduced. None of the 519 earlier persistent misses at five was recovered.

| Method | Five / ten | Editors | Pairs | Joint five / ten | Joint editors | Joint pairs | Other at five, sequential / joint |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing networks | 678/1431 | 342+336 | 15 | 684/1433 | 343+341 | 16 | 1309 / 1300 |
| Mean | 667/1430 | 339+328 | 16 | 666/1430 | 337+329 | 15 | 1303 / 1302 |
| Mean + existing | 673/1430 | 341+332 | 16 | 672/1432 | 339+333 | 15 | 1308 / 1305 |
| Focus | 668/1430 | 339+329 | 16 | 668/1432 | 338+330 | 14 | 1305 / 1302 |
| Focus + existing | 670/1431 | 339+331 | 16 | 672/1432 | 339+333 | 15 | 1309 / 1306 |
| Neighbors | 672/1431 | 343+329 | 17 | 669/1432 | 340+329 | 16 | 1295 / 1295 |
| Neighbors + existing | 675/1431 | 343+332 | 16 | 677/1432 | 343+334 | 16 | 1304 / 1304 |
| Matched | 670/1427 | 341+329 | 16 | 668/1428 | 337+331 | 14 | 1305 / 1303 |
| Matched + existing | 673/1429 | 341+332 | 16 | 673/1430 | 338+335 | 14 | 1312 / 1310 |

### Verification

All 43,000 image identities matched. Against the stored whole-image summaries, minimum cosine similarity was 0.99943 across the three outputs. Comparing the batched encoder to the independent CPU pass on twelve training examples gave a minimum of 0.99930 for individual cells. Across the 430 trips the minimum cosine before versus after compression was 0.99990 or higher. These checks cover computation of the visual measurements and carry no credit for recall.

We checked 256 derivatives, reproduced a baseline training run, and used a separate NumPy calculation for all 60 new fits and 15 existing fits. The maximum absolute difference in any prediction was 0.000021. Both comparisons below verify [the opening](regions-orders.json) and [the joint search](regions-sets-orders.json) against the original choices without models or photos. The 30-photo changes in both files are identical.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/regions-orders.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/regions-sets-orders.json
```
