# Which uncertain photographs should cross the review cutoff?

## Plan before building the nested predictions · 21 December 2026

[Learning from preferences](PREFERENCE.md) gave better predictions over all 100 photos but recovered fewer of the ten choices in thirty slots. Train a second decision on examples where the first models already made predictions, including their mistakes. An album must never help fit its own predictors at any level. The second model will have to work on a new trip without votes, labels or feedback.

### Splits

Use the [same five regional folds](TRAIN-COVERAGE.md#what-is-learned) of the 430 development and training trips. Keep Amsterdam out of fitting. Do not include additional seasons, the repeatability panel, development repetition grades, test trips or personal photographs. Preserve the existing [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) and the original two reference edits. Keep the two questions separate. Change only positions inside the first thirty to study the opening, and keep the first fifteen fixed when assessing coverage.

1. For evaluation fold A, use only models whose visual projections, input normalization, readouts, networks and any correction training all excluded A. Reconstruct the existing single-fold predictions as a check.
2. For each training album in fold B outside A, generate the same model inputs using predictions fitted outside **both A and B**. Use ten unordered pairs of excluded folds. This includes the linear estimates of inclusion and pairwise preferences, the extra opening estimates, and the five-, ten- and thirty-photo logits from each of the three album networks. Keep the original three random initializations shifted by 171 times the smaller excluded fold. Use each album's existing ballots for its role in the fit. Do not use any of the later votes.
3. When fitting those first predictors on a trip in a third fold C, its visual projections must also exclude C. Build the ten additional sets of five projections with three folds withheld. This leaves two training folds. Calculate projection inputs in bounded batches and compare with the original single- and double-exclusion process. The earliest quadratic estimate is held fixed at evaluation and excluded from the new training features.
4. Save the membership of each fitting and prediction set. Recheck all masks, including the pilot, and reconstruct held-out predictions from the saved inputs and weights before using them. Hashes identify photographs and break exact ties. They are never features. At evaluation no correction sees the current trip's answers.
5. Predeclare the correction features, losses, ranking settings and checks before measuring the new decisions. Measure the effect on both the original 142 trips and the other 288 trips with their own folds held out. Report gains and losses at the real discrete limits as well as loss on inclusion probabilities. This study can qualify a future test. It cannot certify 90% recall.

### Correction settings before comparison

Use only the original two edits per album as targets of this stage. Predict the chance of any one editor choosing each photo in the strongest five and, separately, in the ten. For probability loss, credit the exact responses of both editors at the relevant cutoff.

- Form one row per photo. The basic inputs are the three networks’ five-, ten- and thirty-photo logits, disagreement across initializations, the two linear readouts, the single five-photo readout and the five readouts that also use competitors across layers. Include scores relative to the trip's average and in percentile ranks. Compare with a richer row that adds the existing 66 hints, distance to other candidates, disagreement on which frames clear a cutoff, and differences from similar frames.
- In the richer row use each of the six visual similarities and four language similarities from the existing feature set. Compare the photo with its closest neighbor and with a weighted average over neighbors. Exclude the photo itself. Include how much support neighboring photos have for inclusion among the strongest five, ten and thirty, as well as whether another high-ranking frame has similar content. For this proxy ranking average the standardized mean of the network scores with the standardized mean of the two linear readouts. Use no other estimator of the current ranking.
- Fit regularized logistic readouts on the basic and richer inputs using L2 coefficients 200 and 1,600. Fit the richer version again giving more weight to uncertain examples around the proxy cutoff. For a photo at position `r` and cutoff `b` use `0.25 + 2 exp(-|r-b| / b)` with `b=5` for the strongest choices and `b=30` for coverage. Use the same weight for both labels of a given photo. Scaling uses training trips only. As a nonlinear check fit histogram gradient boosting on the same three groups of inputs and weights with 80 rounds, seven leaves, learning rate 0.08 and L2 coefficient 10. Keep both votes in the loss even if the labels differ. Do not tune a cutoff using development edits.
- At evaluation standardize each prediction within the trip. Give it a weight of either 0.25 or 0.65 in combination with the existing estimate. Use the five-photo prediction in the [opening comparison](ALTERNATIVES.md) and the ten-photo prediction in [Scene coverage](COVERAGE.md). Check the same [exhaustive search](FIVE.md) using the base pair cost. Keep all other pair penalties, the threshold of 686 for a five-photo change and the threshold of 2,467 for a full change. Test the released and original alternative orders independently for reproducibility. No new test photos or ranking changes unless a method qualifies.

## Results on development trips

None of the 18 combinations qualified. The best thirty-photo result recovered **2,409/2,840** choices, one fewer than Scene coverage. In that run the album context tree changed 203 review slots. Three fewer primary choices and two more repeat choices survived. The strongest opening was 673/1,420, or 678 with the exhaustive search. The respective controls recovered 678 and 684. These are exploratory comparisons on the same development trips.

The nested fits gave substantially better inclusion probabilities under log loss. The context readout with regularization 200 improved the loss at ten from 0.23958 to 0.21708 on the 142 trips and from 0.23508 to 0.21605 on the other 288. A better probability estimate can preserve nearly the same order. Only changes at the boundary can change the number recovered.

In five and in ten refer to the alternative opening. Set search tries every five within the same thirty. In 30 holds the released first fifteen constant. The following two counts use nine or more hits out of ten for one edit or for both edits on a trip.

| Additional fit | Mix | In five | Both edits | In ten | Set search in five | In 30 | Both edits | Edits at nine | Trips twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 0% | 678 | 342 + 336 | 1,431 | 684 | 2,410 | 1,216 + 1,194 | 155 | 53 |
| Basic 200 | 25% | 664 | 335 + 329 | 1,429 | 670 | 2,401 | 1,210 + 1,191 | 150 | 51 |
| Basic 200 | 65% | 656 | 331 + 325 | 1,427 | 661 | 2,395 | 1,201 + 1,194 | 145 | 47 |
| Basic 1600 | 25% | 666 | 337 + 329 | 1,431 | 675 | 2,405 | 1,213 + 1,192 | 152 | 53 |
| Basic 1600 | 65% | 659 | 331 + 328 | 1,434 | 662 | 2,399 | 1,206 + 1,193 | 151 | 51 |
| Basic tree | 25% | 660 | 334 + 326 | 1,427 | 663 | 2,403 | 1,212 + 1,191 | 152 | 52 |
| Basic tree | 65% | 658 | 331 + 327 | 1,424 | 659 | 2,395 | 1,202 + 1,193 | 149 | 50 |
| Context 200 | 25% | 669 | 335 + 334 | 1,429 | 667 | 2,407 | 1,212 + 1,195 | 152 | 51 |
| Context 200 | 65% | 654 | 326 + 328 | 1,428 | 653 | 2,399 | 1,205 + 1,194 | 142 | 43 |
| Context 1600 | 25% | 668 | 336 + 332 | 1,429 | 668 | 2,408 | 1,214 + 1,194 | 153 | 50 |
| Context 1600 | 65% | 656 | 328 + 328 | 1,423 | 650 | 2,395 | 1,200 + 1,195 | 143 | 46 |
| Context tree | 25% | 669 | 338 + 331 | 1,423 | 678 | 2,408 | 1,214 + 1,194 | 153 | 52 |
| Context tree | 65% | 650 | 328 + 322 | 1,420 | 652 | 2,409 | 1,213 + 1,196 | 152 | 51 |
| Weighted 200 | 25% | 665 | 334 + 331 | 1,431 | 661 | 2,408 | 1,212 + 1,196 | 149 | 49 |
| Weighted 200 | 65% | 648 | 325 + 323 | 1,429 | 654 | 2,402 | 1,207 + 1,195 | 146 | 45 |
| Weighted 1600 | 25% | 673 | 339 + 334 | 1,431 | 668 | 2,408 | 1,214 + 1,194 | 152 | 49 |
| Weighted 1600 | 65% | 656 | 328 + 328 | 1,426 | 647 | 2,402 | 1,205 + 1,197 | 146 | 47 |
| Weighted tree | 25% | 656 | 332 + 324 | 1,418 | 661 | 2,406 | 1,213 + 1,193 | 153 | 52 |
| Weighted tree | 65% | 646 | 325 + 321 | 1,420 | 651 | 2,402 | 1,206 + 1,196 | 148 | 49 |

| Log loss before mixing | At five | At ten | Other trips at five | Other trips at ten |
| --- | ---: | ---: | ---: | ---: |
| Original networks | 0.13218 | 0.23958 | 0.13272 | 0.23508 |
| Basic 200 | 0.12186 | 0.21742 | 0.12301 | 0.21632 |
| Basic 1600 | 0.12255 | 0.21845 | 0.12382 | 0.21706 |
| Basic tree | 0.12185 | 0.21840 | 0.12333 | 0.21735 |
| Context 200 | 0.12159 | 0.21708 | 0.12262 | 0.21605 |
| Context 1600 | 0.12180 | 0.21725 | 0.12312 | 0.21649 |
| Context tree | 0.12204 | 0.21750 | 0.12294 | 0.21684 |
| Weighted 200 | 0.12218 | 0.21728 | 0.12341 | 0.21613 |
| Weighted 1600 | 0.12231 | 0.21723 | 0.12385 | 0.21648 |
| Weighted tree | 0.12280 | 0.21805 | 0.12421 | 0.21736 |

### Verification

The single-fold checks reproduced the linear estimates within 9e−15 and the network weights and predictions exactly. I reconstructed all 30 inner network predictions and both linear comparisons for every withheld pair, checked the fold exclusions, and verified the training-only scaling and all eighteen ranking comparisons. The frozen [orders](nested-orders.json) record the two independent changes for each setting. To repeat the main comparison from those positions run `uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/nested-orders.json`. No production model or reference edit changed.
