# Which frame is the strongest alternative for the others?

## Plan before training · 21 December 2026

The [scene network](fit_coverage_network.py) lets each photo look at the rest of the album and use the mix of alternatives it finds. A portrait might have several almost identical alternatives. Another portrait may have none. In both cases each of the model's four attention heads distributes a total weight of one. A feature that tells the two situations apart could help preserve a unique moment. A second question is how often **other** photos find this one worth looking at.

### Measurements

Use the model’s existing four attention matrices. Each entry `A[i,j]` is the weight photo `i` gives photo `j`, after the normal self penalty. Within each head compute two values for each frame.

- **Rivals.** Take the negative log of the diagonal entry `A[i,i]` via the log normalizer minus the diagonal logit. Use `log(1 + value)` to compress large values. A high value means the alternatives collectively have high weight relative to this photo.
- **Incoming.** Take the sum of column `i`, excluding the diagonal, and apply `log(1 + value)`. High values indicate that several other photos give this photo weight.

Center each value by subtracting its mean over the album. Fit one model adding only the four rival values, another with only the four incoming values and a third with all eight. Learn a projection from the additional inputs into the existing 32-unit hidden layer that predicts a correction to the inclusion logits. Start the projection at zero so predictions and every other initial weight match the control. Differentiate through the measurements including the attention logits.

For a fourth comparison keep the same eight values and change how the network reads its neighbors. Before pooling, divide every entry by the sum of its column, then divide by the new sum of its row. Repeat these two normalizations once. Floor denominators at 0.000001. This makes attention to unusually popular photos more costly. Calculate both new inputs on the unmodified matrix. Keep the four heads separate in every test. Do not mix information between albums.

### Decisions and checks

Use the [same training data and exclusions](TRAIN-COVERAGE.md), the original labels, five held folds, three seeds, 22 epochs and existing dropout masks. Exclude Amsterdam from fitting. Do not use any test trips, personal data or new album annotations. For the first three trials verify predictions with a zero projection before learning, and verify derivatives, invariance to adding a constant per row, album permutations and a single-image case. Compare a repeat of the original training run against its saved weights. Independently recompute the held predictions from all trained weights.

For each of the four trials, use the result alone and averaged equally with the original networks after standardization. Retain the same linear estimates and costs. Change only positions 16 to 30 when comparing coverage. Separately test the opening with sequential and [exhaustive](FIVE.md) selection among the original 30. Report the two original edits, the [recurring misses](PERSISTENT-MISSES.md), the other 288 trips and log loss for membership in ten. Require the [same evidence](ALTERNATIVES.md#how-to-check-a-candidate) to justify another independent trial. These experiments run on cached inputs and need no extra image encoder.
