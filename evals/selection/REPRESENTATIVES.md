# Learning which frames can represent other photos

## Plan before fitting · 20 December 2026

A strong photograph may stand in for several similar alternatives or be the only frame showing an important detail. The [album model](TRAIN-COVERAGE.md#what-is-learned) already asks what each photograph’s neighbors look like. Can we also learn how many other frames would choose it to represent a particular visual feature?

- Use the original local embeddings, four similarity matrices and 32 hidden values per image. Keep the 429 eligible training trips, five regional folds, original votes, held-out projections, optimizer, three seeds and 22 epochs. Score the same 142 development trips against the two original edits. Keep Amsterdam out of fitting. Exclude all later votes, reserved regions and personal photographs.
- Divide the 32 hidden values into four groups of eight. Each group uses one of the model’s four fixed similarities. Standardize each hidden value across photos in the trip. Cap its magnitude at three. Compare the value on each frame to the alternatives and give the network two additional measurements per value.
- A frame gives every other frame a weight proportional to exp(similarity / 0.06). Exclude self and normalize the row. For each of the eight values, multiply those weights by exp(2 × the other frame’s standardized value). The first measurement compares the frame’s own value to half the log of the sum of those products. The second measures the total weight the other frames assign to this frame, after each normalizes its products. Use log(1 + total weight) to limit the influence of a very frequent subject.
- Compare a control using the frame’s own standardized value and its positive part, a comparison giving equal weight to all alternatives, a comparison using similar alternatives and a fourth version using only the incoming weights alongside the standardized value. Feed each pair of measurements to the original hidden gate through the same extra 64-by-32 matrix. Start the new weights at zero. Hold everything else fixed.
- Check the weights against a direct calculation on small examples. Test permutation symmetry, ties, finite gradients and the total incoming weight. Verify the initial scores against the original implementation. Check the no-change training loop against a stored fold.
- Average each model’s standardized estimates across seeds. Evaluate each alone and mixed equally with the release network estimates in the [same two comparisons](VOTES.md#is-there-a-signal-in-a-second-vote). Report the development results at 5, 10 and 30, log loss at ten and the number of shortlists reaching nine. Use the existing [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). No test collection will be used to choose among the models.

## Results

The extra comparisons did not improve the set of 30. The best variant, mixing the whole-trip comparison with the control, lost six matches on the first edit and two on the repeat. Reweighting similar alternatives also fell short. Even adding the same number of parameters to process each frame's own values reduced accuracy. All four fits raised log loss at ten on both sets of trips.

For five and ten the control is the [experimental opening](ALTERNATIVES.md#results-on-development-trips) using the existing networks. It can only reorder the first 30. The separate comparison at 30 always retains the released first 15. The first 142 trips supply 1,420 strongest choices and 2,840 choices at ten. The last two columns report the other 288 trips with 2,880 and 5,760 choices respectively. Every prediction withholds the full fold containing that trip.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Frame only | 674 | 340 + 334 | 1,433 | 2,387 | 1,198 + 1,189 | 143 | 48 | 1,310 | 4,872 |
| Frame only + control | 678 | 344 + 334 | 1,430 | 2,398 | 1,208 + 1,190 | 149 | 51 | 1,309 | 4,884 |
| Whole trip | 665 | 335 + 330 | 1,432 | 2,394 | 1,203 + 1,191 | 145 | 50 | 1,314 | 4,881 |
| Whole trip + control | 668 | 336 + 332 | 1,430 | 2,402 | 1,210 + 1,192 | 153 | 52 | 1,309 | 4,874 |
| Similar alternatives | 663 | 333 + 330 | 1,428 | 2,396 | 1,205 + 1,191 | 147 | 52 | 1,316 | 4,871 |
| Similar alternatives + control | 676 | 340 + 336 | 1,429 | 2,398 | 1,208 + 1,190 | 150 | 53 | 1,314 | 4,867 |
| Incoming weight | 671 | 338 + 333 | 1,433 | 2,381 | 1,196 + 1,185 | 143 | 49 | 1,323 | 4,871 |
| Incoming weight + control | 674 | 337 + 337 | 1,430 | 2,397 | 1,209 + 1,188 | 150 | 52 | 1,317 | 4,875 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.239583 | 0.235076 |
| Frame only | 0.241561 | 0.236518 |
| Whole trip | 0.242080 | 0.237598 |
| Similar alternatives | 0.241818 | 0.237207 |
| Incoming weight | 0.243386 | 0.237127 |

Log loss here averages the log odds across seeds before comparing with the original two edits at ten. The incoming-weight version increased loss by 0.003803 on the development trips. Resampling paired trips 20,000 times with seed 20261220 gave a 95% interval of +0.001923 to +0.005701. This comparison does not account for trying several methods.

The calculation matched explicit sums on trips of 2, 11 and 100 photos within 0.000002. We checked ties, permutation, finite differences and the total incoming weight, then matched all the original parameters and predictions on the first control fit. The labels, new weights and estimates were checked for all 60 additional fits. Replay both comparisons from [the eight pairs of orders](representatives-orders.json).

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/representatives-orders.json
```
