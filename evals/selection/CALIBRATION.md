# Do better inclusion probabilities help identify a difficult trip?

## Plan before analysis · 21 December 2026

The [nested fits](NESTED.md) improved probability estimates but recovered fewer exact choices. Find out whether a simpler calibration could do as well. If the scores can identify a trip where the regular 30 photos are unlikely to be enough, this could inform a reviewer. A warning earns no extra matches. The goal and the original size of the review stay fixed.

Keep the same 430 trips, original two votes and [nested exclusions](NESTED.md#splits). Test on each held region using no information from its reference choices. Never use Amsterdam for training. Exclude all test trips, personal photographs and additional edits.

1. For the strongest five and the full ten, average the three original network logits for each photo. Compare the raw mean to a constant base rate, a logistic calibration of this one value, a separate calibration of its within-trip standardized value and the previous context fit with regularization 200. Estimate slopes and intercepts from the nested training predictions with equal weight on the two votes. Check that the fitted slopes are positive and that the two one-dimensional fits yield exactly the original order in every trip.
2. Repeat each nonconstant estimate with a single shift of the intercept within each trip. Choose the shift without any reference choices so that the inclusion probabilities add up to exactly five or ten. Compare log loss, Brier score and the total matches at five and at thirty when simply sorting by these scores. No similarity penalties enter this diagnostic. Use the same development and secondary splits as the earlier study.
3. For the **released set** of thirty, sum the adjusted ten-photo probabilities in that set. Compare the expected number of matches with the actual number in each of the two edits. Compare against a constant forecast for every trip formed from *nested training* predictions of the earlier proxy ranking at 30. Report mean, absolute error, and correlation between expected and observed hits per trip. Group trips into thirds by expectation, breaking ties by trip key, and show how often each edit reaches nine. Keep groups formed using predictions alone. Separately compare the expected inclusion rate of kept and omitted frames near the real boundary (ranks 21–30 and 31–40).
4. Report uncertainty for log loss and mean absolute error differences by resampling whole trips 20,000 times with seed 20261221. Treat this as a diagnostic only. The previous study chose the comparison on these data and the constant comes from a different ranking. Do not select test trips, modify the reference or claim a ranking improvement from these estimates.

## Findings

Calibrating a single score explains about **63% of the reduction in ten-photo log loss** for the shifted context estimate. The calibration did this without changing a single rank. The adjusted context fit still reduces loss by 0.00834 beyond adjusted calibration (paired 95% interval 0.00649 to 0.01021). Simply sorting by this context fit recovers 43 additional choices at 30 compared with sorting by the network alone, yet trails the released ranking by 20. The released ranking combines several estimates and accounts for repetition.

The first two hit counts below use 142 trips, out of 1,420 strongest choices and 2,840 full choices. The two right columns use the 288 other training trips with each whole fold excluded, out of 2,880 and 5,760. Loss and Brier scores refer to the 142 trips. Compare forecasts below against **the same released set** in every row. It found 8.486 choices per edit on the first group of trips and 8.470 on the others.

| Probability estimate | Loss at 5 | Loss at 10 | Brier at 5 | Brier at 10 | Hits in 5 | Hits in 30 | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Base rate | 0.19852 | 0.32508 | 0.04750 | 0.09000 | — | — | — | — |
| Network | 0.13218 | 0.23958 | 0.03586 | 0.06839 | 653 | 2,347 | 1,261 | 4,789 |
| Network with shift | 0.13007 | 0.23709 | 0.03594 | 0.06849 | 653 | 2,347 | 1,261 | 4,789 |
| Calibrated | 0.12514 | 0.22603 | 0.03519 | 0.06652 | 653 | 2,347 | 1,261 | 4,789 |
| Calibrated with shift | 0.12448 | 0.22519 | 0.03504 | 0.06630 | 653 | 2,347 | 1,261 | 4,789 |
| Standardized | 0.12596 | 0.22644 | 0.03541 | 0.06665 | 653 | 2,347 | 1,261 | 4,789 |
| Standardized with shift | 0.12539 | 0.22632 | 0.03523 | 0.06658 | 653 | 2,347 | 1,261 | 4,789 |
| Context | 0.12159 | 0.21708 | 0.03423 | 0.06416 | 667 | 2,390 | 1,339 | 4,870 |
| Context with shift | 0.12140 | 0.21685 | 0.03418 | 0.06406 | 667 | 2,390 | 1,339 | 4,870 |

| Forecast for the released 30 | Mean estimate | Mean absolute error in hits | Correlation | Mean estimate on other trips | Mean absolute error on other trips | Correlation on other trips |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Training average per fold | 8.367 | 0.935 | −0.069 | 8.364 | 0.975 | −0.128 |
| Network with shift | 9.039 | 0.921 | 0.342 | 9.028 | 0.945 | 0.394 |
| Calibrated with shift | 7.888 | 1.003 | 0.361 | 7.859 | 1.040 | 0.399 |
| Standardized with shift | 7.896 | 1.032 | 0.152 | 7.870 | 1.077 | 0.209 |
| Context with shift | 8.335 | 0.885 | 0.286 | 8.314 | 0.905 | 0.403 |

For the adjusted context forecast, mean absolute error drops by 0.050 hits relative to the constant per fold (paired interval 0.018 to 0.082). The change on the other albums is 0.070 (0.046 to 0.094). This estimate predicts 1.257 and 0.710 matches at ranks 21–30 and 31–40, where the observed counts per edit are 1.225 and 0.623 respectively. This is a check on the boundary. All reporting of recall still stops at thirty.

| Trips grouped by expected hits from context | Predicted | Actual | First edit at nine | Second edit at nine | Other trips, both counts combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lowest | 8.056 | 8.271 | 23/48 | 22/48 | 69/192 |
| Middle | 8.342 | 8.404 | 28/47 | 19/47 | 116/192 |
| Highest | 8.611 | 8.787 | 32/47 | 31/47 | 128/192 |

Even in the most favorable group, 31 of 94 edits fall short. This does not support a message claiming the user has seen enough. Keep showing measured results when an edit is available.

Run `uv run python -m evals.selection.calibration` to check forecast errors, correlations and groups using the five stored estimates per trip, the released shortlists and the two independent edits. The training average is constant within a fold only. Its correlation across folds can reflect the training split. Per-photo loss metrics above came from the nested prediction arrays and require those local inputs to recompute.
