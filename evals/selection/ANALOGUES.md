# Do close matches on other trips predict missed choices?

## Plan before collecting matches · 21 December 2026

The [earlier comparison](TRANSFER.md) pooled evidence from all frames in other albums. Here a few close matches can disagree with that average. A burst of very similar photos in one album gets at most one vote. Work from the frozen numeric archive only. Never open a photo, call an encoder or ask for another edit. No personal albums, no test trips, no extra votes. Use only the 430 existing development and training trips with five regional folds. The pilot can be a query but never a source.

### Choosing neighbors without the answers

* Use the six blocks in [the saved input to the album network](TRAIN-COVERAGE.md). In each block the original unit vectors were centered, scaled and added to 0.3 times the original vectors. Their mean direction and their centered directions are preserved up to rounding. Restore the lengths from the saved within-trip cosine matrix. Its mean is the squared length of the original mean. Its mean diagonal less its mean gives the mean squared length after centering. Normalize each restored row, concatenate the six views with equal weights, and check the reconstruction against the stored cosines.
* Compare photos using the cosine of the restored vectors (**appearance**), the cosine after subtracting their respective album means (**role**), or the average of both (**combined**). Calculate a cross-album block once and use it in both directions. Exclude every album from the query's fold. Never normalize using the averages of unrelated albums.
* For each photo, take the best match on each eligible training trip. Break score ties within a trip by the saved digest order, then across trips by the existing album order. Seal the matches before applying choices. Use the closest 8, 32 or 128 distinct trips. Cross-check a sample by direct calculation.

### Applying the saved choices

For a query in fold `g` use the calibrated ten-choice probability `p` from the saved fits excluding `g` and each source's own fold, with a separate intercept for ten expected choices on each trip. Let `y` be the existing fractional target. Estimate a local offset in log odds by summing `y − p` over the selected matches and dividing by `2 + Σp(1 − p)`. The two units of regularization shrink estimates for small neighborhoods. Convert to the coverage scale using the previously fitted slope for `g`. Apply half or all of the offset.

The specified comparison is **combined, 32 trips, full offset**. In each of the nine neighborhoods also test a diagnostic that uses the neighbors alone after position 15. Use the log odds of `(1 + Σy) / (10 + k)` divided by the same slope. Keep the same first fifteen positions and repetition costs for all 27 rankings. Freeze the orders before counting, then run the [usual development check](ALTERNATIVES.md#how-to-check-a-candidate), check the other 288 trips separately and count previously missed picks outside the [earlier union](PERSISTENT-MISSES.md). This is a feasibility study. Do not include a lookup table of other people's photos or choices in the app.
