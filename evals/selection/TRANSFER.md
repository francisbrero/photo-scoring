# Do similar albums teach the same editing choices?

## Plan before fitting · 21 December 2026

A sports sequence and a landscape trip can each include one exceptional frame. The distinction between that frame and its neighbors may be quite different in the two albums. Test whether a training choice transfers better to another album when both have similar subjects or both vary in similar ways. Use every eligible pair of photographs across training albums. Avoid a fixed threshold for identifying a similar trip.

### Comparisons

Use the [same 430 development and training trips](TRAIN-COVERAGE.md), five regional folds, six cached image representations, 100 photos per trip, original targets and fixed checks at five, ten and thirty. Use no new inputs. Amsterdam is for evaluation only. Never include a test or private album. The evaluation trip can supply its own photos for normalization. Its photos and answers cannot contribute to training. This is a feasibility study. Do not ship training images or their individual representations.

For album `a` let `X_a` be the 100 by 7,808 input to the released [album network](../../photo_score/triage/coverage.py), after storage in half precision and before dropout. Let `m_a` be its mean image vector. Subtract that mean and scale the rows together to give a root mean square row length of one. Call this matrix `Z_a`. Compare two albums as follows.

- **Frame difference.** Start with the matrix `G_ab = Z_a Z_bᵀ` of dot products. The control is an ordinary linear fit to the centered images.
- **Similar subjects.** Let `M_ab` be the fourth power of the average of one and the cosine of the two album means. It gives more influence to examples from trips with similar average content.
- **Similar variations.** Let `V_ab` be the cosine between the two covariance matrices `Z_aᵀ Z_a` and `Z_bᵀ Z_b`, treating each as one long vector. Evaluate the numerator as the sum of squares in `G_ab`. Use the same expression on the diagonal blocks for the two norms. This can match albums based on how photos vary even if their mean subjects differ.
- **Interaction.** Separately square each entry of `G_ab`, center that matrix over each album on both axes, and rescale each album to give a mean diagonal of one in its own block. The result is a linear fit to all pairwise products of centered features.

Compare the linear and interaction fits with four weights on the blocks between albums, giving eight fits in total. The weights are one, `M`, `V` and `M V`. The primary comparison uses `V` with linear image differences. There is no nearest-neighbor search, explicit genre classification or fitting of these weights. Use the same calculation at training and prediction. A prediction must be identical whether or not other validation albums are present.

### Fitting and checks

Use the [one-step correction](CONTACT.md#results--21-december-2026), penalty 1.5, 13 conjugate gradient steps. Express all calculations through matrix products of the blocks above to avoid forming billions of feature products. Compare against an explicit small example using direct feature expansion, including both the subject and covariance weights. Verify the effect of image and album permutations, training masks and the linear prediction by a separate calculation. Check the original file digests and folds before scoring.

Compare all three established target combinations at 0.06 and 0.16. Use the [alternative opening](ALTERNATIVES.md) for a change within the 30, and separately the [Scene coverage](COVERAGE.md) first fifteen for changes at thirty. Report results against both original edits for the 142 development trips. Report separately the other 288 trips with each trip’s fold excluded, and the [206 recurring misses](PERSISTENT-MISSES.md). Keep the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). A prospective trial would also require a compact model reproducing the qualifying result without distributing individual photo representations.

## Numerical check before scoring

The first single-precision calculation of the linear control disagreed with a separate fit in feature coordinates. Their largest prediction difference was 0.083. The direct calculation on tiny matrices agreed, but it did not test the original scale or the effect of many nearly parallel directions. No ranking or recall calculation used those predictions.

Keep the same inputs, weights, step count and objective. For each of the 13 steps, remove projections on the previous directions twice in double precision. Minimize the same quadratic objective over their span. In exact arithmetic this is the same space explored by conjugate gradients. Check the linear solution by generating the directions separately in the original 7,808 coordinates. Also check the ordinary recursion in double precision and the effect of computing the image dot products in single precision. Avoid basing any decision on an unexplained difference.

