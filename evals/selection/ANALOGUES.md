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

## Results

No change qualified. The specified 32-trip adjustment found 29 choices but displaced 61. The best development result among the 18 adjustments was one below the app and 20 below it on the other 288 trips. Those 18 together added only 19 distinct photos from outside the earlier pool, including two of the 181 previously missed choices.

| Method | In 30 / 2,840 | Edits ≥9 / 284 | Both / 142 | Swaps | Gained / lost | Other 288 / 5,760 |
|---|---:|---:|---:|---:|---:|---:|
| Current | 2410 | 155 | 53 | 0 | 0 / 0 | 4879 |
| Appearance, 32, full | 2390 | 141 | 43 | 254 | +35 / −55 | 4872 |
| Role, 32, full | 2379 | 132 | 41 | 274 | +38 / −69 | 4859 |
| Combined, 32, full (specified) | 2378 | 142 | 47 | 269 | +29 / −61 | 4865 |
| Role, 128, half (best adjustment) | 2409 | 154 | 53 | 126 | +25 / −26 | 4859 |
| Combined, 128, neighbors alone after 15 (best control) | 2201 | 88 | 25 | 1055 | +89 / −298 | 4495 |

Ranking directly from the matches after slot 15 reached further outside the previous pool, at a high cost. Across the nine controls, **2,210** additional photos included 85 previously missed choices, with seven photos chosen by both editors. No individual control recovered more than 33 of the 181. Even the best control lost over three choices for every one it gained. The union is a diagnostic that uses far more than 30 slots.

### Verification

* The largest difference from the stored within-trip cosines was 0.000323. All ten pairs of folds contributed to the 44,039,100 matches across the three measures, excluding the pilot as a source. The SHA-256 of the locked match manifest was `80210780cf6306e06c025ca23edbe708d5bdf05da4feb37a6c0df483dbbecc1a`.
* In a direct double-precision check of 6,000 matches across all pairs of folds, every identity agreed. The maximum difference in cosine was 0.0000158, above the initial diagnostic tolerance of 0.00001. We checked exact identities independently of the tolerance. Reconstructing the local estimates by a separate calculation for all 387,000 neighborhoods gave a maximum difference below 2 × 10⁻¹⁵.
* Locked the 27 orders before counting picks. The SHA-256 of their manifest was `87fdda436b2eacc481fe17f8c8ed1266eb17218f036de6c13087cd608c22d0c4`. Verified all 1,161,000 positions and the two sets of counts independently. The stored benchmark, app and CLI were unchanged.
