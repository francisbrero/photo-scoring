# Can earlier keepers improve a later shortlist?

This [offline experiment](profile.py) measures whether a photographer's earlier print choices help recover their later submissions. It does not change library scores or train on anyone's desktop reviews.

## Decision set before matching the later submissions

Compare the profile with the shipped 75% Apple Vision and 25% Curator rank blend. Use the first floor(0.30 × collection size) distinct exposures in every method. Only the exact submitted exposure counts. Show the minimum number of reviews for 90% recall for each shoot. A pass requires at least 90% recall within budget **on each shoot**.

For the profile to merit a further trial it must gain at least three exact matches in total over the blend, improve more photographers than it hurts, require no more reviews in total to reach 90%, and beat the 95th percentile of the shuffled controls. Sum both projects by the same photographer for the photographer comparison. Disclose any missing or ambiguous matches and withhold a positive verdict if any project is incomplete.

## Inputs and comparison

Freeze all full orders including controls before opening later submissions for matching. Use complete unmarked contact sheets from three photographers in the [earlier studies](HISTORY.md). Exclude annotated sheets and sets containing both edits and originals of the same exposures. The [manifest](../shoots/profile-sheets.json) fixes the sources, boundaries, color conversions and hashes. Use only the images inside the cells. Hide camera names, order, captions, notes and later picks from the model.

| Later project | Earlier project | Earlier frames | Later frames | Review slots |
| --- | --- | ---: | ---: | ---: |
| [Ballot](https://ocamartynrainbird.wordpress.com/2016/06/29/collecting-contact-sheet/) | [River walk](../shoots/ASSIGNMENTS.md) | 113 | 96 | 28 |
| [Shadow](https://emma519041.wordpress.com/wp-content/uploads/2021/09/reworked-contact-sheet-1.jpg) | [Square mile](NEIGHBORS.md) | 261 | 94 | 28 |
| [Studio](https://lauraslearninglog1.wordpress.com/wp-content/uploads/2019/04/contact-sheet-1.pdf) | [Caldwell, July](NEIGHBORS.md) | 56 | 33 | 9 |
| [Town](https://lauraslearninglog1.wordpress.com/wp-content/uploads/2019/04/assignment-5-contact-sheet.pdf) | [Caldwell, July](NEIGHBORS.md) | 56 | 54 | 16 |

We tried many feature sets and penalties on four previously measured pairs. The selected rule matched 23 of 38 later submissions on those pairs. The blend matched 14. These are development results and cannot establish generalization.

- Compute all features independently per shoot. Convert the two model ratings to centered midrank percentiles scaled by √12. Use Apple Vision's people signal. Combine standardized upper-third brightness with standardized exposure balance, then standardize the sum. Also use two sums of centered midrank percentiles from the local estimates, one for each of the aesthetic and technical attribute groups. Standardize each sum. Clip each standardization at ±2 population standard deviations.
- Fit a binary logistic model to the earlier choices with quadratic penalty 3 toward coefficients 0.6 for Vision, 0.25 for Curator and zero for the other four features. Penalize the intercept at 0.01 toward the smoothed earlier log odds. Break ties by ascending image hash.
- Shuffle earlier labels 999 times, preserving the number of picks. Use the same permutation for both later projects sharing one history. Compare the total matched exposures with each pooled shuffled total. The [commitments](../shoots/profile-orders.json) include all four unshuffled rankings and every shuffled ranking per shoot. The scoring command checks the commitments before reading the later selections.

## Reproduce

On an Apple silicon Mac with Apple Vision and the local Curator model, use a separate cache directory. Omit `--offline` only when fetching the pinned public pages for the first time.

```sh
for study in assignments dense neighbors profile
do
  uv run --extra curator python -m evals.shoots.projects "$work/$study" --study "$study" --offline
done
uv run --extra curator python -m evals.selection.profile "$work" --score --freeze
uv run --extra curator python -m evals.selection.profile "$work"
```
