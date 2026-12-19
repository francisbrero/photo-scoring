# How well does the blind edit repeat?

This is a robustness check for the [original two travel edits](EDITOR.md). The first two results and answer keys stay fixed. We want to know whether a change of editor or a change of trip would lead us to give different advice.

## What held up

**The app does not consistently reach 90%.** Among 30 suggestions per trip the frozen SigLIP editor recovered 64 of 80 picks on eight unseen trips. Three trips reached the target. Apple Vision recovered 25 of 80 and reached the target on none. The larger model is useful for a first pass. Do keep the other photos.

| First editor | Trips reaching 9 | Strongest 5 in first 5 | Hits in 10 | Hits in 30 | Recall at 30 | Precision at 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original two | 2/2 | 3/10 | 10/20 | 18/20 | 90% | 30% |
| Six new contributors | 1/6 | 11/30 | 27/60 | 46/60 | 76.7% | 25.6% |
| All eight | 3/8 | 14/40 | 37/80 | 64/80 | 80% | 26.7% |

With the same number of picks as the editor, the app agreed on 37 of 80 exact frames. With 30 slots, five trips missed the target by one or two frames. Hitting nine on **every** trip would have required another eight matches across those five trips. Reviewing 50 per trip would yield 74 matches in aggregate, but it would still fall short on two trips and exceed the allowed review budget.

| New trip | Strongest 5 in first 5 | Hits in 10 | Hits in 30 | Rank of 9th | Apple Vision hits in 30 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Istanbul 1 | 3 | 4 | 8 | 39 | 4 |
| Istanbul 2 | 1 | 5 | 7 | 56 | 4 |
| Istanbul 3 | 1 | 4 | 7 | 46 | 4 |
| New York 1 | 3 | 6 | 9 | 28 | 2 |
| New York 2 | 1 | 3 | 7 | 44 | 5 |
| New York 3 | 2 | 5 | 8 | 52 | 2 |

The [audit plan](https://github.com/francisbrero/photo-scoring/commit/2f2d445) predates the new downloads and the [six edits](https://github.com/francisbrero/photo-scoring/commit/1e989ab) were fixed before scoring. Each trip is from a different contributor. All 3,800 files across development, the original pair and the audit have distinct content hashes. There were no cached predictions for these six contributors before the audit. Every frame scored.

### A different edit of the same two trips

The second editor saw shuffled sheets and no app output. The two ten-photo edits shared only four exact files in Istanbul and six in New York. The frozen app order recovered 17 of those 20 second choices at the same budget. These are repeated measurements on the original photos. We do not add them to the eight-trip total.

| Second edit | Shared with first ten | Strongest 5 in first 5 | Hits in 10 | Hits in 30 | Rank of 9th | Apple Vision hits in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Istanbul | 4 | 2 | 5 | 8 | 44 | 2 |
| New York | 6 | 3 | 4 | 9 | 26 | 4 |

### Replay

Use **Selection benchmarks → AI travel edits** to compare all eight trips, the original pair, or the new contributors separately. The app includes the counts. To reproduce them from photos, first follow the [native setup](../../README.md#travel-editor) for SigLIP and [install the first albums](ALBUMS.md). The first command below downloads only missing new contributors. Omit `--download` to verify a local copy. The two gallery exports embed previews and only write to new files. Omit `--gallery` to print the numbers alone.

```sh
uv run --frozen python -m evals.selection.editor_albums --audit --download
uv run --offline --frozen --extra siglip python -m evals.selection.editor_audit --gallery build/recall-lab/editor/AUDIT.html
uv run --offline --frozen --extra siglip python -m evals.selection.editor_audit --repeat --gallery build/recall-lab/editor/SECOND.html
```

The [source manifest](editor-audit.json) records the source albums, photographer credits and licenses. The two [new](editor-audit-choices.json) and [repeat](editor-test-repeat.json) answer keys use one-based cell numbers in file hash order. The code used for fitting reads neither of these files.

## Plan before collecting more photos

Keep the original method, prompt and thresholds. Run Travel editor · SigLIP from `c34185d` without grouping. Use Apple Vision as the control. Score each 100-photo trip separately. Count only exact matches. Report the first five against the strongest five, the first ten against all ten, the first 30 against all ten, and the rank of the ninth match. A trip succeeds at nine of ten within 30. Include every complete new trip even if the pictures are repetitive. No refitting or picking a winner among methods.

1. Ask the second editor from the development study to choose ten photographs on each original test trip, with the same brief and no scores or prior picks. Use the existing shuffle rule with trip numbers 31 and 32. Report agreement with the first edit and coverage of the repeat. This tests repeatability on the same images.
2. Sample up to three further contributors per test city from the [Visual Storygraphs city archive](https://hucvl.github.io/visual-storygraphs/). Exclude contributors from the five original travel albums and all development trips. Within each city combine a contributor’s days. Require at least 100 distinct source paths with one common CC BY or CC BY-SA license. Visit contributors in increasing order of the SHA-256 of their Flickr identifier. Use each contributor at most once. Take the first 100 available distinct photos in SHA-256 order of source path. Reject unavailable or invalid downloads and duplicate files or identical thumbnails. Keep a manifest with the exact positions so subsequent runs can verify the same sample.
3. Before ranking any additional trip, freeze all new reference edits. Use the first editor and the same two sheets of 50 per trip as in development. This tests new photographs. Keep the new results separate from the original pair and from the second edit.

The original 90% result applies to two particular edits. An independent repeat can tell us whether we should expect that level of agreement on other trips. No result here measures the owner’s taste.
