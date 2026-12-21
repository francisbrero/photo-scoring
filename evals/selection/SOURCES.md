# Which mistakes can several different image models catch?

## Plan before combining the signals · 21 December 2026

The [earlier ensemble](ENSEMBLE.md) tried different supervision on the same inputs. Its estimates tended to move together. A subject detector, a captioner and a depth model can see different evidence in a frame. Test whether any shared evidence helps, then whether strong evidence in a minority of models helps. This is a diagnostic study. Running every model on every photograph would be expensive.

Keep all five regional exclusions and the original 430 development and training trips. Include only additional visual representations with the same five correction targets on this complete sample. Use the existing predictions for each trip from fits that withheld its region. Amsterdam remains outside fitting. Do not select or weight contributors by the earlier results. Any held-out trip can use its own image statistics. Its choices are hidden from the method. Keep personal photos, test trips, their references and the later seasons outside this study.

### Eight sources

Use every representation within each of these studies, with each source receiving the same total weight.

| Source | Representations |
| --- | ---: |
| [Qwen Vision on small previews and pages](CONTACT.md) | 15 |
| [Memorability](MEMORY.md) | 15 |
| [C-RADIO local detail](DETAIL.md) | 16 |
| [Depth](DEPTH.md) | 14 |
| [ScoreLens](LENS.md) | 13 |
| [Visual attention](GAZE.md) | 16 |
| [Caption transfer](CAPTIONS.md) | 10 |
| [Subject geometry](SUBJECTS.md) | 14 |

Each existing correction estimates a change to five outputs. Use the first five, first ten and original ten-photo votes for the opening. Use the first ten, first thirty and original ten-photo votes for the review budget. Standardize each output within the album, average the three outputs and standardize again for each representation. Average representations and standardize again for each source. Use population standard deviations with floor `1e-7` throughout. Keep rankings for the two budgets separate.

### How to use agreement

Compare the mean, median, second-highest score and second-lowest score across the eight sources. The second-highest rewards strong support from at least two sources. The second-lowest requires wider support. Also try the mean plus or minus one population standard deviation and the mean of within-trip percentile ranks using midranks. Finally, test a mean that discounts correlated sources. For each trip form the eight by eight correlation matrix of the standardized scores as the mean of the per-photo outer products. Add half the identity. Solve against a vector of ones, clip negative weights to zero and normalize them to sum to one. This calculation uses no labels.

