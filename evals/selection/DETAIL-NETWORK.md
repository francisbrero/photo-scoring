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
