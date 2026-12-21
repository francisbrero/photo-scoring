# Can we choose 30 photographs by estimating the chance of finding nine?

## Plan before fitting · 21 December 2026

[Learning from competing pairs](FINALISTS.md) helped us predict the preferred photo in isolation. It did not improve recall on whole trips. Here we will learn a distribution over complete edits from the photographs alone. Use it to compare two goals for a particular review set. One is the expected number of exact choices it contains. The other is the probability of finding at least nine. Both can be calculated exactly under the model. Whether those numbers reflect new edits is an empirical question.

### A model of a complete edit

Use a [fixed-size determinantal point process](https://icml.cc/2011/papers/611_icmlpaper.pdf), a distribution on sets that favors high scores and complementary directions. An [early comparison](LEARNING.md) tried combinations of this kind without fitting them to the probability of the entire edit. The later [completion model](COMPLETION-MODEL.md) learned by hiding one choice at a time. This time compute the likelihood of each entire edit with all 100 photos competing.

1. Use the same [nested predictions](NESTED.md) as the completion model for five and ten. Keep its continuous quality estimates, both original edits, regional folds and exclusions. Train once for each withheld region. Each training trip's estimates must additionally exclude its own region. No Amsterdam during training. No personal, reserved, test or other new trips. No pair judgments, layouts or reference positions as inputs.
2. Let `q` be the estimate per photo and `b` its learned positive multiplier. Define `L = D S D` where `D` has diagonal entries `exp(b q / 2)` and `S` is a similarity matrix with unit diagonal. For `k` of five and ten assign each set `A` of exactly `k` photos a probability proportional to the determinant of its submatrix `L[A,A]`. Divide by the elementary symmetric polynomial of degree `k` of all 100 eigenvalues. The diagonal-only calculation is also a control for the [earlier fixed-size loss](NINE.md).
3. Compare four representations for `S`. The first is identity. For the others start with the mean of the six existing image cosine matrices and the mean of the four text-derived similarities. Symmetrize each mean, project away negative eigenvalues introduced by rounding and renormalize the diagonal. Mix matrices with nonnegative weights summing to one. Include identity in every mixture. The second representation adds the image matrix alone. The third adds both image and text. The fourth also includes the two matrices squared entry by entry and their entrywise product. Use 0.1% fixed identity for numerical stability in all cases. These representations can differ in how strongly they treat a shared subject and setting as repetitive.
4. Parameterize weights by a softmax with identity logit fixed at zero. Minimize the sum of the two negative log likelihoods per training trip plus half the squared length of the parameters including `b`. Start at `b = 1.7` and equal shares. Bound `b` between 0.01 and 6 and all free logits between −12 and 12. Check the gradient by finite differences. Freeze held-out predictions before inspecting any development ranking.

### Decisions

- **Five.** Within the released 30 choose a set of five. Compare the most probable set, the set with the highest sum of inclusion probabilities and an equal blend of the previous [joint utility](FIVE.md) with log probability divided by `b`. For every comparison preserve the rule against adding a close pair. Enumerate admissible sets and break ties in file digest order. Restore the earlier alternative ordering within and outside each winning five. Keep membership of the 30 exactly.
- **Thirty.** Lock the first fifteen. Fill the other slots from the remaining 85 by decreasing marginal probability of belonging to a ten-photo edit. This maximizes the expected number found subject to the locked positions. Start there and, separately, from the released 30. For each start test all single replacements of an unlocked photo with an unreviewed one. Make the replacement with the greatest improvement in the probability of at least nine exact choices. Use ascending outgoing then incoming content order to break ties. Stop when no improvement exceeds `1e−10` or after fifteen replacements. For the final review set preserve the locked positions then use marginal order within and outside the set. This search is local. It provides no guarantee of a global optimum.
- **Checks.** Verify normalization, marginal probabilities, event probabilities and candidate swaps by exhaustive enumeration of small examples including diagonal and repeated eigenvalues. Cross-check ten-photo probabilities on larger examples separately. Report held-out log likelihoods and calibration for the event. Compare actual match counts, edits and trips reaching the threshold, gains and losses and [recurring misses](PERSISTENT-MISSES.md). Report the 288 extra albums separately. Pair the three opening and coverage comparisons in the order listed. Apply the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) to each independently. The [checks for additional network initializations](SUBSTITUTES.md) and review of changed pairs still apply before any fresh test of an opening. A better probability estimate alone cannot qualify a change.

### Independent checks on the calculation

For a review set `R`, sum the principal minors of order `k` entirely in `R`. This is the weight of the edits with no misses. To count the edits with one miss at photo `j`, multiply `L[j,j]` by the sum of the minors of order `k−1` inside `R` after subtracting the outer product of column `j` and row `j` there, divided by `L[j,j]`. Sum over outside photos. This gives a separate check on the [implementation](set_probability.py), which diagonalizes the inside block just once. The normalizer is common to all review sets for the same album.

For an exchange, remove the outgoing photo first. Adding an outside candidate creates a new success precisely when the edit contains the candidate, `k−2` photos in the remaining review and one more outside photo. Compare that gain with the gain from restoring the original photo. The implementation uses elementary symmetric polynomials excluding one and two directions to evaluate all additions together. It treats gains within `1e−13` as numerical ties.

