# Flagging possible repeats inside a shortlist

## Plan before calibration · 21 December 2026

A short edit can put two similar views near the top. An existing comparison lets the user inspect alternatives *outside* the shortlist. Inspecting those photos costs additional reviews. Test whether we can instead offer a useful comparison **between choices already shown**, including in a five-photo edit. Two similar frames can both be worth keeping. Leave the ranking, automatic grouping, selected set, reference answers and recall calculations unchanged. A flag is only an invitation to compare. Count no improvement toward [the nine-of-ten goal](../../docs/plans/keeper-recall.md) from flags or later manual changes.

### Calibrate on existing training pairs

Use the [original](STORIES.md) and [finalist](FINALISTS.md) grades on 11,520 distinct pairs from 288 training contributors. Count a repeat when **both** independent reviewers said 1 or 2. A shared event alone does not count. Ignore the preferred side and all selection labels in the fit. Do not fit on the 142 development trips, their pair audit, earlier tests, private photos or the [additional 224 contributors](SEASONS.md). The last group supplies only an independent check of flags. These contributors can share a region with prior training trips. They remain outside the test reserve.

- Fit separate logistic models to one Apple scene cosine and to the six visual cosines already available in Scene coverage, in [the same order and precision](finalists.py) as for the pair study. Use the same stored half-precision cosines and a linear combination of the standardized values. Give each training pair equal weight and use a unit squared penalty on the slopes in the summed negative log likelihood, with the conventional factor of one half. Use no photo ID, title, time, user activity or app rank as a predictor.
- For each model collect held-out scores with the entire geographic fold omitted. Choose the **lowest** cutoff on a grid of log odds spaced by 0.05 from 0 to 10 for which at least 200 pairs remain and at least 95% of the flagged pairs are agreed repeats. Require that precision also holds at every higher grid point retaining 200 or more pairs. A model without a qualifying cutoff is ineligible. Refit on all 288, freeze weights and thresholds. Treat the scores only as comparison signals. The training sample deliberately contains many similar pairs.
- Within one visible shortlist, visit qualifying pairs in descending score order, using earlier ranks to break ties. Retain up to five disjoint pairs, skipping photos already paired. Apply this same rule at each budget. Never compare across separately ranked folders. Do not use any keeper answer or any frame outside the displayed shortlist to choose a pair.

### Independent check before offering a comparison

Use the first 48 contributors in **each** of the 180- and 365-day groups ordered by ascending SHA-256 of `repeat-check-v1/{trip}` in UTF-8. Require all 100 photos on each trip. Evaluate Apple Vision using the single scene cosine and Travel editor · Scene coverage using all six. Obtain the actual released orders, with visual grouping off. Check 5 and 30 slots separately.

For each trip include every pair among the opening five for both orders and every proposed comparison among the first 30. Deduplicate unordered pairs within the trip. Fill to 30 pairs with the next highest scoring unused pairs from each top 30 in alternating order, starting with Scene coverage. The fill gives the reviewers additional hard comparisons and stays outside the flag precision estimates. Seal all inputs before judging. Use two fresh AI reviewers per pair, the [same brief](STORIES.md), random pair and page order and reversed sides. Withhold scores, identities, ranks, selection decisions and flag status. Require complete sheets. Report each reviewer's choices, agreement, the fraction of all agreed opening repeats caught, the number of trips affected and how often the reviewers favor the lower-ranked photo.

The primary check for each model is **at least 85% of proposed comparisons at 30 judged repetitive by both reviewers**, based on at least 100 flags on at least 40 trips, with the lower endpoint of a descriptive 95% interval at least 80%. Resample 96 trips with replacement 20,000 times using NumPy's default generator and seed 20261221. Report the smaller five-slot sample separately. If there are 20 or more opening flags require at least 80% agreed there too. Decide independently for the two modes. Do not use the outcomes to retune the rule. A passing result would support an optional review aid in that mode, with no automatic rejection or extra inference on hidden photos. This study cannot establish the quality of a new ranking.

### Frozen training result

Of 11,520 training pairs, both judges saw repetition in 5,795. Held-out fold counts were 3,200, 2,160, 2,240, 2,240 and 1,680. With the Apple scene vector alone the cutoff was 1.60, with 3,951 agreed repeats among 4,157 flags (95.04%). Using six views the cutoff was 1.55, with 4,502 of 4,731 (95.16%). Both met the training requirement. These rates are specific to how the pairs were sampled.

The [replay](repeat_calibration.py) needs only the earlier votes, fold assignments and [six measurements per pair](repeat-cosines.json). Each trip's row contains its fold and 40 consecutive groups of six little-endian binary16 values in hexadecimal. They follow the order of the 20 original pairs, then the 20 finalist pairs. The six views are the SigLIP pooled features, Apple scene features, two Qwen Vision features (first and third), PE-Core and FGAesQ. A separate optimizer agreed on the standardized parameters in every fit to within 0.000002. For the new trips use double precision for unit normalization and dot products, then round the cosine once to the same half precision. Keep all parameters fixed.

