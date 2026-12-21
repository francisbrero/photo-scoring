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
