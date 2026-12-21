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

## Result on existing data

**Retain the current ranking.** The proposed 30-photo change lost two choices for every one it recovered. The strongest of the 126 changes at 30 was six behind the control. At five the strongest change recovered 675, short of the screening threshold of 686 and the [later five-photo release](RANK-FUSION.md) at 689. No candidate passed. All calculations reused the original picks and numerical measurements.

| Development comparison | Five of 1,420 | Ten of 2,840 | Found in 30 of 2,840 | Edits at nine of 284 | Both edits of 142 |
|---|---:|---:|---:|---:|---:|
| Scene coverage | 657 | 1,419 | 2,410 | 155 | 53 |
| Focus, proposed opening | 663 | 1,431 | 2,410 | 155 | 53 |
| Focus, proposed coverage | 657 | 1,419 | 2,398 | 148 | 48 |
| Focus alone, diagnostic | 430 | 982 | 1,907 | 26 | 8 |
| Highest at five, difference in block 20 | 675 | 1,430 | 2,410 | 155 | 53 |
| Highest at 30, picture in block 28 | 657 | 1,419 | 2,404 | 149 | 49 |
| Highest alone at 30, end in block 12 | 470 | 1,014 | 1,992 | 39 | 8 |

The main opening swapped 151 slots at five, gaining 86 and losing 80 choices. Its two editor totals were 335 and 328. The main coverage comparison swapped 136 slots at 30, gaining 12 and losing 24 choices. The two totals were 1,210 and 1,188. Across all 126 coverage trials just three of the 181 previously unrecovered choices appeared even once. A different, unconstrained ranking from the focus signal alone recovered 46 of those choices, but lost 628 of the original matches.

| Additional training trips | Five on 206 available | Ten on 206 | In 30 on 206 | In 30 on 82 missing | In 30 on all 288 |
|---|---:|---:|---:|---:|---:|
| Scene coverage | 902 | 2,027 | 3,501 | 1,378 | 4,879 |
| Proposed opening | 945 | 2,122 | 3,501 | 1,378 | 4,879 |
| Proposed coverage | 902 | 2,027 | 3,497 | 1,378 | 4,875 |
| Focus alone | 627 | 1,494 | 2,876 | 1,378 | 4,254 |

In a follow-up check, 97 photos outside the previous union appeared in at least 19 of the 21 direct shortlists. They accounted for eight choices, including one photo selected by both editors. The last five slots of the control contained 159 choices in 710 photos. This compares aggregate rates. A paired swap would depend on which trips contain those frames. The 21 predictions share a model and training data, so agreement need not be independent.

### Checks and limits

* Verified 34,800 distinct identities, the original inputs and the stored compression checks. Minimum cosine after compression was 0.999866. The two earlier numerical implementations differed on 199 of 27,840 letter decisions. The weakest attention correlation was 0.998045, and the median per-trip median logit difference was 0.03021. The original measurements remain in place.
* The five fits used 268, 272, 279, 285 and 284 training trips. A separate calculation reproduced all 4,384,800 held-out numbers to within 0.000003 and verified the training masks and the final equation residuals. The fixed 13 steps are approximate. The median relative residual across 630 systems was 2.84% and the largest was 40.47%. These findings apply to that fixed procedure.
* A second implementation checked all 11,739,000 positions from 126 openings, 126 coverage changes and 21 standalone diagnostics. It checked the original order for every missing trip and all three sets of counts. The local input manifest SHA-256 is `20f53a967e43e7b70768a2d42e3a7b1f1da7a5dd9bfc644d66d03079060ddff1`. The order manifest SHA-256 before counting is `eb54e1a5b08033363eb732668aed75b853653ab8913e6e5e0f36c64ea6e98141`.

### Numerical accuracy follow-up, before further calculation

The fixed 13 steps left a substantial residual in some of the training equations. Check whether stopping early affected the decision. Resume the same 630 systems from their saved coefficients, residuals and search directions. Stop once each residual norm divided by its initial norm is below 0.0001, with a limit of 120 total steps. Check the residuals independently against the original equations. Hold the input records, regional splits, targets, weights, feature groups, fallback on missing trips, decisions and [screen](ALTERNATIVES.md#how-to-check-a-candidate) fixed. Compare the resulting 273 orders with the 13-step orders and the original control. This follow-up uses only saved numerical records.

**The decision held.** Every system reached the tolerance by step 53. A separate calculation found a worst relative residual of 0.00009672 and reproduced the held-out values to within 0.000003. It verified all 11,739,000 resulting positions and the exact changes against the 13-step run. No setting passed the screen.

| Main comparison | 13 steps | Tighter solve | Changed slots | Gained / lost vs 13 steps |
|---|---:|---:|---:|---:|
| Opening in five | 663 | 663 | 0 | 0 / 0 |
| Coverage in 30 | 2,398 | 2,396 | 6 | 0 / 2 |
| Focus alone in 30 | 1,907 | 1,903 | 93 | 24 / 28 |

Across the 126 coverage trials the median change was five slots out of 4,260. The median change in recovered choices was zero, and the range was −8 to +8. The best setting stayed at 2,404 in 30. The best opening stayed at 675 in five. The diagnostic alone reached at most 1,987. The 82 fallback trips never changed. The new order manifest SHA-256 is `867be28dd20e5d1d5c310ee5010effc31ffc4306ff1f9769def8a1f67909a018`.
