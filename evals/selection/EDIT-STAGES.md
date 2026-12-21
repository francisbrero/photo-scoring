# Do shortlists and favorites follow different rules?

## Plan before fitting · 21 December 2026

[Two independent AI edits included 260 of the app’s 430 misses in their shortlists](SUPPORT.md#which-misses-would-another-editor-have-put-in-30). On 85 of those choices neither editor put the frame in their first ten. The current model predicts the three sizes separately. Test whether a model that treats them as stages of the same decision can better distinguish a candidate for review from a favorite.

### Fixed inputs and controls

Use the [same four edits](SUPPORT.md) on each of the 429 permitted training albums. The original two development edits stop at ten. The other two and the four on each additional training trip extend to 30. Hold out the entire region group on each of the five splits for every input and prediction. Amsterdam is for evaluation only. No private albums, test trips, extra judgments, photo access or image inference. Use only the earlier numeric records.

Preserve the [existing album network, data order, dropout, normalization, seeds, optimizer and 22 epochs](TRAIN-COVERAGE.md#what-is-learned). Use CPU batches and check the training masks against the saved inputs. Compare with the three released predictions and the previously recorded four-edit models trained with separate losses for five, ten and thirty. Verify checksums and reconstruct the current positions before ranking.

### Two ways to order the decisions

Give every editor on the trip the same weight. There are four mutually exclusive observations for a long ballot. A frame lands in the first five, the next five, the next twenty or outside the shortlist. A short ballot merges the latter two outcomes. Optimize the negative log probability of the observed outcome, summing probabilities for merged categories. A short edit supplies **no negative evidence about positions 11–30**. Offset initial log odds so that zero evidence gives the correct base rates. Verify category probabilities and gradients independently, including extreme logits and short edits.

1. **Shortlist first.** Estimate inclusion in thirty, then ten given thirty, then five given ten. Multiply probabilities along the path.
2. **Favorites first.** Estimate inclusion in five, then five more given exclusion from the first five, then twenty more given exclusion from ten. Add the probabilities of the disjoint categories to recover cumulative probabilities.

### Decision

Convert cumulative probabilities to log odds. Standardize the estimates of each seed and size separately within the trip as in the release. Test each model, their equal average in standardized units, and the separate-loss four-edit control. Use either all three sizes or only the 30-photo estimate, standardized after averaging. Replace the network half of the existing coverage score, or average that component equally with the original. The specified comparison uses **shortlist first, all three sizes, replacement**. Preserve all earlier per-photo scores, the first fifteen positions and both repetition costs. Seal all 16 orders before counting.

Use the [existing screen](ALTERNATIVES.md#how-to-check-a-candidate) including exact gains and losses and unchanged early budgets. Check the other 288 trips separately. Report movements among the 260 choices supported by both lists and on the 181 choices outside the old pool. These subsets have already been examined and cannot replace the original target. No evidence on the 103 test trips enters this comparison.

## Results

No variant passed. The specified method found 27 of the 260 misses independently included in both other shortlists. It displaced **45 choices with that same support**. None of the 16 settings improved the count of such choices. The two stages learned to predict some individual probabilities better, while changes to the first 30 lost exact matches. Leave the app unchanged.

| Method | In 30 / 2,840 | Edits ≥9 / 284 | Both / 142 | Swaps | Gained / lost | Supported gains / losses | Other 288 / 5,760 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current | 2410 | 155 | 53 | 0 | 0 / 0 | 0 / 0 | 4879 |
| Shortlist first, all sizes (specified) | 2391 | 142 | 46 | 229 | +34 / −53 | +27 / −45 | 4868 |
| Favorites first, all sizes | 2388 | 134 | 41 | 208 | +32 / −54 | +29 / −44 | 4891 |
| Equal average, all sizes | 2394 | 143 | 46 | 195 | +34 / −50 | +26 / −45 | 4887 |
| Four edits, separate losses, all sizes | 2388 | 143 | 48 | 163 | +20 / −42 | +16 / −36 | 4875 |
| Equal average, all sizes, half change (best) | 2403 | 148 | 51 | 99 | +16 / −23 | +13 / −20 | 4885 |

The specified method found 1,203 choices on the first edit and 1,188 on the repeat. Its counts fell on both. Across the 16 alternatives only five photos entered from outside the union of the earlier shortlists. None matched any of the 181 previously missed choices.

### Probability checks

The first two edits on each album supply ten-photo targets. The other two supply separate 30-photo targets. Average the three seeds’ probabilities before calculating binary log loss. Lower values are better. Omit Amsterdam here because it has no extended pair. A violation occurs if a frame's estimated chance at five exceeds its chance at ten, or its chance at ten exceeds its chance at thirty.

| Model | Development 10 | Development 30 | Other trips 10 | Other trips 30 | Violations across 42,900 frames |
|---|---:|---:|---:|---:|---:|
| Current | 0.23708 | 0.40837 | 0.23185 | 0.41405 | 168 |
| Four edits, separate losses | 0.23363 | 0.40810 | 0.22925 | 0.41245 | 151 |
| Shortlist first | 0.23014 | 0.41017 | 0.22750 | 0.41506 | 0 |
| Favorites first | 0.22974 | 0.40735 | 0.22686 | 0.41428 | 0 |

### Checks

The [likelihood](edit_stages.py) has [numeric tests](../../tests/test_editor_edit_stages.py). A separate finite-difference calculation matched all 1,200 checked derivatives within 0.000000001. The training input hashes and all five regional masks matched. Before the experiment the two earlier control calculations reproduced all 4,260 saved positions. To preserve the production baseline even where half precision affected a score, we added half the difference between standardized network estimates to the original coverage scores. For the half change, we used one quarter. Each seed and output was standardized before averaging.

A memory stop left 27 fits on disk. Verified all 27 checksums on resumption and kept them. The 30-fit manifest has SHA-256 `93aef61a0a0be93cc502cfaa3db30c1127b1080519d5bce5aa19bb49c1d28486`. The 16 orders were locked before comparison under manifest `b7515fed61be3e130bed2021ec6beca99ba8e4387a89d6bd09273dc82e88962a`. An independent implementation reconstructed the marginal logits to within 0.00000000000001 and verified all 688,000 positions and reference counts.