```sh
uv run --offline --frozen python -m evals.selection.repeat_calibration
```

### Blind comparison on 96 additional trips

Both rules passed for an **optional comparison**. The first and second reviewers are separate AI reviews of the same two photographs with reversed presentation. They agreed on the presence of repetition for 2,697 of 2,880 pairs (93.6%), on the precise grade for 2,639 and on which to keep, including ties, for 2,380.

| Ranking and budget | Trips with flags | Flags | Repeats by first / second | Both agree | Agreed fraction (95% interval) | Both see near substitutes | Both prefer lower rank | Different preferences |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Apple Vision, 30 | 89 | 336 | 309 / 310 | 299 | 89.0% (84.9–92.7) | 100 | 122 | 61 |
| Scene coverage, 30 | 83 | 275 | 262 / 265 | 256 | 93.1% (89.8–96.0) | 83 | 82 | 50 |
| Apple Vision, 5 | 41 | 51 | 48 / 45 | 44 | 86.3% (75.5–95.2) | 14 | 20 | 5 |
| Scene coverage, 5 | 5 | 5 | 5 / 5 | 5 | 5 of 5 | 0 | 1 | 1 |

Every pair in each five-photo opening was reviewed. Apple Vision had 136 agreed repeats in 960 pairs on 59 trips, including 22 near substitutes. Scene coverage had nine on eight trips, with no near substitutes. On 58 trips Apple Vision had more, 34 tied and four had fewer. The paired difference of 127 repeated pairs had a descriptive 95% resampling interval of 92 to 166.

The flags found **44/136** and **5/9** of those repeats. A clean comparison can still miss a distracting pair. The five Scene coverage flags are too few to estimate precision reliably. At 30 only a sample of unflagged pairs was judged, so repeat detection recall is unknown. Of the 299 and 256 agreed repeats at 30, the reviewers both preferred the lower rank in 108 and 80 cases. Automatically dropping the lower rank could discard a better photo.

A separate descriptive check against the [two previous album edits](SEASONS.md) found 837/960 and 843/960 exact choices with Scene coverage at 30, with 63 and 62 trips reaching nine. Apple Vision found 397/960 and 353/960 with no trips reaching nine. At five against the strongest five, the numbers were 243/480 and 238/480 for Scene coverage, 49/480 and 47/480 for Apple Vision. These are existing development contributors. None of the counts include changes made during comparison.

### Replay

[Recorded data](repeat-votes.json) include the first 30 positions of each ranking as one-based indices in the original album, the leading pair candidates as zero-based positions in that ranking and the rounded cosines in the same format as training. Each vote row gives two album indices in the first reviewer's left-to-right order, then two grade-and-choice replies. L and R refer to the displayed sides for each reviewer and T is a tie. The second reviewer saw reversed sides. The replay verifies the sample, presentation order within each pair, score order, disjoint choices, all grades and the criteria above. Separately, a full enumeration of all 83,520 possible candidate pairs across both rankings reproduced the archived flags and all 5,760 replies were checked against their assignments.

```sh
uv run --offline --frozen python -m evals.selection.repeat_check
```

## Using the comparison in 0.6.14

Choose **Compare similar picks** after ranking with Apple Vision or Travel editor · Scene coverage. In the CLI, add `--compare-similar`. The comparison uses the original shortlist for the selected folder, even when some photos have since been unchecked or extra photos inspected. Each photo occurs in at most one pair. Other frames and reference choices cannot affect the flags. Apple Vision can add missing feature prints on demand. Saved-only runs and Scene coverage read existing measurements. The app never removes a photo on the strength of this signal.

The [implementation](../../photo_score/triage/repeats.py) uses a strip of the similarity matrix at a time. Before the fifth comparison at most eight endpoints can have been taken, so retaining the nine best later partners per row preserves the exact greedy result. The [tests](../../tests/test_triage_repeats.py) compare this with an exhaustive search, including tied scores, the exact threshold and multiple blocks. Replaying all 384 lists on the 96 trips from their measured features matched every precomputed pair in order.

For a separate integration check, the packaged app and native CLI ranked all 15 [sample trips](COVERAGE.md#every-trip) at 30%, grouping off. Every one of the 900 chosen positions across both methods matched the saved orders. Both programs produced the same 56 pairs for Scene coverage and 67 for Apple Vision. Independent recomputation from the 7,500 saved measurements gave the same results. Inspecting pairs added no reviews, and selecting and deselecting a photo left the measured matches unchanged at 126/150 and 52/150 respectively. These are replay checks on earlier trips.
