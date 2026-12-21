# Can a new image representation change which photos compete?

## Protocol before evaluating the new measurements · 21 December 2026

The [detail test](DETAIL.md) measures the value of separate image representations with a fixed correction to an existing score. That leaves the comparisons between photos inside the model unchanged. A useful detail could distinguish a shot from other pictures of the same subject. Test the same measurements inside the [album network](TRAIN-COVERAGE.md#what-is-learned). No extra image encoding or new selections are needed.

Use the 430 training and development trips. Train outside the entire fold for each prediction and exclude Amsterdam from training. Keep the original three inclusion targets, order of the 100 photographs by digest, hints fitted outside the held fold, trip batches, loss and optimizer. Use the same three seeds at the existing 22 epochs. Keep private and test photos out. The following comparisons use cached measurements for research only.

### Four fits per seed

Use a group of six views of the whole frame. At each of the two scales take the first and second summary vectors and the mean of the patch representations. Use each normalized to unit length. For each view subtract its mean over the 100 frames and divide by the root mean square length of those differences. Add 0.3 times the original unit vector. Concatenate the six views and divide by the square root of six. Use the same procedure with a second group containing the changes in the first two summary vectors across scales, followed by the four [regional comparisons](DETAIL.md). Use half precision at the input boundary as in the original network.

1. Supply only the six whole-frame views as image inputs. Keep the four existing similarity matrices.
2. Keep the same six views but replace the four matrices used inside attention with cosines of the two original summary vectors at each of the two scales, larger view first. Compare with the first fit using identical initialization and dropout masks.
3. Replace the six views by the group of differences and regional comparisons. Use the original four similarity matrices.
4. Combine the original image features with the two large summary vectors and the two small summary vectors. Scale the original features by the square root of 2/3 and the new group by the square root of 1/3. Use the original four similarity matrices. This is the primary proposal. The extra parameters are a consequence of the additional inputs.

### Checks and outcomes

Validate feature scaling and input order separately. Reproduce a training control, check that changing a held trip's labels cannot affect its training set and calculate every held prediction again from saved weights using NumPy. Keep both linear estimates and all penalties at inference. Compare each set of predictions on its own and averaged with the existing networks, after the usual within-trip normalization. Report membership at ten using log loss on the original choices and exact counts for the two [development decisions](ALTERNATIVES.md#how-to-check-a-candidate). Include both the sequential and exhaustive opening. Check whether any of the [recurring misses](PERSISTENT-MISSES.md) are rescued. The other 288 trips are a secondary analysis. Require the same gates and an independent trial before any claim of improvement.

## Results

The primary combination of the existing images and the new summary vectors changed 250 of 4,260 review slots. It recovered 44 new choices and displaced 46. The closest result at 30 was the average of the whole-frame network and the control. It gained three exact choices but lost three passing edits. Neither it nor the seven other changes qualified.

Using only the detail group found five of the 206 recurring misses. All five were originally below position 40 and one was among an editor’s strongest five. That came at a cost of 28 fewer correct choices overall. This same network mixed with the control found 23 additional choices on the other 288 trips but lost 24 on the first 142. Those other albums cannot substitute for the original decision.

The control predicts with the original networks. The first four numeric columns compare two ways of choosing the opening among the same 30 frames. Its sequential opening uses the [alternative method](ALTERNATIVES.md) and its exhaustive opening tests [all possible sets of five](FIVE.md). For the independent test at 30, the control uses the released ranking. A row with “+ control” uses the equal average of the two network estimates. Use 1,420 as the denominator at five, 2,840 at ten and thirty, and 5,760 at thirty for the additional trips.

| Network | Sequential 5 | In 10 | Exhaustive 5 | First + repeat at 5 | In 10 | In 30 | First + repeat at 30 | Found / lost | Edits at nine | Trips twice | Other trips in 30 | Recurring found |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 678 | 1,431 | 684 | 343 + 341 | 1,433 | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 | 4,879 | 0 |
| Whole | 664 | 1,428 | 662 | 335 + 327 | 1,430 | 2,399 | 1,208 + 1,191 | 48 / 59 | 149 | 48 | 4,884 | 1 |
| Whole + control | 654 | 1,424 | 655 | 332 + 323 | 1,426 | 2,413 | 1,214 + 1,199 | 23 / 20 | 152 | 51 | 4,881 | 0 |
| New similarities | 658 | 1,430 | 657 | 331 + 326 | 1,432 | 2,397 | 1,205 + 1,192 | 48 / 61 | 147 | 49 | 4,885 | 2 |
| New similarities + control | 657 | 1,422 | 660 | 334 + 326 | 1,425 | 2,401 | 1,208 + 1,193 | 20 / 29 | 148 | 49 | 4,880 | 0 |
| Detail | 649 | 1,429 | 647 | 327 + 320 | 1,428 | 2,382 | 1,192 + 1,190 | 54 / 82 | 136 | 45 | 4,881 | 5 |
| Detail + control | 665 | 1,426 | 666 | 334 + 332 | 1,427 | 2,386 | 1,202 + 1,184 | 26 / 50 | 145 | 46 | 4,902 | 0 |
| Mixed | 662 | 1,429 | 666 | 335 + 331 | 1,429 | 2,408 | 1,217 + 1,191 | 44 / 46 | 150 | 51 | 4,885 | 0 |
| Mixed + control | 675 | 1,431 | 679 | 341 + 338 | 1,434 | 2,407 | 1,214 + 1,193 | 24 / 27 | 150 | 52 | 4,881 | 0 |

Only the whole-frame network reduced the mean log loss of membership in ten on both sets of trips. The difference was small and that version lost 11 exact choices on the main comparison.

| Network | First 142 | Other 288 |
| --- | ---: | ---: |
| Control | 0.239583 | 0.235076 |
| Whole | 0.236711 | 0.234367 |
| New similarities | 0.238053 | 0.235800 |
| Detail | 0.246054 | 0.239211 |
| Mixed | 0.244718 | 0.242696 |

The control matched the original training run exactly. We compared the half-precision inputs with a separate double-precision calculation. An initial bound on absolute vector error failed for long vectors. The maximum relative error over individual vector lengths was below 0.000232 after rounding. The largest absolute similarity difference was below 0.000246. For each of 60 new fits and 15 controls we checked the training mask, scaling, held predictions and exact counts. NumPy reproduced all held predictions to within 0.000006. The recorded file covers the sequential and 30-photo tests.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/detail-network-orders.json
```
