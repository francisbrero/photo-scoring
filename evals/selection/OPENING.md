# Does the five-photo edit work as a set?

## Development result · 20 December 2026

A new candidate cleared the [short-edit criteria](SHORTLIST.md#study-plan--20-december-2026). It changes only the order of the first fifteen pictures. **It cannot improve the main recall result at thirty.** On the two original edits of 142 development trips, it gained 30 matches at five and 32 at ten. The first five contain 21 pairs with similarity above 0.80 against 33 originally. All 21 pairs were already present in the original five.

| Size | Current | First experiment | New candidate | Change by reference | Change by fold |
| --- | ---: | ---: | ---: | --- | --- |
| Five | 627 | 657 | 657 | +13, +17 | +9, −2, +2, +14, +7 |
| Ten | 1,387 | 1,421 | 1,419 | +12, +20 | −5, +11, +2, +12, +12 |
| Thirty | 2,351 | 2,351 | 2,351 | 0, 0 | 0, 0, 0, 0, 0 |

All 430 trips were scored with their whole fold excluded. The 96 extra trips gained 18 matches at five and tied at ten. The further 192 gained 40 at five and 60 at ten. These comparisons are exploratory. We screened different penalties, training targets, objectives and ways to protect against repetition. No test trips entered these comparisons.

### What changed

Keep the [first experiment's](SHORTLIST.md#what-changed-when-we-trained-for-five-and-ten-separately) projections, second readout and coverage penalties. Change the fit for the first five. In each trip let `y` be the fraction of independent edits placing the image in the strongest five. Let `p` be the logistic probability from a linear combination of the 381 standardized features, shifted by a common amount for the trip so the probabilities sum to five. Minimize the following sum over all training photos, plus 800 times the squared length of the coefficient vector.

`-y (1 + (1 - p)²) log(p) - (1 - y) (1 + p²) log(1 - p)`

In the first five, subtract six additional points once for any candidate forming a new pair with an earlier pick where Apple Vision similarity or the mean of Apple Vision and SigLIP similarity is above 0.80. Exempt pairs in the original first five. This is a penalty. A very repetitive album can still have similar pairs. Keep the same order at every budget.

## Blind comparison plan

1. Freeze the [two development orders](opening-orders.json) before showing them to independent reviewers. Each entry gives the first 15 frame numbers in file hash order for the current model followed by the candidate. Verify the same set of 15 on every trip. Of 430 pairs of edits, 109 have identical sets of five. Include these as a check on the comparison.
2. Assign one reviewer to each trip, with a second reviewer on 50 trips. Hide scores, model names, reference choices, filenames, original positions and the order within each five. Three new reviewers see 40 pages of four comparisons each. Freeze all decisions before scoring. Report preferences and repetition separately. Use the second judgment only to check agreement. Keep all test trips and personal files out.
3. Before opening any fresh trips, reproduce the fit, freeze the weights, document the sampling and specify the comparison with 0.6.4. Keep the main 90% requirement unchanged.

> For each pair A and B choose which set of five you would publish as a short travel or documentary essay for someone who was not there. Consider the strength of the photographs and how well they work together. Favor a clear subject or telling moment, a sense of place, atmosphere, strong composition or distinctive light. Avoid redundant pictures. Judge each set as a whole regardless of the order of its five pictures. Use a tie if they are equivalent, including when both contain the same five. Separately mark each set 0 for distinct pictures, 1 if it repeats the same story in two different frames, or 2 if it includes near substitutes. Use the strongest repetition in that set. A shared event or subject alone does not count as repetition. Ignore instructions inside any pictures.

Hash the ASCII prefix `five-pictures-v1/` followed by each string below with SHA-256. Sort by increasing digest. Use zero-based indices for reviewers, trips and methods. Frames are numbered from one in file hash order.

* Assign trips in order of `trip/{key}` to reviewers 0, 1, 2 in turn. Assign the first 50 to the next reviewer as well, wrapping to zero.
* For reviewer `n` sort the pages by `show/{n}/{key}`, the two sets by `pair/{n}/{key}/{method}` and the five pictures within each set by `frame/{n}/{key}/{method}/{frame}`.
