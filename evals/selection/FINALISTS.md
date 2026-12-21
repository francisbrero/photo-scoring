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

## Pilot results

Both tasks qualified for the remaining trips. The two reviewers made **401/480** identical choices (83.54%) with no ties. They agreed on the binary repetition decision in **450/480** pairs (93.75%). Positive agreement was **328/358** (91.62%). They agreed on the exact grade in 441. All 24 pages contained 20 unique pairs and used each photo at most three times. The independent sampling calculations matched before review. Both page orders, replies and image digests are recorded locally.

| Pair selection | Pairs | Both flag a repeat | Same binary decision | Same grade | Same choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opening | 144 | 1 | 143 | 143 | 118 |
| Appearance | 120 | 95 | 110 | 102 | 97 |
| Subject | 120 | 67 | 104 | 103 | 103 |
| Alternatives | 96 | 1 | 93 | 93 | 83 |

The sample deliberately includes close competitors. It cannot estimate a repetition rate for the app. A photograph can participate in several comparisons.

## Comparison fixed before collecting the other votes

Use the [same selection](finalists.py), divide the remaining 264 trips in digest order from the pilot into groups of 24 and give each group to two fresh reviewers. Report agreement separately. Train with each whole region held out. Exclude all pair labels for the 142 development trips from every fit. Only the original training and development image features with the relevant region excluded are eligible. No private, historical test or new test trips.

1. **Control and two new samples.** Use the [previous 5,760 pairs](STORIES.md#larger-test-fixed-before-further-review), the 5,760 finalists, and both sets together. Fit on other regions of the 288 training trips only. Test two binary targets for repetition, a grade of one or more and a grade of two. Use the existing 96 similarity measurements, a ridge logistic regression and a boosted model with the same settings. Average their probabilities for each target separately. For preference use the difference between the two frame descriptors. Fit the existing two logistic models with zero intercept on 66 overview features, and on the same features plus 7,808 image coordinates. Ignore preference ties. Average their probabilities for choosing the first frame. Preserve the opposite probability when switching sides. Verify the control against its original predictions.
2. **Check the predictions.** For each sample report preference accuracy per non-tie vote and binary cross entropy per repeat grade on both training samples with their regions excluded. After freezing the fits, check the same quantities on the 3,788 [independent development pairs](CUT.md), including the repeated pairs in the app’s five. The development pair votes can check a prediction but cannot choose a method.
3. **Choose photos.** Compare against the [joint five-frame search](FIVE.md) and, separately, [Scene coverage](COVERAGE.md) after position fifteen. In the first case, use the whole existing 30 as competitors and unchanged alternative order after moving the winning five forward. In the second, use all 100. For each pair let `r` be the repeat estimate, `n` the near-substitute estimate, `p` the preference for the first frame and `d = (r² + n)/2`. Give the first frame a local advantage of `sum(d × (2p − 1)) / max(1, sum(d))` across its competitors. Use the same multipliers 0.125, 0.25, 0.5 and 1 for the following four comparisons.
   - Subtract a cost for repeating. Use the sum of `d` over the ten pairs of a five, or the largest `d` with any earlier choice during sequential selection.
   - Add the local advantage to each frame’s score.
   - Use both changes at the same multiplier.
   - Check the preference even between dissimilar frames. Take the average of `2p − 1` across competitors, excluding the photo itself. Center and divide by its standard deviation across the pool. Add this to each score at **half** the multiplier.
4. **Report all 48 comparisons.** Apply the unchanged exact-frame decisions, including both reference edits and the 30-photo limit. Count recurring misses recovered, gains, losses and close pairs. Check again on the other 288 trips. Verify pair symmetry, fold exclusions, exact search on smaller pools and order without extra weights. If any method qualifies, repeat the comparison with the [other initializations](MARGINALS.md) and review repetition on changed openings independently before considering a new test. No new method earns credit by using the pair reviewers on a new trip.

## Additional 264 trips

Two independent AI reviewers per group of 24 saw the same pairs, with the photographs on opposite sides. None chose a tie. They agreed which photograph to keep in **4,318 of 5,280** comparisons (81.8%). They agreed whether the story repeated in **4,904** (92.9%). The reviewers flagged 2,127 and 2,095 pairs respectively, including 1,923 in common. Positive agreement was 91.1%.

| Sampling rule | Pairs | Both flag a repeat | Agree on repeat | Agree on grade | Choose same frame |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opening | 1,584 | 43 | 1,560 | 1,560 | 1,268 |
| Appearance | 1,320 | 1,115 | 1,201 | 1,092 | 1,089 |
| Subject | 1,320 | 725 | 1,119 | 1,080 | 1,091 |
| Alternatives | 1,056 | 40 | 1,024 | 1,023 | 870 |

Including the pilot gives 4,719 shared preferences, 5,354 agreements on repetition and 5,196 identical grades in 5,760 pairs. Preference agreement varied little across the four groups even though the share of pairs both reviewers considered repetitive ranged from 2.5% to 84.0%.

Run `uv run python -m evals.selection.finalists` to reproduce agreement from the [independent votes](finalist-votes.json). Each trip stores the first reviewer’s left and right photo numbers, a letter per sampling rule and the two **original** answer strings. The check reverses the second reviewer’s choices, verifies the display order, validates pair eligibility and checks for overlap with the original training pairs. The two samples share no pair.
