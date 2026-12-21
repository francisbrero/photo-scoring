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
