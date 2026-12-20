# Which channels make a frame stand out?

## Development plan before fitting · 20 December 2026

Of the 25 development photographs missed despite four votes, only one enters the first 30 when we remove both scene penalties. Many show something distinctive about a familiar subject. A bird feeding a chick placed 65th in a trip full of birds. Can we recover these specific differences by changing the inputs to the model?

The [current inputs](TRAIN-COVERAGE.md#what-is-learned) subtract a trip average from each image and preserve a fraction of its original representation. A quality that varies little across a trip can be lost when we compress the image to 35 values. Compare four ways of changing the image vectors **before** the learned projection.

- Use the existing six vectors concatenated as in the released network. Work on one trip at a time. Call the mean vector `m` and the centered rows `X`. Scale the output of each transformation to the same total length as `X` and add `m` back. Keep the same half precision as the release.
- For **per channel**, divide each column of `X` by the square root of its variance plus one quarter of the average column variance. For **per direction**, use the matrix of dot products `X Xᵀ` divided by its mean diagonal. Multiply `X` by the inverse square root of that matrix plus 0.25 times the identity. Both changes should reduce the influence of frequently varying details.
- For **nearby frames**, subtract a weighted average of the other rows from each row of `X`. Set weights proportional to the exponential of mean similarity divided by 0.04, using the four existing network similarities and excluding the frame itself. For **nearby channels**, also divide each resulting entry by the square root of that column’s variance among the neighbors plus one quarter of the average column variance for the trip.
- Check the transformations on ties, constant values, shuffled rows and changed input scale. Check the direction transform against a direct calculation in feature coordinates. Check that the unchanged model reproduces a previous fit.
- Reuse the original 429 eligible albums outside each validation fold. Keep the original annotations, hints, projections, attention inputs, loss, seeds and optimizer fixed. Use neither Amsterdam for fitting nor any personal or test photographs. Average the three seeds. Compare each method on its own and in an equal mixture with the original network estimates, using the two [fixed comparisons](VOTES.md#is-there-a-signal-in-a-second-vote). Report exact matches at five, ten and thirty, per-trip performance, log loss at ten and the number of the 604 unanimous choices recovered on the 141 non-pilot trips.
- The [same criteria](ALTERNATIVES.md#how-to-check-a-candidate) determine whether a prospective test is warranted. The unanimous cases explain the motivation. They have no effect on a frame’s score, and the ten original choices retain equal weight.

## Findings on the 142 trips

**None of the four transformations helped the short or full edit.** Comparing with similar photos found up to three of the 25 unanimous misses, but the variant that found three displaced eight other unanimous choices. With either mixture that preserved the most matches at 30, the count fell from 2,410 to 2,401 out of 2,840.

The two comparisons are separate. At five and ten, rerank within the same 30. At 30, keep the first 15 fixed. The two editor columns give the primary and repeat counts. The last two columns check the 288 additional training trips with each trip’s fold excluded. A blend uses equal weights for the original and the new network estimates.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Per channel | 664 | 334 + 330 | 1,429 | 2,400 | 1,208 + 1,192 | 150 | 50 | 1,318 | 4,877 |
| Per channel + control | 663 | 334 + 329 | 1,428 | 2,400 | 1,210 + 1,190 | 152 | 52 | 1,311 | 4,878 |
| Per direction | 647 | 327 + 320 | 1,427 | 2,387 | 1,198 + 1,189 | 145 | 50 | 1,286 | 4,858 |
| Per direction + control | 663 | 335 + 328 | 1,423 | 2,395 | 1,203 + 1,192 | 149 | 53 | 1,300 | 4,870 |
| Nearby frames | 657 | 332 + 325 | 1,436 | 2,395 | 1,205 + 1,190 | 150 | 51 | 1,314 | 4,868 |
| Nearby frames + control | 673 | 339 + 334 | 1,434 | 2,401 | 1,210 + 1,191 | 150 | 51 | 1,318 | 4,881 |
| Nearby channels | 661 | 335 + 326 | 1,436 | 2,387 | 1,192 + 1,195 | 146 | 53 | 1,313 | 4,862 |
| Nearby channels + control | 671 | 338 + 333 | 1,434 | 2,401 | 1,206 + 1,195 | 150 | 53 | 1,313 | 4,880 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.239583 | 0.235076 |
| Per channel | 0.242765 | 0.238145 |
| Per direction | 0.244908 | 0.245487 |
| Nearby frames | 0.243688 | 0.241227 |
| Nearby channels | 0.245581 | 0.242868 |

| Trial | Of 604 unanimous choices | Gained | Displaced |
| --- | ---: | ---: | ---: |
| Released networks | 579 | 0 | 0 |
| Per channel | 577 | 1 | 3 |
| Per channel + control | 578 | 1 | 2 |
| Per direction | 574 | 1 | 6 |
| Per direction + control | 575 | 1 | 5 |
| Nearby frames | 571 | 1 | 9 |
| Nearby frames + control | 575 | 1 | 5 |
| Nearby channels | 574 | 3 | 8 |
| Nearby channels + control | 575 | 2 | 6 |

The first row uses the [experimental opening](ALTERNATIVES.md#results-on-development-trips) with the released estimates. The installed opening finds 657 at five and 1,419 at ten. Across the 60 new fits, every variant had higher average log loss on both sets of trips.

To check the 142 trips from the [saved positions](contrast-orders.json), run the following command.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/contrast-orders.json
```
