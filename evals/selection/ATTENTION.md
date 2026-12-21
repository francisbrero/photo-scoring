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

## Results

No setting increased the number of exact choices in 30 slots. The balanced network changed 202 of 4,260 review places. It found 40 choices and lost 41. The version that tied the original combined count changed 38 places, with nine choices gained and nine lost. It lost two passing edits. Neither it nor any of the other variants recovered a single one of the 206 recurring misses.

The sequential and exhaustive methods compete for the opening five places within the same 30. The control uses the [alternative opening](ALTERNATIVES.md) or its [exhaustive search](FIVE.md). For the independent decision at 30 the control uses the released order. “+ control” averages the network estimates. There are 1,420 strongest choices in five slots and 2,840 choices at ten or thirty slots. The separate comparison on the remaining 288 training albums has 5,760 choices.

| Network | Sequential 5 | In 10 | Exhaustive 5 | First + repeat at 5 | In 10 | In 30 | First + repeat at 30 | Found / lost | Edits at nine | Trips twice | Other trips in 30 | Recurring found |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 678 | 1,431 | 684 | 343 + 341 | 1,433 | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 | 4,879 | 0 |
| Rivals | 668 | 1,429 | 666 | 335 + 331 | 1,430 | 2,403 | 1,212 + 1,191 | 11 / 18 | 151 | 51 | 4,871 | 0 |
| Rivals + control | 670 | 1,431 | 670 | 338 + 332 | 1,431 | 2,410 | 1,214 + 1,196 | 9 / 9 | 153 | 51 | 4,878 | 0 |
| Incoming | 661 | 1,428 | 666 | 333 + 333 | 1,426 | 2,401 | 1,209 + 1,192 | 15 / 24 | 151 | 53 | 4,883 | 0 |
| Incoming + control | 671 | 1,429 | 677 | 339 + 338 | 1,429 | 2,403 | 1,211 + 1,192 | 9 / 16 | 149 | 50 | 4,883 | 0 |
| Both | 657 | 1,430 | 658 | 332 + 326 | 1,430 | 2,402 | 1,208 + 1,194 | 14 / 22 | 150 | 51 | 4,869 | 0 |
| Both + control | 666 | 1,431 | 670 | 337 + 333 | 1,430 | 2,403 | 1,209 + 1,194 | 10 / 17 | 150 | 50 | 4,873 | 0 |
| Balanced | 667 | 1,428 | 670 | 333 + 337 | 1,429 | 2,409 | 1,210 + 1,199 | 40 / 41 | 151 | 53 | 4,868 | 0 |
| Balanced + control | 670 | 1,429 | 677 | 338 + 339 | 1,431 | 2,406 | 1,215 + 1,191 | 18 / 22 | 151 | 51 | 4,876 | 0 |

All four changes increased log loss when predicting membership in the first ten. The control retained an advantage on the additional albums, even though the incoming attention feature recovered four more choices there in 30 slots.

| Network | First 142 | Other 288 |
| --- | ---: | ---: |
| Control | 0.239583 | 0.235076 |
| Rivals | 0.240173 | 0.236255 |
| Incoming | 0.240307 | 0.235206 |
| Both | 0.240409 | 0.235371 |
| Balanced | 0.240647 | 0.238161 |

### Verification

The 288 derivatives in the small numerical checks matched to within 0.00000008. The repeated control run gave exactly the same weights and predictions. We checked the region exclusions, rebuilt all predictions across 60 new networks and 15 controls with independent NumPy calculations, and found maximum logit differences below 0.000004. Neither the sequential nor the exhaustive selection reached the five-photo criteria.

Replay both decisions for the [eight sequential alternatives](attention-orders.json). No model or image is needed.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/attention-orders.json
```
