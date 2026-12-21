# Finding more of the editor’s picks in 30 reviews

The goal is to recover **at least nine of my ten independent picks on each 100-photo trip**. Each photo costs one review. Show the five strongest in five, ten in ten, and the number of reviews to find nine as separate checks. No credit for another frame of a scene. A pooled average alone cannot satisfy this goal.

## Development decision · 20 December 2026

Keep [the current opening](OPENING.md) and change the order after the first 15%. Two additional local image encoders, PE-Core L/14 and FGAesQ, provide a view of subjects and aesthetics. A linear model uses these features, including similarities to fixed text descriptions. Three small networks compare frames with other options in the trip. The final ranking uses both estimates and discounts subjects already well represented. Every review budget takes a prefix of one order. No user feedback or new generation is needed during ranking. The two optional downloads total 1,867,871,142 bytes, in addition to the existing SigLIP and Qwen models.

Use the [five fixed development folds](../../docs/plans/keeper-recall.md#what-remains-after-065), keeping each expansion region together. The 288 training-only albums help fitting. Never fit Amsterdam, the previous 76 test albums, new reserve trips or private photos. The 142 evaluation albums, each with two independent ten-photo edits, have been used repeatedly for model selection.

| Candidate | Exact in 30 | Edits at nine | Trips with both at nine |
| --- | ---: | ---: | ---: |
| 0.6.6 · SigLIP + Qwen | 2,351/2,840 | 136/284 | 43/142 |
| Topic estimates | 2,409 | 149 | 48 |
| More descriptors | 2,413 | 154 | 52 |
| Compare alternatives, five fits | 2,409 | 153 | 51 |
| Compare alternatives, eight fits | 2,394 | 143 | 46 |
| **Scene coverage, three fits** | **2,410** | **155** | **53** |

Prefer the three-fit candidate for the number of edits reaching nine, including both edits of a trip. It cleared the [2,408-pick screen](../../docs/plans/keeper-recall.md#what-remains-after-063) on the first and repeat references combined. Hits went from 1,172 to 1,216 and from 1,179 to 1,194. Fold gains were 15, 16, 6, 6 and 16. Of 570 changes to the first 30, the model gained 134 exact picks and displaced 75. At five and ten the results stayed at 657/1,420 and 1,419/2,840. The variation across fits and the small margin over the screen warrant a fresh test. The app code on cached vectors matched both research orders at every position across 430 trips, including the training-only albums.

## Protocol frozen before collecting the test photos

1. Use [the same 90-day sampling rules](SCALE.md#sampling-and-assumptions) in the 15 remaining reserve regions. Exclude all previously used contributors, the whole initial 378-candidate list and regions represented in z001–z068. In the fixed contributor order take up to two passes, one candidate per region per pass where possible, then stop. Keep every complete trip. Apply the existing file availability, size, license, duplicate and placeholder checks. Start numbering at z069. Do not select or replace a trip based on content or results.
2. Lock the trip manifest before viewing the photos. Use [the same travel essay brief](EDITOR.md#protocol-fixed-before-reviewing-photos), two numbered sheets and no filenames, metadata, rankings or other edits. I will pick ten in hash order, strongest five first. Have two fresh independent AI editors do the same, one in the same order and the other with the [predefined shuffle](EDITOR-EXPANSION.md#additional-development-trips--19-december-2026). Each repeat editor may nominate 20 more after locking ten. Keep these alternatives separate. Lock all edits before scoring. The primary ten are the sole reference for the main result. Keep these trips out of training and model selection.
3. Compare ungrouped **Scene coverage** against the shipped 0.6.6 **SigLIP + Qwen**, plus SigLIP alone and Apple Vision. Freeze `photo_score/triage/_coverage.npz` at SHA-256 `2f97e90f28013035eeb9500210939f843997f1795061297d5e72dce7798cf054` with the ranking code in this commit. Verify that every original opening is identical, and check offline CLI and desktop results against the replay. Never drop a failed prediction from the denominator.
4. Offer Scene coverage as an optional ranking if it finds more primary picks in 30 in total, reaches nine on at least as many primary trips, and preserves every opening. Otherwise keep it experimental. Preserve the existing default. This is a product decision distinct from the 90% goal. Report all trips including failures, both repeat edits separately and the change in exact hits at 30 with descriptive 95% intervals from 20,000 paired resamples of whole trips, seed 20261220. Regions can repeat.

## Fresh result · 20 December 2026

**Scene coverage recovered 126 of 150 exact picks (84%) in 450 reviews. Eight of 15 trips reached nine.** The 90% goal remains open. Version 0.6.7 offers the new method as a separate option. The default is unchanged. The [training recipe](TRAIN-COVERAGE.md) and [numeric test rankings](coverage-orders.json) are available separately.

| Method | Strongest five in five | Ten in ten | Ten in 30 | Trips at nine in 30 | Fixed reviews per trip for 90% pooled | For every trip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scene coverage | 30/75 | 77/150 | 126/150 | 8/15 | 37 | 57 |
| SigLIP + Qwen | 30/75 | 77/150 | 123/150 | 6/15 | 46 | 61 |
| SigLIP | 23/75 | 69/150 | 116/150 | 5/15 | 51 | 75 |
| Apple Vision | 2/75 | 19/150 | 52/150 | 0/15 | 83 | 94 |

Compared with SigLIP + Qwen, the new method gained eight choices and lost five. Five trips improved, six tied and four got worse. The difference was +2 percentage points with a paired 95% interval from −4 to +8. Fifteen trips give limited evidence about how often this will generalize. The two rankings agreed at all 225 positions in the first 15. All methods scored every image.

The five-photo shortlists recovered 46 of all 150 choices. When comparing only my strongest five with the app’s first five, the overlap was **30/75**. In the first 30 the app recovered 70 of those 75 and 56 of the remaining 75. Trips 79 and 80 illustrate the distinction. The app found all ten choices in 30 yet none of the strongest five in five.

### Every trip

The first three measurements use Scene coverage. The ninth rank tells you how many photos the app would have to show to reach nine on that trip. The last four columns count exact matches in the first 30.

| Trip | Five in five | Ten in ten | Ninth rank | Scene coverage | SigLIP + Qwen | SigLIP | Apple Vision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 69 | 4 | 7 | 21 | 9 | 9 | 9 | 5 |
| 70 | 1 | 4 | 34 | 8 | 8 | 7 | 5 |
| 71 | 2 | 6 | 17 | 10 | 10 | 10 | 2 |
| 72 | 1 | 7 | 17 | 10 | 9 | 9 | 4 |
| 73 | 2 | 5 | 21 | 9 | 10 | 9 | 4 |
| 74 | 2 | 5 | 40 | 7 | 7 | 7 | 3 |
| 75 | 4 | 7 | 30 | 9 | 8 | 8 | 4 |
| 76 | 4 | 6 | 23 | 9 | 9 | 10 | 1 |
| 77 | 1 | 3 | 38 | 7 | 8 | 5 | 3 |
| 78 | 2 | 4 | 40 | 6 | 8 | 8 | 3 |
| 79 | 0 | 5 | 24 | 10 | 8 | 7 | 6 |
| 80 | 0 | 5 | 26 | 10 | 7 | 8 | 2 |
| 81 | 3 | 3 | 54 | 6 | 6 | 5 | 3 |
| 82 | 2 | 6 | 57 | 8 | 7 | 7 | 3 |
| 83 | 2 | 4 | 36 | 8 | 9 | 7 | 4 |

### How much the editor matters

Two repeat edits gave Scene coverage 131/150 each, with ten trips reaching nine in the same layout and nine in a shuffled layout. SigLIP + Qwen recovered 118 and 120, with five trips each. The new ranking found 81 of 88 choices shared by all three editors, up from 76. The gallery links directly to the seven misses.

Each repeat editor also chose twenty more photographs after locking ten. With the same layout their original ten shared **110/150** exact picks with mine. Extending to thirty recovered **145/150** of mine and met the goal on 14 trips. With the shuffled layout it was **100/150**, then **137/150** and 11 trips. These numbers describe other AI edits. Only the standalone offline ranking counts toward the app’s goal.

### Reproduce this trial

The [decision and weights](https://github.com/francisbrero/photo-scoring/commit/3f2f8f3) preceded sampling. Each remaining region provided one eligible contributor. All 15 trips were complete. We verified all 1,500 public source rows and [credits](coverage-trips.json), with eleven trips under CC BY and four under CC BY-SA. [The manifest](https://github.com/francisbrero/photo-scoring/commit/943995e) preceded viewing. [The main choices](https://github.com/francisbrero/photo-scoring/commit/8d0df52) and [both repeat edits](https://github.com/francisbrero/photo-scoring/commit/460fc87) were locked before running any ranking. Keep all 91 test trips out of training and model selection.

For counts, individual ranks, checks and uncertainty from the saved one-based positions, use the following command. No source images or model weights are needed.

```sh
uv run --offline --frozen python -m evals.selection.coverage_audit --frozen
```

For the full replay start with [the pinned public metadata](SCALE.md#sampling-and-assumptions) and [install the four image models](../../README.md#travel-editor). Use native Python on Apple silicon with macOS 15 or later. Run the download command only to restore missing photos. Public originals may become unavailable. Supply new destinations for the embedded previews and the test folders. Keep both local.

```sh
uv run --frozen --with pyarrow python -m evals.selection.coverage_audit --download-from "$METADATA"
uv run --offline --frozen python -m evals.selection.coverage_audit --verify
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
coverage_audit() {
  uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.coverage_audit "$@"
}
coverage_audit --gallery build/recall-lab/editor/COVERAGE-TRIPS.html
coverage_audit --replay-folders build/recall-lab/editor/coverage-test
coverage_audit --curves > build/coverage-results.json
cmp build/coverage-results.json evals/selection/coverage-results.json
```

Open `START.html` inside `coverage-test`. In **Check my picks** choose the batch’s **Photos** folder and **AI picks** reference folder, **Rank each folder separately**, **Travel editor · Scene coverage** and **Top 30%**. Leave burst grouping off. The guide includes the CLI equivalent. After the initial offline analysis, the packaged app and CLI independently replayed the saved features. We checked all 5,400 review positions across four methods, three references and fifteen trips. We compared the desktop order, CLI selection links, exact counts and the CLI’s ninth ranks against the frozen trial.

### Running the installed sample

After verifying the public photos above, install the example once. The command creates `~/.photo_score/examples/travel-15` with author credits and three sets of independent choices. It refuses to overwrite an existing sample. The app and CLI can also open the `coverage-test` folder directly.

```sh
uv run --offline --frozen python -m evals.selection.coverage_audit --install-sample
```

Choose **Check my picks → Load sample trips → First AI edit**. Check **Travel editor · Scene coverage**, **30%** per trip and grouping off, then choose **Start Triage**. The first run may need to analyze all 1,500 photos locally. Once the measurements are cached, **Use saved reviews** repeats the test without running any models. The [CLI equivalent](../../README.md#run-the-15-trip-test) uses `--travel-edit primary`.

We checked 1,500 originals and 450 copies by content. With saved measurements, the packaged Mac app showed every expected file in order and the CLI exported exactly the same files across 1,350 review slots. All 45 trip counts and the CLI ranks of the ninth choices matched. The first edit found 126/150 in 30 slots per trip, with 8 of 15 trips reaching nine. The second and shuffled edits each found 131, with 10 and 9 trips reaching nine respectively. Repeating this test checks the software. These trips remain excluded from fitting and model selection.

In 0.6.10, the counts above the folders separate the overall match rate from the number of folders that reach 90% within budget. The first trip scored 9/10. Use **Next folder below 90%** to inspect the seven shortfalls. We verified all seven jumps, all 1,350 previews and all three exported CLI summaries against the same references. A synthetic pair of trips scoring 10/10 and 8/10 checks that a 90% average cannot make the second trip pass.

We also extracted the 0.6.10 Mac ZIP into a separate directory and started with an empty database, the sample and the installed local models. On one Apple M4 Pro, **Start Triage** took 368 seconds to show the first results. **Use saved reviews** took 4.69 and 4.70 seconds on the other two edits. Each measurement starts at the button click and ends when the folder results appear. Download and setup times are excluded.

The cold run reproduced all 6,000 saved responses byte for byte. There were 1,500 each for Apple Vision scene features, SigLIP, Qwen Vision and the combined scene encoders. The earlier comparison also stored 1,500 standalone Apple aesthetic ratings. Scene coverage does not use them. The CLI repeated all three edits from a copy of the clean run’s database. It matched every selection, keeper count and ninth-pick rank without recomputing a response.

### Checking the opening in 0.6.11

The first five and the full ten in each edit are frozen separately. We now save the strongest group with each answer folder, independent of the order of its copies. The app and CLI read it only for comparison. The displayed overlap counts exact photos in both sets, in any order. Keep the 30-slot decision tied to the full ten.

| Scene coverage | Five vs five | Ten vs ten | Strongest five in 30 | All ten in 30 | Trips reaching nine |
| --- | ---: | ---: | ---: | ---: | ---: |
| First AI edit | 30/75 | 77/150 | 70/75 | 126/150 | 8/15 |
| Second edit | 38/75 | 78/150 | 68/75 | 131/150 | 10/15 |
| Shuffled edit | 36/75 | 78/150 | 69/75 | 131/150 | 9/15 |

We extracted the updated app and portable sample, then checked all four rankings on all three edits using saved measurements. All 5,400 desktop positions agreed with the frozen orders. The CLI exported the same photos. All 180 per-trip reports matched the four columns of counts and the rank of the ninth choice. The 7,500 cached measurements stayed unchanged. This verifies the comparison and leaves the selection algorithm unchanged.

### Comparing exact frames in 0.6.12

Choose **Compare edits** in a folder's results. Both rows use the original app ranking. The reference specifies a set of strongest pictures and a full set. Reordering the copies or changing which app photos are checked cannot affect these comparisons. **Differences only** removes frames that appear in both sets. On Trip 70 of the sample, one of the first five matches the primary strongest five. The other four appear at ranks 10, 12, 18 and 23.

Only previews from the initial shortlist and photos already opened in this test appear automatically. An individual reveal adds one new review. **Reveal page** charges once per distinct new frame on the current page, including frames that appear in both rows. An extra review can put a folder over its budget. It never gives credit for a missed keeper. The CLI flag `--compare-edits` lists the same ranks, relative filenames and membership without displaying previews. Those names stay out of the shareable summary.

Using the extracted Mac app and the CLI, I checked all 15 trips across all four rankings and three AI edits with their original measurements. All 5,400 selected positions, 360 equal-size comparisons and 180 ninth-choice ranks matched the frozen data. The desktop checks covered 7,172 displayed images and 1,586 covered positions with the different filters. Some images appear more than once. The CLI printed the expected 4,379 entries, counting a shared photo once in each comparison. All 7,500 measurements remained unchanged. This verifies the comparison using existing data. The ranking is unchanged.

### Checking all three AI edits in 0.6.13

Choose **All three AI edits** in **Check my picks** before loading the sample. In the CLI use `--travel-edit all`. The primary edit remains the target. For each trip the other two edits need ten original photos each. Both checks use the same initial shortlist. The app validates all three sets, checks for changes between loading and starting, and passes only the original photographs to the ranking step. No additional inference is needed. The comparison can reuse saved measurements.

| Same 30 slots per trip | First edit of 150 | Second edit of 150 | Shuffled edit of 150 | Unanimous picks of 88 |
|---|---:|---:|---:|---:|
| Scene coverage | 126 | 131 | 131 | 81 |
| SigLIP + Qwen | 123 | 118 | 120 | 76 |
| SigLIP | 116 | 118 | 117 | 74 |
| Apple Vision | 52 | 45 | 50 | 29 |

The unanimous column counts the photographs selected in all three ten-photo edits. Although Scene coverage recovered 92% of this subset, it still missed 24 of the first editor's 150 choices. Across all 15 trips only eight recovered nine or more. **Compare edits** marks the unanimous choices with **3/3** even when viewing the first five. This tells you about the full ten-photo edits. The top-five match is separate.

The extracted Mac app and local CLI reproduced all 1,800 selected positions, 60 trip reports and the frozen choices at five, ten and thirty. The 7,500 cached measurements stayed unchanged. The desktop checks verified 2,438 visible previews and 508 covered positions across the comparisons and filters. The CLI comparison printed 1,473 entries. Counts in the shareable summary exclude filenames and identities.

In a separate app profile with the original measurements, I used **Show missed unanimous picks** to reveal all seven on six trips. Trip 78 needed two additional reviews. The other five needed one each. I opened the same photos again and exported the results. The initial result remained 126/150. Only seven trips now satisfied both numeric limits because Trip 69, with nine matches in 30, had passed before its 31st review. This verifies how the review budget is charged. The extra frames are never included in the original result.

## Replaying all 91 trips

The [earlier 76 trips](OPENING.md#replaying-76-trips) and the [15 new ones](#fresh-result--20-december-2026) give 9,100 photos from 91 public albums. Only the last 15 were fresh for version 0.6.7. This replay measures the same four rankings on all 91 using the original ten picks for each album. It cannot replace a new trial.

| Ranking | Strongest five in five | Ten in ten | Ten in 30 | Trips reaching nine in 30 | Reviews for 90% pooled | For every trip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scene coverage | 208/455 | 447/910 | 770/910 | 46/91 | 38 | 87 |
| SigLIP + Qwen | 208/455 | 447/910 | 751/910 | 36/91 | 42 | 83 |
| SigLIP | 181/455 | 417/910 | 715/910 | 31/91 | 46 | 95 |
| Apple Vision | 41/455 | 152/910 | 365/910 | 0/91 | 87 | 99 |

Scene coverage preserved the first 15 positions on every trip. It replaced 391 slots across 90 trips, gaining 48 picks and losing 29. It found more on 30 trips, the same number on 45 and fewer on 16. Thirteen trips crossed nine matches and three fell below nine. In the first 76 alone it found 644/760, with 38 trips reaching nine. The full set includes 19 perfect trips, 27 with nine, 28 with eight, 12 with seven and five with fewer than seven. All trips get the same 30 slots, even if a different limit would bring overall recall to 90%.

**How repeatable is that result?** With the same shortlist and a second independent AI edit, Scene coverage recovered 759/910 and passed 48 trips. The editor who saw the photos in shuffled order gave 752/910 and 39 passing trips. Only 27 trips passed on all three edits. The app found 420/460 unanimous choices, 210/249 primary choices shared with one other editor and 140/201 chosen by the primary editor alone. The unanimous count leaves out almost half the target choices.

The second editor’s own 30 choices recovered 868/910 primary picks and reached nine on 84 trips. The shuffled editor’s 30 recovered 808/910 and reached nine on 58 trips. The ten-photo edits alone shared 620/910 and 549/910 with the primary. Presentation and editorial variation matter even when the editor uses the same brief.

### Reproduce the replay

Recompute every score from the [first 76 complete rankings](coverage-history.json), the [last 15](coverage-orders.json) and the fixed edits. The saved numbers are positions from 1 to 100 in ascending file digest order within each trip. This command needs no images, model weights or Apple hardware.

```sh
uv run --offline --frozen python -m evals.selection.travel_regression --frozen
```

In desktop 0.6.8, **Selection benchmarks → Replay 91 trips** shows the [saved curves](history-results.json) at 20 budgets, separately for all three edits. The four rankings stay fixed. For an optional grouping comparison we identified [89 groups](coverage-groups.json) with multiple photographs on 33 trips. Moving additional frames to the end of each shortlist changed the primary result for Scene coverage from 770 to 769 in 30 slots, still with 46 trips reaching nine. The first five matched 208 of the 455 strongest picks either way. The grouping comparison is exploratory.

The following commands check every displayed count. Where grouping has no effect, the report uses the same counts for both settings. To also recompute the groups and rankings on the original photos, replace `--frozen --curves` with `--coverage --curves` and add `--extra siglip` before `python`. Both runs produced identical report files.

```sh
mkdir -p build
uv run --offline --frozen python -m evals.selection.travel_regression --frozen --curves > build/travel-curves.json
cmp build/travel-curves.json evals/selection/history-results.json
```

For an actual rerun, prepare the two sets of albums linked above and install the models. The command below uses a separate `coverage-history/eval.db` in the local evaluation directory. It keeps the photos and the results on this computer. Use new destinations for both outputs. The HTML gallery includes previews, and each of the seven batches in the test guide fits in a single desktop run.

```sh
uv run --offline --frozen --extra siglip python -m evals.selection.travel_regression \
  --coverage --gallery build/recall-lab/editor/ALL-91.html \
  --replay-folders build/recall-lab/editor/all-91-test > build/all-91.json
```

The replay using local features matched all 36,400 saved positions. The offline gallery displayed the expected counts across all four rankings, three edits and six budgets. Each image preview decoded.

We also ran all **84 combinations** of seven batches, four rankings and three AI edits in both the packaged 0.6.7 Mac app and the installed CLI. Each used a separate copy of the cached ratings for the 9,100 photos. Across 32,760 review slots per interface, the desktop displayed each expected file in order and the CLI exported exactly the expected files. All folder hit counts and the CLI ranks of the ninth choices matched the replay. We checked each reference copy against its original by content. This tests selection, presentation and export with saved ratings. The fresh scoring test above covers the newest 15 trips.
