# Do small previews carry more information together?

## Development plan · 20 December 2026

My [blind edit](EDITOR.md#protocol-fixed-before-reviewing-photos) starts with small photographs side by side. The current offline models look at each file separately before comparing summaries. A [language model asked to select a grid number](CONTEXT.md#showing-ten-pictures-at-once) often chose the same cell. Here the local [Qwen Vision encoder](../../photo_score/inference/local/_qwen_image.py) will compare patches across photographs without generating a response.

- Use the original 430 development and training albums. Withhold the [same five regional folds](ALTERNATIVES.md#how-to-check-a-candidate) including every annotation of each withheld trip. Exclude Amsterdam from fitting. Leave all test and private images out.
- Fit each upright photograph within a 156 × 124 area in a 160 × 128 cell on a dark background. Keep its proportions. Compare three ways of running the same frozen encoder. First, encode each cell alone. Then encode four pages of 25, each a five-by-five grid. Lastly, repeat the pages with different neighbors. No blank cells or numbers. For layout `j`, sort by the SHA-256 digest of `page-v1/{j}/{id}` with the lowercase file digest in place of `{id}` and `j` equal to 1 or 2. Use neither reference order, the page number nor position as an input to the fit.
- Each cell covers 20 merged tokens. Measure the mean final representation, mean intermediate representation and final variation in each cell. For the two shared layouts also measure how the cell changes compared with isolation, and average the two layouts. Verify that isolating attention between cells and repeating single-cell coordinates reproduces individual encoding. Verify that varying the neighboring photos really changes the representation of the same photograph.
- Fit corrections to the inclusion estimates from the separate summaries, the mean of the page estimates, and the difference from looking at the same frames in isolation. Keep all other comparison conditions identical. Test the existing [five-photo alternative](ALTERNATIVES.md#what-the-alternative-model-measures) within the 30 and, separately, [Scene coverage](COVERAGE.md) after position fifteen. Report both reference edits and the exact-match screen. This is exploratory. A high result on one arrangement alone would need to survive the other.
- No new test sample or change to the app without the [existing decision criteria](../../docs/plans/keeper-recall.md#what-remains-after-067). No new model download is needed for this experiment.

## Results · 21 December 2026

**Looking at neighboring pictures changed the representation, but the edits did not improve.** On the verification album, matching a photo to itself in isolation produced a cosine of at least 0.999996. Changing just the layout gave a mean cosine of 0.956 for the final cell mean. The minimum cosine after 8-bit storage was 0.9983. We checked the two page orders on all 430 albums and compared the bounded-memory fit against its numerical reference (maximum absolute difference below 0.00001 on the verification inputs).

We tried 24 settings in each row after the control. None of the 120 passed the five- or thirty-photo criteria. The table shows the largest number of exact choices in five for each representation and, separately, the largest number at thirty. Those two maxima may use different corrections. The closest at thirty recovered 20 extra choices and displaced 21. It left the primary count unchanged and lost one on the repeat. No new test photos were used.

| Representation | Short setting | In 5 | Editors at 5 | In 10 | Long setting | In 30 | Editors at 30 | Gain / loss | Edits at nine | Trips twice |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Control | Opening alternative | 678 | 342 + 336 | 1,431 | Released ranking | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 |
| Isolated | `2-short-0.06` | 671 | 337 + 334 | 1,427 | `0-short-0.06` | 2,402 | 1,212 + 1,190 | 18 / 26 | 149 | 49 |
| First layout | `5-focus-0.06` | 672 | 336 + 336 | 1,433 | `3-short-0.06` | 2,402 | 1,211 + 1,191 | 19 / 27 | 150 | 48 |
| Second layout | `6-tall-0.06` | 671 | 340 + 331 | 1,426 | `8-tall-0.06` | 2,405 | 1,213 + 1,192 | 20 / 25 | 151 | 50 |
| Mean of both | `9-tall-0.06` | 677 | 342 + 335 | 1,422 | `9-short-0.06` | 2,402 | 1,212 + 1,190 | 15 / 23 | 148 | 48 |
| Change from isolation | `12-tall-0.06` | 671 | 340 + 331 | 1,433 | `12-focus-0.06` | 2,409 | 1,216 + 1,193 | 20 / 21 | 152 | 51 |

The first number of each setting is the zero-based representation index. Each group of three is in the order final mean, intermediate mean and final variation. The correction uses a single regularized Newton step with penalty 1.5 and 13 conjugate gradient iterations. `short` combines the five- and ten-photo targets with the primary and repeat ten-photo average. `tall` uses ten and thirty in place of five and ten. `focus` combines the five-photo target with the squared ten-photo target. The last number is the weight on the standardized correction. We compared 0.06 and 0.16 for each representation and the average of each group of three.

Recompute the checks on the ten retained settings.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/contact-orders.json
```
