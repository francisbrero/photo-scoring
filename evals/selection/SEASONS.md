# Can more photographers help the scene model?

## Plan before collecting the photographs · 20 December 2026

Keep [the same goal and validation thresholds](ALTERNATIVES.md#how-to-check-a-candidate). After [adding 192 contributors](SCALE.md), an earlier ranking found more of the strongest five choices, with little change at thirty. Those fits used fewer visual features. Test whether additional examples help the two newer scene encoders, particularly on albums with many similar photographs.

1. Use the same [public metadata, licenses, camera, geographic split and file checks](SCALE.md#sampling-and-assumptions). Exclude contributors in the original 378-candidate list, all earlier trips and the full 90-day candidate list. Also exclude any contributor with a reserve assignment in the metadata-only 90, 120, 180, 365 or 730-day searches. No reserve region, private photograph, Amsterdam training example or past test may enter a fit.
2. In the first group allow capture windows of at most 180 days. In the second allow up to 365 days and exclude every candidate from the first group. Use the existing contributor order with one per region per pass, separately in each group. Take the first 112 complete albums of each group or all available if fewer qualify. Start each at 001, using `h` for the first group and `y` for the second. An album has 100 distinct photographs and one photographer. The wider windows can include several outings. This is training material only.
3. For each new trip make two blind AI edits, using the [same brief](EDITOR.md#protocol-fixed-before-reviewing-photos) and two numbered sheets of 50. Use ascending file digest order for the first and the existing deterministic shuffle for the other. Each editor supplies five strongest, five more and twenty alternatives. Save the decisions before running any ranking on the trip. Never replace a complete trip because of its contents or editorial choices. Keep all photographs and previews local.
4. Keep every contributor from a two-degree geographic cell in the same one of the five development folds, including inner fits. Use the [existing assignments](supplement.py) and the next eight hexadecimal digits of the region digest modulo five for new regions. Compare the released model to the larger training sets on the same 142 development trips and two reference edits. Start with the existing scene features and the [recent opening experiments](ALTERNATIVES.md). Report changes at five, ten and thirty, the two reference totals and the number of edits and trips reaching nine. Check how results change with different fits.
5. Freeze a candidate and the sampling plan before testing on any new contributors from the reserve regions. The [91 prior test albums](COVERAGE.md) cannot decide what goes into a new version. Use of additional training trips alone cannot establish that the 90% goal has been achieved.

## What we collected

The [source manifest](seasons-trips.json) and [two sets of decisions](seasons-edits.json) add 224 contributors and 22,400 photos. Of the 115 geographic cells represented here, 74 also occur in previous training or validation data. Each stays in its original fold. The new fold sizes are 57, 38, 48, 40 and 41. The first 100 usable photographs can cover fewer days than the qualifying window. One album in the second group has photos from just one day.

| Maximum window | Eligible | Tried | Incomplete | Included | Regions | CC BY | CC BY-SA | Median span in days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 180 days | 129 | 127 | 15 | 112 | 68 | 60 | 52 | 173.5 |
| 365 days | 151 | 123 | 11 | 112 | 80 | 75 | 37 | 351 |

We checked the order of the contributors, all source links, dates, licenses and file digests. All 22,400 file digests and thumbnail digests were distinct and absent from the earlier pool of 52,300 public images. The metadata and public links are from the [pinned YFCC14M sample](EDITOR-EXPANSION.md#reproduce-this-comparison). No photos or previews are included in Git.

### Can a second AI edit recover the first?

| Window | Same five | Same ten | First ten in second 30 | Trips reaching nine | Second ten in first 30 | Trips reaching nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 180 days | 348/560 | 714/1,120 | 1,034/1,120 | 94/112 | 1,024/1,120 | 88/112 |
| 365 days | 346/560 | 706/1,120 | 1,030/1,120 | 94/112 | 1,033/1,120 | 90/112 |

The independent second edit found **2,064 of 2,240 picks (92.1%)** with 30 slots, yet missed the target on 36 albums. In the reverse direction, 46 albums fell short. These counts describe the editors and the order in which they saw the pictures. They give no credit to the app.

## What changed when we added the photographs?

We tested two separate changes with each fit. At five and ten, try to improve the [678-match opening](ALTERNATIVES.md#what-the-alternative-model-measures) within the same 30 photographs. At 30, keep the first fifteen from Scene coverage and choose the next fifteen from the rest of the album. Never let the outcome of one comparison affect the other. The 142 evaluation albums, their two reference edits and the five folds stay fixed.

| Training set | First five / 1,420 | First ten / 2,840 | Found in 30 / 2,840 | First edit | Repeat edit | Edits at nine / 284 | Both edits at nine / 142 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released Scene coverage | 657 | 1,419 | 2,410 | 1,216 | 1,194 | 155 | 53 |
| Opening experiment, original 429 eligible albums | 678 | 1,431 | 2,410 | 1,216 | 1,194 | 155 | 53 |
| Add 112 albums from the 180-day group | 649 | 1,425 | 2,384 | 1,199 | 1,185 | 144 | 48 |
| Add both groups, 224 albums | 653 | 1,429 | 2,389 | 1,196 | 1,193 | 142 | 48 |
| Both groups, refit visual projections too | 646 | 1,429 | 2,398 | 1,202 | 1,196 | 145 | 50 |

The first two larger fits kept the original visual projections and retrained the final linear models and three networks with the [existing recipe](TRAIN-COVERAGE.md). With both groups added, the new second fifteen replaced 240 photos across the 142 trips. It recovered 34 choices and displaced 55. Retaining the three original networks and refitting only the linear models brought the total to 2,405. Averaging the larger fit with the original yielded 2,397. We raised the iteration limit for the linear fit from 120 to 320 after one of the optimizers required 123 iterations to converge. Tolerance and regularization stayed fixed.

The final row repeats all fifteen nested visual fits, including the SigLIP, Qwen and scene projections, before fitting the two readouts and three networks in each fold. It replaced 318 photos in 30 slots, gaining 48 picks and losing 60. At five it found 324 primary and 322 repeat choices. The two fits above it found 328 and 321, then 328 and 325. None of the larger fits cleared either [threshold](ALTERNATIVES.md#how-to-check-a-candidate). Keep the released ranking.

**Sensitivity to the sample.** On the [twelve other edits per trip](RELIABILITY.md#do-new-shortlists-hold-up-across-editors) of 16 development trips, the three larger fits recovered 1,552, 1,549 and 1,584 of 1,920 choices. Scene coverage found 1,596. On the other 288 training albums, with each album’s fold excluded, the direction reversed. Scene coverage found 4,879 of 5,760. Adding 112 albums yielded 4,905 and adding both groups yielded 4,911. Refitting the projections as well yielded 4,931. These checks stay separate from the 142-trip decision.

### Reproduction

The first command checks the sample, its separation from earlier data and the two edits. It needs no downloads. The second replays the [three comparisons](seasons-orders.json) from one-based photo numbers alone. Each trip records the reordered ten and the replacement second fifteen separately. The third checks local photos. To restore missing photographs, replace `--verify` with `--download-from /path/to/metadata.parquet` and add `--with pyarrow==26.0.1` before `python`. Public files can disappear. Verification requires every file in an album to match.

```sh
uv run --offline --frozen python -m evals.selection.seasons
uv run --offline --frozen python -m evals.selection.seasons --rankings
uv run --offline --frozen python -m evals.selection.seasons --verify
```

After [setting up the three feature caches](TRAIN-COVERAGE.md#prepare-the-development-data), prepare each group of local models in turn on Apple silicon.

```sh
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache siglip
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache qwen
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache scene
```
