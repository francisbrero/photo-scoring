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
