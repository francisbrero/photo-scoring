# Which compositions stand out at preview size?

## Plan before collecting measurements · 21 December 2026

The [overhead tables](SUBJECTS.md#a-picture-that-came-back) illustrate a limitation of naming a subject. A repeated pattern can be the reason to pick a picture. [Leading lines](https://www.mdpi.com/2313-433x/10/1/5) are another way a visually simple frame can invite attention. Test whether a small set of spatial measurements adds information to the current ranking. Measure both the intact frame and a control which preserves local texture while scrambling its position.

### Measurements

Use the [same public development and training albums](NESTED.md#splits) and the existing 43,000 image identities. Keep all test, private and additional season images out of this comparison. Use the upright RGB frame, with its original proportions. Resize independently into 384 × 384 and 196 × 166 using Lanczos without enlargement. The latter approximates the space available on a contact sheet. No sheet position, text, file ordering or image metadata enters the estimates.

1. For each of 16 × 16 cells, compute luminance gradient energy and direction, local coherence, and prominence based on color and edge contrast with the surrounding area. Summarize edge strength, coherence, axis alignment, diagonal energy, parallelism, contrast and concentration of the prominence map.
2. Compare corresponding edges across 17 axes for each direction of reflection and measure repeated patterns by offset correlations. Ask how much support each focal cell receives from nonadjacent lines pointing toward it. Reduce the score for votes with parallel directions to measure convergence separately. Account for the original aspect ratio. Measure peak support and convergence and the support and convergence in prominent areas.
3. Keep the 20 measurements on each scale. Measure the persistence across sizes with their elementwise minima and differences, plus alignment of the corresponding edge, prominence, support and convergence maps. Separately redistribute the small-view cells with one fixed permutation of the 256 locations, seed 20261221. Keep the same edge and prominence values together. Recompute the 13 spatial features. Verify that the seven global quantities remain identical. Keep the shuffled measurements and the spatial differences as separate comparisons.

### Fitting and decision

For each group standardize columns within a trip with SD floor `1e-5`, clip to ±5, center and scale to unit root mean square row length. Use seven representations. Test large, small, persistence, shuffled and small minus shuffled separately. Combine the two scales with persistence as a sixth, giving the three groups equal weight. For the primary representation combine persistence and the small minus shuffled differences equally. Scale each concatenation to unit root mean square row length.

Use the [earlier one-step adjustments](EVIDENCE.md) with the same five exclusion folds, 13 conjugate gradient iterations, penalty 1.5, three target combinations and weights of 0.06 and 0.16. Exclude Amsterdam from fitting. Evaluate the opening separately from the 30-photo shortlist. At five and ten restrict changes to within the original 30. For the main comparison keep the released first fifteen and let the prediction change which other fifteen to include. The primary comparison uses the combination favoring ten and thirty, weight 0.06.

Report hits and losses, both reference counts, trips reaching nine twice, [recurring misses](PERSISTENT-MISSES.md) and checks on the other 288 trips with their fold left out. A change still needs to pass the [same development screen](ALTERNATIVES.md#how-to-check-a-candidate). Distinguish the effect of spatial arrangement from the seven shared measurements using the shuffled control.
