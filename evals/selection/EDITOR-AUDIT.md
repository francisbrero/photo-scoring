# How well does the blind edit repeat?

This is a robustness check for the [original two travel edits](EDITOR.md). The first two results and answer keys stay fixed. We want to know whether a change of editor or a change of trip would lead us to give different advice.

## Plan before collecting more photos

Keep the original method, prompt and thresholds. Run Travel editor · SigLIP from `c34185d` without grouping. Use Apple Vision as the control. Score each 100-photo trip separately. Count only exact matches. Report the first five against the strongest five, the first ten against all ten, the first 30 against all ten, and the rank of the ninth match. A trip succeeds at nine of ten within 30. Include every complete new trip even if the pictures are repetitive. No refitting or picking a winner among methods.

1. Ask the second editor from the development study to choose ten photographs on each original test trip, with the same brief and no scores or prior picks. Use the existing shuffle rule with trip numbers 31 and 32. Report agreement with the first edit and coverage of the repeat. This tests repeatability on the same images.
2. Sample up to three further contributors per test city from the [Visual Storygraphs city archive](https://hucvl.github.io/visual-storygraphs/). Exclude contributors from the five original travel albums and all development trips. Within each city combine a contributor’s days. Require at least 100 distinct source paths with one common CC BY or CC BY-SA license. Visit contributors in increasing order of the SHA-256 of their Flickr identifier. Use each contributor at most once. Take the first 100 available distinct photos in SHA-256 order of source path. Reject unavailable or invalid downloads and duplicate files or identical thumbnails. Keep a manifest with the exact positions so subsequent runs can verify the same sample.
3. Before ranking any additional trip, freeze all new reference edits. Use the first editor and the same two sheets of 50 per trip as in development. This tests new photographs. Keep the new results separate from the original pair and from the second edit.

The original 90% result applies to two particular edits. An independent repeat can tell us whether we should expect that level of agreement on other trips. No result here measures the owner’s taste.
