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

## What the two editors agreed on

We saved [120 new replies](size-edits.json) before ranking the small or large folders. Each editor saw the same image files in a different order. For each reply the blind test helper verified the sheet code, contact sheet checksums and contents of the numbered keeper copies. We converted shuffled answers to one-based file digest order. At 100 we retained the [original choices](scale-edits.json). No labels from the 16- or 168-photo folders enter training.

| Photos | Same strongest picks | Same picks at equal list size | Trips with 90% agreement at equal size |
| ---: | ---: | ---: | ---: |
| 16 | 16/30 | 44/60 | 15/30 |
| 100 | 90/150 | 183/300 | 1/30 |
| 168 | 146/240 | 321/510 | 0/30 |

With 168 photos the two independent edits shared 10.7 of their 17 choices on average. Even the closest pair of edits shared only 14. This illustrates why matching the exact same 17 is a different task from finding 16 of one editor’s picks in 50 reviews. The latter remains the app’s test. Run `uv run --offline --frozen python -m evals.selection.folder_sizes --agreement` to repeat this comparison without pictures, models or scores.

## Results at each folder size

**With 168 photographs, Scene coverage recovered 432 of 510 first choices (84.71%) in 50 reviews per folder. Seven of the 30 folders reached the required 16 of 17.** With 100 photos it reached nine in 20 folders, and with 16 it reached both in 22 folders. A pooled average alone hides how often a shortlist falls short. For 168 photos the integer target of 16/17 requires 94.12% recall. Fifteen picks would give 88.24%.

Each cell lists the **first edit · second edit**. At the opening we compare just the strongest 1, 5 or 8 picks. The next column compares 2, 10 or 17 picks at the same list size. The primary review limit is 4, 30 or 50. The final two columns give the median and maximum number of reviews required to reach 90% on a folder. A median ending in half a photo averages the middle two ranks.

| Photos | Ranking | Opening | Equal size | Within limit | Folders at 90% | Median rank | Last rank |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | Scene coverage | 14/30 · 13/30 | 35/60 · 30/60 | 52/60 · 47/60 | 22/30 · 18/30 | 3.5 · 4 | 12 · 12 |
| 16 | SigLIP + Qwen | 14/30 · 13/30 | 35/60 · 30/60 | 50/60 · 45/60 | 20/30 · 15/30 | 3 · 4.5 | 14 · 14 |
| 16 | Apple Vision | 7/30 · 3/30 | 12/60 · 10/60 | 25/60 · 23/60 | 7/30 · 6/30 | 11 · 11 | 16 · 16 |
| 100 | Scene coverage | 64/150 · 65/150 | 154/300 · 145/300 | 261/300 · 249/300 | 20/30 · 16/30 | 22.5 · 30 | 70 · 57 |
| 100 | SigLIP + Qwen | 64/150 · 65/150 | 154/300 · 145/300 | 246/300 · 242/300 | 15/30 · 11/30 | 31 · 34 | 82 · 76 |
| 100 | Apple Vision | 14/150 · 14/150 | 39/300 · 38/300 | 107/300 · 106/300 | 0/30 · 0/30 | 86.5 · 82.5 | 98 · 98 |
| 168 | Scene coverage | 112/240 · 99/240 | 247/510 · 241/510 | 432/510 · 418/510 | 7/30 · 8/30 | 60.5 · 67 | 113 · 130 |
| 168 | SigLIP + Qwen | 112/240 · 99/240 | 247/510 · 241/510 | 412/510 · 404/510 | 4/30 · 4/30 | 77.5 · 75.5 | 111 · 114 |
| 168 | Apple Vision | 23/240 · 25/240 | 79/510 · 82/510 | 187/510 · 193/510 | 0/30 · 0/30 | 150.5 · 155 | 167 · 164 |

On the 168-photo folders, Scene coverage exchanged 218 of 1,500 slots compared with SigLIP + Qwen. It gained 38 exact choices and lost 18 on the first edit. Fifteen folders improved, nine tied and six got worse. The second edit gained 31 and lost 17. Neither ranking improves on the other at eight or seventeen because they share the first 25 positions.

### What gets missed?

- In eight slots the app shared **112 of 240 strongest picks** with the first editor. In 50 slots it recovered **229 of those 240** and **203 of the other 270**. An edit that can recover a strong photo eventually can still put it too far down the list to help with a short selection.
- Of the 321 exact frames the two editors shared at 168, the app missed 37. This leaves real omissions even where independent edits agree. On v014 the app found 11 of each editor’s 17 choices. On v015 it found all 17 for each.
- On the first edit of 168, the app recovered 254 of 295 picks from the original photos and 178 of 215 from the additions. We matched frames by file digest. Only 181 of the original 300 first-edit choices appear in the expanded first edits. The selections change as well as the rankings.

### Reproduce the comparison

The app ranked each of the 90 folders independently. It used the five existing measurements per image and the production shortlist code with grouping off. For each of the two learned rankings, we substituted the existing fit that excludes the contributor’s whole development fold. The shipped models have seen these 100-photo training albums, so running the shipping app directly on this sample would answer a different question.

We reused the saved measurements of the original 3,000 photos. For the 2,040 additions we loaded one model layer at a time to keep memory low. SigLIP and Qwen Vision matched the original outputs exactly on the spot checks. The two scene encoders matched the stored single-photo outputs on all 36 separate development pictures we checked. Their earlier batched measurements can differ slightly in rounding. The earlier order of each of the 30 original albums was reproduced at every one of the 6,000 positions across the two travel rankings. No image was left unscored.

Run the first command for totals from the [saved positions](size-orders.json). Append `--details` for the rank of each choice. No local images or models are needed for these counts. The gallery command uses the verified local photos and writes a new private HTML file. The file embeds one preview per photograph. Open a photo to compare its position across sizes.

```sh
uv run --offline --frozen python -m evals.selection.folder_sizes --rankings
uv run --offline --frozen python -m evals.selection.folder_sizes --gallery build/recall-lab/editor/FOLDER-SIZES.html
```
