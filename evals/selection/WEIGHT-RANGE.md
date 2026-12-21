# How far can changing a weight move the shortlist?

## Plan before combining the scores · 21 December 2026

A single-photo rating does not know which other pictures are in the folder. The travel editor also estimates which frames a reviewer would choose from this trip, then lowers the priority of views that repeat earlier choices. Quantify how much this distinction matters, and how much of the remaining gap one slider could plausibly close. **This is a hindsight bound.** No fitted weights, new reviews, image measurements, app changes or claims on the held-out test trips.

Use the same 142 development and 288 training trips, regional exclusions and exact first two reference edits. Start with the released [Scene coverage](COVERAGE.md) ranking and actual first 15. Use the existing estimates for each photo, the two repetition costs and the original order of the file hashes to break ties. Also count descending single-photo AestheticSigLIP ratings and unadjusted coverage scores across all 100 photos separately, without protecting the opening. The SigLIP rating is one of the model inputs. It is not the Apple Vision score or the slider in the library.

### Three separate questions for positions 16–30

For each remaining photo, write `S` for its saved coverage estimate and `C` for the current penalty. Update both parts of `C` after every choice as the [live ranking](../../photo_score/triage/coverage.py) does. In each comparison try every real `t` from zero to one, including endpoints and exact ties. Change one parameter at a time.

1. **Repetition.** Maximize `(1 − t) S − t C`. The middle reproduces the app. This includes every finite nonnegative multiplier on the two penalties taken together. At one, use the penalties alone as an extra extreme case.
2. **Learned estimates.** Write `D` for half of the relative network estimate minus half of the linear estimate, from the [checked numerical controls](EDIT-STAGES.md). Maximize `S + (2t − 1) D − C`. This changes their proportions while preserving the original production score at the midpoint, including small differences due to storage precision.
3. **Single-photo rating.** Maximize `(1 − t) S + t R − C` with `R` the saved SigLIP rating standardized within the album. Start from the app at zero. Keep the repetition costs unchanged.

Round each scalar `S`, `D`, `R` and the current total cost `C` to the nearest multiple of 10⁻⁸, rounding ties to even. Verify the app positions at the specified control point on every trip. Use exact integer comparisons and rational intersections thereafter. For each fixed prefix, find the whole interval on which each next frame wins. Split at every change, including isolated ties, and continue each surviving prefix independently to 30. Verify that every point is covered once. Check small synthetic cases by exhaustive enumeration. Lock the resulting intervals before counting choices.

### What can the bound tell us?

Compare the best **single** setting, a different best setting per trip and a different setting for each edit after seeing the answers. Maximize total hits, number of edits reaching nine and number of trips reaching nine on both edits separately. Include a further upper bound that chooses which of the three sliders to adjust for each trip or edit. Count how many of the 181 previously unreachable choices could enter at all. Count every exact match under the same 30-slot limit. Keep the 288 other trips separate. These are bounds only for the specified one-dimensional families and the stated numerical precision. They cannot establish that some other ranking is impossible.
