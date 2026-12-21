# Do different ways of learning from the same photos catch different misses?

## Plan before combining predictions · 21 December 2026

The [reason](REASONS.md), [preference](PREFERENCE.md) and [coverage](COVERAGE.md) losses reward different kinds of evidence. A missed pick could have strong support from a minority of models. Test whether that disagreement helps when choosing 30 pictures. Separately test whether the opening should favor agreement.

Keep the original [430 albums and regional exclusions](TRAIN-COVERAGE.md#what-is-learned). No retraining, fitted combination weights, new data or tuning on the 91 test trips. Every contributor to each score must have excluded the given trip's whole fold. The pilot album remains outside training. Use the same two independent edits as before. Require the existing [two development decisions](ALTERNATIVES.md#how-to-check-a-candidate). Report the 288 extra albums separately.

### Membership

Use models on the original 430 trips that run from the existing local features. Exclude models that need additional image or text processing, training sequences from additional seasons, single-editor experiments, thresholds for number of supporters, new first-stage projections or in-sample predictions. Group the variants by experiment. Every family contributes one vote regardless of its size.

1. The released three networks.
2. [Additional ballots](VOTES.md) from both original long edits, four long edits and the version that keeps the extra sheet.
3. The [four-vote mean](SUPPORT.md) where four votes are available.
4. The five [within-trip and fixed-budget objectives](BUDGET.md).
5. The four [forced-choice objectives](PREFERENCE.md).
6. The five [visual reason and impact comparisons](REASONS.md), including the extra-parameter control.
7. The four [representative-frame variants](REPRESENTATIVES.md).
8. The four [album and neighborhood contexts](ALTERNATIVES.md#does-the-choice-depend-on-the-kind-of-trip).
9. The four [relative image representations](CONTRAST.md).

Verify each contribution against previously recorded rankings before pooling. Within each family normalize the three scores separately over the 100 photos per trip before averaging across the three seeds. For each variant take the standardized five-photo score for the opening and the standardized average of all three for coverage. Average within family and standardize again.

### Choices fixed before the calculation

- Compare three groups. The first six families retain the original input representations. All nine allow the alternate contexts. The third group has only the five families that alter training objectives or ballots (2–6).
- Combine each group by mean, median, and mean plus or minus one population standard deviation across families. Also try an equal average of the mean and median. Use no other mixture, ranking weight or uncertainty factor.
- Standardize each combination per trip. Compare at full weight and halfway back to the original network score. Keep the two original linear components, scene costs, penalty strength and nearest-pair guard. The opening reorders the same 30 using both sequential selection and the [exhaustive five-photo search](FIVE.md). For coverage use the original first fifteen and leave the opening unchanged.
- Compare all thirty settings. Check the correlation of votes among families. For each family and for their mean report which of the released 430 missed choices moved across the 30-photo limit, and how many previously found choices were displaced. This is exploratory. The existing controls and individual contributions have already been assessed on these development trips.

## Findings

All 31 variants reproduced their previous opening and coverage decisions on every development trip. The comparison used 465 saved predictions, three seeds on five folds per variant. Although the fits used different supervision, their scores were very similar. Over the 14,200 photographs the 36 correlations between different families ranged from 0.913 to 0.997 for the opening, with a median of 0.987. For coverage the range was 0.960 to 0.997 with a median of 0.988.

The table counts exact picks on the two original edits of each trip. All entries use the full weight of that group. The last three rows average the indicated families. Found and lost compare the new set with the released one, out of 2,840 reference choices on the first 142 trips and 5,760 on the other 288. The trip columns compare the sums across two edits. Each album always gets 30 reviews.

| Group | Hits in 30 | Found | Lost | Trips better | Trips worse | Hits on 288 other trips | Found there | Lost there |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Release | 2,410 | 0 | 0 | 0 | 0 | 4,879 | 0 | 0 |
| Extra ballots | 2,387 | 11 | 34 | 7 | 22 | 4,878 | 48 | 49 |
| Four votes | 2,388 | 20 | 42 | 13 | 27 | 4,875 | 62 | 66 |
| Budget | 2,392 | 20 | 38 | 9 | 21 | 4,884 | 41 | 36 |
| Preference | 2,400 | 39 | 49 | 18 | 29 | 4,883 | 81 | 77 |
| Visual reason | 2,401 | 25 | 34 | 13 | 19 | 4,907 | 86 | 58 |
| Representatives | 2,386 | 17 | 41 | 8 | 22 | 4,888 | 63 | 54 |
| Trip context | 2,400 | 23 | 33 | 13 | 17 | 4,885 | 65 | 59 |
| Contrast | 2,390 | 21 | 41 | 11 | 23 | 4,876 | 40 | 43 |
| All nine | 2,399 | 15 | 26 | 9 | 15 | 4,888 | 43 | 34 |
| First six | 2,397 | 15 | 28 | 9 | 18 | 4,886 | 45 | 38 |
| Two through six | 2,401 | 20 | 29 | 12 | 18 | 4,885 | 56 | 50 |

**No combination reached either threshold.** The 30 coverage variations recovered 2,390 to 2,409, compared with 2,410 for the release. The upper end came from adding the across-family deviation and then averaging equally with the original network. That changed 62 slots, found 12 missed choices and displaced 13. It reached nine on 153 edits and on both edits of 53 trips.

Sequential openings matched 666 to 677 of 1,420 strongest choices in five slots. Exhaustive openings matched 675 to 685. The high count came from subtracting the deviation across all nine families and then averaging equally with the original network. It found 344 first and 341 repeat choices, recovered 90 of the released opening's misses and displaced 62 choices. The first ten matched 1,431, the five contained 16 close pairs with no new ones and all 30 remained the same. This gained a single match over the [previous exhaustive result](FIVE.md), less than the improvement set in advance. The same change gained six over that earlier result on the other 288 trips (1,306 versus 1,300). Those trips have already informed development. They cannot confirm the effect.

To check all thirty exhaustive openings and the thirty separate proposals at the 30-photo limit, run the following command using the two original edits and anonymized proposed positions.

```sh
uv run --frozen --offline python -m evals.selection.validation_screen --paired evals/selection/ensemble-orders.json
```

The key `all-minus-half` refers to the strongest observed opening. The corresponding change to the set of 30 is a separate, unsuccessful comparison. No changes were made to either desktop or CLI ranking.
