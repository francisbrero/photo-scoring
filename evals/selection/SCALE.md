# Does more varied training improve selection?

## Plan before collecting the new training images · 20 December 2026

The [current visual model](VISUAL.md) found 2,351 of 2,840 development choices. The two ten-photo edits per trip share only part of their selections. Training the final layer against a third edit of the same scenes [did little](LEARNING.md#adding-a-third-edit-to-training). Test whether seeing different photographers and new scenes helps instead.

Keep the [same five folds, targets and criteria](../../docs/plans/keeper-recall.md#what-remains-after-063). Do not train on Amsterdam, personal photos or any of the 53 test albums. Training-only collections never join the validation denominator. Treat the results as development evidence only. A model still needs a frozen, prospective comparison on previously unseen trips.

### Sampling and assumptions

1. Use the same [YFCC14M metadata, licenses, date range and camera requirement](EDITOR-EXPANSION.md#decisions-before-looking-at-more-images). Exclude the earlier city contributors and everyone in the original 378-candidate list, including contributors we never used. Keep the existing two-degree regions. A region whose first eight hexadecimal digest digits are divisible by five remains in reserve.
2. Allow up to 90 days beginning on a capture day in place of a single calendar month. Keep one photographer, license and region per album. Require at least 105 distinct source paths, two days and four locations rounded to two decimal places. This can mix outings, a limitation worth checking against the more tightly defined original validation set. A metadata-only count found 221 potential training contributors in 104 regions.
3. Within a region and license, visit start days in order. Keep the largest eligible window so far, stopping at 220 paths. Order the paths by the SHA-256 digest of the relative JPEG path. Break ties between regions and licenses by the digest of the first path, preferring the larger digest. Use at most 220 paths. Choose the most populated window up to that cap before assigning a contributor to training or reserve.
4. Sort contributors by the digest of `travel-v3/` followed by their Flickr ID. Take one per region in each pass. Use only the development side. Admit the first **192 complete albums** or all available if fewer qualify. Apply the same download, file, duplicate and thumbnail checks as before. Use the first 100 qualifying photos per album. Keep the files and analysis local.
5. Get two independent edits of numbered contact sheets per album, keeping the [original brief](EDITOR.md#protocol-fixed-before-reviewing-photos). Show file digest order to the first editor and the same deterministic shuffle as the [earlier supplement](LEARNING.md#additional-training-data-plan) to the second. Record five strongest, five more and twenty alternatives. Neither editor sees rankings, other edits, model output or metadata. Seal choices before running any ranking on the album.
6. Withhold the whole region with each validation example using the same assignment as the existing supplement. Compare the original fit with larger training sets. Report the full 30-slot outcome, both references, per-fold results, trips passing, strongest five in five and overlap at ten. Check how gains change with sample size. Keep every competing model on the same initial budget.

## What we collected

The first 217 contributors yielded **192 complete albums** from 96 regions. Twenty-five had too few qualifying photos. Four candidates remained unused. Of the 192 complete albums, 121 have a CC BY license and 71 have CC BY-SA. We verified all 19,200 source links against the pinned metadata, checked the file hashes and found 19,200 distinct thumbnails. The [manifest](scale-trips.json) contains credits, licenses, metadata row numbers and commitments to the exact sets of photos. Images stay local.

Two independent AI editors viewed two pages of 50 numbered photos each. Both picked five standouts, five more and twenty alternatives. The [answer key](scale-edits.json) records positions from 1 to 100 in file hash order. We checked that applying the second presentation order to those answers recovered all 5,760 original display numbers. Each album's edits were fixed before scoring.

| How closely do the two editors agree? | Exact matches | Trips with 9+ of 10 |
| --- | ---: | ---: |
| Five choices each | 580/960 (60.4%) | — |
| Ten choices each | 1,168/1,920 (60.8%) | — |
| Thirty choices each | 4,138/5,760 (71.8%) | — |
| First editor’s ten found in the other’s thirty | 1,734/1,920 (90.3%) | 144/192 |
| Second editor’s ten found in the other’s thirty | 1,722/1,920 (89.7%) | 139/192 |

This comparison measures the repeatability of a blind edit. The app supplied neither list. Pooling both directions gives exactly 90% while 101 of the 384 individual comparisons missed the target.

## What changed when we added the trips?

**Keep the released ranking.** More training trips helped the first ten. The combined recall in 30 stayed close to 83%, with fewer edits reaching nine. We measured the same 142 development trips twice each and counted every choice in both edits. The maximum possible score at five is 1,420. At ten and thirty it is 2,840.

| Additional training trips | Five in five | Ten in ten | First edit in 30 | Repeat in 30 | Combined in 30 | Edits with 9+ | Hits in each fold |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 627 | 1,387 | 1,172 | 1,179 | 2,351 | 136 | 464, 472, 465, 482, 468 |
| 48 | 618 | 1,386 | 1,156 | 1,172 | 2,328 | 124 | 456, 469, 460, 477, 466 |
| 96 | 629 | 1,390 | 1,165 | 1,176 | 2,341 | 121 | 466, 472, 458, 477, 468 |
| 192 | 640 | 1,416 | 1,167 | 1,182 | 2,349 | 126 | 461, 473, 461, 482, 472 |

With all 192 extra trips, 3,950 of the original 4,260 shortlisted photos stayed in the first 30. Across both edits together, 32 trips improved, 79 tied and 31 lost matches. The difference in recall was −0.07 percentage points. A descriptive 95% interval from 20,000 paired trip resamples with seed 20261220 was −0.92 to +0.74 points. The mean position of the ninth pick fell from 35.26 to 34.86. Reaching nine on both edits dropped from 43 to 40 trips.

No larger fit cleared the [development screen](../../docs/plans/keeper-recall.md#what-remains-after-063). We opened no new reserve albums.

### Would the extra data help a shorter edit?

We kept the original 30 photos and let the larger fit reorder just those frames. We kept coverage at 0.4. This preserved the gains of 13 in five slots and 29 in ten slots. In the paired resamples above the 95% intervals for those gains were −7 to +34 and +1 to +58 matches. The five fold changes at ten were −3, +7, +7, +9 and +9. At 25 slots the method found 2,207 choices, up 35. At 30 the score stayed at 2,351 by construction. We also tried reordering shorter prefixes and increasing the coverage penalty. This experiment remains separate from the released ranking.

## How did the existing app rank these 192 albums?

We also applied the already released models to the new training albums, without fitting anything to them. Each method used one list per trip. We checked that list separately against each editor’s first ten. The twenty alternatives earned no credit. These are training data for the experiment above, separate from the [13-trip test](VISUAL.md#fresh-result--20-december-2026).

| Released ranking | Strongest in five | Matches in ten | First edit in 30 | Repeat in 30 | Combined in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision | 200 | 586 | 732 | 716 | 1,448/3,840 | 0/384 |
| Travel editor · SigLIP | 768 | 1,777 | 1,536 | 1,501 | 3,037/3,840 | 130/384 |
| Travel editor · SigLIP + Qwen | 827 | 1,860 | 1,574 | 1,554 | 3,128/3,840 | 156/384 |

The combined model recovered **81.46%** of both editors’ choices in 30 slots, with 84 trips reaching nine on the first edit and 72 on the repeat. The same list reached nine against both editors on 44 trips. Within that budget it found 1,711 of their 1,920 strongest picks and 1,417 of their remaining 1,920. Its research implementation and desktop ranking function agreed at all 19,200 positions. Each photo had a score in all three rankings.

## Reproduce the training comparison

Use the [original visual experiment](VISUAL.md#reproduce-the-development-comparison) to prepare the first 238 albums, the Python environment and both encoders on Apple Silicon. On a new machine, run `uv run --frozen --with pyarrow==26.0.1 python -m evals.selection.scale --download-from /path/to/metadata.parquet` with the [pinned metadata](EDITOR-EXPANSION.md#reproduce-this-comparison). Some public photos may later become unavailable. An incomplete collection fails verification.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --offline --frozen python -m evals.selection.scale
uv run --offline --frozen --extra siglip python -m evals.selection.scale --cache siglip
uv run --offline --frozen --extra siglip python -m evals.selection.scale --cache qwen
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.scale --replay
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual --additional 48
```

Set `--additional` to 0, 48, 96 or 192 to measure the learning curve. The new trips are training only. They join folds 0–4 in groups of 57, 33, 36, 43 and 23. Every validation prediction excludes the entire outer fold. The final readouts learn from predictions that also exclude the training example’s own fold.

For the first comparison, refit the three linear projections and both readouts. Keep the original quadratic term fixed for each fold to isolate the effect of more data on those five fits and limit memory use. We checked this procedure at zero additional trips against the earlier predictions. All 14,200 positions matched. A separate `--extend-quadratic` option includes the new trips in that term too. It allocates a square matrix with one row per training photo.
