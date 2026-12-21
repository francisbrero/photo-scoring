# Do the same photographs stand out when the model gets less information?

## Plan before collecting new predictions · 21 December 2026

The [ensemble](ENSEMBLE.md) compared networks trained with different objectives. At five slots the best setting gave a little more weight to photos supported across the different networks. Here we test a different source of variation. If a photograph scores well because of a few particular directions in an image vector, how sensitive is its place in the edit to losing those directions? [Monte Carlo dropout](https://proceedings.mlr.press/v48/gal16.html) motivates the repeated calculations. We measure the stability of an estimate. We make no assumption that this gives a calibrated probability of an editor choosing a photograph.

Keep the trained [Scene coverage](TRAIN-COVERAGE.md#what-is-learned) networks fixed. Use their existing inputs from the original 430 development and training trips only. Preserve the five fold assignments by region, the exclusion of Amsterdam from fitting, both frozen edits and the 30% limit. No extra labels or outside scores are required.

### Three ways to hide inputs

In [training](fit_coverage_network.py) a randomly chosen input coordinate is hidden across a whole trip. The chance of being hidden is 42% for each image coordinate and 20% for each of the other inputs to the network. The matrices of similarities stay fixed. We will apply the same masking at prediction time, removing either image coordinates only, other inputs only, or both. Include the two kinds of other inputs together, standardized with training statistics and standardized within a trip.

For each of three networks draw **100 masks**. Use two independent blocks of 50. Within each block, shuffle the draw indices separately for each input coordinate. Keep 29 or 40 positions as appropriate and divide the retained input values by the fraction retained. Each input has exactly the same mean over a block as it has unmasked. A given draw uses the same mask on every photo, regardless of album, its position in that album or region. Use separate random streams for each network and type of input. The first stream uses seed 268000. Increment by 100 for each network, by ten for the second block, and by one for the other inputs. Reuse these draws across the three comparisons.

### Readouts

For each draw, apply the original normalization and average the three fits. Use the strongest-five output for the opening, and the mean of the three outputs for coverage. Standardize each of the two resulting scores over the album.

- Compare the mean alone, the mean minus one population standard deviation, and the mean plus one population standard deviation. Compute the deviation for each photo across draws. A second check uses the two blocks separately to measure the repeatability of this estimate.
- As a fourth readout, average **rank percentiles** for each photo across draws. Give equal values their shared average rank.
- Standardize each resulting estimate over the album. Substitute it for the corresponding network component at full strength or as a 50–50 average with the usual component. Keep the two linear scores, similarity costs and all other terms unchanged. For openings the primary comparison is half strength with both inputs masked, subtracting one deviation. At thirty the primary comparison uses half strength with both inputs masked, adding one deviation.

### Checks and outcomes

Independently verify masking, scale, mean input and prediction order. Verify no change for constant predictions. Recover the previous unmasked scores and all rankings on the original photos. Check a sample of masked forward passes by another implementation. Verify all winners by recomputing the selection costs including the [joint five-photo search](FIVE.md).

Report the [usual two comparisons](ALTERNATIVES.md#how-to-check-a-candidate) for each setting. Use the same candidate pool of 30 at five and ten, both sequential and joint openings, and the same first fifteen in the coverage test. Report exact changes at thirty, edits reaching nine, trips reaching nine twice and [recurring misses](PERSISTENT-MISSES.md). Give the additional 288 training trips with their fold left out separately. The same screens apply before any trial on new trips. Nothing here changes the benchmark or the app.

## Results · 21 December 2026

**No method passed.** Favoring stable photographs at five found 677 sequentially or 681 jointly. The two unchanged controls found 678 and 684. Giving uncertain photographs a boost at 30 found 2,408, a gain of seven picks and a loss of nine compared with the app.

The best result at 30 came from a simple average after hiding image coordinates, mixed equally with the usual network measurement. It gained seven choices and lost four. It also cost a passing edit and a trip where both edits reached nine. On the other 288 trips it found three fewer choices. The primary comparisons and the best result used different settings.

### How stable were the predictions?

Within each trip we measured correlation between the two independent blocks of 50 masks. The table gives the average over the original 142 trips. Each pair is the opening score followed by the coverage score, before either enters the linear combination. The average scores were reproducible. **Which pictures were most sensitive** depended more on the mask sample. Hiding image coordinates produced greater variation than hiding the other inputs.

| Inputs masked | Mean per-photo SD | Correlation of block means | Correlation of block SDs | Correlation of SD with unmasked score |
| --- | ---: | ---: | ---: | ---: |
| Images | 0.119 / 0.119 | 0.99999 / 0.99999 | 0.754 / 0.756 | −0.378 / −0.036 |
| Other inputs | 0.064 / 0.066 | 1.00000 / 1.00000 | 0.828 / 0.843 | 0.013 / 0.272 |
| Both | 0.135 / 0.135 | 0.99998 / 0.99998 | 0.720 / 0.725 | −0.333 / 0.028 |

### Each comparison

There are 1,420 strongest choices in five slots and 2,840 choices at ten and thirty. The two opening comparisons keep the original 30. Coverage holds the released first fifteen fixed. The release found 2,410 (1,216 + 1,194), 155 edits reaching nine and 53 trips reaching nine twice. The additional 288 trips have 5,760 choices from 576 edits. The release found 4,879 of these choices.

In the table `hints` masks the other inputs, `lower` subtracts one deviation, `upper` adds one, and `rank` uses mean rank percentiles. The final number is the fraction of the network term replaced. The two primary settings are `both-lower-0.5` at five and `both-upper-0.5` at thirty.

| Setting | Sequential five / ten | Joint five / ten | Thirty (first + repeat) | Gained / lost | Edits at nine | Trips twice | Other trips, hits / edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| image-mean-0.5 | 675 / 1,431 | 682 / 1,433 | 2,413 (1,217 + 1,196) | 7 / 4 | 154 | 52 | 4,876 / 314 |
| image-mean-1.0 | 675 / 1,431 | 681 / 1,433 | 2,412 (1,217 + 1,195) | 8 / 6 | 153 | 51 | 4,875 / 313 |
| image-lower-0.5 | 677 / 1,431 | 683 / 1,433 | 2,410 (1,215 + 1,195) | 5 / 5 | 154 | 52 | 4,875 / 312 |
| image-lower-1.0 | 672 / 1,431 | 679 / 1,433 | 2,405 (1,213 + 1,192) | 7 / 12 | 151 | 51 | 4,873 / 310 |
| image-upper-0.5 | 674 / 1,431 | 681 / 1,433 | 2,409 (1,216 + 1,193) | 6 / 7 | 153 | 52 | 4,871 / 311 |
| image-upper-1.0 | 673 / 1,430 | 674 / 1,432 | 2,404 (1,215 + 1,189) | 5 / 11 | 150 | 50 | 4,878 / 314 |
| image-rank-0.5 | 671 / 1,429 | 675 / 1,431 | 2,401 (1,212 + 1,189) | 2 / 11 | 149 | 49 | 4,874 / 313 |
| image-rank-1.0 | 668 / 1,430 | 674 / 1,432 | 2,397 (1,210 + 1,187) | 5 / 18 | 152 | 52 | 4,874 / 312 |
| hints-mean-0.5 | 674 / 1,431 | 681 / 1,433 | 2,411 (1,216 + 1,195) | 5 / 4 | 154 | 52 | 4,877 / 313 |
| hints-mean-1.0 | 673 / 1,429 | 677 / 1,429 | 2,411 (1,216 + 1,195) | 5 / 4 | 154 | 52 | 4,871 / 313 |
| hints-lower-0.5 | 676 / 1,431 | 682 / 1,433 | 2,407 (1,214 + 1,193) | 3 / 6 | 153 | 51 | 4,877 / 314 |
| hints-lower-1.0 | 671 / 1,429 | 674 / 1,429 | 2,406 (1,213 + 1,193) | 5 / 9 | 153 | 51 | 4,874 / 312 |
| hints-upper-0.5 | 676 / 1,431 | 681 / 1,433 | 2,411 (1,216 + 1,195) | 5 / 4 | 154 | 52 | 4,871 / 313 |
| hints-upper-1.0 | 676 / 1,431 | 676 / 1,433 | 2,410 (1,216 + 1,194) | 6 / 6 | 153 | 52 | 4,870 / 312 |
| hints-rank-0.5 | 672 / 1,427 | 677 / 1,429 | 2,402 (1,212 + 1,190) | 3 / 11 | 150 | 50 | 4,874 / 314 |
| hints-rank-1.0 | 668 / 1,428 | 673 / 1,430 | 2,393 (1,208 + 1,185) | 5 / 22 | 151 | 52 | 4,873 / 310 |
| both-mean-0.5 | 678 / 1,431 | 684 / 1,433 | 2,412 (1,217 + 1,195) | 8 / 6 | 153 | 51 | 4,873 / 313 |
| both-mean-1.0 | 672 / 1,429 | 675 / 1,429 | 2,410 (1,216 + 1,194) | 8 / 8 | 152 | 51 | 4,868 / 309 |
| both-lower-0.5 | 677 / 1,431 | 681 / 1,431 | 2,407 (1,214 + 1,193) | 6 / 9 | 153 | 51 | 4,872 / 310 |
| both-lower-1.0 | 670 / 1,429 | 674 / 1,429 | 2,402 (1,212 + 1,190) | 8 / 16 | 150 | 51 | 4,869 / 309 |
| both-upper-0.5 | 676 / 1,431 | 677 / 1,433 | 2,408 (1,215 + 1,193) | 7 / 9 | 152 | 52 | 4,877 / 313 |
| both-upper-1.0 | 669 / 1,428 | 669 / 1,428 | 2,404 (1,212 + 1,192) | 8 / 14 | 151 | 51 | 4,881 / 313 |
| both-rank-0.5 | 671 / 1,427 | 677 / 1,429 | 2,401 (1,212 + 1,189) | 3 / 12 | 149 | 49 | 4,871 / 314 |
| both-rank-1.0 | 665 / 1,430 | 672 / 1,432 | 2,395 (1,210 + 1,185) | 5 / 20 | 151 | 52 | 4,872 / 312 |

None of the settings recovered a [recurring miss](PERSISTENT-MISSES.md) at five or thirty. The joint opening with the best count matched 343 choices in the first edit and 341 in the second. Its 684 matches still fell short of 686. None of the 24 settings in either opening added a forbidden pair.

### Reproduction checks

We verified both blocks one column at a time, checked the original predictions on all 430 trips, and compared 450 masked network runs on five training trips with the [training implementation](fit_coverage_network.py) under a permutation of the photo order. All measured logit differences were below `4e-6`. The calculations with masks took a median 0.28 seconds per trip on this Mac, with a 95th percentile of 0.31 seconds. These timings include reading saved inputs and computing predictions for all three masking modes, excluding image processing, final ranking and file export.

A second implementation checked all 10,320 changes to the network estimates. The maximum absolute difference was below `5e-7`. It verified each sequential decision, the 30-frame membership and every winning five considering all 142,506 sets of candidates on each trip. [Tests](../../tests/test_editor_stability.py) check masking balance, normalization, directions, ties and constant predictions.

```sh
uv run python -m evals.selection.validation_screen --paired evals/selection/stability-orders.json
uv run python -m evals.selection.validation_screen --paired evals/selection/stability-sets-orders.json
```
