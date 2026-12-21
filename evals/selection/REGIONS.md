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