Standardize each combined score. Add it with weights 0.06 and 0.16 to the [alternative opening](ALTERNATIVES.md) or to the [review score after the first 15](COVERAGE.md). Use both the sequential and [joint five-photo decision](FIVE.md), preserving membership of the first thirty for the opening and the first fifteen positions exactly for coverage. Keep the existing repetition costs. Report every setting, changes in matches, passing edits and trips, [persistent misses](PERSISTENT-MISSES.md) and agreement on the other 288 trips. Compare against the same controls. Check the effect of using just one source at a time at the smaller weight as a diagnostic only. Check the correlations, assignment of rows, input hashes and both decision tables independently. Use the [same criteria for any prospective trial](ALTERNATIVES.md#how-to-check-a-candidate).

### Checks before evaluating the combinations

The [calculation](sources.py) takes one trip at a time when computing weights and ranks. [Tests](../../tests/test_editor_sources.py) verify column membership, shifts and scale changes, duplicated sources, ties, singular correlations and changes of photo and source order. The per-photo midranks matched a separate calculation on arrays of one, two, ten and 100 photos. Solving the regularized system or forming its inverse directly gave agreement within `1e-14` on the original weighted scores. The largest observed difference after standardization on constant two-photo examples was below `5e-10` because the floor scales rounding error by ten million. The comparisons use 100-photo albums.

## Results

**The signals differed, but combining them missed more choices than it recovered.** The best of the sixteen combinations on 142 development trips found 15 extra choices and displaced 19. All sixteen fell short of both five-photo controls. We will keep these extra inputs out of the product.

For each pair of sources we averaged the within-trip correlation over all 142 trips. At the review budget those 28 averages ranged from .079 to .505 with a median of .353. For the opening the range was .089 to .525 with a median of .362. Local detail and the page model were the most correlated in both comparisons. The visual attention correction received the largest average weight when discounting correlated sources, 23.3% at 30. A different signal need not identify a missed keeper. The weighted average at 0.06 found ten new choices and displaced 26.

### All eight sources

The first two columns compare variants for ordering the existing shortlist. They count the strongest five choices of each edit at five and the full ten at ten. The remaining columns describe the separate 30-slot comparison, with the first fifteen pictures fixed. “Recurring” counts recovered choices among the 206 misses that [earlier studies](PERSISTENT-MISSES.md) never found. The last column gives matches out of 5,760 and passing edits out of 576 on the additional training trips, with the corresponding region excluded.

| Setting | Sequential 5 / 10 | Joint 5 / 10 | Thirty | First + repeat | Gain / loss | Edits at nine | Trips twice | Recurring | Other 288 at 30 / edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Controls | 678 / 1,431 | 684 / 1,433 | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 | 0 | 4,879 / 313 |
| `mean-0.06` | 658 / 1,423 | 660 / 1,424 | 2,406 | 1,213 + 1,193 | 15 / 19 | 152 | 51 | 0 | 4,883 / 312 |
| `mean-0.16` | 647 / 1,422 | 649 / 1,422 | 2,381 | 1,198 + 1,183 | 39 / 68 | 146 | 46 | 0 | 4,896 / 317 |
| `median-0.06` | 661 / 1,425 | 667 / 1,426 | 2,402 | 1,211 + 1,191 | 15 / 23 | 150 | 49 | 0 | 4,880 / 314 |
| `median-0.16` | 654 / 1,427 | 660 / 1,426 | 2,379 | 1,197 + 1,182 | 38 / 69 | 144 | 46 | 0 | 4,897 / 316 |
| `high-0.06` | 653 / 1,421 | 658 / 1,423 | 2,402 | 1,212 + 1,190 | 16 / 24 | 148 | 50 | 0 | 4,885 / 313 |
| `high-0.16` | 652 / 1,421 | 660 / 1,422 | 2,373 | 1,195 + 1,178 | 36 / 73 | 141 | 42 | 0 | 4,895 / 318 |
| `low-0.06` | 654 / 1,421 | 663 / 1,422 | 2,400 | 1,209 + 1,191 | 13 / 23 | 154 | 52 | 0 | 4,887 / 307 |
| `low-0.16` | 643 / 1,420 | 645 / 1,421 | 2,388 | 1,199 + 1,189 | 41 / 63 | 151 | 49 | 1 | 4,900 / 308 |
| `plus-0.06` | 653 / 1,422 | 660 / 1,423 | 2,398 | 1,210 + 1,188 | 11 / 23 | 146 | 48 | 0 | 4,879 / 313 |
| `plus-0.16` | 649 / 1,420 | 659 / 1,419 | 2,380 | 1,198 + 1,182 | 38 / 68 | 141 | 44 | 0 | 4,887 / 316 |
| `minus-0.06` | 655 / 1,417 | 664 / 1,420 | 2,404 | 1,211 + 1,193 | 16 / 22 | 152 | 50 | 0 | 4,891 / 311 |
| `minus-0.16` | 650 / 1,423 | 656 / 1,423 | 2,388 | 1,202 + 1,186 | 38 / 60 | 152 | 50 | 0 | 4,908 / 312 |
| `ranks-0.06` | 661 / 1,425 | 664 / 1,426 | 2,405 | 1,211 + 1,194 | 16 / 21 | 152 | 51 | 0 | 4,884 / 310 |
| `ranks-0.16` | 650 / 1,420 | 653 / 1,419 | 2,381 | 1,197 + 1,184 | 37 / 66 | 148 | 46 | 0 | 4,897 / 316 |
| `weighted-0.06` | 653 / 1,418 | 660 / 1,419 | 2,394 | 1,206 + 1,188 | 10 / 26 | 151 | 48 | 0 | 4,888 / 313 |
| `weighted-0.16` | 651 / 1,424 | 657 / 1,423 | 2,372 | 1,194 + 1,178 | 36 / 74 | 147 | 45 | 0 | 4,896 / 317 |

Only `low-0.16` found one of the 206 recurring misses. It had been below rank 40 and among the strongest five in its edit. None of the combinations rescued one of the six recurring pictures that four editors picked. The 288 additional trips tell a different story in aggregate. The largest gain there was 29 choices for `minus-0.16`. The same setting lost 22 on the 142 trips and one passing edit on the 288. The training comparison cannot substitute for a fresh test.

### One source at a time

These use all representations of a single source. The nearest result on the development trips came from the memorability study. Even it lost two choices at 30.

| Setting | Sequential 5 / 10 | Joint 5 / 10 | Thirty | First + repeat | Gain / loss | Edits at nine | Trips twice | Recurring | Other 288 at 30 / edits at nine |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `page-0.06` | 659 / 1,430 | 668 / 1,428 | 2,402 | 1,213 + 1,189 | 15 / 23 | 150 | 50 | 0 | 4,884 / 313 |
| `memory-0.06` | 665 / 1,426 | 672 / 1,428 | 2,408 | 1,213 + 1,195 | 18 / 20 | 152 | 50 | 0 | 4,881 / 312 |
| `detail-0.06` | 651 / 1,420 | 657 / 1,419 | 2,405 | 1,216 + 1,189 | 17 / 22 | 152 | 50 | 0 | 4,889 / 310 |
| `depth-0.06` | 644 / 1,420 | 649 / 1,422 | 2,394 | 1,205 + 1,189 | 14 / 30 | 151 | 52 | 0 | 4,884 / 312 |
| `lens-0.06` | 661 / 1,428 | 664 / 1,430 | 2,404 | 1,214 + 1,190 | 14 / 20 | 148 | 49 | 0 | 4,886 / 306 |
| `attention-0.06` | 660 / 1,425 | 664 / 1,426 | 2,402 | 1,213 + 1,189 | 15 / 23 | 152 | 49 | 0 | 4,882 / 312 |
| `caption-0.06` | 656 / 1,428 | 665 / 1,430 | 2,389 | 1,205 + 1,184 | 17 / 38 | 142 | 46 | 0 | 4,879 / 310 |
| `subject-0.06` | 649 / 1,421 | 645 / 1,421 | 2,393 | 1,204 + 1,189 | 11 / 28 | 148 | 47 | 0 | 4,865 / 304 |

We rechecked the frozen inputs and exclusions for all 113 representations, all 430 trips, the score combinations, the edits at both opening budgets, the coverage changes and the recurring misses. No setting met the [requirements for a new trial](ALTERNATIVES.md#how-to-check-a-candidate). Recompute the [sequential](sources-orders.json) and [joint](sources-sets-orders.json) comparisons against the recorded editors.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/sources-orders.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/sources-sets-orders.json
```
