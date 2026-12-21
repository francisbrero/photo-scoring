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
