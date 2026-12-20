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

## Reproduce the training comparison

Use the [original visual experiment](VISUAL.md#reproduce-the-development-comparison) to prepare the first 238 albums, the Python environment and both encoders on Apple Silicon. On a new machine, run `uv run --frozen --with pyarrow==26.0.1 python -m evals.selection.scale --download-from /path/to/metadata.parquet` with the [pinned metadata](EDITOR-EXPANSION.md#reproduce-this-comparison). Some public photos may later become unavailable. An incomplete collection fails verification.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --offline --frozen python -m evals.selection.scale
uv run --offline --frozen --extra siglip python -m evals.selection.scale --cache siglip
uv run --offline --frozen --extra siglip python -m evals.selection.scale --cache qwen
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual --additional 48
```

Set `--additional` to 0, 48, 96 or 192 to measure the learning curve. The new trips are training only. They join folds 0–4 in groups of 57, 33, 36, 43 and 23. Every validation prediction excludes the entire outer fold. The final readouts learn from predictions that also exclude the training example’s own fold.

For the first comparison, refit the three linear projections and both readouts. Keep the original quadratic term fixed for each fold to isolate the effect of more data on those five fits and limit memory use. We checked this procedure at zero additional trips against the earlier predictions. All 14,200 positions matched. A separate `--extend-quadratic` option includes the new trips in that term too. It allocates a square matrix with one row per training photo.
