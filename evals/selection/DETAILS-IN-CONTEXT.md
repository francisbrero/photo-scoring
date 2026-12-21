# Which details support a choice between ten pictures?

## Plan before collecting the internal vectors · 21 December 2026

The [pilot](RIVALS.md) tested how much a photo influenced the local model on 32 training trips. It discarded most of the information about *what* was in the frame. A separate [study of intermediate representations](https://arxiv.org/abs/2610.12707) used a frozen Qwen model for a different task. Here we will use the same local forward passes as the [opponent comparison](EVIDENCE.md) and ask whether extra weight on a few patches encodes a detail that separates two similar photographs.

Use the same 430 public trips, two layouts in both directions, identical question branches, photo preprocessing, verification and exclusions as in that comparison. Add read-only measurements in language blocks 7, 12, 20 and 28, numbered from one. Preserve all pilot attention and letter measurements. No answer, earlier score or decision enters the model. The hidden states at the photo and its end marker cannot see the question because that text comes later in the prompt.

### Four summaries of each picture in each block

1. **Picture.** Average the twenty hidden states for this photo at the output of the block.
2. **End.** Use the hidden state of the vision end marker immediately following this photo.
3. **Focus.** For the final query token of each question, restrict each attention head to the twenty tokens of this picture and normalize to sum to one there. Compute the weighted mean of their values. Subtract the uniform mean of the same values. Flatten all sixteen heads to retain 2,048 coordinates. Average the results for the two questions.
4. **Difference.** Subtract the cut result from the keep result before taking any average over presentations. A head paying uniform attention gives zero in both comparisons.

For each of the four summaries remove the mean at each letter within a presentation and average the four presentations by photo. Normalize each result to unit length, leaving a zero vector unchanged. Apply the same [block storage](REGIONS.md#measurements) as for spatial cells. Check decoding error. Compare the measurements with separate causal passes on the original pilot examples. Test artificial position preferences, identical questions, uniform attention, repeated frames and permutations. Verify the pilot measurements of the other study stay unchanged.

### How to compare the results

Use the [same five regional exclusions](EVIDENCE.md) and keep Amsterdam out of fitting. Fit each of the sixteen groups separately. In addition fit a concatenation of the four layers for each summary, and one using all four summaries in the final block. In each input center the vectors within the trip and scale the rows to unit root mean square length. Give each constituent group the same weight. Use all three target combinations and both weights from the same one-step comparison. This gives 126 settings. The primary proposal is the four layers of focus together at weight 0.06 with the combination for five and ten in the short edit and ten and thirty in the full edit.

Report both fixed-budget decisions, reference counts, passes, changes and [recurring misses](PERSISTENT-MISSES.md) on the 142 trips. Report separately the results on the 288 training trips, including the pilot, each predicted outside its own fold. No image, test or personal information is required to replay the retained rankings. Keep the existing [criteria for trying a new method](ALTERNATIVES.md#how-to-check-a-candidate).

### Checks before running the collection

Using Transformers on CPU, collect separate causal traces for the same first ten training photos, in both directions and with both questions. All the previous attention and answer measurements reproduced exactly. The lower-memory implementation on CPU also reproduced its own earlier measurements exactly. A test with random queries, keys and values agreed with a direct calculation to within 0.000002. Across the four summaries and four blocks, the minimum cosine against the separate runs on the real photos was 0.9926. The lowest median was 0.9996. These are numerical checks, independent of votes.

A synthetic input test exercised all 21 combinations. The largest discrepancy in the score calculation against a separate implementation was below 0.00001.

### Numerical correction before the larger comparison

The original half-precision GPU implementation preserved the earlier answer and attention measurements exactly, but the added **difference** had a worst cosine of 0.92948 against a separate float32 calculation in the last block. Its median in that block was 0.99957. The worst case missed the 0.94 check, so do not use that path for the detail experiment. Retain the original path for the [original measurements](EVIDENCE.md) and check it separately. Keep every forecast independent.

For the four summaries only, repeat the same model on the same recorded inputs, using float32 for floating-point arithmetic throughout. Keep the four-bit weight codes and their specified scales. Require minimum cosine above 0.999 and median above 0.9999 for each kind against the independent causal passes. Check the original two-question pilot remains unchanged. Record the difference between the two calculations in the letter choice and attention measurements for all 430 trips. Do not mix the recomputed letter choices into the opponent comparison.

## Separate analysis of the available records · 21 December 2026

Collection stopped at the laptop's memory limit. The current [fixed-input policy](../../AGENTS.md) preserves every measurement and forbids collecting them again for a replay. The 430-trip experiment above remains incomplete. **Before fitting anything**, define a separate comparison restricted to what was already on disk.

* All 142 development trips and 206 of the 288 additional training trips have saved detail vectors. Use every one, including the pilot. Membership is determined entirely by the input manifest. The five regions are missing 29, 8, 16, 22 and 7 training trips. No held-out test trips or personal photographs enter this study.
* Keep all 430 trips in the report. Exclude missing rows, the evaluation fold and Amsterdam from fitting the new coefficients. Use the existing frozen estimates for all available trips and the original Scene coverage order, unchanged, for each missing trip. Break out the 206 and 82 separately. This measures a fallback policy. It cannot tell us what new measurements on the missing images might have done.
* Use the 126 changes above. Each feature group gets one weighted least squares step on the residuals of the five saved predictions with penalty 1.5 and 13 conjugate gradient steps. Standardize within each trip before and after averaging the relevant channels. Use the [alternative opening](ALTERNATIVES.md) for the short test and the unchanged first fifteen for the 30-photo test. Keep the two decisions separate.
* Also test whether these representations could find choices far from the cutoff if used alone. For each of the 21 groups take one step starting from a constant probability of 0.1 for each photo, using the existing fractional ten-choice targets, the same penalty and iteration count. Rank by this signal alone, with no control prefix or similarity costs. The main diagnostic uses all four focus layers. This is a diagnostic only, never a release candidate.
* Check the identities, original records and compression for every available trip. Freeze the resulting orders before looking up any matches. Report coverage of the [181 choices](CROSS-VIEW.md) missed by all 680 earlier comparisons separately from net gains. Apply the criteria already defined for the two release decisions. Keep all new calculations separate from the locked inputs.
