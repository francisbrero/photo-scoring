# Which frames survive a change of neighbors?

## Plan before recomputing the estimates · 21 December 2026

A frame might stand out among 50 pictures but disappear when competing with 99 others. Or its apparent strength might depend on seeing it alongside another photograph. The [contact sheet study](CONTACT.md) changed neighboring cells. Here the app sees the photographs as individual files. Recompute the album-dependent features from the current offline model on a series of smaller selections. This needs no new image models or additional assistant votes.

Use the same 430 development and training trips, original two reference edits, training exclusions and five regional folds. Use the actual checkpoints with the corresponding fold left out, including the projection weights. Keep Amsterdam out of fitting. Verify the estimates on all 100 photos against the previous offline replay. Never fit on, or inspect, test trips or personal photographs in this comparison.

### Change the competition

Split each album into two halves of 50. For each of eight rounds, form three partitions. Use SHA-256 digest order of `half-v1/{round}/{id}` with the round numbered from zero and the lowercase file digest in place of `{id}`.

1. Divide the shuffled photos into the first 50 and the rest.
2. Greedily match unused pairs in descending order of mean Apple Vision and SigLIP cosine similarity. Sort tied pairs on their two ascending file digests. Put the earlier shuffled item in each pair in one half, the other in the other half. This separates similar frames.
3. With the same pairs, sort them by the earlier shuffled position in each. Keep the first 25 pairs together in one half and the other 25 in the second.

Use all 100 frames every round. Within each half use ascending file digest order. Compute the existing network’s standardized strongest-five estimate and the full Scene coverage estimate again from the cached visual inputs, recomputing comparisons only within the half. The position on any answer sheet and the identity of the other half are unknown to the model. Save the two values for each frame and its assignment in every round. Check pair coverage, equal group sizes, independence from input order and that changing an excluded frame cannot change estimates for a fixed half.

### Rank the whole trip

Compare the three partition methods separately. Average the eight estimates per photograph. Also test the mean plus or minus one population standard deviation. This measures sensitivity to the presence of other photos within the same trip. Match the mean and standard deviation of each aggregate to the corresponding full-trip estimate. Compare replacing the estimate and mixing in equal shares. Keep the two current linear predictors in the [alternative opening](ALTERNATIVES.md). At five keep all 30 photos and compare both the sequential and [exhaustive](FIVE.md) methods. In the separate test at 30 keep the released first 15. Use the existing costs on the whole trip in both cases.

Report all 18 comparisons. Assess the two original edits, the [recurring misses](PERSISTENT-MISSES.md), the number of shortlists reaching nine, the computational cost and the [original decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). A change must still pass those criteria before trying it on new trips.
