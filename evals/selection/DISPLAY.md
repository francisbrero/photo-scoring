# Which decisions follow the photo when it moves on a sheet?

## Plan before the 512-trip comparison · 21 December 2026

[Two independent editors](VOTES.md) recovered 94% of one another's choices with matching display order and 90% across different orders. Both the reviewer and sometimes the order changed. Check whether there is a reusable position effect before treating the whole difference as variation in taste.

- Use the 288 [additional training trips](VOTES.md) and check separately on the 224 [later training trips](SEASONS.md). Keep all 142 development comparisons, reserved test trips, personal photos and app scores out. Recover display positions from the recorded permutations. Original sheets had two pages of five rows and ten columns. Each thumbnail has one integer from 1 to 100. Use exactly the first five, first ten or all thirty choices.
- On the first 288 trips use five unordered pairs of different layouts. The first and third editors saw file digest order. The second saw the `repeat-1` shuffle and the fourth the `more-edits-v1` shuffle. On the other 224 use the two original layouts. Never compare two different photographs as a within-photo effect.
- For a photo that appears on different pages, tally whether the editor chose it only on page one, only on page two, both times or neither time. Count the same contrasts for top row, bottom row, left edge, right edge, outer border and four corners of each page. Include a negative control that assigns matching arbitrary layouts to each pair of decisions via a third, independent permutation for each layout. Report selection rates and differences. The main contrast is first page versus second at ten. Resample whole trips 20,000 times with seed 20261221 for intervals. Treat the other contrasts as exploratory.
- Measure whether learning where an image appeared on the sheet could explain the differences. Among decisions on the same photo where exactly one reviewer chose it, estimate the conditional probability of choosing the first occurrence using a logistic regression on differences in one-hot page, row and column. Compare an intercept-free model for the 100 different cells. Give each trip the same total potential weight as one pair of editors and use a ridge penalty of 10 on each coefficient. Fit only on the 288 trips. Compare with an even chance on the 224 other trips. Check agreement between the fitted direction and the decision for non-tied predictions. Also test the independent layout control.
- The placement of a picture on a particular answer sheet is never an input to an app ranking. Keep all existing edits and success criteria unchanged. Any subsequent attempt to reduce the effect of presentation in training needs a separate evaluation against both original edits.

## What changed when the same frame moved

**The second page had an advantage.** On the 224 later trips the same photo made the final ten 8.70% of the time on page one and 10.93% on page two. In the 822 cases with only one vote, it was picked on the second page 536 times (65%). For the 691 cases chosen both times, and the 9,711 chosen neither time, page made no difference to the decision.

Each row below compares the same photos across two edits. A change of page is required. The 288 trips contribute up to five comparisons per photo. The later 224 contribute one. The final column is the difference in percentage points, first page minus second, with paired 95% resampling intervals.

| Trips | Choices | Comparisons | Only on first | Only on second | Both | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 288 | 5 | 72,094 | 1,238 | 1,666 | 2,138 | −0.59 [−0.81, −0.38] |
| 288 | 10 | 72,094 | 2,348 | 3,516 | 4,278 | −1.62 [−1.92, −1.33] |
| 288 | 30 | 72,094 | 5,457 | 6,594 | 15,426 | −1.58 [−2.02, −1.13] |
| 224 | 5 | 11,224 | 148 | 278 | 328 | −1.16 [−1.53, −0.78] |
| 224 | 10 | 11,224 | 286 | 536 | 691 | −2.23 [−2.74, −1.71] |
| 224 | 30 | 11,224 | 682 | 1,075 | 2,451 | −3.50 [−4.25, −2.76] |

At ten choices the top row also did better (+0.97 and +0.95 points). The far right column did worse (−2.30 and −2.04 points). The border overall gave little difference (−0.08 and 0.00). The control using unrelated permutations gave page differences of −0.04 and +0.16 points. We used the digest prefix `display-control-v1/` followed by the layout name (`original`, `repeat-1` or `more-edits-v1`), a slash, the trip key, another slash and the zero-based photo index. The earlier exploratory check on just 96 of the 288 training trips had already suggested a page and right-edge effect. The 224-trip group does not include those trips.

### Can we tell which of two reviewers would pick a photo from its location alone?

Each example here has exactly one vote. Fit on 288 trips and predict on the other 224. Tied predictions count for log loss and are left out of accuracy. Even odds give log loss 0.6931. Both models estimate a single log odds difference between the two cells. The penalty is `10 × sum(coefficients²) / 2`.

