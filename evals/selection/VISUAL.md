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

Use a new output file. The fitted archive contains numeric coefficients. It excludes photos, per-photo features, identifiers, answers and private settings. The SHA-256 of the [frozen model](_visual.npz) is `80df3ef66d0a1717bb19c069bbd18c302c0b558b04c4a8210eba59dfbf5dc393`. Numerical libraries and hardware can affect a new fit. Use the frozen model for comparisons.

## Decision before opening new trips

1. Keep the final 237-trip model fixed. Compare it to the shipped 0.6.2 Travel editor · SigLIP and to Apple Vision. Turn grouping off. Give all three methods identical photos and review budgets. Freeze the model and this protocol before drawing photos.
2. Continue the [reserve split](EDITOR-EXPANSION.md#decisions-before-looking-at-more-images) after z032. There are two unused first contributors and fourteen second contributors in the first two passes over the reserve cells. Visit them in that order, using the existing contributor order within each pass. Take the next **up to 16** complete trips with one new contributor per cell in this trial. A second contributor can share a region with an earlier test. All reserve regions remain outside expansion training.
3. Use the same licensing, availability, placeholder and duplicate checks. Exclude exact files and exact decoded 48-pixel thumbnails from earlier inputs. Never exclude an album for content, quality or difficulty. Commit the new inputs before looking at them.
4. I will view all 100 photos per trip in numbered sheets in content hash order. Follow the [same travel brief](EDITOR.md#protocol-fixed-before-reviewing-photos) without any metadata, scores or prior selections. Commit my own ten choices, strongest five first, before ranking any test trip.
5. To offer this extra model in the app, require a complete ranking on each new trip, **more exact matches** in the first 30 across all the trips and no decline in total matches at five or ten slots or in the number of trips reaching nine. Check both the desktop and CLI orders before release. If the comparison misses these checks, keep the current app ranking.
6. Publish the outcome for every new album. Use 20,000 paired resamples of whole trips with seed 20261220 for a descriptive 95% interval on the change in overall recall. **The goal still requires at least nine matches in 30 slots on each trip.** Do not use any of the test results to tune another model.
