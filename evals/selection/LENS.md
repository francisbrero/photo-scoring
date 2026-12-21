# Do different standards for rating one photo improve selection?

## Development plan · 21 December 2026

A picture can be compelling despite motion blur. A technically excellent one can repeat the last shot. Test an offline model that can evaluate the same photograph by several different criteria, trained separately from the [assistant edits](EDITOR.md#protocol-fixed-before-reviewing-photos).

Use the six-domain [ScoreLens checkpoint](https://huggingface.co/Ray2627/ScoreLens/tree/797e07684909e9e00b0e1b55db56a8e7fb5dc978/ScoreLens) and [model definition](https://github.com/Ray2627/ScoreLens/tree/d2244187d26ed0855c79f815e53618690137d541/scorelens). The checkpoint is published under Apache 2.0. Use only its visual encoder, six domain vectors and common scoring head. Do not fetch or use the nine-domain or facial attractiveness models. Treat all outputs as evidence, never as the reference edit.

1. For a bounded comparison, resize each upright photograph to the closest aspect ratio in log space from (8, 8), (7, 10), (6, 11), (5, 13), (4, 16) and their transposes. The numbers count 32-pixel cells. For aspect ratios more extreme than 4 to 1, fit the photo inside the nearest rectangle on mid-gray. Use bicubic resampling and the model's RGB normalization. This changes resolution and rounds aspect ratios. Keep the same pixels across domains. Do not crop a photo to its predicted subject.
2. Run TAD66K, AVA and Flickr for aesthetics, and KonIQ, SPAQ and KADID for technical quality. Estimate the 1–10 rating and its standard deviation from the 51-bin distribution. Retain the average merged image vector and its length. Verify every adapter and compare the optimized implementation on a sample with a separate PyTorch calculation using the official Qwen3-VL vision implementation. Require cosine similarity above 0.99 for every final mean, median absolute score error below 0.05 and maximum below 0.20. Verify all images, regions and model file digests.
3. On the [430 development and training albums](TRAIN-COVERAGE.md), report the stand-alone rankings for each score and the mean of each group. Fix ties by file digest. For all fitted comparisons withhold a whole regional fold at a time, omit Amsterdam from training, keep the same existing network and linear estimates and compare against the original two reference edits. Never use private or test images.
4. For a correction from the six scores, compare using all ratings, the three aesthetic ratings, the three technical ratings and the difference between group means. Include within-album standardization, predicted spread, feature length and comparisons against similar photographs. For a vector correction use the normalized group means and their difference, then the six separate representations. Apply the same [fixed correction procedure](CONTACT.md#results--21-december-2026) and report all settings tested. Treat all 30-photo measurements as independent of the experiment with the first five. Retain all thirty photos when changing the opening and keep the first fifteen unchanged when comparing full coverage.
5. The [existing development criteria](ALTERNATIVES.md#how-to-check-a-candidate) determine whether there is a reason for a prospective trial. Leave the app, desktop model installer and test albums alone unless a change qualifies.

### Corrections fixed before batch inference

For each scalar group use rating, spread and the logarithm of vector length per domain. For a difference take the mean of the three aesthetic values minus the mean of the three technical values for each measurement. Compute standardized values, centered percentile ranks, differences from the nearest neighbor, and differences from the mean of the five nearest. Find neighbors by the mean of the existing six image cosines, excluding the photo itself. Center and scale each column within a trip before giving each row block a root mean square length of one. Use the same normalization on each group of 100 vector inputs after centering. Form the two vector averages by averaging three unit vectors, then normalize again. Also normalize their difference. Do not mix the six single-domain representations with these group corrections.

For each of those 13 inputs take one step with the existing regularization of 1.5 and 13 conjugate gradient iterations. Apply the three target combinations and both weights from the [page study](CONTACT.md#results--21-december-2026). Check a direct computation on a small example and replay all 78 comparisons. Stand-alone rankings use the six predicted ratings and the raw group means. Rank by descending rating with the same stable digest tie break. Report agreement at five, ten and thirty, plus how many edits and pairs of edits reached the goal.

## Results

**The AVA rating was the best direct sort. It found 1,568 of 2,840 exact choices at 30, with six of 284 edits reaching nine.** The app found 2,410 choices and reached nine on 155 edits. Adding information from the six ratings to the app found three more choices in the best of 78 trials, with five fewer edits reaching nine. Keep the existing method and downloads.

### Rating one photo at a time

All six estimates came from the same 43,000 photos. At five we count each editor's strongest five. At ten and thirty we count the same original ten. The last two columns cover the 288 other training trips.

| Rating | Five | Ten | Thirty | First | Repeat | Edits at nine | Other 288 at 30 | Other edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TAD66K | 160 | 501 | 1,236 | 623 | 613 | 1 | 2,622 | 1 |
| AVA | 301 | 749 | 1,568 | 809 | 759 | 6 | 3,134 | 8 |
| Flickr | 247 | 599 | 1,268 | 646 | 622 | 1 | 2,670 | 4 |
| KonIQ | 141 | 439 | 1,115 | 564 | 551 | 0 | 2,376 | 3 |
| SPAQ | 141 | 439 | 1,115 | 562 | 553 | 0 | 2,376 | 3 |
| KADID | 152 | 459 | 1,149 | 583 | 566 | 0 | 2,384 | 4 |
| Mean aesthetic | 238 | 611 | 1,362 | 699 | 663 | 0 | 2,852 | 5 |
| Mean technical | 151 | 457 | 1,124 | 570 | 554 | 0 | 2,399 | 4 |

### Added to Scene coverage

Within each group the table uses the [two separate decisions](ALTERNATIVES.md#how-to-check-a-candidate). The opening column shows the best five and its corresponding ten, retaining all 30 photos. The remaining columns use the best result at 30 with the first fifteen held fixed. All totals for the other 288 trips use the same withheld regions and the 30-slot winner from the development comparison.

| Inputs | Opening 5 / 10 | Thirty | Gained / lost | Edits at nine | Trips passing twice | Other trips at 30 | Other edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current app | 657 / 1,419 | 2,410 | 0 / 0 | 155 | 53 | 4,879 | 313 |
| Scalar summaries | 669 / 1,433 | 2,413 | 24 / 21 | 150 | 50 | 4,885 | 310 |
| Vector means and contrast | 668 / 1,427 | 2,405 | 12 / 17 | 153 | 52 | 4,892 | 313 |
| Aesthetic vectors | 663 / 1,429 | 2,407 | 16 / 19 | 152 | 51 | 4,864 | 307 |
| Technical vectors | 663 / 1,427 | 2,403 | 17 / 24 | 151 | 52 | 4,890 | 314 |

The leading result at 30 used scalar summaries from all six domains and the 0.06 correction. It gained 24 choices and displaced 21. It recovered 1,219 first-edit choices and 1,194 repeats. One of the mean-vector contrasts reached nine on 157 edits but lost six matches overall. Across all trials the strongest five counts ranged from 630 to 669 and the coverage counts from 2,381 to 2,413. The trials together recovered six of the [206 recurring misses](PERSISTENT-MISSES.md), all previously ranked below 40. They recovered none of the six with four votes.

### Checks

The model digest matched the source, with 496 stored tensors. Fusing the 98 adapter updates in single precision and rounding to half precision left a maximum relative change of 0.000215. On the reference batches the local GPU calculation had a minimum vector cosine of 0.99993 or better against the single-precision reference, with median absolute score error 0.0015 and maximum 0.0095. Against the bfloat16 reference the minimum cosine exceeded 0.99920, with median absolute score error 0.0059 and maximum 0.0132. The CPU check met the same thresholds. All 258,000 predictions passed validation. A second count checked both editors, all exact changes, all 78 opening and coverage decisions and the direct sorts.

Replay the [eight leading paired results](lens-orders.json) without the checkpoint or photos.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/lens-orders.json
```
