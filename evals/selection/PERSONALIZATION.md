# Does feedback improve a 30% shortlist?

**Keep this experiment out of the app for now.** Across seven [REAL-CUR development albums](README.md), the strongest fixed ranking found 142 of 205 five-star photos. Learning from each keep or pass added two hits and helped three owners. Only one album reached 90% recall with that method. These are owner ratings used as proxy keepers. The [product goal](../../docs/plans/keeper-recall.md) requires independent keeper decisions on unseen collections.

## Feedback during review

Each method spent exactly 410 reviews across 1,376 photos. Each album got its own floor(0.30 × size) slots, including every calibration photo. The simulated reviewer revealed a label only after the method chose a new photo. The binary model saw only whether the owner gave it 5/5. A second model saw the original 1–5 rating, which would require more effort from a photographer.

| Starting ranking | No feedback | Keep/pass | 1–5 stars | Albums reaching 90% with keep/pass | Albums reaching 90% with stars |
| --- | ---: | ---: | ---: | ---: | ---: |
| Curator | 126/205 | 125/205 | 131/205 | 0/7 | 0/7 |
| Apple Vision | 134/205 | 113/205 | 129/205 | 1/7 | 1/7 |
| Apple Vision ranks | 134/205 | 130/205 | 141/205 | 1/7 | 2/7 |
| Apple Vision + Curator | 142/205 | 144/205 | 142/205 | 1/7 | 2/7 |

No fixed ranking reached 90% on any of these albums. The production blend uses 75% Vision and 25% Curator by rank. With keep/pass, its mean owner recall rose by 0.5 percentage points, with an owner resampling interval from −3.4 to +3.7. With stars, the unchanged pooled result hides losses on album 7 (21 → 15 hits) and gains on album 9 (22 → 26). Converting Vision scores to ranks before adding feedback was an exploratory check on score scale.

## Simulated prior history

Suppose the owner had already rated 35% of the album and could review 30% of the remaining photos. That would cost about 54.5% of the original album if the history had to be collected now. The table shows mean owner recall on the remaining photos, with a 0.90 cosine threshold.

| Starting ranking | No feedback | Keep/pass | Stars | Shuffled keep/pass | Shuffled stars | Keep/pass alone | Stars alone |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Curator | 62.9% | 63.7% | 66.5% | 56.3% | 57.6% | 55.5% | 59.0% |
| Apple Vision + Curator | 70.2% | 69.6% | 71.2% | 64.2% | 64.2% | 55.5% | 59.0% |

Across all six split settings, prior stars improved Curator by 2.1–5.2 points and the blend by 0.2–1.8 points. Every resampling interval for the latter included zero. Shared subjects and surroundings can make this within-album simulation optimistic even after grouping. Before adding calibration, test whether real ratings from earlier shoots help on a different shoot by the same photographer.

## Method and assumptions

- Fit a separate linear ridge model per owner on normalized Curator embeddings, with a free intercept and unit penalty. Add 0.6 times the standardized prediction to the standardized starting score. Constant predictions add zero. Break ties in content-hash order.
- In live review, update after two keeps and two passes, or four star ratings. Refit after each further choice and standardize over unseen photos. The starting ranks use the full album.
- For prior history, join app visual groups and all connected pairs with CLIP cosine at least 0.93 or 0.90. Shuffle whole groups without consulting labels. Fill 20%, 35% or 50% history rounded to the nearest photo, skipping groups too large for the remaining quota. Compute starting ranks on the remaining photos alone.
- Repeat each split 40 times with seeds 100 × album number + 0 through 39. Shuffle controls permute the history labels together. The “alone” controls omit the starting ranking. Only history labels enter training.
- Average recall over repeats within each owner, then weight owners equally. Compare each method to the same owner's no-feedback ranking on identical splits. The intervals show the middle 95% of 20,000 paired resamples of the seven owners with seed 42. Pooled history counts include repeated photos. Repeating splits does not add independent owners.

## Reproduce offline

Follow the [research data preparation](README.md#reproduce) and [Curator setup](../../README.md) once. Run from the repository root. The first benchmark command populates the separate `eval.db` cache. The study requires complete cached predictions and reads development albums only.

```sh
data="$HOME/.cache/photo-score-realcur"
uv run --frozen --offline --extra curator python -m evals.selection --data "$data" --split dev --backend curator
uv run --frozen --offline --extra curator python -m evals.selection.personalization --data "$data"
uv run --frozen --offline --extra curator python -m pytest -q tests/test_selection_personalization.py
```

Optional Vision comparisons use the current OS and CPU architecture. These results used `curator-v1` and `vision-v1-26.7.3-arm64`.

```sh
uv run --frozen --offline --extra curator python -m evals.selection --data "$data" --split dev --backend apple
for base in apple apple-ranked apple-curator; do
  uv run --frozen --offline --extra curator python -m evals.selection.personalization --data "$data" --base "$base"
done
```
