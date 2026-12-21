# Can we tell which photos to swap?

## Plan before fitting · 21 December 2026

A [different penalty on repetitions](WEIGHT-RANGE.md) rarely moves the right photographs. Compare an entrant and an incumbent with the **same 29 other frames** in view. For example, an entrant with a similar alternative in those 29 may be a poor use of one slot. If the incumbent is its only close substitute, that same entrant might improve the shortlist.

Use only the existing numbers from the [nested fits](NESTED.md#splits) and the [four fixed edits](SUPPORT.md) on the training trips. Hold out each of the five regions in turn. Omit Amsterdam from training. No new judgments, visual inference, test trips or private data. Provide no ballot, response, filename, display position or identifier to the swap decision.

1. For a training trip, reconstruct a shortlist using the ten-photo estimate from a fit excluding both its own and the evaluation folds. Apply the usual two repetition penalties from the first position. Never use the final app order as a training input, as that order could have learned from the evaluation region. At evaluation start from the actual withheld app order. Freeze positions 1–15. Consider every one of the 15 × 70 possible exchanges across the cutoff.
2. Count a win if the entrant alone was in an editor's ten, a loss if the incumbent alone was there. A tied decision supplies no direction. Fit logistic regression to these counts with the difference in calibrated log odds for ten as a fixed offset. Use only differences of the two images' attributes, multiplied where appropriate by symmetric properties of the pair. Reversing the comparison must reverse the predicted log odds.
3. Compare a basic model using the three saved estimates, five visual ratings and 66 album features with one that also uses the other 29. Include the amount and strength of remaining competition and interactions with the similarity between the two contenders. Divide features by their training root mean square. Minimize average loss per decisive vote plus half the mean-square penalty coefficient times the sum of squared weights. Compare coefficients 0.01, **0.1** and 1.
4. Multiply the fitted difference between win and loss probabilities given a decisive vote by the estimated chance of a decisive vote. Approximate the latter by treating the two prior probabilities as independent. Also check the uncorrected prior. Choose disjoint positive exchanges maximizing their summed estimated benefit with a limit of one, **three** or fifteen per trip. Freeze the evidence from the original 29 for this single decision. Keep all unexchanged ranks unchanged.
5. The main run uses the other 29, penalty 0.1 and up to three exchanges. Test small assignments by full enumeration, reverse the comparisons and check every fit and proposed order. Freeze the orders before counting matches. Report gains and losses against the original two exact edits on 142 trips and check the other 288 separately, using the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate).

## Results

The main comparison changed **210 of 4,260 slots**, recovered 27 picks and displaced 46. It found **2,391 of 2,840** (84.2%), split 1,200 and 1,191 between the two edits. Sixteen trips improved, 101 tied and 25 got worse. The changes by region were −9, −2, −8, +5 and −5. Three more trips reached nine on both edits (56), while five fewer individual edits reached nine (150). The additional 288 trips lost one match in total.

All 21 settings fell below the current 2,410. No exchange brought in a frame outside the [earlier 680 shortlists](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026) for the corresponding trip. The comparison never reached the 181 picks missed by all those methods. No change to the app.

Each column limits exchanges per trip. The first three count matches out of 2,840 on 142 development trips, the last three out of 5,760 on the additional 288.

| Method and penalty | 1 | 3 | 15 | Other 1 | Other 3 | Other 15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Current order | 2,410 | 2,410 | 2,410 | 4,879 | 4,879 | 4,879 |
| Uncorrected | 2,397 | 2,379 | 2,378 | 4,896 | 4,874 | 4,870 |
| Individual differences, 0.01 | 2,408 | 2,398 | 2,398 | 4,876 | 4,863 | 4,861 |
| Individual differences, 0.1 | 2,400 | 2,392 | 2,392 | 4,880 | 4,873 | 4,870 |
| Individual differences, 1.0 | 2,395 | 2,381 | 2,382 | 4,891 | 4,881 | 4,878 |
| Same 29, 0.01 | 2,399 | 2,391 | 2,390 | 4,889 | 4,871 | 4,869 |
| Same 29, 0.1 | 2,394 | 2,391 | 2,390 | 4,882 | 4,878 | 4,874 |
| Same 29, 1.0 | 2,395 | 2,387 | 2,387 | 4,888 | 4,876 | 4,874 |

### Checks

[Pair comparisons and assignment](conditional_swaps.py) have [small exhaustive tests](../../tests/test_editor_conditional_swaps.py). A second computation removed the incumbent column from the 30 to check the features. It checked the training votes, normalization, objective and derivatives for all 30 fits and agreed on 3,160,500 gain predictions to within 4 × 10⁻¹⁶. Independent upper bounds using the assignment dual matched the chosen totals to within 10⁻⁹ in all 9,030 decisions. All 903,000 positions and 180,600 reference comparisons were checked. The pre-count manifest for the local numerical files has SHA-256 `36c34f644053c5c24940e32fb58da4f96c904f1f1eb0ebe63532bb6c179e330f`.
