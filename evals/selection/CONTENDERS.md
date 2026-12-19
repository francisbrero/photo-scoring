# Which frames deserve a second look?

## Purpose and assumptions

The goal is to find nine of the assistant’s ten exact choices in at most 30 of 100 photographs **on each new trip**. This measures a travel edit for an audience. It does not measure a photographer’s attachment to a particular memory. A different shot of the same subject earns no credit. Report how many of the strongest five we find in five slots and how much the equally sized ten-photo edits overlap.

The [earlier 16-trip comparison](EDITOR-EXPANSION.md#held-out-result--19-december-2026) showed that 0.6.1 recovered 126 of 160 choices. A fresh assistant sometimes did much better given the same 30 slots. Can we teach the offline model which photographs to include when it has room for a longer edit? Keep all 24 earlier test trips, their references and the private Vietnam example outside fitting and parameter selection.

## Development only · 19 December 2026

[The development test](https://github.com/francisbrero/photo-scoring/commit/d3da1ad) requires at least two percentage points more combined recall than the 0.6.1 recipe, more edits reaching nine, and no loss in the first five or ten. Compare like for like by refitting both methods on the same five training splits. Assign trips by index modulo five in manifest order. Hold out every edit of a trip together, including the longer one. Keep Amsterdam out of fitting even when it falls in a training fold. This differs from the earlier leave-one-trip-out comparison.

Use the 30 original and 112 additional development trips. Score the two independent ten-photo edits separately. For the 141 eligible trips, [a third editor](EDITOR-EXPANSION.md#can-an-editor-teach-the-model-which-pictures-merit-review) chose ten then extended that selection to 30. The initial ten affect which alternatives remain and which scenes are covered. Only the following 20 decisions add training loss. At inference the model sees the same cached SigLIP and Apple Vision features as 0.6.1, with no reference picks.

1. Fit a linear model using the two short edits and another including the extensions. Use the existing within-trip features and the same sequential training loss.
2. Fit a second-order model with the extended examples. Add five times the squared dot product of the centered, normalized visual directions to the linear kernel. Give equal length to pooled, Vision and two intermediate feature blocks. Retain the 128 components with the largest absolute eigenvalues in half precision. Store only fitted coefficients.
3. Learn a logistic model of inclusion in the short edits using 212 features about alternative frames, similarity and the two linear models’ predictions. Use an inner split to generate these predictions without training on the trip or the outer test fold. Average its standardized output with that of the second-order model after an 80% competition adjustment. Use the existing coverage algorithm with a weight of 0.4.
4. Evaluate the compact parameters in [the study implementation](contenders.py). It handles the 100-photo study size. No new vision model or network call is involved.

| Ranking and reference | Strongest five in five | Matches in ten | Matches in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: |
| 0.6.1 recipe · first | 300 | 643 | 1,090 | 40 |
| 0.6.1 recipe · repeat | 288 | 636 | 1,113 | 46 |
| Second pass · first | 302 | 673 | 1,135 | 50 |
| Second pass · repeat | 291 | 665 | 1,136 | 47 |
| 0.6.1 recipe · both | 588/1,420 | 1,279/2,840 | 2,203/2,840 | 86/284 |
| Second pass · both | 593/1,420 | 1,338/2,840 | 2,271/2,840 | 97/284 |

All frames scored. Combined recall increased from 77.57% to 79.96% (+2.39 points). The two edits of a trip share the same 30 suggestions. They are dependent measurements. Many settings and variants were tried on these development examples, including models using thumbnails, attention and the longer edits. These numbers justify one fresh comparison. They are optimistic estimates of performance on new collections.

## Decision fixed before the new draw

- Continue the [original sampling procedure](EDITOR-EXPANSION.md#decisions-before-looking-at-more-images) after z016. Take the next **up to 16** complete trips, at most one contributor per unused two-degree reserve cell. Stop when first visits to reserve cells run out. Apply the same completeness, duplicate, availability and licensing checks. Never skip a complete trip based on subject matter, scores or difficulty. Freeze the inputs separately before looking at any photos.
- I will choose ten per trip from the numbered contact sheets in content hash order, strongest five first, using the [same blind brief](EDITOR.md#protocol-fixed-before-reviewing-photos). Commit all choices before scoring any new trip. Keep file metadata, previous rankings and other editors’ decisions hidden during the edit.
- Compare the frozen second pass against the actual 0.6.1 editor and Apple Vision with grouping off. Check desktop and CLI order against the benchmark. Report all trips. Keep the 0.6.1 editor unless the second pass scores every photo, recovers **more** exact picks in the same 30 slots and loses nothing in total matches at five or ten or number of trips reaching nine. These release checks compare implementations. The user’s goal still requires at least nine matches on every trip.
- Never adjust either model using this comparison. Keep the answer key separate from ranking and preserve the result regardless of outcome.

## Reproduce the fit

Populate the [development caches](EDITOR-EXPANSION.md#reproduce-this-comparison) first. Use native Apple Silicon Python and the same installed SigLIP model as the app. The fit used NumPy 2.4.3 and SciPy 1.17.1. Limit BLAS threads to one for reproducibility. Use a fresh destination since the fit refuses to overwrite a file.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p build/recall-lab/editor/verification/contenders
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_contenders
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_contenders --out build/recall-lab/editor/verification/contenders/model.npz
```

SHA-256 of the original cross-validation JSON is `9994ac539b3eafcee572dc07ba44b48b1c17103138ef059893cbac6ef1cede0a`. The 141-trip model archive is `ba891fd2395168d3eb891ea17ba3abf04cdb6129fe2fc5c2b833c2b5cb7ad31e`. Numeric libraries and hardware can affect the fitted coefficients. The 1.21 MB [shipped archive](../../photo_score/triage/_second_pass.npz) contains just the learned numeric parameters. The photos and visual features stay local.

## Fresh result · 19 December 2026

**The second pass found 128 of 160 choices (80%). Seven of the 16 trips reached nine within 30 reviews.** The model passed the release checks but missed the 90% target. When both sides selected ten photos, the overlap was 74 of 160 (46.25%). Of the 32 misses at 30%, six were in the strongest five of a trip.

[The method](https://github.com/francisbrero/photo-scoring/commit/45eabc5), [the 16 new albums](https://github.com/francisbrero/photo-scoring/commit/95cd4d1) and [my 160 choices](https://github.com/francisbrero/photo-scoring/commit/c4954af) were committed in that order. The original files and decoded 48-pixel thumbnails had no exact overlap with any earlier album in this study. No new photo had a cached prediction. Includes difficult collections such as documentation of apartments, a race, food photos and architectural details. No photos failed to score.

| Ranking | Strongest five in five | Matches in ten | Matches in 30 | Recall | Precision | Trips with 9+ | Mean reviews to nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision | 7/80 | 28/160 | 70/160 | 43.75% | 14.58% | 0/16 | 73.94 |
| SigLIP · 0.6.1 | 35/80 | 73/160 | 126/160 | 78.75% | 26.25% | 6/16 | 40.50 |
| SigLIP · Second pass | 36/80 | 74/160 | 128/160 | 80.00% | 26.67% | 7/16 | 36.06 |

The change gained a match on three trips, tied on twelve and lost one on one trip. A paired bootstrap of 10,000 resamples of the 16 trips (NumPy default generator, seed 20261219) gives a 95% percentile interval for the recall change of **−1.25 to +3.75 percentage points**. This is compatible with no improvement. The ninth match arrived 4.44 photos earlier on average (interval 1.63 to 7.31 photos earlier). One would need 47 photos on every trip to reach 90% pooled recall, and 63 to reach it on every trip. Neither meets the agreed review budget.

The 0.6.1 result happens to match the total of the earlier 16-trip comparison. Across the two separate sets it found 252 of 320 in 960 slots, with ten of 32 trips reaching nine. Only the new 16 are the prospective comparison for the second pass.

The columns 5, 10 and 30 give exact matches at each budget. At five, only the five strongest choices count. The ninth column for each method gives the rank of the ninth keeper.

| Trip | 0.6.1 · 5 | 10 | 30 | Ninth | Second pass · 5 | 10 | 30 | Ninth | Vision · 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 17 | 2 | 4 | 8 | 31 | 1 | 4 | 9 | 28 | 1 |
| 18 | 3 | 4 | 7 | 65 | 3 | 3 | 7 | 59 | 3 |
| 19 | 2 | 3 | 8 | 43 | 2 | 3 | 8 | 31 | 6 |
| 20 | 2 | 4 | 7 | 59 | 2 | 3 | 7 | 44 | 6 |
| 21 | 2 | 6 | 9 | 27 | 1 | 6 | 9 | 22 | 2 |
| 22 | 3 | 6 | 9 | 16 | 3 | 6 | 9 | 15 | 5 |
| 23 | 4 | 5 | 9 | 26 | 4 | 5 | 9 | 28 | 6 |
| 24 | 1 | 6 | 9 | 30 | 1 | 6 | 10 | 20 | 4 |
| 25 | 1 | 4 | 8 | 35 | 1 | 4 | 8 | 36 | 5 |
| 26 | 3 | 4 | 7 | 70 | 3 | 4 | 7 | 59 | 5 |
| 27 | 2 | 3 | 4 | 62 | 2 | 3 | 4 | 63 | 2 |
| 28 | 4 | 4 | 7 | 48 | 4 | 5 | 7 | 53 | 5 |
| 29 | 2 | 6 | 7 | 58 | 3 | 6 | 7 | 47 | 4 |
| 30 | 3 | 5 | 7 | 38 | 3 | 7 | 8 | 31 | 7 |
| 31 | 0 | 4 | 10 | 26 | 1 | 4 | 9 | 26 | 6 |
| 32 | 1 | 5 | 10 | 14 | 2 | 5 | 10 | 15 | 3 |

### Reproduce this comparison

Use the [source manifest](contender-trips.json), [answer key](contender-edits.json) and [saved counts](contender-results.json). To restore missing inputs use `--download-from /path/to/metadata.parquet` with the [pinned metadata](EDITOR-EXPANSION.md#reproduce-this-comparison) in place of `--verify`. Installation requires network access. The comparisons and gallery run locally. Use a new destination for each gallery and export keeper folders only once.

```sh
uv run --offline --frozen python -m evals.selection.contender_audit --verify
uv run --offline --frozen python -m evals.selection.contender_audit --export-picks
uv run --offline --frozen --extra siglip python -m evals.selection.contender_audit --gallery build/recall-lab/editor/CONTENDERS.html
uv run --offline --frozen --extra siglip python -m evals.selection.contender_audit --curves
```

In **Check my picks** choose the corresponding trip under `albums` and `next-keepers`. Use **Travel editor · SigLIP** at **Top 30%** with extra grouping off. The equivalent CLI command for trip 17 uses a new output directory and summary file.

```sh
root=build/recall-lab/editor/expansion
uv run --offline --frozen --extra siglip photo-score triage \
  -i "$root/albums/z017" --keepers "$root/next-keepers/z017" \
  -o "$root/shortlist-z017" --backend apple-siglip --top 30% \
  --test-summary "$root/z017-summary.txt"
```

### Offline implementation

The [production calculation](../../photo_score/triage/second_pass.py) in 0.6.2 runs in NumPy. It compares 64 rows at a time with the entire folder, keeping memory use linear in the number of photos. Work still grows quadratically. For sizes other than 100, the method scales competitor totals by `99 / (N − 1)` and uses the furthest available neighbor if a requested rank is missing. A single photo ranks first automatically. The 100-frame experiment provides no guarantee about other sizes.

To replay the original SciPy calculation, add `--with scipy==1.17.1` before `python` and `--model photo_score/triage/_second_pass.npz` after `evals.selection.contender_audit`. The production calculation agreed with the original on all 1,600 ranks. A local timing of the ranking alone from in-memory development features took 0.20 seconds for 500 images, 0.65 seconds for 1,000 and 2.76 seconds for 2,000 on one Apple silicon Mac. This excludes discovery, file decoding and visual inference.

### Repeatability check

Use the [previous protocol](EDITOR-EXPANSION.md#follow-up-question--repeatability) with two new assistant sessions. Each will choose ten on all 16 trips, then extend each locked list by twenty. Order A repeats the original presentation. Order B uses `repeat-1/{trip}/{index}`, sorted by SHA-256 with zero-based indices. Hide the references, rankings, filenames and other edits. Compare both new edits with the original ten and the fixed app rankings. Keep the original result intact. These follow-up edits are diagnostics and cannot change the measured outcome.

The two ten-photo edits were sealed before asking either assistant for additional picks. Their combined SHA-256 after mapping to the original positions was `533dac2a2ee511f674750c9432f6953f145ce0a7fd450b64dc6084367af93890`. The format is the same as [the previous repeats](editor-reserve-repeats.json), truncated to the first ten positions in each list.
