# Which of two photographs would the editor pick?

## Development · 20 December 2026

The original 142 trips have two independent ten-photo edits each. We also have [96 training-only albums](LEARNING.md#additional-training-data-plan) from different contributors. The strongest candidate recovered **2,351 of 2,840 exact selections (82.78%)** in the first 30 pictures. It reached nine on **136 of 284 edits**. Each new album still has to reach nine to meet the goal.

| Fit | Strongest in five | Matches in ten | First edit in 30 | Repeat in 30 | Combined in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.6.2 recipe | 593 | 1,338 | 1,135 | 1,136 | 2,271 | 97 |
| 0.6.2 recipe with 96 more contributors | 612 | 1,361 | 1,140 | 1,135 | 2,275 | 100 |
| Add Qwen image features and estimate inclusion | 617 | 1,385 | 1,165 | 1,172 | 2,337 | 132 |
| Also compare pairs within each trip | 627 | 1,387 | 1,172 | 1,179 | 2,351 | 136 |

On each of the five folds, the 0.6.2 recipe recovered 439, 458, 447, 461 and 466 selections. The last row recovered 464, 472, 465, 482 and 468. Across the two edits of each trip, 58 trips improved, 53 tied and 31 lost matches. The ninth pick was at position 35.26 on average, down from 38.06. The model cleared the [screen for a new comparison](../../docs/plans/keeper-recall.md#what-remains-after-062). All 40 earlier test trips and all personal photographs stayed outside fitting and model selection.

The two editors agreed on 871 photos. The new ranking found 798 of those, up from 762. Of the 1,098 photos chosen by only one editor, the gain was much smaller, from 747 to 755. Consensus is useful for diagnosing the improvement. **Every independent selection still counts**, even when the editors disagree.

We used these folds repeatedly to develop the method. We tried other visual summaries, fitting a single model for each of the two objectives, changing the weights of selections in the first five and the wider review list, and approximating recall directly with a smooth cutoff. The selected method is a development result. We need unseen photographers and frozen references to assess its value.

## How it works

1. Use the same [fold assignments](LEARNING.md#additional-training-data-plan) as the 0.6.2 training extension. Exclude Amsterdam from fitting. Every example associated with a validation region in the expansion dataset stays out of that fold's training. There are 237 eligible trips for the final fit.
2. Keep the two [SigLIP projections and the quadratic model](CONTENDERS.md#development-only--19-december-2026). They use the original long edit on each of the 141 eligible initial trips and both long edits for each added trip.
3. Use only the visual encoder from [Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) in a [pinned MLX conversion](https://huggingface.co/mlx-community/Qwen3-VL-Embedding-2B-4bit/tree/c713a965783416b9467b419f2d14ca6445847455). A photo fits inside 288 by 288 pixels before patching. Keep the mean final visual tokens, the mean intermediate tokens from layer 18 and the per-channel variation of the normalized final tokens. Store unit vectors in half precision. A check of one image per development album across eleven patch shapes gave exactly the same saved vectors as the original encoder in all 238 cases.
4. Fit a separate projection from these three summaries and the SigLIP rating using both long edits on every training trip. For the two long edits, the first ten choices establish which photos are still available. They add no loss. The remaining twenty each have weight 0.25 per edit. Keep the original short edits and their weights.
5. Predict on withheld training trips to assemble 381 inputs for the last two fits. These include the prior 212 features plus information about the additional projections, how the two branches agree and the strengths of neighboring frames. In each outer validation fold, every inner fit also excludes that entire outer fold.
6. Estimate both the chance of inclusion and which photograph wins in a comparison between two frames from the same collection. For a photo chosen in a fraction `y` of the edits and an alternative chosen in fraction `z`, the comparison has weight `y × (1 − z) / 90`. Use logistic losses with the same regularization on both fits. Normalize the resulting three score lists within each folder. Give the quadratic projection 25% and the other two scores 37.5% each. Keep the existing coverage penalty and the separate early adjustment for very similar scenes.
7. Keep model parameters separate from the references. Ranking uses the photographs alone. The extra checkpoint is a separate 1.78 GB download for the experiment. No language model runs at ranking time.

## Reproduce the development comparison

Install the [development albums and SigLIP caches](LEARNING.md#additional-training-data-plan) first. Use native Apple Silicon and the environment described in [the previous fit](CONTENDERS.md#reproduce-the-fit). Only the first command needs network access once the Python environment is ready. It checks the checkpoint against the pinned size and SHA-256. Omit `--download` to require a local copy. The features and the optional model file stay under the ignored `build` directory.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --frozen --extra siglip python -m evals.selection.visual_features --download
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual --out build/recall-lab/editor/visual/fit.npz
```

Use a new output file. The fitted archive contains numeric coefficients. It excludes photos, per-photo features, identifiers, answers and private settings. The SHA-256 of the [frozen model](../../photo_score/triage/_visual.npz) is `80df3ef66d0a1717bb19c069bbd18c302c0b558b04c4a8210eba59dfbf5dc393`. Numerical libraries and hardware can affect a new fit. Use the frozen model for comparisons.

## Decision before opening new trips

1. Keep the final 237-trip model fixed. Compare it to the shipped 0.6.2 Travel editor · SigLIP and to Apple Vision. Turn grouping off. Give all three methods identical photos and review budgets. Freeze the model and this protocol before drawing photos.
2. Continue the [reserve split](EDITOR-EXPANSION.md#decisions-before-looking-at-more-images) after z032. There are two unused first contributors and fourteen second contributors in the first two passes over the reserve cells. Visit them in that order, using the existing contributor order within each pass. Take the next **up to 16** complete trips with one new contributor per cell in this trial. A second contributor can share a region with an earlier test. All reserve regions remain outside expansion training.
3. Use the same licensing, availability, placeholder and duplicate checks. Exclude exact files and exact decoded 48-pixel thumbnails from earlier inputs. Never exclude an album for content, quality or difficulty. Commit the new inputs before looking at them.
4. I will view all 100 photos per trip in numbered sheets in content hash order. Follow the [same travel brief](EDITOR.md#protocol-fixed-before-reviewing-photos) without any metadata, scores or prior selections. Commit my own ten choices, strongest five first, before ranking any test trip.
5. To offer this extra model in the app, require a complete ranking on each new trip, **more exact matches** in the first 30 across all the trips and no decline in total matches at five or ten slots or in the number of trips reaching nine. Check both the desktop and CLI orders before release. If the comparison misses these checks, keep the current app ranking.
6. Publish the outcome for every new album. Use 20,000 paired resamples of whole trips with seed 20261220 for a descriptive 95% interval on the change in overall recall. **The goal still requires at least nine matches in 30 slots on each trip.** Do not use any of the test results to tune another model.

## Fresh result · 20 December 2026

**The 90% goal is still open.** Travel editor · SigLIP + Qwen recovered 106/130 picks (81.54%) in 390/1,300 reviews. It reached at least nine matches on four of thirteen trips. Giving both sides exactly ten slots produced 65 matches (50%). Nine each would require 117 matches distributed across the thirteen trips.

| Ranking | Strongest in five | Matches in ten | Strongest in 30 | All picks in 30 | Trips with 9+ | Mean position of ninth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SigLIP + Qwen | 33/65 | 65/130 | 59/65 | 106/130 | 4/13 | 41.46 |
| SigLIP · 0.6.2 | 32/65 | 61/130 | 57/65 | 104/130 | 4/13 | 42.85 |
| Apple Vision | 8/65 | 23/130 | 29/65 | 55/130 | 0/13 | 76.08 |

The combined model gained matches on three trips, lost matches on three and tied on seven. The estimated gain was 1.54 percentage points. The paired 95% interval runs from −4.62 to +8.46 points. For the ninth match the difference was −1.38 photos with an interval of −5.08 to +2.46. Both intervals include zero. The model meets the criteria above for an optional download. The existing defaults stay in place.

At a fixed budget across all trips, the combined model would need 42 photos per trip to reach 90% pooled recall and **83** to reach 90% everywhere. Both are over budget. It recovered 59 of my 65 strongest choices within 30 slots, but only 47 of my next 65. Counting only the strongest choices would change the goal.

### All new trips

The first four measurements are for the combined ranking. The two controls each get the same 30 review slots. Budget for nine is the position where the ninth exact match appears.

| Trip | Strongest in five | Matches in ten | In 30 | Budget for nine | SigLIP alone in 30 | Apple Vision in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 33 | 3 | 6 | 8 | 32 | 8 | 7 |
| 34 | 3 | 6 | 10 | 24 | 10 | 5 |
| 35 | 2 | 4 | 9 | 29 | 9 | 2 |
| 36 | 2 | 5 | 8 | 35 | 8 | 1 |
| 37 | 3 | 4 | 7 | 83 | 6 | 3 |
| 38 | 3 | 5 | 7 | 44 | 8 | 4 |
| 39 | 2 | 5 | 9 | 30 | 7 | 5 |
| 40 | 3 | 5 | 7 | 47 | 8 | 4 |
| 41 | 3 | 5 | 8 | 31 | 10 | 7 |
| 42 | 4 | 5 | 8 | 71 | 8 | 5 |
| 43 | 2 | 4 | 8 | 40 | 5 | 4 |
| 44 | 1 | 6 | 8 | 44 | 8 | 6 |
| 45 | 2 | 5 | 9 | 29 | 9 | 2 |

### What was held out

- We [froze the model and protocol](https://github.com/francisbrero/photo-scoring/commit/5f0e789) before the new draw. Of the 16 planned contributors, 13 had complete albums. Three were unavailable before editing. The [13 contributors](visual-trips.json) were new. Eleven shared a reserve region with an earlier test, two came from new regions. Six albums used CC BY photos and seven used CC BY-SA. Attribution and source indices accompany the local data.
- The [input lock](https://github.com/francisbrero/photo-scoring/commit/71e4138) preceded the edit. The 1,300 inputs were absent from the evaluation cache. All 29,300 development and test images were distinct by file digest and decoded 48-pixel thumbnail. No private photographs enter the benchmark.
- I reviewed the 100 photos per trip in hash order on numbered contact sheets. I recorded [my ten picks, strongest five first](https://github.com/francisbrero/photo-scoring/commit/0a3d0d3), before running the models. There was no opportunity to revise answers after scoring. All 13 albums and every original choice remain in the denominator.
- The paired intervals use `numpy.random.default_rng(20261220).integers(0, 13, (20000, 13))`. For each draw average the within-trip differences in numeric trip order. Multiply the match differences by ten to get percentage points and take the 2.5th and 97.5th percentiles across draws. These are descriptive estimates on this sample.

### How repeatable were my choices?

Two [independent repeat editors](https://github.com/francisbrero/photo-scoring/commit/71306d0) chose their strongest five, five more and twenty alternatives. Each worked from numbered photos without access to the original answers or model output. In the same presentation order, the second editor's ten shared 90 of my 130 choices. Their 30-photo shortlists contained 124, passing twelve trips. After shuffling, a separate editor shared 81 exact choices at ten and recovered 114 at 30, passing eight trips. The difference includes both order and editor variation.

All three editors put 63 identical frames in their top tens. The app found 59 of those. It missed four unanimous choices and twenty other primary choices. The app's fixed 30-photo shortlists contained 103 of the same-order editor's 130 picks and 107 of the shuffled editor's. The official result uses the original choices throughout.

### Reproduce this comparison

Use the [source manifest](visual-trips.json), [primary edits](visual-edits.json), [repeat edits](visual-repeats.json) and [saved counts](visual-results.json). To obtain missing photos, replace `--verify` with `--download-from /path/to/metadata.parquet` using the [pinned metadata](EDITOR-EXPANSION.md#reproduce-this-comparison). Install [SigLIP](../../README.md#travel-editor) and the [research checkpoint](#reproduce-the-development-comparison). The audit uses its own features directory. The desktop and CLI share a separate download. Prepare the frozen Python environment with SciPy 1.17.1 before going offline. Export keeper folders once and choose new gallery filenames.

```sh
uv run --offline --frozen python -m evals.selection.visual_audit --verify
uv run --offline --frozen python -m evals.selection.visual_audit --export-picks
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.visual_audit --gallery build/recall-lab/editor/VISUAL-TRIPS.html
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.visual_audit --curves
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.repeatability --visual
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.misses --visual --out build/recall-lab/editor/MISSES-VISUAL.html
```

Open **Triage → Travel editor · SigLIP + Qwen**, set up both downloads and leave extra burst grouping off. In **Check my picks** compare an album with its matching folder under `visual-keepers`. To run the same comparison on the command line after installing the two models, use a new output directory and report.

```sh
root=build/recall-lab/editor/expansion
uv run --offline --frozen --extra siglip photo-score triage \
  -i "$root/albums/z033" --keepers "$root/visual-keepers/z033" \
  -o "$root/combined-z033" --backend apple-siglip-qwen --top 30% \
  --test-summary "$root/z033-summary.txt"
```

The SHA-256 of the primary JSON from `visual_audit` with no flags is `f0069db6cf65c2c7386b0a0d4816e0c1a7118f679ac075b2f795f2392e694864`. The [NumPy implementation](../../photo_score/triage/second_pass.py) matched the SciPy research ranking in all 15,500 positions across the 142 cross-validated development trips and 13 new trips.

The packaged Apple silicon app and native command line ran on the same 13 trips under separate profiles. Their saved rankings, visible selections and keeper counts matched the research results on all 1,300 photos. The app retained access to both sets of saved features across restarts and after removing the optional models. The ranking uses the visual part of Qwen only. Scoring a library and shortlisting for a travel essay still have different purposes. Choose **Library scores** for the same order as the scored grid.

## Replay across all 53 public test trips

This is a regression check. Only the last 13 trips were a new prospective test for this release. We reused the original edits for all 53, with identical budgets and no burst grouping. At 30% the new method found **444/530 (83.77%)**, passing **23/53** trips and recovering 238 of 265 strongest choices and 206 of the remaining 265. When both sides chose ten, they shared **258/530 (48.68%)**.

The last two columns give the minimum fixed number of reviews per 100 photos to reach 90% across the pooled picks or on every trip. Neither is used to extend the official shortlist. The first simple heuristic, Quick · Standout, recovered 168. Reviewing 30 uniformly random photos would recover 159 in expectation.

| Offline ranking | Strongest in five / 265 | In ten / 530 | In 30 / 530 | Trips with 9+ / 53 | Pooled 90% | Every trip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SigLIP + Qwen | 124 | 258 | 444 | 23 | 41 | 83 |
| SigLIP · 0.6.2 | 117 | 244 | 426 | 19 | 43 | 95 |
| SigLIP · 0.6.1 | 114 | 241 | 418 | 17 | 46 | 94 |
| SigLIP · 0.6.0 | 96 | 226 | 395 | 13 | 55 | 78 |
| Travel editor · Curator | 91 | 199 | 370 | 4 | 55 | 80 |
| Curator | 50 | 124 | 274 | 1 | 80 | 94 |
| Apple Vision + Curator | 43 | 105 | 233 | 0 | 81 | 98 |
| Apple Vision | 30 | 92 | 217 | 0 | 86 | 98 |
| Travel highlights | 33 | 90 | 216 | 0 | 86 | 98 |
| Quick · Standout | 25 | 72 | 168 | 0 | 88 | 99 |
| Quick · Portfolio | 19 | 62 | 167 | 0 | 88 | 99 |
| Technical quality | 11 | 54 | 157 | 0 | 90 | 97 |

Prepare the [previous 40 trips](CONTENDERS.md#regression-check-across-all-40-trips) and the 13 above. The following command also needs Curator for the controls. Omitting `--controls` retains the SigLIP series and Apple Vision. Omit `--visual` to replay just the previous 40 without the new model.

```sh
uv run --offline --frozen --extra siglip --extra curator --with scipy==1.17.1 python -m evals.selection.travel_regression --visual --controls --gallery build/recall-lab/editor/ALL-53.html
```

## Do the misses persist across independent edits?

### Plan before filling the eight missing pairs · 20 December 2026

Keep all 53 primary edits and the released rankings fixed. The 45 most recent trips already have one independent follow-up edit in file digest order and another with the photos shuffled. Obtain corresponding edits for the original eight. These are descriptive checks on the historical results. Keep every answer out of model selection and training.

1. Use the [same brief](EDITOR.md#protocol-fixed-before-reviewing-photos) for each trip. Two editors see only anonymous numbered sheets of 50. Neither sees rankings, other edits, the two earlier follow-ups for Istanbul and New York, or which albums they are editing.
2. Display the first set in file digest order. Sort the second by the SHA-256 digest of `repeat-1/{trip}/{j}` where `j` is the zero-based file digest position. Each editor locks ten in order of five strongest then five others. Once the ten on every trip are fixed, ask for 20 additional alternatives without changing the ten.
3. Use the same frozen 30-photo shortlist for three separate comparisons per trip. Show recall against each editor, agreement at equal list sizes, trips passing for all three and the number of primary misses that the other two editors also selected. Report trip counts without treating the three edits as independent albums. Compare with the repeat editors’ own thirty against the primary ten.
4. Preserve the earlier eight-trip results. The historical replay for SigLIP + Qwen still has just thirteen prospective trials. None of the repeat comparisons is a fresh trip test.

### Results across three edits of each trip

The app missed **27 photographs that all three editors picked**. This points to a selection problem even where individual taste played a smaller role. SigLIP + Qwen reached nine against all three edits on only **7/53 trips**. On 19 trips it fell short on all three.

| Independent reference | Strongest in five / 265 | Matches in ten / 530 | In 30 / 530 | Recall | Trips with 9+ / 53 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original test | 124 | 258 | 444 | 83.77% | 23 |
| Repeat A, same order | 122 | 250 | 428 | 80.75% | 19 |
| Repeat B, shuffled | 114 | 248 | 419 | 79.06% | 16 |

Across all three edits, 1,291 of 1,590 choices appeared in the first 30 (81.2%). A descriptive 95% interval was 78.4–83.9% in 20,000 bootstrap resamples of the 53 trips, keeping all three edits together (NumPy default generator, seed 20261220). This describes sensitivity to which trips we sampled. It does not account for shared destinations or for having seen earlier results.

| Other editors who also picked each original choice | Original choices | Found | Missed |
| --- | ---: | ---: | ---: |
| Both | 265 | 238 | 27 |
| One | 154 | 129 | 25 |
| Neither | 111 | 77 | 34 |

Repeat A’s own shortlist of 30 recovered 504 of the original 530, with 50 trips reaching nine. Repeat B recovered 467 with 32 reaching nine. With ten choices on each side they shared 360 and 324 with the originals. Both the presentation order and the AI session changed between repeats. The primary metric still counts every original choice.

The [first eight follow-ups](original-repeats.json) use the same schema as the other three trials. Running the following after [preparing the 53 trips](#replay-across-all-53-public-test-trips) adds both follow-up edits to the offline gallery. Changing **AI edit** never changes the ranking. **View shared misses** opens the exact photographs that all three chose and the current shortlist omitted. Use the arrow keys to browse and **Open this trip** to see a miss in context.

```sh
uv run --offline --frozen --extra siglip --extra curator --with scipy==1.17.1 python -m evals.selection.travel_regression --visual --controls --repeats --gallery build/recall-lab/editor/ALL-53-REPEATS.html
```

An independent count from the embedded gallery matched every table, including the review counts needed for 90%. The original gallery and the repeat comparison agreed on all 63,600 ranking positions across the twelve methods. We checked every editor, method and trip combination in an offline browser.

## Run a whole test set in Photo Scorer

The [53 public test trips](#replay-across-all-53-public-test-trips) can be replayed without marking photos. The export creates four batches with at most 1,600 photos each. Each batch contains a `Photos` folder and three independent keeper folders. These are private local copies. The extra space needed on this machine was about 484 MiB. Keep the originals and attribution records from the study.

After preparing all the trips and local features, use a new destination.

```sh
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.travel_regression \
  --replay-folders build/recall-lab/editor/replays
```

1. Open `build/recall-lab/editor/replays/START.html` locally. Start with **Trips 33–45** and **Original AI edit**. Use **Check my picks** on the desktop, then **Browse** for `Photos`. Use **Choose keeper folder** for `AI picks`. The app should show 1,300 photos and 130 matched keepers.
2. Select **Travel editor · SigLIP + Qwen**, **Top 30%** and **Rank each folder separately**. Leave **Show one per burst first** off. Check the preview for 13 limits of 30 each. Run triage. The initial result should find 106 of 130, with four trips meeting the threshold. Additional reviews count toward the budget.
3. Keep the same input to try **Second edit** or **Shuffled edit**. The first ten choices per editor count. No alternatives enter the keeper folders. The guide updates the expected counts and includes an equivalent CLI command for each choice. These are historical replays. The new path and filenames do not create an independent test.

We replayed all four batches with each reference using saved image analysis and separate empty test histories in the packaged 0.6.4 app and CLI. We checked all 5,300 photos, 1,590 keeper copies and 159 per-trip outcomes. The desktop order and the CLI’s selected files agreed with the 30 expected photos in all cases. Changing references left every shortlist unchanged.
