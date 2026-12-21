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
