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
