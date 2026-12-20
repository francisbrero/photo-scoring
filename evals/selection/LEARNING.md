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

## Installed training sample

The [source manifest](training-trips.json) covers 9,600 additional files by 96 photographers in 70 two-degree regions. Of these trips, 49 use photos marked CC BY and 47 use CC BY-SA. Ten other candidates were unavailable or incomplete. We checked the contributor, license, region and URL for every source against the pinned metadata, and the digest of every album. Seventy trips share a region with a prior development trip. The five folds hold out 23, 21, 20, 13 and 19 additional trips respectively, including in the inner fits. Each ranker can train on the other contributors but none of these additional trips enter the validation results.

Two independent AI editors viewed only numbered previews for each trip. Their [answers](training-edits.json) are one-based positions in file hash order after undoing the second presentation's shuffle. We saved each pair before extracting that trip's model features. The two edits shared 294 of 480 choices at five slots, 598 of 960 at ten and 2,173 of 2,880 at 30. The second editor recovered 874 of the first editor's 960 choices in 30 slots, passing 71 of 96 trips. The reverse comparison recovered 900, passing 82 trips. These numbers measure editing consistency. They say nothing about the app's performance.

For already downloaded albums, the first command verifies the 96 sets and reports the label overlap. The second fills the local SigLIP and Apple Vision feature cache on Apple Silicon. On a new machine use the [pinned metadata file](EDITOR-EXPANSION.md#reproduce-this-comparison) and `uv run --frozen --with pyarrow==26.0.1 python -m evals.selection.supplement --download-from /path/to/metadata.parquet` first. No personal collection is used.

```sh
uv run --offline --frozen python -m evals.selection.supplement
uv run --offline --frozen --extra siglip python -m evals.selection.supplement --cache
```

For the [original second pass](CONTENDERS.md#reproduce-the-fit) with additional training, run the following command. The first ten from each additional editor supply the short choices. The two sets of 20 alternatives each receive half the usual extension weight. Add `--paired` to include the second extensions on the earlier trips as well.

```sh
VECLIB_MAXIMUM_THREADS=1 uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_contenders --extra-training
```

### Results with new contributors

The 96 training trips improved the opening five by 19 matches and the opening ten by 23. At 30 they added four matches, with one fewer on the repeated edit. The fold totals were 440, 462, 448, 466 and 459. Adding a second extension on the original trips as well lost another five matches. Neither cleared the threshold for a new test.

| Extensions on the original trips | Strongest in five | Matches in ten | First in 30 | Repeat in 30 | Both in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One each | 612 | 1,361 | 1,140 | 1,135 | 2,275 | 100 |
| Two each | 610 | 1,361 | 1,139 | 1,131 | 2,270 | 99 |

## What changed when we added the second long edit?

Keep both ten-photo reference edits and the original 142 validation trips. In each training fold only, give the two extensions half of the previous extension's loss apiece. Each starts from its own ten initial choices. The first ten condition later choices but contribute no extra loss. The second long edit reduced recovery by 20 matches across the two references, ten in each. It also cost four matches at five and eight at ten.

| Training on the original trips | Strongest in five | Matches in ten | First in 30 | Repeat in 30 | Both in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One long edit · 0.6.2 recipe | 593 | 1,338 | 1,135 | 1,136 | 2,271 | 97 |
| Two long edits | 589 | 1,330 | 1,125 | 1,126 | 2,251 | 92 |

The initial fit used 32-bit copies of the scene vectors for the extra extension. The replay read the cache directly at full precision. All five, ten and 30-slot results agreed, including individual trips. Four reference positions moved one place on trips x058 and x082. Use the full-precision fit for rank comparisons.

Use the [same development caches and versions](CONTENDERS.md#reproduce-the-fit) to rerun this comparison. Omit `--paired` to reproduce the first row.

```sh
VECLIB_MAXIMUM_THREADS=1 uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_contenders --paired
```

## Visual features

The [next experiment](VISUAL.md) combined visual comparisons with the extra training trips. On the original 284 development edits it gained 80 exact matches over 0.6.2. This clears the screen for a prospective comparison.

The first Qwen visual encoder experiment processed only the 14,200 development photos. Each preview was fit inside 288 by 288 pixels before model preprocessing. The comparison used the final image tokens, their variation within a photograph and the intermediate visual features at layer 18. No text generation or reference images were needed at ranking time. The features and models in this experiment run separately from the desktop app.

One exploratory blend put 45% weight on a separate linear projection of the three visual summaries plus the SigLIP rating, and 55% on the 0.6.2 score. The projection used the standard similarity adjustment before mixing. It recovered 2,301 of 2,840 choices across both edits, with 111 passing edits, 620 matches at five and 1,350 at ten. Its fold totals were 448, 474, 444, 479 and 456 compared with 439, 458, 447, 461 and 466. Skipping the similarity adjustment on the projection gave 2,305, but lost three matches in ten relative to the released recipe. Neither met the screening rule. These exploratory variants informed the next development experiments and do not provide an independent test of generalization.

### Other development comparisons

Two further ways to compare photographs fell short in development. Neither enters [the app ranking](VISUAL.md).

- In a 16-trip pilot, Qwen3.5-4B read ten candidates at a time in four randomized layouts. It chose the first position once and the third 127 times out of 640 groups. Combining four readings gave 174/320 and no edits reaching nine, compared with 271/320 and 16 passing edits for the visual model. A blend with 5% weight on these readings changed 271 to 273 but lost two of the strongest picks at five.
- Spatial summaries of SigLIP features used 6 by 6 grids from three layers. The strongest tested blend of these fits with the visual model found 2,340 of 2,840, with 138 passing edits. It dropped four of the strongest choices at five compared with the visual model. The extra computation did not justify a prospective trial.

## When two editors disagree

The [current screen](../../docs/plans/keeper-recall.md#what-remains-after-063) keeps the 142 development trips with their original two edits apiece. The other 96 remain training-only. We continue to withhold whole regions in the expansion data. All 53 test trips and any personal photos stay outside model selection.

### Do editors choose substitutes?

On each development trip compare the photos chosen by only one editor with the photos chosen by only the other. Exclude trips with fewer than two such choices per side and Amsterdam. This leaves 228 trips. Compare close pairs from opposite sides to pairs within one side. Each trip receives the same weight. For the ten-photo edits, the fraction of pairs that were mutual nearest neighbors in the pooled SigLIP features was 3.05% between editors and 0.02% within an editor's choices. The estimated difference was 3.03 percentage points with a 95% album-bootstrap interval from 2.34 to 3.76. For the longer edits the difference fell to 0.34 points.

We tried an unordered model of ten-photo sets. It learned pairwise interactions from swaps between the two editors’ exclusive choices, then fitted a photo score conditional on the other nine. We averaged conditional probabilities while resampling one choice at a time, keeping the first ten app suggestions unchanged. Using half the fitted interaction strength recovered 2,315 of 2,840 and passed 121 edits. Using zero recovered 2,311 and passed 114. Using the full strength recovered 2,295 and passed 117. We also tried exchanging photos near the 30-slot boundary to improve the fraction of simulated edits with nine hits, with two sampling seeds. None of these trials matched the released 2,351 and 136 passing edits.

### Does the position on the sheet matter?

Repeat the analysis with `uv run --offline --frozen python -m evals.selection.presentation`. The command needs only the public development ballots. It reconstructs the original order and each shuffled order for the same photographs. The first Amsterdam edit used four smaller sheets, so we exclude that pilot. The remaining 141 original pairs of edits and 96 additional pairs each used two sheets of 50. For each comparison, keep only frames that changed the relevant position and were selected in exactly one edit. The intervals resample complete trips 20,000 times with seed 42. A frame's position and the editor both change, so the results measure an association.

| Where did the chosen version appear? | Original 141 trips | Additional 96 trips |
| --- | ---: | ---: |
| On the second page | 369/564 (65.4%) | 230/366 (62.8%) |
| On the second page, strongest five only | 161/280 (57.5%) | 107/181 (59.1%) |
| In the later row on the same page | 209/413 (50.6%) | 129/280 (46.1%) |
| In the rightmost column on the same page | 36/99 (36.4%) | 23/74 (31.1%) |

The second-page interval was 61.6–69.2% on the original trips and 57.3–68.3% on the additional trips. Adding page, row and column terms to the inclusion fit during training only left overall recall unchanged at 2,351 with 135 passing edits. Neither the old nor the experimental ranking used page numbers at inference.

### Can the layout change which photos get picked?

We [specified the comparison](https://github.com/francisbrero/photo-scoring/commit/ec6de19) before scoring. Take the first 32 development trips in ascending SHA-256 order of `contact-sheet-development-v1/{trip}` excluding Amsterdam. Reorder the 100 images in each by the digest of `mosaic-1/{trip}/{j}` where `j` is the zero-based index in file digest order. Show one 10 by 10 sheet of 1,930 by 1,800 pixels to one independent AI editor and four 5 by 5 sheets of 1,500 by 1,280 pixels to another. Use the same photo order. Both choose five strongest frames, five more and twenty alternatives. A third reviewer rates each image for standalone travel appeal from 0 to 4, ignoring repetitions. The original two reference lists stay fixed.

| View | Strongest in five | Matches in ten | Matches in 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: |
| One sheet | 190/320 | 386/640 | 567/640 | 42/64 |
| Four sheets | 189/320 | 408/640 | 580/640 | 49/64 |

Changing the layout changed image size, page boundaries and reviewer together. The 13-match difference cannot be attributed to any one of these. Of the 32 trips, 19 have app rankings from a fit excluding the trip and its fold. On those 19, the app found 326/380, the single-sheet editor 334/380 and the four-sheet editor 342/380. The remaining 13 are training-only trips. The one-sheet and four-sheet lists included 36 and 35 of the 54 individual choices the app missed.

| Standalone grade | Photos | Matches in two ten-photo edits | Share of opportunities |
| --- | ---: | ---: | ---: |
| 0 | 113 | 0/226 | 0.0% |
| 1 | 1,422 | 58/2,844 | 2.0% |
| 2 | 1,316 | 274/2,632 | 10.4% |
| 3 | 332 | 278/664 | 41.9% |
| 4 | 17 | 30/34 | 88.2% |

The [mixed-album study](INDIVIDUAL.md) separately tested 7,722 photographs drawn from 429 trips. It includes a comparison against whole-album edits and a test of adding predicted grades to the visual ranking.

### Adding a third edit to training

We collected one-sheet edits for the other 205 development trips with the same ordering rules and brief. Across all 237 trips these editors shared 2,904 of 4,740 choices at ten and recovered **4,261 of 4,740** (89.89%) at 30. They passed 349 of 474 edits. The 141 original development trips contributed 2,513/2,820 and the extra 96 training trips 1,748/1,920. These numbers measure agreement between AI editors.

The [ballots](editor-mosaic.json) contain the cell numbers as shown to the editors. The individual grades are in display order. To validate the records, undo the shuffles and reproduce these counts, run `uv run --offline --frozen python -m evals.selection.mosaic`. No images or model weights are needed.

Keeping the visual features fixed, we fitted both final readouts again in each of the five folds. A photo's target was the fraction of all three editors who included it in their top ten. The training fold excluded every annotation of each withheld trip. The original two references remained the only evaluation targets. This recovered **2,346 of 2,840** choices and passed 132 edits, below 2,351 and 136 with the original fit. At five and ten it recovered 619 and 1,382, down from 627 and 1,387. Using just the new edit to fit these readouts recovered 2,333 and passed 125. We kept the existing weights.

### What gets lost?

Among the 141 validation albums eligible for three edits, all three editors put the same 660 photographs in their respective lists of ten. The original model recovered 627 of these in 30 slots, including 303 of 313 that all three considered among the strongest five. Of 1,054 photos chosen by only one editor, 670 appeared in the first 30. A consensus-only test would therefore give a much easier result. All official scores continue to count every exact choice on each original edit.

### Does the order inside each group matter?

The brief specifies five strongest, five more and twenty alternatives. It leaves the order within a group open. The original loss treats each edit as a sequence. We fitted an alternative projection that gives all members of a group equal probability, with only the preceding groups removed. We also tried predicting each member given the other members, and charging half of the same-group similarity cost without removing any of them. The projections used the same fold exclusions as the original.

Replacing the original Qwen projection with these three versions gave **2,340**, **2,336** and **2,344** matches respectively. Adding the first version's scores and their normalized components alongside the existing features gave 2,354 with 137 passes. This gained three matches but lost four at ten. Adding the corresponding SigLIP projection gave 2,346 and 133 passes. Separately, learning the Qwen projection from all three edits and keeping the original final targets gave 2,337 as a replacement or 2,354 as extra inputs. None reached the [development threshold](../../docs/plans/keeper-recall.md#what-remains-after-063).

### Additional visual cues

These are exploratory measurements on the fixed development references. All training and comparisons used the original five folds. The optional experiments ran in separate local environments. None changes the app’s downloads.

| Method | Strongest in five | In ten | In 30 | Edits with 9+ |
| --- | ---: | ---: | ---: | ---: |
| Released visual model | 627 | 1,387 | 2,351 | 136 |
| [Q-ReAlign Mini](https://huggingface.co/q-future/Q-ReAlign-Mini-0.8B) aesthetic score alone | 259 | 718 | 1,605 | 11 |
| Add its aesthetic predictions to the final fit | 631 | 1,388 | 2,361 | 132 |
| [SAMP-Net](https://github.com/bcmi/Image-Composition-Assessment-Dataset-CADB#testing) composition score alone | 120 | 426 | 1,149 | 1 |
| Add its composition score to the final fit | 628 | 1,385 | 2,348 | 133 |

For Q-ReAlign Mini we used the expected rating, log odds of excellent versus fair and the log probability of each extreme. Standardize these per album before fitting. The 10 additional matches were split evenly across the original and repeat references, with fold changes of +3, +12, +1, −3 and −3. Fewer edits reached nine. For SAMP-Net we added one standardized expected composition score. In a separate pilot on just the first 30 development trips, [MemCoach](https://github.com/laitifranz/MemCoach) memorability recovered 252/600 against 523/600 for the visual model. Giving memorability 4% of the score gained two matches and lost one of the strongest five.

### Short edits

We froze the 30 selected photos and trained two additional readouts for membership among the strongest five. The input features and fold exclusions stayed the same. We used the inclusion and preference losses with 200 as the L2 coefficient and 95 as the alternative mass. We averaged the new and original scores, then greedily chose ten within the fixed 30. The coverage coefficient was 0.6 with no extra penalty based on Vision alone. Preserve the existing order within the resulting first five, second five and remaining twenty.

The two ten-slot lists shared **1,404/2,840**, up 17. The five-slot comparison gained eight to reach **635/1,420**. The first 30 were identical by construction. In 20,000 paired trip bootstrap samples with seed 20261220, the 95% intervals for the gains were −2 to +37 and −4 to +20 respectively. Fourteen of the seventeen additional matches at ten came from one fold. We kept this as a development experiment.

### Can another image encoder help?

We ran the image branch of [Mistral Multimodal Embed 1B](https://huggingface.co/mistralai/Mistral-Multimodal-Embed-1B/tree/bfdaf7bd6fd65a1c3c5cbb3cecf884ce153751ff) locally on the original 142 trips and 96 training-only albums. We scaled each long edge to 336 pixels and rounded both dimensions up to the nearest multiple of 28. We used the pooled visual representation, the mean of the tokens after blocks 16 and 21 and the standard deviation of unit tokens after block 24. We normalized each vector and centered each channel within its own trip, using the same scales as the final Qwen image features.

We fitted one additional projection from these four summaries plus the SigLIP rating, using both extended edits on each training trip. We excluded the same outer and inner folds as in [the visual comparison](VISUAL.md#how-it-works). Adding its total score and within-trip standardized score to the two final readouts gave **2,342/2,840** in 30 slots, with 132 passing edits. It shared 1,399 choices in ten and 619 of the strongest in five. The fold totals were 463, 477, 460, 477 and 465. The gain of 12 at ten came with nine fewer matches at 30 and eight fewer at five. This experiment stays outside the app.

### Can a local language model settle close calls?

On the first 30 development trips, we asked [Qwen3.5 4B](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit/tree/32f3e8ecf65426fc3306969496342d504bfa13f3) to judge each photograph for a short travel essay. This separate experiment ran locally, outside the released Qwen Vision encoder. We capped each input at 288 pixels on the long edge before tokenization and used the model’s first-token probabilities for five grades from discard to exceptional. The model saw no app predictions, file names or reference choices.

Ranking by the expected grade with the usual coverage penalty recovered 348 of 600 choices. The existing model trained outside each album’s fold found 523. Giving the new score 4% of the weight after standardizing within each trip gained two choices, lost one match at five and left the count of passing edits unchanged at 38 of 60. Increasing that weight to 15% lost four choices compared with the existing model.

We also presented two images at a time. We paired the app’s positions 23–30 with distinct alternatives from positions 31–48. We chose the matching with the highest total mean SigLIP and Apple Vision similarity, subtracting 0.006 for each position beyond 31. For a shorter edit we paired 1–5 with 6–17 in the same way. Each pair appeared in both orders. We recorded the log odds of the first frame over the second and averaged the two differences after correcting for the swap. We kept the original on ties.

| Test | Pairs | Same strict preference in both orders | Swaps by mean log odds | Choices gained | Choices lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| First 30, all ten picks | 240 | 73 | 108 | 15 | 19 |
| First five, strongest five picks | 150 | 59 | 49 | 19 | 36 |

The model favored the second image in 404 of 480 presentations near the review cutoff, favored the first in 73 and tied in three. Even requiring both orders to favor the challenger yielded zero net gains in 30 slots and six fewer matches at five. Keep this comparison out of the app.

### Can an independent edit recover misses?

In a [blind comparison](COMPLETION.md), holding the first fifteen app suggestions fixed and letting another assistant fill the remaining slots recovered 61 extra reference choices on 141 trips. An assistant making an independent ranking of the whole trip helped more. Neither experiment supplies a ranking at runtime.

We also tried using how editors treated visually similar pictures in other albums. Both the common test fold and each query album’s own fold were excluded from the examples. We compared photo embeddings directly and relative to their own trip, using both the seven closest examples and similarity-weighted votes. None of the combinations improved on the visual model in 30 slots. Estimating how similar each picture was to other likely picks in its own album, then using those estimates only after the first fifteen places, also fell short. One variant added three exact matches and lost four.

### Editorial prompts on individual photos

We tested [Qwen3.5-4B in four bits](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit/tree/32f3e8ecf65426fc3306969496342d504bfa13f3) on the same 142 development and 96 additional training trips. One preview at a time, fit within 288 pixels, got a score from 0 to 4 for inclusion in a travel essay. The expected grade with the existing diversity rule recovered **1,567/2,840** choices. Five of 284 edits reached nine.

A supervised projection of the hidden vector at the last prompt token after block 30 of 32 performed better. Use both long edits for the projection, with the same nested exclusions as in [the visual model](VISUAL.md). Add the total and the within-trip standardized score to its two final readouts. This exploratory fit recovered **2,357** choices and passed 137 edits. The five fold totals were 465, 479, 464, 481 and 468. The six extra matches were all on the original reference. It missed the requirements for a new trial.

In a separate 30-trip pilot [Qwen3-VL-Reranker-2B](https://huggingface.co/Qwen/Qwen3-VL-Reranker-2B) with [eight-bit weights](https://huggingface.co/mlx-community/Qwen3-VL-Reranker-2B-8bit/tree/e9cd8bbefa68882550b30cfe1c9905b882965888) compared a travel photography brief with individual images. We used the model’s reranking prompt and log odds of yes over no. With the same diversity rule it recovered 271/600 choices against 523/600 for the visual model. Neither model is required by the app.

### Combining an album model with independent scores

The [context comparison](CONTEXT.md) kept the first fifteen suggestions fixed. Combining attention across the album with three additional local models replaced 411 of the next 2,130 suggestions. It recovered 85 missed choices and displaced 47, for a net gain of 38. This fell 19 matches short of the development screen, so we kept the existing download and preserved the unused test trips.
