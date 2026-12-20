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

## What did the reviewers prefer?

Independent reviewers preferred the new five **198 times** and the original **123 times**. The remaining 109 sets contained identical photos. All 109 were called ties. Of the 142 original development trips, 61 favored the candidate and 35 the original, with 46 ties.

| How well did the five work together? | Current | Candidate |
| --- | ---: | ---: |
| Distinct pictures | 337 | 341 |
| At least one repeated story | 86 | 84 |
| At least one near substitute | 7 | 5 |

These are mutually exclusive grades. We count the strongest repetition in each set. The large drop in close pairs by cosine similarity translated to a small change in how often reviewers saw repetition. On the 50 repeated comparisons, preferences agreed 42 times and the repetition grade agreed on 92 of 100 sets. These judgments were made after [locking the two orders](https://github.com/francisbrero/photo-scoring/commit/7437c70) and were never used in fitting.

The [review file](opening-judgments.json) retains the original A, B or T answer followed by the repetition grades for A and B. Use `uv run --offline --frozen python -m evals.selection.opening` to undo the shuffles and reproduce the counts.

## Verification and frozen fit

The [reference implementation](fit_opening.py) reproduced all 430 ordered prefixes. Use the [training setup](SHORTLIST.md#reproduce-the-short-comparison) and the same visual caches. With the optional `--out` argument the second command fits a single model for new trips. It continues to exclude Amsterdam. Provide a new file.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_opening
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_opening --out build/opening.npz
```

The 429-trip model has three arrays of 6,145 numbers and two columns of 381 coefficients. Its SHA-256 is `c0c54c0f144a0fe091a75d1f9ccc1a2099b662781aa4b9c13d7bc44b954e65b7`. It uses the same cached image features as 0.6.4. The [original visual model](../../photo_score/triage/_visual.npz) with SHA-256 `80df3ef66d0a1717bb19c069bbd18c302c0b558b04c4a8210eba59dfbf5dc393` supplies the starting order.

## Decision before opening new trips

1. Follow the [90-day sampling rules](SCALE.md#sampling-and-assumptions) on the reserve side. Use only the 16 reserve regions already represented among z001–z045. Keep the 15 entirely new regions for future work on 30-slot recall. Skip contributors from every previous study and the entire original list of 378. Take the first two passes over the 16 regions, one new candidate per region per pass where available. This gives 26 candidates. Keep every complete trip. Use the same checks for availability, duplicates, placeholders and licensing. Never select by content or replace a missing trip based on results.
2. Freeze the trip manifest before viewing photos. I will choose ten, strongest five first, from two numbered sheets in file hash order using the [same brief](EDITOR.md#protocol-fixed-before-reviewing-photos). I will see no filenames, metadata, rankings or other edits. Obtain two more independent edits, one in the same order and one in the [usual shuffle](LEARNING.md#additional-training-data-plan). Use the first ten of each for separate sensitivity checks. Lock choices before running either ranking. Never train or select further settings on these trips.
3. Use exactly the 0.6.4 SigLIP + Qwen order as the control, with grouping off. Give the candidate only the first 15 to reorder, with the frozen coefficients and rule above. Require more exact matches on my first five in five, no loss at ten in ten, and identical sets at every budget from 15 on every trip. Also require no increase in the total count of close pairs above 0.80 in the first five. Verify both interfaces before shipping. Keep 0.6.4's ranking if the candidate misses the checks.
4. Report each trip and both repeat comparisons separately. Use 20,000 paired resamples of whole trips with seed 20261220 for descriptive 95% intervals on the differences at five and ten. Contributors are distinct but regions can repeat. The main test is still **at least nine of ten exact picks per trip in 30 slots**. A short-edit gain cannot satisfy it.
