# Does the folder size matter?

## Development plan before getting extra photos or edits · 20 December 2026

The [main benchmark](EDITOR.md) always has 100 photos per trip. In practice a folder can be much smaller or larger. Check **16, 100 and 168 photographs** from the same public contributors. Report each size separately. This is a diagnostic on existing training contributors, outside the 142-album decision and the 91 reserved trips. It cannot change a reference, qualify an update or count as a fresh trial. No personal photographs or selections enter this study.

1. Use only contributors from the [192 training trips](SCALE.md#sampling-and-assumptions). Keep their original 90-day windows and ordering of at most 220 paths. After the last source used in each existing trip, at least 68 paths remain for 58 contributors in 43 regions. Visit those contributors in ascending trip key order. Admit at most one per region and up to six per development fold. Keep the first 68 extra files passing the original checks for content, resolution and duplicates. Exclude matches to all previously collected public files and earlier additions. Skip an incomplete extension and record the reason. Keep the first 100 and the extra 68 together.
2. Take a separate small sample of 16 from the original 100. Sort by the SHA-256 digest of `folder-size-v1/{trip}/{j}`, where `j` is the zero-based index in file digest order. Take the first 16, then restore file digest order. Do not select by content, scores, ranks or previous editorial choices. Freeze all samples before making the edits.
3. For each new size use two independent assistant edits following the [same brief and rounding](EDITOR.md#preparing-an-independent-edit-of-another-folder). Use the app's blind sheets. The first editor sees file digest order. The second sees the blind helper’s shuffled order. Never show an editor two sizes of the same album or reveal prior choices or rankings. Keep the original two long edits at 100 and count only their strongest five and first ten. Freeze the new decisions before computing the new rankings.
4. Use the existing [Scene coverage](COVERAGE.md) and SigLIP + Qwen models trained with the contributor’s whole development fold excluded. Include Apple Vision for comparison. Check the original 100-photo order against the previous computation. Recompute all comparisons between photos for each size. Do not filter an existing ranked list to get a new ranking. Keep grouping off and the ranking independent of the requested budget.
5. The primary metric is exact hits against the first editor at the 30% limit, plus the number of trips reaching 90%. Repeat for the second editor. Compare strongest picks at the opening size and all picks at equal list size. Report the rank of the last required choice. Count an unreadable choice as a miss, never as an exclusion. The one-photo opening for a 16-photo folder uses the app's minimum and exceeds 5%. The 30% limit always rounds down.

| Folder | Strongest | All picks | Review limit | Required for 90% |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 2 | 4 | 2 |
| 100 | 5 | 10 | 30 | 9 |
| 168 | 8 | 17 | 50 | 16 |

Both the number of competitors and the reference choices can change with size. Larger public albums can span several outings. This comparison will tell us how the released method behaves on these folders. It cannot isolate the effect of adding photos from the effect of changing the edit.

## Frozen sample

All 30 extensions were complete. Each of the five folds has six contributors from different regions. Of the [original albums](scale-trips.json), 22 had CC BY photographs and eight had CC BY-SA photographs. The 2,040 additional photographs came from the same license, contributor and time window as the corresponding original 100. We compared full content hashes and upright 48-pixel thumbnail hashes against 74,700 earlier public photographs and the other additions.

The [extension manifest](size-sample.json) records the 68 new metadata row indices and both new content digests for each original key. A local scan verified the author, license, URL, region, camera and date range against the [pinned metadata](EDITOR-EXPANSION.md#reproduce-this-comparison). All windows were at most 90 days. The local sheets come from the same [blind test helper](../../photo_score/triage/blind.py) as desktop and CLI.

To check the manifest alone, run `uv run --offline --frozen python -m evals.selection.folder_sizes`. To check all 90 local folders, append `--verify`. With an empty data directory, use the commands below to restore the public images and make new sheets. Previously published images may become unavailable. All folders must match the original checksums.

```sh
uv run --frozen --with pyarrow==26.0.1 python -m evals.selection.folder_sizes --download-from "$METADATA"
uv run --offline --frozen python -m evals.selection.folder_sizes --sheets build/new-folder-size-test
```
