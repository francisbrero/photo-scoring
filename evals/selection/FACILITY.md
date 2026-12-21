# Which selected frame represents the other good options?

## Protocol before evaluation · 21 December 2026

The [set of five](FIVE.md) rewards strong photos and charges a cost for including similar pairs together. It gives no credit to a photo that can represent several alternatives left out. Test a separate incentive for covering the other photographs, using the [facility location function for image summaries](https://proceedings.neurips.cc/paper_files/paper/2014/file/41321d693c015a6a92f55f29c8a76079-Paper.pdf#page=5). Similarity can affect ranking, but **only exact photographs count as hits**.

Keep the same 430 public trips, 142 development comparisons and regional exclusions. Take every score from a fit excluding the entire fold. No Amsterdam answers enter a fit. Use no test images, private photos or additional seasons. No new training or measurements. Compare the original two votes on each trip, with the other 288 trips reported separately.

### Estimating coverage

- Take the mean Apple and SigLIP cosine used in the existing penalties. Separately try the existing subject cosine. For both, set similarity to `exp((cosine − 1) / 0.13)` after clipping to [−1, 1], with a diagonal of one.
- Compute three possible weights for each photo in the candidate pool. The first gives each one unit weight. For the second, divide by the sum of its similarities to all candidates including itself, to limit the influence of a repeated scene. The third, the primary proposal, further multiplies the second by the exponential of its merit clipped to ±2. Use the existing opening estimate as merit when choosing five and the full Scene coverage estimate when filling the review budget. Normalize each scheme to have mean one over its pool.
- The reward for selecting a set is the sum, over all candidates, of their weight times their highest similarity to any selected photo. A second similar photo will add little unless it also represents some other candidates. Use coefficients 0.05 and 0.20. Both positive coefficients, both similarities and all three weighting rules are fixed here. Include the unchanged control. Treat the visual similarity and 0.05 coefficient with the third weighting as the primary comparison.

### Two decisions

1. **Opening.** Within the released first 30, search all sets of five with the [existing utility, costs and disallowed pairs](FIVE.md). Add the new reward over the same 30. Break ties in file digest order. Preserve the alternative ordering within and outside the winning five. Keep all 30 photos. Verify the decision by direct enumeration on small pools, including ties. Use the original three networks, then check any qualifier with the [other five initializations](MARGINALS.md) and with all eight. Require an increase at five on both edits with the five other networks, and no new similar pair, as in that experiment.
2. **Thirty choices.** Retain the released first 15, with the entire trip of 100 photographs as the pool. At each step add the incremental reward to the merits after the usual similarity costs. Extend through position 35 to check the sensitivity to budget. Reproduce the first 35 existing choices with coefficient zero. Check all thirty positions against direct recomputation of coverage after each choice.

Use the [same two requirements for a new trial](ALTERNATIVES.md#how-to-check-a-candidate). Report exact matches at five, ten and thirty, the two edits separately, passing edits, trips reaching nine twice and performance on [persistent misses](PERSISTENT-MISSES.md). An improvement to five cannot count as a gain at thirty.

## Findings

**The twelve changes each recovered fewer exact choices at five and at thirty than the corresponding controls.** In the primary comparison the opening found 680 strongest choices, four fewer than the joint search without the new incentive. At thirty it found six previous misses but displaced seven choices. Three fewer edits reached nine. No proposal reached the decision point for checking other seeds or testing on new albums.

Only one setting, equal weights and the higher subject incentive, recovered any of the 206 recurring misses. It recovered two, neither unanimous across four reviewers. Overall it gained 30 choices, lost 57 and cost 15 passing edits. With the larger visual incentive and density weighting, the opening had eleven pairs above the original similarity cutoff instead of sixteen, at the cost of 21 exact matches. These flags measure similarity only.

Opening results count 1,420 strongest choices in five slots and 2,840 choices in ten. The control for this comparison is [the joint search](FIVE.md), which itself exceeds the released 657 and 1,419. The independent thirty-slot comparison uses the release as control and keeps its first fifteen. The last two columns measure 2,880 and 5,760 choices respectively on the 288 other training trips.

| Similarity | Weight | Factor | In 5 | Editors at 5 | In 10 | Pairs | In 30 | Editors at 30 | Edits at nine | Twice | Other in 5 | Other in 30 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | — | 0 | 684 | 343 + 341 | 1,433 | 16 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,300 | 4,879 |
| Visual | unit | 0.05 | 675 | 339 + 336 | 1,433 | 15 | 2,404 | 1,214 + 1,190 | 150 | 51 | 1,292 | 4,874 |
| Visual | unit | 0.2 | 665 | 336 + 329 | 1,431 | 12 | 2,397 | 1,207 + 1,190 | 146 | 50 | 1,287 | 4,866 |
| Visual | density | 0.05 | 676 | 340 + 336 | 1,433 | 15 | 2,407 | 1,216 + 1,191 | 151 | 51 | 1,294 | 4,875 |
| Visual | density | 0.2 | 663 | 332 + 331 | 1,430 | 11 | 2,393 | 1,206 + 1,187 | 145 | 48 | 1,303 | 4,872 |
| Visual | merit | 0.05 | 680 | 341 + 339 | 1,433 | 16 | 2,409 | 1,216 + 1,193 | 152 | 52 | 1,298 | 4,876 |
| Visual | merit | 0.2 | 665 | 333 + 332 | 1,432 | 14 | 2,395 | 1,208 + 1,187 | 147 | 50 | 1,298 | 4,874 |
| Subject | unit | 0.05 | 681 | 341 + 340 | 1,433 | 16 | 2,402 | 1,214 + 1,188 | 149 | 52 | 1,305 | 4,867 |
| Subject | unit | 0.2 | 667 | 335 + 332 | 1,436 | 16 | 2,383 | 1,198 + 1,185 | 140 | 47 | 1,304 | 4,839 |
| Subject | density | 0.05 | 680 | 341 + 339 | 1,433 | 16 | 2,400 | 1,209 + 1,191 | 151 | 53 | 1,304 | 4,868 |
| Subject | density | 0.2 | 673 | 336 + 337 | 1,434 | 15 | 2,369 | 1,193 + 1,176 | 137 | 45 | 1,307 | 4,839 |
| Subject | merit | 0.05 | 681 | 341 + 340 | 1,433 | 16 | 2,404 | 1,213 + 1,191 | 151 | 52 | 1,305 | 4,871 |
| Subject | merit | 0.2 | 668 | 331 + 337 | 1,431 | 15 | 2,376 | 1,196 + 1,180 | 139 | 47 | 1,309 | 4,856 |

### Verification

The [calculation](facility.py) reuses the best similarities within each triple and pair of photos. [Small exhaustive tests](../../tests/test_editor_facility.py) check every combination directly. A separate calculation maximized similarity over all five selected photos for all 142,506 sets on each of 430 trips. It reproduced every winning set. At each position from 16 through 35 it also checked total coverage after a proposed addition, using the whole prefix in place of the running increments. All decisions agreed with the saved rankings. Both zero-weight orders matched their controls.

Replay the [twelve pairs of decisions](facility-orders.json) without the models or images.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/facility-orders.json
```
