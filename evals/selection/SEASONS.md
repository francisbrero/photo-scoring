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

### Reproduction

The first command checks the sample, its separation from earlier data and the two edits. It needs no downloads. The second also verifies the local files. To restore missing photographs, replace `--verify` with `--download-from /path/to/metadata.parquet` and add `--with pyarrow==26.0.1` before `python`. Public files can disappear. Verification requires every file in an album to match.

```sh
uv run --offline --frozen python -m evals.selection.seasons
uv run --offline --frozen python -m evals.selection.seasons --verify
```

After [setting up the three feature caches](TRAIN-COVERAGE.md#prepare-the-development-data), prepare each group of local models in turn on Apple silicon.

```sh
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache siglip
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache qwen
uv run --offline --frozen --extra siglip python -m evals.selection.seasons --cache scene
```
