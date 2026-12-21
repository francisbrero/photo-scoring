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

## Results

The half-album estimates lost matches at both five and 30 compared with using all 100 photos in the same ranking method. Grouping and separating alternatives changed *which* frames were missed. On the 142 development trips, adding a standard deviation to the score with pairs separated gained 52 exact choices but displaced 72. Five of those gains were photos the app missed in [every earlier comparison in the audit](PERSISTENT-MISSES.md). They were five different frames, two among the strongest five, all originally below position 40. None of the six repeatedly missed photos on which all four edits agreed came back.

| Estimate for the set of 30 | Found of 2,840 | Gained | Displaced | Edits at nine of 284 | Both edits at nine of 142 | Other 288 trips, of 5,760 |
|---|---:|---:|---:|---:|---:|---:|
| Released | 2,410 | 0 | 0 | 155 | 53 | 4,879 |
| Random halves, mean | 2,391 | 30 | 49 | 145 | 48 | 4,864 |
| Pairs apart, mean | 2,382 | 44 | 72 | 137 | 45 | 4,845 |
| Pairs together, mean | 2,382 | 26 | 54 | 142 | 48 | 4,859 |
| Pairs apart, mean plus deviation | 2,390 | 52 | 72 | 141 | 45 | 4,838 |
| Random halves, mean minus deviation, blended | 2,408 | 16 | 18 | 149 | 51 | 4,879 |

The last row had the highest count across all 18 changes. Both original edits lost one choice. The sequential openings recovered 644–672 of 1,420 strongest choices in five slots, compared with 678 from the same model on the whole album. Joint selection recovered 648–676, compared with 684 on the whole album. The best joint opening among the 18 changes kept pairs together, subtracted a standard deviation and blended with the full trip. It matched 339 primary and 337 repeat picks, preserved every one of the 30 and matched 1,432 at ten. No change qualified.

### Verification

Checking the 48 halves of a trip from cached features took a median 0.77 seconds on this Mac, with a 95th percentile of 0.91 seconds. This excludes image encoding, loading, grouping and the final search. We checked all 20,640 halves for their membership under a separate implementation and shuffled input, reran 60 half estimates through the original scoring functions and verified that replacing excluded inputs with missing values left each isolation check unchanged. On the full albums the largest differences from the previous estimates were 0.000004 for the opening and 0.00284 for coverage. Reusing the previous estimates exactly reproduced the controls.

To check the 18 sequential openings and 18 separate full-budget decisions, run the following command. The alternative five-photo search was checked separately against the same criteria.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/halves-orders.json
```
