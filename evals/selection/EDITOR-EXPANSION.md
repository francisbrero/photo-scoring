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

## Held-out result · 19 December 2026

**The app found 126 of 160 choices (78.75%) in 480 reviews. Four of 16 trips reached 90%. The goal remains open.** The ten-photo shortlists matched 69 of 160 picks. The top five matched 34 of the 80 photographs I put first. These are three different comparisons.

We [fixed the 16 albums](https://github.com/francisbrero/photo-scoring/commit/b831201), then [locked all 160 choices](https://github.com/francisbrero/photo-scoring/commit/457c9bc) before running any ranking. Every contributor and region is new relative to the 112 extra development trips. The splits use grid cells. A city can recur from the earlier city study. The input check found 16,800 distinct files and distinct small previews across the earlier public sample and this expansion. No test frame had a saved score or scene print in the evaluation cache. All 1,600 test photos scored.

| Ranking | Strongest five in five | Matches in ten | Matches in 30 | Recall at 30 | Precision at 30 | Trips with 9+ | Mean reviews to nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Travel editor · SigLIP 0.6.1 | 34/80 | 69/160 | 126/160 | 78.75% | 26.25% | 4/16 | 40.1 |
| Travel editor · SigLIP 0.6.0 | 28/80 | 66/160 | 123/160 | 76.88% | 25.63% | 4/16 | 46.9 |
| Apple Vision | 12/80 | 28/160 | 67/160 | 41.88% | 13.96% | 0/16 | 72.8 |

The expanded fit passed the [decision rule](#candidate-and-decision-rule). Both the desktop app and CLI now use it for **Travel editor · SigLIP**. This changes only the ordering. It reuses the same model download and cached features. The original eight-trip test still replays 0.6.0. We keep its results separate.

The new ordering gained matches on five trips, tied on nine and lost matches on two. The increase of three matches is small. A paired bootstrap over trips puts the change in recall at −2.5 to +6.25 percentage points (95% interval, 10,000 resamples with NumPy default_rng, seed 20261219). We cannot conclude the gain will hold on other trips. Reaching nine took fewer reviews on 11 of the 16 trips. The median fell from 47 to 40. A single fixed budget for all 16 would have to reach 66 for every trip to pass. That exceeds the target.

| Trip | Strongest five in five | Matches in ten | Matches in 30 | Reviews to nine | 0.6.0 in 30 | Apple Vision in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 3 | 5 | 7 | 44 | 9 | 2 |
| 02 | 4 | 6 | 8 | 31 | 8 | 3 |
| 03 | 4 | 5 | 8 | 40 | 8 | 4 |
| 04 | 2 | 4 | 8 | 45 | 7 | 5 |
| 05 | 3 | 4 | 7 | 48 | 7 | 4 |
| 06 | 1 | 2 | 7 | 40 | 7 | 2 |
| 07 | 3 | 7 | 10 | 20 | 10 | 2 |
| 08 | 0 | 3 | 7 | 39 | 7 | 5 |
| 09 | 2 | 4 | 9 | 27 | 7 | 7 |
| 10 | 1 | 3 | 8 | 51 | 7 | 5 |
| 11 | 2 | 4 | 7 | 37 | 7 | 2 |
| 12 | 1 | 4 | 9 | 24 | 8 | 6 |
| 13 | 2 | 5 | 9 | 28 | 9 | 6 |
| 14 | 3 | 6 | 7 | 66 | 7 | 5 |
| 15 | 3 | 5 | 8 | 40 | 9 | 3 |
| 16 | 0 | 2 | 7 | 62 | 6 | 6 |

At five slots the [interactive report](REPORT.md) counts any match among the ten choices. It finds 48 of 160. The stronger check in this table restricts the answer key to the first five. In both tests a second view of a chosen scene earns no credit unless that frame also appears in the edit.

### Reproduce the 16-trip comparison

Open **Selection benchmarks → AI travel edits** and choose **0.6.1 · Trips 1–16** in **Collection**. Use **Ranking** to compare versions. No photos or model download are needed to view the counts. The [next study](CONTENDERS.md) tests 0.6.2 on different trips.

Run these commands from the repository root with the [local SigLIP setup](../../README.md#travel-editor). The first command verifies the installed albums. On a new machine append `--download-from /path/to/metadata.parquet` and use the pinned index described above. The next command prints all matched ranks, and the third writes a new self-contained gallery with local thumbnails. Keep the photo gallery private. The last command prints the aggregate counts for comparison with [reserve-results.json](reserve-results.json).

```sh
uv run --offline --frozen python -m evals.selection.expansion_albums --reserve
uv run --offline --frozen --extra siglip python -m evals.selection.reserve
uv run --offline --frozen --extra siglip python -m evals.selection.reserve --gallery build/recall-lab/editor/RESERVE.html
uv run --offline --frozen --extra siglip python -m evals.selection.reserve --curves
```

The study commands preserve the 0.6.1 ranking. For an exact replay with **Check my picks** or the CLI, use desktop 0.6.1 or [that release’s CLI](https://github.com/francisbrero/photo-scoring/commit/574e31f). Create the 16 keeper folders once. This command refuses to overwrite an existing keeper directory. In the desktop app select the same trip number under `albums` and `keepers`. Turn off extra grouping, choose **Travel editor · SigLIP** and keep 30%. The CLI equivalent for Trip 01 follows.

```sh
uv run --offline --frozen python -m evals.selection.expansion_albums --reserve --export-picks
root=build/recall-lab/editor/expansion
uv run --offline --frozen --extra siglip photo-score triage \
  -i "$root/albums/z001" --keepers "$root/keepers/z001" \
  -o "$root/shortlist-z001" --backend apple-siglip --top 30% \
  --test-summary "$root/z001-summary.txt"
```

## Follow-up question · repeatability

The original edit is fixed. How well can a fresh instance of the same assistant find those exact ten photos, given 30 slots? This diagnostic takes place after the primary results and cannot change the goal, the comparison or the ranking.

Use two independent assistant sessions without the earlier conversation, scores or choices. Show each the same two numbered sheets of 50 per trip. For session A use the original order. For session B use the same deterministic shuffle as the repeat development edit. Each applies the original travel brief to choose ten and writes all 16 lists before being asked to extend each by 20. The extra choices should be the next strongest shots to consider in assembling that travel essay. Keep the ten untouched.

Report both comparisons with the original edit separately. Count exact overlap at five and ten and recovery in 30 for each trip. Also break down the app's primary result by whether each repeat editor independently picked the same photo in their ten. This is a measure of repeatability, with no change in denominator or removal of difficult photos. A repeat editor's performance does not set an upper bound on the model.

### What the repeat editors found

With the original order, a fresh AI editor recovered **149 of the original 160** in 30 choices, reaching nine on 14 of 16 trips. After shuffling, another editor recovered **135 of 160** and reached nine on seven trips. The difference shows how much the result can vary across repeat edits. There is only one run per ordering, so it cannot isolate the effect of presentation order from other variation.

| Compared with the original ten | Strongest five in five | Matches in ten | Matches in 30 | Trips with 9+ | App matches among shared ten | App matches among remaining picks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeat A · Same order | 56/80 | 107/160 | 149/160 | 14/16 | 89/107 | 37/53 |
| Repeat B · Shuffled | 47/80 | 97/160 | 135/160 | 7/16 | 81/97 | 45/63 |
| App · 0.6.1 | 34/80 | 69/160 | 126/160 | 4/16 | — | — |

The app found **67 of 80** original photographs chosen by all three editors. Even on this subset it missed 13. The full primary result remains **126/160**. A repeat editor and the app can also disagree in either direction. On their 30-photo shortlists, A recovered 29 references the app missed, and the app recovered six that A missed. For B those counts are 21 and 12.

We also compared **the same app order** against each editor's own first ten. The first row is the original evaluation. The other rows show how the choice of reference affects that result. No rankings changed. The 16 trips repeat across rows, so the rows cannot be treated as independent samples.

In the private [16-trip gallery](#reproduce-the-16-trip-comparison), change **AI edit** to compare references. The large counts describe the selected trip. The line below shows totals across all 16 at the same budget. At 5% it also counts how many of each editor's strongest five appeared. Open a photo to see how many editors independently chose it.

| Reference for the fixed 0.6.1 order | Strongest five in five | Matches in ten | Matches in 30 | Recall | Trips with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 34/80 | 69/160 | 126/160 | 78.75% | 4/16 |
| Repeat A | 34/80 | 69/160 | 120/160 | 75% | 4/16 |
| Repeat B | 33/80 | 62/160 | 118/160 | 73.75% | 2/16 |

| Trip | Original picks in A's 30 | In B's 30 | In app's 30 | App matches among unanimous picks |
| --- | ---: | ---: | ---: | ---: |
| 01 | 10 | 9 | 7 | 4/7 |
| 02 | 9 | 9 | 8 | 4/4 |
| 03 | 10 | 10 | 8 | 6/7 |
| 04 | 8 | 8 | 8 | 3/3 |
| 05 | 10 | 8 | 7 | 5/5 |
| 06 | 9 | 8 | 7 | 3/4 |
| 07 | 9 | 8 | 10 | 6/6 |
| 08 | 10 | 7 | 7 | 4/5 |
| 09 | 10 | 8 | 9 | 4/5 |
| 10 | 9 | 8 | 8 | 3/3 |
| 11 | 10 | 10 | 7 | 4/7 |
| 12 | 10 | 10 | 9 | 5/6 |
| 13 | 9 | 9 | 9 | 6/7 |
| 14 | 9 | 8 | 7 | 3/4 |
| 15 | 10 | 9 | 8 | 3/3 |
| 16 | 7 | 6 | 7 | 4/4 |

### Inspect the misses

The 34 missed photos include 15 at ranks 31–40 and 8 after rank 60. In Trip 08 the assistant editors chose the symmetrical station interior (photo 88). The app put a similar angled view at rank 28 and photo 88 at 39. In Trip 03 the ring of the eclipse (photo 02) reached only rank 85. The nearest suggestion shows the projection of the eclipse. Both count as misses.

The [saved repeat edits](editor-reserve-repeats.json) use the original one-based photo numbers. Entries 1–10 were saved before asking for the next 20. The [diagnostic plan](https://github.com/francisbrero/photo-scoring/commit/4e39ebd) preceded both additional sessions. To reproduce the counts, run the following command after installing the 16 trips.

```sh
uv run --offline --frozen --extra siglip python -m evals.selection.repeatability
```

To browse the misses offline, run the following command using a new output filename. The private file contains previews and photographer credits. Each pair shows the missed frame and the closest photo within that trip's first 30 suggestions, using the mean of SigLIP and Apple Vision cosine similarity. Ties favor the earlier suggestion. The comparison gives no extra credit for similar frames.

```sh
uv run --offline --frozen --extra siglip python -m evals.selection.misses --out build/recall-lab/editor/MISSES.html
```

## Can an editor teach the model which pictures merit review?

After freezing the results above, three assistant sessions divided up the **141 training trips** and made [one new 30-photo edit per trip](editor-wide.json). Each session saw only numbered photos in the original order and the travel brief. It selected its strongest five, then five more, then 20 more contenders. The original two reference lists stay fixed. Amsterdam, the eight earlier tests and all 16 reserve trips are excluded. The new lists were requested in one step, unlike the two-stage repeat exercise on the reserve.

| How many of the earlier picks appear in the new edit? | Strongest five in five | Matches in ten | Matches in 30 | Recall | Trips with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: |
| First edit in the original order | 468/705 | 966/1,410 | 1,331/1,410 | 94.4% | 123/141 |
| Second edit from shuffled photos | 419/705 | 852/1,410 | 1,245/1,410 | 88.3% | 97/141 |

These are comparisons between AI edits. The **94.4%** figure measures how often the third editor recovered the first editor's choices. The same editor brief can produce a useful review list while still missing the goal on individual albums. Both earlier lists are kept as separate targets for model development. Reproduce this comparison without downloading the photos.

```sh
uv run --offline --frozen python -m evals.selection.repeatability --development
```
