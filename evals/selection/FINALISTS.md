# Choosing between two plausible frames

## New annotation plan · 21 December 2026

The [earlier preference model](PREFERENCE.md) mostly learned on very close neighbors and pairs sampled at random across a trip. In a real edit two photographs have often already cleared a first review. On the [repeated pairs](CUT.md#when-a-full-edit-included-just-one-photograph) in the app’s five, the frame favored by both pair reviewers matched the single survivor of the primary edit 50 times in 56. The app’s order matched it 44 times on the same pairs. Test whether a local model can learn that distinction **without seeing the development judgments**.

### New sample

Use only the 288 [training trips](VOTES.md), their four independent ballots and the ordinary image measurements. The original 142 comparisons, test trips, personal photos and rankings from models trained on any of them cannot determine which training examples to show. Use the same one-based frame numbers in digest order. On each trip take 20 distinct pairs. Exclude every pair from the [first training exercise](STORIES.md). No new grade can change any reference choice.

1. **Opening**, six pairs. Consider frames either of which could plausibly start the edit. Both must occur in the union of the four ten-photo selections. Prefer pairs that co-occurred in any first five, then any first ten, then other pairs in this union. Shuffle within a tier.
2. **Appearance**, five pairs. Both must occur within an edit’s 30, allowing different edits. Require at least one of the two in the union of the tens. Sort by decreasing mean of the six image cosines.
3. **Subject**, five more under the same eligibility rules. Sort by decreasing mean of the two existing subject cosines and the category cosine.
4. **Alternatives**, four pairs. One photo occurred in a ten, the other in at least one 30 but no ten. Shuffle eligible pairs.

For each step start with a limit of three appearances per photo on the page, including earlier steps. Raise it one at a time only if needed. Break ties and shuffle by the SHA-256 of `finalists-v1/{trip}/{i}/{j}/draw` with the smaller one-based number first. For the left photo use the larger number if the first byte with suffix `side` is below 128. Mix the four strata by sorting on the digest with suffix `order`. Check each sample independently. No display shows where a photo came from or which images survived another edit.

### Pilot

Sort trips by the digest of `finalists-v1/{trip}/pilot` and start with the first 24. Use two fresh AI reviewers, each seeing the 24 numbered pages in an independent order with opposite sides. Use the [same pair brief](STORIES.md) and 20 comparisons per page. Each decision gives a grade from 0 to 2 for repetition and the choice of photograph to keep if limited to one. Store exactly what each reviewer saw. Reconstruct the common orientation before computing agreement.

- Require at least 65% preference agreement out of at least 400 pairs with two non-tie decisions to study preference. Require at least 80% binary agreement, 70% positive agreement and 60 cases both marked as repeating to study repetition. Report results by sampling rule. Continue with 264 further trips if at least one task passes. Fix the intended model comparisons before collecting the remaining judgments.
- Reserve a separate audit on the 3,788 previously rated development pairs. Neither the repeat grades nor the preferred sides of those pairs may be used for training or model selection. Measure selection on the [unchanged development decisions](ALTERNATIVES.md#how-to-check-a-candidate). Better predictions about pairs cannot substitute for better recall at a fixed budget.
