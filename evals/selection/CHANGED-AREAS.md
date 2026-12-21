# Which part of a familiar scene changed?

## Plan before matching · 21 December 2026

A reviewer can pick a bird feeding a chick and skip a different pose of the same bird. The [regional model](REGIONS.md) lets several areas match the same patch of any of four other photos. Instead, compare two photographs at a time and **use each part exactly once**. Measure how much one area changed given that the rest of the scene matches well. This also distinguishes a picture with new content from one that just moves the subject.

### Inputs and correspondences

Use the 16 unit vectors per photo from the [frozen spatial measurements](REGIONS.md#measurements) on 430 development and training trips. Preserve the same file identities, five regional folds and two original edits. Use no other albums, annotations, private pictures or test results. No reference choices inform the matching or the choice of neighbors. As before, Amsterdam is excluded from fitting.

1. Within each album subtract the mean vector of all 1,600 areas and normalize each result. Compute the cosine of every cell with each cell from a different photo. For each of 4,950 pairs find a [linear assignment](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html) maximizing the sum of those cosines. This equal-mass calculation is related to [matching regions for image comparison](https://arxiv.org/abs/2003.06777). Apply no distance penalty. Use ascending digest order for the two frames and row-major order for their cells. Use the inverse assignment for the opposite comparison.
2. The mean matched cosine ranks the other 99 frames. Use the nearest four, resolving exact ties by file digest. Separately compare the same neighbors by matching each cell to its original position, and by letting each cell choose its closest match without any restriction. Hold the neighbors fixed across all three variants.
3. For each neighbor let `s` be the vector of sixteen matched cosines and `m` its mean. Give that neighbor a weight proportional to `exp(m / 0.08)`. Within it weight the local changes in proportion to `exp((m − s) / 0.08)`. Each neighbor’s sixteen area weights sum to one. Use the original restored, uncentered unit vectors for the summaries below.

For each correspondence rule measure three vectors per photo. First take the weighted mean of the candidate's cells that changed. Second subtract the weighted mean of the matched cells of the neighbors. Third subtract the corresponding difference with equal weights on the sixteen cells within each neighbor. This last vector isolates changes beyond a general difference between photos. Include a fourth comparison giving the three vectors equal weight after scaling. As separate controls compare the average of all candidate cells and the difference between average candidate and neighbor cells under the one-to-one pairing.

### Decisions and checks

Use the [same residual fit](EVIDENCE.md) with one held region at a time. Center each vector across the trip and scale to unit root mean square length. Use the three previously defined target combinations and both correction weights. The primary proposal is the one-to-one difference after subtracting the equal-area contrast, weight 0.06, with the short and tall combinations for five and thirty respectively.

- At five, keep every released set of thirty. Recompute the [alternative opening](ALTERNATIVES.md) with each correction. Also run the [joint five-photo search](FIVE.md) using the same updated merit. Retain the corresponding sequential order among each group. Count close pairs. Separately keep the first fifteen unchanged and apply the correction after place fifteen with existing scene penalties.
- Before ranking, verify the assignment on small examples by exhaustive search. Check real pair optima against a separate algorithm, including examples with tied matches. Check orientation, weights, cell and frame order, the meaning of the equal-area contrast and every saved identity. Verify controls and independently check results. Inspect a few real matches to understand the measurements.
- Report the two original edits separately, changes, [recurring misses](PERSISTENT-MISSES.md), edits at nine, trips passing twice, and results on the 288 additional training trips with folds excluded. Follow the [same decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). Only a qualifying method with no new close opening pair can justify a prospective test. No ranking changes on the strength of the visual examples.
