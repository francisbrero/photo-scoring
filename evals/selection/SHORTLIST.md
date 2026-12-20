# Which five photographs should open a travel edit?

## Study plan · 20 December 2026

At a 5% budget the app shows only five photographs out of 100. A strong photograph at position 20 helps the 30% recall score but the photographer never sees it in a short edit. The [larger training run](SCALE.md#would-the-extra-data-help-a-shorter-edit) suggested that changing the order of the first thirty could help. Its gain at five was uncertain.

We will keep working on the [primary recall goal](../../docs/plans/keeper-recall.md#what-remains-after-063). This separate experiment cannot improve that metric. It tests whether we can improve the first few suggestions without costing the user a single frame at 30%.

1. Preserve the existing first 30 as a set and leave the rest of the ranking unchanged. Produce one order for the collection at all budgets. With a variable number of photos, the protected size is the integer 30% limit. Use only the same local image analysis available to Travel editor · SigLIP + Qwen.
2. Keep the 142 development trips, both original edits and their five folds. Exclude each album and all training examples in its fold from the entire fit. Exclude Amsterdam from fitting. Do not fit on the twelve new edits from the [repeatability study](RELIABILITY.md), test trips, their reserve regions or personal photos.
3. Investigate how much the strongest choices and the first ten agree with a common ranking. Try learning the strongest five directly and compare them with the current ranking and a model that learns all three budgets. Check for redundant suggestions using the same near-duplicate controls as the app.
4. For a useful short-budget candidate, look for a gain of at least two percentage points at five and one point at ten. This means at least **656/1,420** and **1,416/2,840** against the released 627 and 1,387. Require gains on both references and at least three folds at each size, and no loss in the combined counts at 15, 20 and 25. Verify exactly the same 30 photographs on every trip.
5. Before judging any candidate on new photographs, freeze the method, weights, sampling and reporting rules. Keep results at five and ten separate from recall at 30. A short-budget improvement alone cannot satisfy the primary goal. Continue to require at least nine of ten exact photographs on each new trip.
