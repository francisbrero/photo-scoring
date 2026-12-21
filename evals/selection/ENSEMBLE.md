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
