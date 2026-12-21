# Which combinations of visual features travel between albums?

## Plan before computing the kernel · 21 December 2026

The [earlier quadratic estimate](CONTENDERS.md) used fewer trips and the [analogy experiment](ANALOGUES.md) used one nearest example per other trip. Here learn from **all** eligible photographs at once. This asks whether pairs of features within each view can predict choices the existing ranking underestimates. Use only saved numbers from the original 430 development and training trips. Load no photographs or image models.

### What changes

- Within each trip, subtract the mean vector for each of the six saved views. Scale the residual vectors to unit length separately per frame and view. Form a kernel by averaging the six **squared** inner products between two frames. This is equivalent to fitting six symmetric matrices, with each pair of feature coordinates allowed its own effect. A new trip needs only the matrices and its own cached measurements. No ballot or photograph from a training trip needs to ship.
- Use the existing [five folds and nested estimates](NESTED.md#splits). Each training trip has a prior learned outside both its own and the evaluation folds. Shift the log odds for ten by a constant per trip to give ten expected choices, giving probabilities `p`. Fit to the [four preserved ballots](SUPPORT.md) and separately to the original release targets. Only training trips outside the evaluation fold provide outcomes. Always exclude Amsterdam. Keep private folders, all test collections and later seasons out.
- With `y` the fraction choosing a photo and `w = p (1 − p)`, learn a correction `f` to the log odds. Use the local quadratic approximation to logistic loss and allow a separate intercept per trip. This gives linear term `(p − y) f` and quadratic term `w (f − m)² / 2` summed over photos, with `m` the weighted mean correction for the trip. Add half the squared model norm times 0.15 or 1.5. Store the symmetric kernel in bounded blocks in half precision and verify the solve against those blocks.
- Add the correction divided by the fitted slope to the saved app estimate after the first 15. Use the full or half adjustment. The main run uses four ballots, 0.15 and the whole adjustment. Use the unchanged sequential penalties for all methods. Recover the exact original ordering with zero adjustment. Compare the dual equations with an explicit feature fit on small data, check the held-out masks and numerical residuals and lock every proposed order before counting choices.
- Keep the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). Report exact choices in thirty, including losses, on 142 trips and check the other 288 separately.

## Results

The main correction brought one photo from **48th into the first 30** that both editors chose and [680 earlier comparisons](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026) had all missed. That earned two matches. Across all **390 replacements**, the method recovered 57 picks and displaced 64. The net loss was seven on the 142 trips and 29 on the other 288. No setting met the requirements to advance.

On the main run 25 trips improved, 87 tied and 30 worsened. The changes by region were −4, −5, +6, −4 and 0. The first and repeat counts were 1,213 and 1,190. The first 15 positions never changed.

| Targets | Penalty | Change | Picks / 2,840 | Gained / lost | Edits at nine / 284 | Both / 142 | Other picks / 5,760 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| App | | None | 2,410 | | 155 | 53 | 4,879 |
| Four ballots | 0.15 | Half | 2,407 | +32 / −35 | 153 | 54 | 4,881 |
| Four ballots | 0.15 | Full | 2,403 | +57 / −64 | 154 | 51 | 4,850 |
| Four ballots | 1.5 | Half | 2,406 | +10 / −14 | 149 | 49 | 4,879 |
| Four ballots | 1.5 | Full | 2,404 | +15 / −21 | 149 | 49 | 4,890 |
| Original | 0.15 | Half | 2,402 | +31 / −39 | 152 | 52 | 4,878 |
| Original | 0.15 | Full | 2,388 | +51 / −73 | 145 | 50 | 4,840 |
| Original | 1.5 | Half | 2,403 | +9 / −16 | 150 | 50 | 4,881 |
| Original | 1.5 | Full | 2,403 | +18 / −25 | 148 | 48 | 4,888 |

### Verification

The [calculation](quadratic.py) agrees with a [small explicit fit](../../tests/test_editor_quadratic.py) including separate unpenalized intercepts. Independent checks of 184,900 kernel entries against double precision found a maximum absolute error of 0.000122. The largest relative equation residual across 20 fits was below 0.000001. A separate calculation reproduced all 860,000 fitted values to within 10⁻¹⁰. The pre-count manifest for the local files has SHA-256 `f243d394fb3dceb429049fb76ad070f590ce491330dac6d1fc63442a5a71536b`. We verified all 344,000 positions and 68,800 reference comparisons.
