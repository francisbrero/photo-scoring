# Which five photographs should open a travel edit?

## Study plan · 20 December 2026

At a 5% budget the app shows only five photographs out of 100. A strong photograph at position 20 helps the 30% recall score but the photographer never sees it in a short edit. The [larger training run](SCALE.md#would-the-extra-data-help-a-shorter-edit) suggested that changing the order of the first thirty could help. Its gain at five was uncertain.

We will keep working on the [primary recall goal](../../docs/plans/keeper-recall.md#what-remains-after-063). This separate experiment cannot improve that metric. It tests whether we can improve the first few suggestions without costing the user a single frame at 30%.

1. Preserve the existing first 30 as a set and leave the rest of the ranking unchanged. Produce one order for the collection at all budgets. With a variable number of photos, the protected size is the integer 30% limit. Use only the same local image analysis available to Travel editor · SigLIP + Qwen.
2. Keep the 142 development trips, both original edits and their five folds. Exclude each album and all training examples in its fold from the entire fit. Exclude Amsterdam from fitting. Do not fit on the twelve new edits from the [repeatability study](RELIABILITY.md), test trips, their reserve regions or personal photos.
3. Investigate how much the strongest choices and the first ten agree with a common ranking. Try learning the strongest five directly and compare them with the current ranking and a model that learns all three budgets. Check for redundant suggestions using the same near-duplicate controls as the app.
4. For a useful short-budget candidate, look for a gain of at least two percentage points at five and one point at ten. This means at least **656/1,420** and **1,416/2,840** against the released 627 and 1,387. Require gains on both references and at least three folds at each size, and no loss in the combined counts at 15, 20 and 25. Verify exactly the same 30 photographs on every trip.
5. Before judging any candidate on new photographs, freeze the method, weights, sampling and reporting rules. Keep results at five and ten separate from recall at 30. A short-budget improvement alone cannot satisfy the primary goal. Continue to require at least nine of ten exact photographs on each new trip.

## What changed when we trained for five and ten separately?

We kept the first 15 frames of the released ranking as a set. We trained two logistic models to put the strongest photographs first, then bring forward choices on which editors agree. Each read the same 381 measurements used by the [visual model](VISUAL.md), recomputed with the 192 extra [training trips](SCALE.md). The target for the first model was the fraction of edits naming the frame among the strongest five. For the second it was the square of the fraction including the frame in ten. Count both original edits, the two longer edits and the [single-sheet edit](LEARNING.md) where available. Each training trip had equal weight. The penalties were 400 and 100 respectively.

On the original two edits of each withheld trip, this gave **657/1,420** in five slots and **1,421/2,840** in ten. The gains were +9 and +21 on the two references at five, +13 and +21 at ten. Fold differences were +3, −3, +7, +17, +6 and −5, +10, +4, +13, +12 respectively. The exact set stayed the same for every trip at 15 slots and beyond. The same comparison on the 96 and 192 extra trips, each time excluding the trip's whole fold, gained 21 and 30 matches at five and one and 59 at ten. These comparisons are exploratory. We tried many variants, including individual models, blends, trees, attention and reordering 30 frames.

**Why keep investigating?** We reviewed pairs among the five picks with similarity above 0.80 in Apple Vision or the mean of Apple Vision and SigLIP. There were 67 distinct pairs across the two methods. Without seeing which method produced each pair, the assistant marked 24 as repeating the same story. Twelve occurred in the original rankings and 20 in the new ones. Some new pairs showed almost the same subject and composition, including a train entering the snow and two drifting cars. This is a material drawback for a short edit. Keep the existing app unchanged while testing stronger protection against repeats.

### Reproduce the short comparison

Prepare the [visual caches](VISUAL.md#reproduce-the-development-comparison) and the [extra training data](SCALE.md#reproduce-the-training-comparison). The first command writes a new file with the ranking of each development trip from a model that excluded that trip's fold. The second command uses these rankings as its starting point and makes a separate fit for each fold. Use a fresh output path.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual --validation-orders build/validation-orders.json
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.shortlist build/validation-orders.json
```

At prediction time the [experiment](shortlist.py) uses the first model for positions 1–5 with coverage 0.25, and the second model for positions 6–15 with coverage 0.4. The first five retain the existing duplicate penalty and add a penalty of up to six points as either mean similarity rises from 0.85 to 0.925 or Apple Vision similarity rises from 0.86 to 0.935. The same scores and penalties apply regardless of the requested budget. Positions 16–100 keep their original order.

## Study plan for repeated scenes

1. Use only the 429 permitted training trips. On each, sort the 4,950 unordered pairs by decreasing mean Apple Vision and SigLIP cosine similarity. Break ties in file hash order. Sample two distinct pairs from each rank range of 1–10, 11–40, 41–100, 101–250 and 251–600 inclusive. Exclude all rankings, filenames, edit decisions, dates and test pictures from the presentation.
2. Ask an independent assistant to label each pair as distinct, the same story in two different images, or near substitutes. Ask a second assistant to label two pairs on every trip to measure agreement. Randomize the display order and left or right placement. Commit the labels before fitting. Keep the 67 exploratory judgments separate.
3. Use the same five folds. Fit the relationship between visual measurements and those labels entirely outside each validation fold. Compare with simple similarity rules. Check matches at five and ten, the number of close pairs, and the 30-frame invariant. For a method that qualifies, review the repeated scenes before deciding whether to spend a new test set. Reuse no test pictures for development.

## How often did the editors see a repeat?

Three independent AI editors each reviewed 1,716 pairs. They saw anonymous thumbnails and no scores. The question was whether to include both images in a five-picture essay. They judged repetition only. An image can tell a different story and still be a poor photograph. A rating of 0 denotes distinct stories, 1 means the same story with a noticeable change in framing, timing or angle, and 2 means nearly interchangeable frames.

| Pair by similarity rank | Distinct | Same story | Near substitute |
| --- | ---: | ---: | ---: |
| 1–10 | 42 | 538 | 278 |
| 11–40 | 139 | 661 | 58 |
| 41–100 | 275 | 570 | 13 |
| 101–250 | 437 | 419 | 2 |
| 251–600 | 567 | 291 | 0 |

These are the first judgments on the 4,290 pairs. We deliberately sampled similar pairs far more often than an arbitrary pair in an album. The proportions apply to this sample.

On the 858 pairs rated twice, the editors agreed on the three-way label **758 times (88.3%)**. They agreed on whether the story repeated **783 times (91.3%)**. All disagreements were between adjacent labels. This agreement measures labeling consistency. It gives no credit toward the nine exact picks required in 30 slots.

The [labels](repetition-labels.json) list two one-based frame numbers in file hash order, similarity rank, first judgment and a second one where available. To reproduce the sample assignments and table without any images or model downloads, run `uv run --offline --frozen python -m evals.selection.repetitions`. The [sampling code](repetitions.py) also reconstructs each pair from its two similarity matrices.