## Results

**None of the 48 changes recovered more choices than the released shortlist.** The closest used a linear comparison of frame differences, weighted by similar variation within the two albums. It changed 117 of the 4,260 review slots, recovered 19 choices and displaced 23. Both editors lost choices. The released method reached nine on 155 of 284 edits, versus 151 here.

Weighting by similar subjects was a modest change. The median weight for different albums was 0.791. Weighting by similar variation brought the median down to 0.121. This makes examples in the same album count relatively more than examples from other albums. The quadratic versions were closer to the [alternative opening](ALTERNATIVES.md) but none matched its 678 in five. The best recovered 675, including 339 first and 336 repeat picks. The opening and coverage comparisons are separate.

| Opening setting | In 5 / in 10 | Coverage setting | In 30 | First + repeat | Recovered / lost | Edits at nine / trips twice | Other trips in 5 / in 30 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Released | 657 / 1,419 | Released | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 / 53 | 1,267 / 4,879 |
| `imageflat-focus-0.06` | 659 / 1,427 | `imageflat-focus-0.06` | 2,401 | 1,211 + 1,190 | 19 / 28 | 149 / 50 | 1,314 / 4,870 |
| `imagemean-focus-0.06` | 659 / 1,429 | `imagemean-tall-0.06` | 2,401 | 1,213 + 1,188 | 16 / 25 | 152 / 50 | 1,311 / 4,877 |
| `imagevariation-focus-0.06` | 658 / 1,425 | `imagevariation-tall-0.06` | 2,406 | 1,215 + 1,191 | 19 / 23 | 151 / 50 | 1,313 / 4,872 |
| `imagejoint-short-0.06` | 656 / 1,427 | `imagejoint-tall-0.06` | 2,405 | 1,215 + 1,190 | 18 / 23 | 150 / 49 | 1,318 / 4,875 |
| `squareflat-focus-0.06` | 670 / 1,426 | `squareflat-tall-0.06` | 2,402 | 1,211 + 1,191 | 14 / 22 | 152 / 51 | 1,321 / 4,886 |
| `squaremean-tall-0.06` | 670 / 1,426 | `squaremean-focus-0.06` | 2,403 | 1,213 + 1,190 | 10 / 17 | 147 / 47 | 1,326 / 4,876 |
| `squarevariation-short-0.06` | 675 / 1,428 | `squarevariation-focus-0.06` | 2,403 | 1,213 + 1,190 | 10 / 17 | 151 / 51 | 1,324 / 4,890 |
| `squarejoint-focus-0.06` | 674 / 1,428 | `squarejoint-tall-0.06` | 2,403 | 1,213 + 1,190 | 13 / 20 | 148 / 48 | 1,316 / 4,879 |

Each row shows the best five and best thirty for that comparison. For the other 288 trips we used exactly those same two settings. They have 2,880 possible strongest picks and 5,760 ten-photo choices. Across all settings we found 640–675 in five and 2,373–2,406 in thirty on the 142 trips. Taken together the changes reached only four of the [206 recurring misses](PERSISTENT-MISSES.md). No change recovered any of the six distinct frames chosen by all four editors among those misses.

### Checks

- Verified the 43,000 inputs, five exclusion masks and all 946 blocks of image dot products. The largest error in sampled values compared with direct double-precision products was 0.00000103. Tested eight explicit feature expansions and 24 small direct solves.
- For the linear control, the stabilized dual calculation differed from the separate primal calculation by at most 0.0000195. The ordinary double-precision primal recursion differed by less than 0.000000003. This removed the earlier numerical discrepancy without changing the fitting objective. The maximum orthogonality error across all eight fits was below 0.00000000000003.
- Independently replayed the 48 decisions using the actual frame numbers. The [saved orders](transfer-orders.json) include the 15 distinct settings in the table. The other changes never reached either threshold.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/transfer-orders.json
```
