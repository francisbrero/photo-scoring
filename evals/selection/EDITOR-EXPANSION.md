# Will more independent edits improve travel selection?

The first [eight-trip comparison](EDITOR-AUDIT.md) reached 80% recall on the assistant's picks at a review budget of 30%. We want to see whether more examples can bring this closer to nine of ten **on each new trip**. Keep the 0.6.0 results intact.

## Decisions before looking at more images

- Use the public [YFCC14M metadata](https://huggingface.co/datasets/ARKseal/YFCC14M_subset_webdataset/tree/9485c1cbaa12d0b1244d653dec04996947a974d1) to locate other contributors. Use only Flickr photos marked CC BY or CC BY-SA. Exclude all the contributors in the earlier city collections. Keep the photos and ranking caches local.
- Form candidate trips from a single photographer, month, two-degree grid cell and license, with at least two days and four locations at 0.01 degree precision. Require camera data, a capture month in 2004–2014, a valid image URL and at least 105 source paths. If there are multiple candidate trips, prefer the largest, capping the size comparison at 300 and breaking ties by the largest digest of the first path in hash order. Keep one trip per contributor.
- Split before viewing pictures. Hash each grid cell encoded as the Python tuple of the latitude and longitude bins, each calculated with floor(coordinate / 2). Reserve cells where the first eight hex digits modulo five are zero. Neither a contributor nor an expansion region may cross this split. The earlier cities are a separate source and can be near one of these regions. Verify disjoint image content with all earlier splits. Use SHA-256 throughout.
- Order contributors by the hash of `travel-v2/` followed by the Flickr identifier. Try different regions before taking a second contributor from a region. Take the first 100 distinct available JPEGs in path hash order from at most 220 paths per candidate. Skip unavailable images, placeholders, duplicates and unusable files. Accept only complete trips. Do not select by subject, appeal, scores or agreement. Keep attribution in a local source manifest.
- Start with up to 64 additional development contributors. Use the same [travel essay brief](EDITOR.md#protocol-fixed-before-reviewing-photos), ten choices from 100 photos and the five strongest first. Use an independent assistant with just the pictures. All development work stays separate from the eight earlier tests. Compare fits by leaving one entire trip out, including every edit of that trip. Keep Amsterdam out of fitting.
- Keep the reserve unopened during development. A new candidate should improve exact recovery on development trips without trading away the shorter edit. Fix the new method and test inputs before editing new test pictures, then freeze all those edits before ranking. Compare to the shipped model at 30%, with grouping off. Show the top-five check, ten-slot overlap, individual hits and reviews needed to reach nine. Do not use any of the original labels for the new trips.

## Additional development trips · 19 December 2026

We installed 64 complete albums from distinct contributors. Each album had two independent blind edits. The first editor saw the images in file hash order. The second saw the images in the order of the SHA-256 digest of `repeat-1/{trip}/{index}` using zero-based indices. Both used the same brief. We converted both edits to one-based positions in file hash order and saved both lists locally before ranking the album. The edits agree on **379 of 640** choices (59.2%). Both edits count separately.

| Photo Scorer 0.6.0 · Travel editor · SigLIP | Best five in five | Matches in ten | Matches in 30 | Recall | Trips with 9+ | Mean reviews to nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First edit | 119/320 | 250/640 | 461/640 | 72.0% | 12/64 | 47.0 |
| Second edit | 114/320 | 245/640 | 474/640 | 74.1% | 15/64 | 43.2 |

These are development data. They include events, collections with many views of one subject and days with uneven variety. One month in the same area is only an approximation to a trip. Public Flickr albums may already have been edited. All 6,400 images scored. The exact matches in the initial 30 on each trip determine the result. The number of reviews required to reach nine is a separate diagnostic.

### Reproduce this comparison

The [source manifest](editor-extra.json) contains the photographer credit, license, region digest, zero-based Parquet row positions and a hash for each complete collection. [The edits](editor-extra-edits.json) contain only cell numbers. Photos and per-frame identifiers stay local. Keep a verified copy if any of the URLs expire. Never substitute a different photo in a locked album.

If the albums are already installed, verify and replay them from the repository root. See [the CLI guide](../../README.md#travel-editor) for the offline model requirements. The separate evaluation cache and albums live under `build/recall-lab/editor/expansion`.

```sh
uv run --offline --frozen python -m evals.selection.expansion_albums
uv run --offline --frozen --extra siglip python -m evals.selection.expansion
```

On a new machine the optional installer takes the pinned [YFCC14M metadata.parquet](https://huggingface.co/datasets/ARKseal/YFCC14M_subset_webdataset/resolve/9485c1cbaa12d0b1244d653dec04996947a974d1/metadata.parquet) as a local file. The full index is 7.42 GB. No image archive is required. The installer uses only the indexed rows, checks credit, license, region and Flickr URL, downloads missing albums and publishes a complete album only after verifying the file contents.

```sh
uv run --frozen --with pyarrow==26.0.1 python -m evals.selection.expansion_albums --download-from /path/to/metadata.parquet
```

## Plan for a second development batch

In an exploratory six-fold comparison on the 94 development trips, adding a second edit and increasing the number of training trips both helped. With two edits per trip and a feature measuring how much each photo differs from its nearest alternatives, the model recovered 1,456 of 1,880 choices with 64 training trips and 1,475 with up to 78. With one edit and up to 78 training trips it recovered 1,438. The denominator here includes both edits and all validation folds.

Continue the existing development sequence to **112** additional contributors. Use the same hash ordering, split and two blind edits. Restrict the next batch to the first contributor attempted in each region. Stop at this limit even if the data run out. Keep the two batches separate when reporting the shipped baseline. Use all development trips together for fitting, still excluding Amsterdam. The reserve stays closed until a single new method is fixed.

## Candidate and decision rule

The new candidate compares each frame to visually similar alternatives in the same trip. Separately for the pooled SigLIP features and the Vision features, take a weighted average over the other images. Use softmax with logits equal to cosine similarity divided by 0.035 plus the standardized SigLIP aesthetic rating of the alternative. Subtract that average from the candidate’s unit vector. Add these two difference vectors to the original model input with scales of 2 and 1.25. At ranking time we can do the averaging *after* projecting the vectors to numbers. This avoids storing a square matrix in the desktop app.

Fit the same conditional choice loss as 0.6.0 with both edits, giving the second five choices 80% of the weight of the first five. Use an L2 coefficient of two for the image coefficients. Use the original score and competition rules. For the accumulated similarity to earlier suggestions use a power of 1.5 in the vector norm, increasing the cost of showing several similar scenes. Keep the original extra duplicate protection at 5%. The ranking uses no source information or choices from the album being ranked.

Before opening any reserve images, freeze the trained parameters, code and input manifests. Take the first **16** complete reserve trips, one contributor per region. Obtain one new blind edit from the assistant for each trip and lock all 16 edits before scoring any. Use the same ten-picture essay brief, five strongest first, exact files, 30 slots, no burst grouping. Compare the candidate with the released SigLIP editor and Apple Vision. Every trip must reach nine for a pass.

An improvement can be worth shipping even if the goal is still open. Require gains on the combined development edits at 5, 10 and 30 slots with each trip held out during fitting. On the reserve require more exact matches in 30 slots than the released editor, at least as many trips with nine matches, and no loss of matches at either five or ten slots. Preserve both results in the report. Keep the current ranking if these checks fail. Never change the rule after seeing reserve scores.

## Development comparison

The second batch added 48 complete trips, with **298 of 480** choices in both edits. Across all 142 development trips the two edits shared 871 of 1,420 choices. Each trip was evaluated without either of its edits in training. For 0.6.0 the first 30 use leave-one-trip-out training and the additional 112 use the frozen release. The candidate uses the other development trips, with Amsterdam always excluded from training. The final candidate learned from 141 trips. All 14,200 photographs scored.

| First edit | Strongest five in five | Matches in ten | Matches in 30 | Recall | Trips with 9+ | Mean reviews to nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original 30 · 0.6.0 | 64 | 140 | 242/300 | 80.7% | 11 | 37.3 |
| Original 30 · Expanded | 71 | 149 | 251/300 | 83.7% | 13 | 33.8 |
| First 64 · 0.6.0 | 119 | 250 | 461/640 | 72.0% | 12 | 47.0 |
| First 64 · Expanded | 134 | 281 | 485/640 | 75.8% | 18 | 39.5 |
| Final 48 · 0.6.0 | 82 | 181 | 341/480 | 71.0% | 8 | 43.9 |
| Final 48 · Expanded | 96 | 214 | 354/480 | 73.8% | 7 | 41.5 |
| All 142 · 0.6.0 | 265 | 571 | 1,044/1,420 | 73.5% | 31 | 43.9 |
| All 142 · Expanded | 301 | 644 | 1,090/1,420 | 76.8% | 38 | 39.0 |

With the repeat edits, 0.6.0 found 1,058 of 1,420 in 30, 563 in ten and 260 of the strongest five in five. The candidate found 1,116, 641 and 287 respectively. It passed the development comparison at all three budgets. We used these photos to compare features and settings, so the numbers are exploratory. Some trips got worse. The primary edit improved on 57 trips, tied on 59 and declined on 26.

After running both [the original development setup](EDITOR.md#reproduce-the-current-models) and the extra album replay above, the following commands reproduce the expanded fit and the leave-one-trip-out evaluation. They require NumPy and SciPy only for model fitting. No reserve or earlier test inputs enter either command.

```sh
uv run --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_expansion > build/recall-lab/editor/expanded.py
uv run --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_expansion --cross-validate
```

The [frozen candidate and decision rule](https://github.com/francisbrero/photo-scoring/commit/faeec0d) precede the reserve download. The SHA-256 digest of the exported weights module is `f1bda0edaf80ecd225c200921bf388dafabf6f8452fced632ffc648347b93bde`.