| Choices | Disagreements | Correct using page, row and column | Log loss | Correct using individual cells | Log loss | Control, page, row and column |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 852 | 511/847 | 0.6616 | 485/847 | 0.6796 | 402/848 |
| 10 | 1,640 | 955/1,633 | 0.6631 | 936/1,633 | 0.6737 | 793/1,626 |
| 30 | 3,464 | 2,009/3,426 | 0.6704 | 2,024/3,426 | 0.6660 | 1,709/3,440 |

We checked every permutation against the 1,600 original blinded replies, counted the crossings again directly and verified the model estimates with an independent optimizer. Changing layout changes neighbors and numbers as well. This experiment cannot isolate those causes or establish why any particular selection changed. The accuracy in the table measures differences between two reviewers of **one** photograph. The app still has to choose among **all** photographs.

Recompute the page, row, edge and corner comparisons and both models without photos or downloads.

```sh
uv run --offline --frozen python -m evals.selection.display
```

## Follow-up before training · Account for placement in the training loss

Keep the original [album training](TRAIN-COVERAGE.md#what-is-learned) and answer keys. Compare the original network with four variants. Use the same three seeds, 22 passes, feature masks, optimizer and first-stage inputs. All five outer folds, the Amsterdam exclusion and the [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) remain fixed. Train only on the original 430 albums outside the held fold. No new test or personal photographs. The 224 trips above do not enter any fit.

1. For each outer fold and each ballot length, fit the additive page, row and column model using the four edits on eligible trips among the 288. Exclude **all** votes from held folds. Add the learned position effect to the predicted log odds only during training. Average the binary logistic losses for the original presentations of each photo. Give the extra [single-sheet vote](LEARNING.md) zero offset. Its weight is unchanged.
2. Repeat with half of those offsets.
3. Try the individual cell model at full strength.
4. Use the first method's learned effects assigned to the **unrelated** control positions. This holds the magnitude of the corrections fixed and breaks the link with what was shown.

The predicted log odds at selection time never use any layout, numbers, file order or editor identity. Check the original fit with zero offsets and compare derivatives to computing a separate logistic loss per vote. Measure the alternative five-photo opening both sequentially and [as a set](FIVE.md). For coverage keep the first fifteen slots. Test full and half weight on the new networks with the two current linear predictors. Compare the original two reference edits, gains, losses and the [206 recurring misses](PERSISTENT-MISSES.md) without ever identifying these cases to the model.

### Adjusting the votes in training

**Knowing the source of a bias did little to improve the shortlist.** The individual cell adjustment found 11 new matches across 54 changed slots and lost eight. It gained four on the first edit and lost one on the repeat. None of the eight proposals found a single one of the 206 recurring misses. The strongest observed opening came from the unrelated positions. We have no evidence for using placement when deciding which photos to show.

The opening tests retain all 30 frames. The test at 30 retains the released 15 and changes the next 15. Blend means equal shares of the original and new network estimates. The base networks use the [alternative opening](ALTERNATIVES.md) at five and the released ordering at 30.

| Training adjustment | Sequential five | Exhaustive five | In 30 | First + repeat | Recovered / lost | Edits at nine | Trips twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Base networks | 678 | 684 | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 |
| Page, row, column | 672 | 672 | 2,410 | 1,218 + 1,192 | 11 / 11 | 156 | 53 |
| Same, blend | 676 | 676 | 2,409 | 1,217 + 1,192 | 5 / 6 | 155 | 53 |
| Half offsets | 672 | 680 | 2,409 | 1,217 + 1,192 | 6 / 7 | 152 | 51 |
| Same, blend | 673 | 680 | 2,411 | 1,217 + 1,194 | 5 / 4 | 154 | 52 |
| Individual cells | 672 | 676 | 2,413 | 1,220 + 1,193 | 11 / 8 | 156 | 53 |
| Same, blend | 673 | 681 | 2,412 | 1,217 + 1,195 | 6 / 4 | 155 | 52 |
| Unrelated positions | 672 | 675 | 2,401 | 1,211 + 1,190 | 12 / 21 | 152 | 50 |
| Same, blend | 680 | 685 | 2,405 | 1,214 + 1,191 | 6 / 11 | 155 | 53 |

For the first 29 eligible trips we reconstructed the original shuffle using the two-digit trial number. Later trips used the saved trip key. The extra sheet was one of three or five eligible votes depending on the trip and budget. We checked all weights for the zero-offset control, reproduced the 60 new and 15 baseline prediction sets with a separate NumPy calculation to within 0.000006 and verified the training derivatives against individual votes to within 0.0000001. No test photos or models are needed for the sequential and coverage replay.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/display-orders.json
```
