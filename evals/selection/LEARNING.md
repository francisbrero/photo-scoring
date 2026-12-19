# Learning a 30-photo shortlist

## Question

Can the offline app approach a second assistant's ability to recover a ten-photo travel edit? At 30 slots, [fresh editors](CONTENDERS.md#repeatability-check) recovered 155 and 149 of 160 choices. The released app found 128. The target stays at **nine exact matches on each trip**. Keep the 40 test trips, their references and all personal photographs outside learning and parameter selection.

## Development experiment

Use the [previous five folds](CONTENDERS.md#development-only--19-december-2026). There are 142 trips, 100 distinct photos per trip and two separate ten-photo edits per trip. Leave Amsterdam out of fitting. In each fold hold out every decision on every validation trip. The reference score for version 0.6.2 is **2,271/2,840** with 97 edits reaching nine, 593 of the strongest 1,420 found in five slots and 1,338 matches in ten. The [screening rule](../../docs/plans/keeper-recall.md#what-remains-after-062) requires at least 2,328 matches, improvements on both references and at least three folds, more passing edits, and no loss at five or ten.

These experiments use development data repeatedly. They can identify promising changes. Only a separate, prospective trial can test whether a change works on new collections. Keep the app, defaults and weights fixed until a candidate passes both checks.

- **Close alternatives.** Try a loss that emphasizes distinguishing each chosen photo from visually similar candidates. Also examine different projections for the five strongest choices and the next five. The best of these preliminary linear blends fell short of the released method.
- **Set diversity.** Test [determinantal point processes](https://proceedings.mlr.press/r9/kulesza11a.html) to estimate the chance of selecting each photograph in a varied set. The best of 504 initial combinations on saved predictions recovered 2,277 with 102 passing edits. It dropped to 592 in five slots and 1,335 in ten. This missed the screening threshold.
- **Another representation.** In an isolated environment, evaluate the visual and instruction-conditioned features of [Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) from this [MLX conversion](https://huggingface.co/mlx-community/Qwen3-VL-Embedding-2B-4bit/tree/c713a965783416b9467b419f2d14ca6445847455). A pilot using only the original 30 development trips and a linear fit found 471 of 600 choices. Adding the final multimodal embedding gave 472. Adding the mean image tokens before language processing instead gave 485. Both are different from training with all the available trips. Test visual features on all development trips before drawing a conclusion.
- **More editorial decisions.** Obtain a fourth blind edit on each of the 141 eligible trips. This time use the second presentation order from the original study. Use the same travel essay brief and the same sequence of five strongest, five more and twenty alternatives. Keep the original answer keys fixed. Measure whether adding supervision on borderline frames helps. Use one editor per album per additional edit.
- **More training trips.** On the same 284 validation edits, a simpler linear model using the two short edits and one extension improved as the number of training trips grew. With 16, 32, 64 and 96 training trips, mean recovery over four samples was 2,075.75, 2,135.25, 2,185.5 and 2,215.5. Using all available trips in each training fold (112 or 113) yielded 2,232. This motivates testing additional training examples on the same validation trips.

## Two independent long edits

Each assistant saw only numbered previews in its assigned order. The [first](editor-wide.json) and [second](editor-wide-shuffled.json) shortlists shared 3,106 of 4,230 slots. The shuffled presentation followed the original second editor's shuffle on each trip. All answers are stored as one-based positions in file hash order. Neither long edit changes the original two ten-photo references.

| 30 suggestions | Ten-photo reference | Matches in 30 | Edits with 9+ |
| --- | --- | ---: | ---: |
| First | Original order | 1,331/1,410 | 123/141 |
| First | Shuffled | 1,245/1,410 | 97/141 |
| Second | Original order | 1,277/1,410 | 101/141 |
| Second | Shuffled | 1,302/1,410 | 114/141 |

Across comparisons with matching order, the two long edits recovered 2,633/2,820 choices (93.37%). With different orders they recovered 2,522/2,820 (89.43%). These are repeatability diagnostics. Reproduce the counts using `uv run --offline --frozen python -m evals.selection.repeatability --development` and then `--development-shuffled`.

## Additional training data plan

Continue the [existing sampling and licensing procedure](EDITOR-EXPANSION.md#decisions-before-looking-at-more-images) on the development side only. Admit up to **96** additional complete trips, with a different photographer on every trip. Continue the first pass through previously unused cells, then visit the second, third and fourth candidates per region in the fixed order. Skip unavailable and incomplete trips and exclude any exact file or decoded 48-pixel thumbnail already present. Keep the source URLs and credits available locally. Do not select by subject, appeal, rankings or agreement.

These extra trips can only contribute to training. Keep the original 142 validation trips and their fold assignments unchanged. If a new contributor shares an expansion region with a validation trip, exclude all training examples from that region during this fold. For a region with no earlier development trip, put every contributor in the same fold using the next eight hexadecimal digits of the region digest modulo five. An example in fold G is unavailable in any training fit that excludes G, including the internal fits used to calibrate the final scores. Reserve regions remain outside training.

Collect two independent 30-photo edits per new training trip, one in file hash order and the other in the established `repeat-1/{trip}/{index}` shuffled order. Retain the five strongest and the first ten in each list. Freeze each set of annotations independently of the models. Use the same study endpoints and compare identical folds. Do not pool any new training edits into the denominator for the development comparison.