The [tests](../../tests/test_editor_set_probability.py) enumerate all edits of two through six photos from ten and every allowed exchange for a seven-photo review. They cover diagonal matrices, shared directions, repeated eigenvalues, complete agreement between training edits and ties. A second calculation conditions separately on each outside photo in a 100-photo example. On the real inputs all five folds reproduced the earlier held-out quality estimates. Projecting the rounded cosine matrices to positive semidefinite form changed an entry by at most 0.000080. On 20 training trips the largest absolute difference between the gradient and a numerical derivative was below 0.000000004 for all eight model and size combinations.

## Results

**The model learned to explain an edit better than it could predict whether the app would recover nine choices.** With both image and text similarities it predicted 131.28 successes for the released shortlist. The actual count was 155 out of 284. Exchanging photos raised the forecast to 135.33 and reduced the observed count to 151. It found 46 previously missed choices and displaced 51. The 12 comparisons recovered none of the [206 recurring misses](PERSISTENT-MISSES.md). Keep the released ranking.

### Forecasts for the existing 30

The losses are mean negative log probabilities per complete held-out edit in natural units. The final two columns compare forecasts and observed counts at nine for the 142 development trips and 288 additional training trips. Each has two independent edits, with the whole region held out. The Brier score averages squared errors in the probability of reaching nine on the development trips. Lower is better for both measures.

| Similarity | Loss at five | Loss at ten | Other 288 at five / ten | Brier | Predicted / actual | Other 288 predicted / actual |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Identity | 10.662 | 20.037 | 10.805 / 19.910 | .259 | 127.49 / 155 | 254.17 / 313 |
| Image | 10.542 | 19.481 | 10.679 / 19.470 | .257 | 130.73 / 155 | 261.77 / 313 |
| Image and text | 10.547 | 19.413 | 10.682 / 19.382 | .258 | 131.28 / 155 | 264.62 / 313 |
| With products | 10.546 | 19.414 | 10.675 / 19.382 | .258 | 131.28 / 155 | 264.60 / 313 |

Adding image and text similarities reduced the ten-photo loss by 0.624 against identity. A descriptive paired 95% interval across trips was 0.506 to 0.744 (20,000 draws, seed 20261221). Yet the low, middle and high thirds of the same model's forecasts anticipated 33.06, 42.54 and 55.68 successes. The actual counts were 53/96, 45/94 and 57/94. None of the four forecasts beat even the 0.250 Brier score from assigning every edit a one-half chance. These estimates would give poor guidance about when to stop reviewing.

### Changing the selection

Each row reports separate opening and coverage tests. For five, **Mode** maximizes set probability, **Marginal** maximizes the sum of inclusion probabilities and **Blend** adds the earlier joint utility. For 30, the first row for each model maximizes expected hits. The next two optimize probability from this solution and from the app respectively. Both starts yielded identical final orders on all 430 trips. No run used all 15 allowed exchanges. None met the [opening or full criteria](ALTERNATIVES.md#how-to-check-a-candidate).

| Similarity | Five rule | Five | Ten | Thirty | Gained / lost | Edits at nine | Trips passing twice | Other 288 at 5 / 10 / 30 | Other edits at nine |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released | Current | 657 | 1,419 | 2,410 | 0 / 0 | 155 | 53 | 1,267 / 2,841 / 4,879 | 313 |
| Identity | Mode | 670 | 1,430 | 2,378 | 33 / 65 | 148 | 54 | 1,309 / 2,959 / 4,870 | 301 |
| Identity | Marginal | 667 | 1,432 | 2,378 | 33 / 65 | 148 | 54 | 1,309 / 2,959 / 4,870 | 301 |
| Identity | Blend | 676 | 1,432 | 2,378 | 33 / 65 | 148 | 54 | 1,307 / 2,958 / 4,870 | 301 |
| Image | Mode | 659 | 1,429 | 2,396 | 30 / 44 | 152 | 52 | 1,305 / 2,956 / 4,884 | 305 |
| Image | Marginal | 662 | 1,432 | 2,399 | 31 / 42 | 155 | 55 | 1,303 / 2,961 / 4,883 | 305 |
| Image | Blend | 666 | 1,432 | 2,399 | 31 / 42 | 155 | 55 | 1,300 / 2,956 / 4,883 | 305 |
| Image and text | Mode | 658 | 1,429 | 2,398 | 40 / 52 | 152 | 52 | 1,306 / 2,953 / 4,887 | 308 |
| Image and text | Marginal | 661 | 1,431 | 2,405 | 46 / 51 | 151 | 51 | 1,308 / 2,959 / 4,884 | 307 |
| Image and text | Blend | 672 | 1,433 | 2,405 | 46 / 51 | 151 | 51 | 1,308 / 2,955 / 4,884 | 307 |
| With products | Mode | 663 | 1,429 | 2,398 | 40 / 52 | 152 | 52 | 1,311 / 2,953 / 4,885 | 307 |
| With products | Marginal | 658 | 1,431 | 2,403 | 44 / 51 | 150 | 50 | 1,316 / 2,956 / 4,884 | 307 |
| With products | Blend | 671 | 1,431 | 2,403 | 44 / 51 | 150 | 50 | 1,307 / 2,957 / 4,884 | 307 |

For the diagonal model no single swap improved the forecast after maximizing expected hits. For image, image and text, and products, it took 14, 19 and 18 swaps respectively across 142 trips from that starting point. The increase in forecast success was under 0.02 of one edit in each case.

We checked 1,754 small search decisions by direct enumeration and 120 event probabilities on three training albums independently. After freezing the 40 fits and their decisions, a separate calculation checked 3,426 distinct model, trip and review-set combinations. The largest absolute error in probability was below 2 × 10⁻¹³. Replay [the paired decisions](set-probability-orders.json) without the images or models.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/set-probability-orders.json
```
