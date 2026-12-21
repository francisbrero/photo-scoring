# Do depth and foreground visibility help identify a stronger frame?

## Plan before extraction · 21 December 2026

[Two unanimous misses](RELIABILITY.md#repeated-decisions-on-the-same-16-trips) suggest a possible blind spot. If a photographer takes a sequence, an object near the lens can obscure the subject in some pictures. Another frame can show the action in context even though the subject fills less of the frame. A single depth estimate cannot decide these questions. Test whether it adds useful evidence to the ranking across *all* trips. Never supply the identities of the example misses to the model.

### Measurement

Use the [Depth Anything V2 Small checkpoint](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/tree/5426e4f0f36572d16453bbda7a8389317b1bef99). Its [model card](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/blob/5426e4f0f36572d16453bbda7a8389317b1bef99/README.md) describes a DINOv2 backbone and a depth head. Verify the 99,173,660-byte archive against the published digest. Use installed Transformers locally in float32. Keep all weights fixed. This is a relative estimate for each image, without information about actual distance.

- Fit the upright image to the closest ratio in log space from 16×16, 14×18, 12×20, 10×24, 8×32 patches or the transposed rectangles. Each patch has 14 pixels on a side. Resize with bicubic filtering, padding pictures beyond 4:1 with gray. Apply the checkpoint's color normalization. These previews are smaller than the model’s standard input. Check several predictions against direct full forwards on the same tensors and a separate calculation of patch summaries. Include a check on the effect of batching and order.
- Use the 2nd and 98th percentiles over the predicted depth map of each image as endpoints. Clip the result to [0,1] and average within each patch. Higher values represent nearer objects. Compare four groups of measurements with no fitted threshold for deciding which part is foreground.
- **Depth and color.** For each patch learn from depth, squared depth, mean luminance and saturation, contrast, mean absolute first and second differences of luminance along both axes, and mean absolute first differences in depth. Summarize them on a 4×4 grid. Compare with the same grid using image measurements only. Split the rows and columns as evenly as possible, giving earlier groups any extra cells.
- **Depth bands.** Give each patch three weights `d²`, `2d(1−d)` and `(1−d)²`, using its average depth `d`. For each band compute the mean and standard deviation of each patch measurement, the share of the picture, mean and spread of normalized x and y, and the share in the central half of the width and height. Include the difference of the outer two bands. Compute separate versions for these statistics, and for their differences to the closest and the mean of the five closest images in the same trip. Find neighbors with the mean of the six existing image cosines.
- **Visual summaries.** Normalize the final 384-dimensional backbone patch vectors. For each image use the normalized mean. Separately use the normalized means weighted by each of the three depth bands, and the unit direction of the difference between the two outer band means. Test each on its own. This compares the same image model with and without the depth information.
- **Clarity at different distances.** Separately weight the same patch vectors by absolute second luminance differences, then multiply these weights by each of the three band weights. Include a difference of the two outer summaries as above. Compress vectors to half precision only after averaging and normalization. Use uniform weights if the required total is negligible, and a zero direction for an exact tie.

### Comparison

Use the [same five regional folds](TRAIN-COVERAGE.md), 430 training and development trips and two original reference edits. Never train on Amsterdam. Exclude all new trips, test trips, personal photos and extra ballots. For each scalar block standardize each column within the trip, centering first. For each vector block center each column. Divide by the root mean square row length in both cases. Apply the [same one-step correction](CONTACT.md#results--21-december-2026) with 13 iterations at penalty 1.5, three target combinations and both weights to all 14 inputs. Check the [two development decisions](ALTERNATIVES.md#how-to-check-a-candidate), the [206 recurring misses](PERSISTENT-MISSES.md) and the 288 training trips separately. No app change, model installation or new test album without the existing qualification criteria and a prospective test.

## Results

The best change at 30 **found 21 additional choices and displaced 20**. It gained four on the second edit and lost three on the first. On 142 trips the number passing on both edits rose from 53 to 54. This was the largest count of recovered choices among 84 settings and was still 56 short of the [development threshold](ALTERNATIVES.md#how-to-check-a-candidate). None qualified for a fresh test. The actual shortlist remains unchanged.

The leading setting used the coarse spatial layout of depth and color. The opening comparison using the prior alternative starts at 678 matches at five and 1,431 at ten. No correction reached 678 in five. Across all settings we found ten of the 206 [recurring misses](PERSISTENT-MISSES.md) at least once. Nine of those ten had been below rank 40. None of the six recurring misses shared by all four editors surfaced.

The settings below maximize choices at five and thirty separately in each group. They can differ. The first number in the last column uses the opening setting on the other 288 trips. The second uses the 30-photo setting there. Each trip's whole region was excluded from its prediction. The released ranking gives 4,879 of 5,760 at thirty on those trips.

| Inputs | Opening setting | At 5 | At 10 | Coverage setting | At 30 | First + second | Edits at nine | Trips both | Other trips at 5 / 30 |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Grid | `color-tall-0.06` | 649 | 1,422 | `layout-short-0.06` | 2,411 | 1,213 + 1,198 | 157 | 54 | 1,311 / 4,882 |
| Distance bands | `neighbor-tall-0.06` | 661 | 1,420 | `neighbor-focus-0.06` | 2,397 | 1,204 + 1,193 | 155 | 54 | 1,305 / 4,874 |
| Visual summaries | `viewnear-focus-0.06` | 662 | 1,426 | `viewall-tall-0.06` | 2,405 | 1,212 + 1,193 | 154 | 51 | 1,313 / 4,873 |
| Clarity | `claritydifference-focus-0.06` | 664 | 1,431 | `claritynear-tall-0.06` | 2,406 | 1,211 + 1,195 | 153 | 52 | 1,316 / 4,879 |

### Checks

- Verified the digest of the 24,785,089-parameter checkpoint and the names and shapes of all 287 tensors. On all nine aspect ratios the maximum difference between model outputs from two-image batches and single-image passes was below 0.000085. Reversing the batches reproduced the maps. A separate calculation of the summaries agreed within 0.00000028 before reduced-precision storage.
- The first extraction stopped at the memory check after four trips. Continuing from verified files with the same measurements and more frequent memory cleanup kept the full extraction within 727 MiB. Checked all 43,000 inputs against the original digests. The bounded-memory correction matched its numerical control within 0.00001.
- Recomputed 84 pairs of decisions with independent set comparisons. Counts ranged from 610 to 664 at five and 2,366 to 2,411 at thirty. The [eight retained comparisons](depth-orders.json) need no photographs or model downloads.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/depth-orders.json
```
