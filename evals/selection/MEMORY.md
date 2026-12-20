# Does remembering a picture predict choosing it?

## Development plan · 20 December 2026

A technically clean photograph of an ordinary scene can outrank a smaller, more memorable moment. Test whether a model built for visual memory supplies any information beyond image quality and subject similarity. Remembering a photograph and choosing it for a travel story are different judgments.

1. Use [ViTMem 1.0.1](https://pypi.org/project/vitmem/1.0.1/) with the [checkpoint used by its authors](https://huggingface.co/brainpriority/vitmem/tree/8ceecc425c1a07aeaf872859cc2d1003d8e08035). Verify the file digest before reading weights. Match the reference resizing, crop, channel normalization and prediction with the specified timm model. Keep the experiment local. No checkpoint is distributed.
2. On the [430 development and training albums](ALTERNATIVES.md) record the score and visual summaries of the classification token, mean image patch and variation across patches. Use blocks 4, 8, 10, 12 and the final normalized representation. Do not select or exclude photos based on scores. Leave all test and private albums out.
3. Check how often the memorability score alone finds the original choices at five, ten and thirty. As a separate diagnostic add the within-album standardized score or log odds to the previous [five-photo alternative](ALTERNATIVES.md#what-the-alternative-model-measures) and to [Scene coverage](COVERAGE.md) after position fifteen with weights of 0.05, 0.125 and 0.25. Keep the same scene penalties.
4. Fit corrections from the visual summaries as in the [detail study](ALTERNATIVES.md). Exclude Amsterdam and each withheld region from training. Record the two references, passing counts and fold changes. The same [decision criteria](../../docs/plans/keeper-recall.md#what-remains-after-067) apply.

## Results · 21 December 2026

**Memorability alone recovered 1,088/2,840 exact choices (38.31%) in 30 slots. No edit reached nine.** The 142 primary edits contributed 547 matches and their repeats 541. At five slots the standalone model found 104 of 1,420 strongest choices. At ten it found 403 of 2,840. The half-precision implementation matched the float32 reference on 18 photos to within 0.000405 in score. All 15 visual summaries had cosine similarity above 0.99998.

### Additional score

Every addition of memorability or its log odds to the previous controls reduced matches at five and at thirty. The 5 and 10 columns measure the change to the opening. The last three columns refer to a separate change after the first fifteen.

| Input and weight | In 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 678 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 |
| score-0.05 | 660 | 1,423 | 2,406 | 1,214 + 1,192 | 150 | 51 |
| score-0.125 | 657 | 1,416 | 2,396 | 1,202 + 1,194 | 144 | 48 |
| score-0.25 | 624 | 1,423 | 2,373 | 1,193 + 1,180 | 140 | 44 |
| logit-0.05 | 660 | 1,423 | 2,403 | 1,212 + 1,191 | 148 | 50 |
| logit-0.125 | 656 | 1,412 | 2,400 | 1,206 + 1,194 | 147 | 49 |
| logit-0.25 | 616 | 1,416 | 2,378 | 1,194 + 1,184 | 145 | 47 |

### Visual features

Of 126 fitted corrections, the largest count at thirty was 2,415 with the patch average from block 10. It found 24 additional choices but displaced 19, and reduced the number of edits reaching nine by four. None reached either decision threshold. Keep the existing ranking without adding another download.

| Representation | Short setting | In 5 | Editors at 5 | In 10 | Long setting | In 30 | Editors at 30 | Gain / loss | Edits at nine | Trips twice |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Control | Opening alternative | 678 | 342 + 336 | 1,431 | Released ranking | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 |
| Block 4 | `2-tall-0.06` | 657 | 337 + 320 | 1,422 | `0-tall-0.06` | 2,407 | 1,211 + 1,196 | 17 / 20 | 153 | 50 |
| Block 8 | `3-tall-0.06` | 660 | 336 + 324 | 1,425 | `4-short-0.06` | 2,411 | 1,215 + 1,196 | 19 / 18 | 150 | 51 |
| Block 10 | `6-short-0.16` | 663 | 335 + 328 | 1,432 | `7-short-0.06` | 2,415 | 1,218 + 1,197 | 24 / 19 | 151 | 50 |
| Block 12 | `last-short-0.06` | 665 | 338 + 327 | 1,428 | `9-short-0.06` | 2,408 | 1,216 + 1,192 | 20 / 22 | 150 | 51 |
| Normalized | `reading-short-0.06` | 665 | 336 + 329 | 1,426 | `reading-focus-0.06` | 2,408 | 1,214 + 1,194 | 21 / 23 | 154 | 52 |
| Class token mean | `cls-focus-0.06` | 664 | 337 + 327 | 1,426 | `cls-short-0.06` | 2,409 | 1,212 + 1,197 | 19 / 20 | 150 | 50 |

The table retains the highest-count short and long setting for each group separately. Settings follow the [contact-sheet study](CONTACT.md#results--21-december-2026). Within each group, the zero-based indices refer to the class token, mean of the image patches and variation across patches. A name in place of a number averages the three corrections at that layer, except for `cls`, which averages the last four class-token corrections.

Recalculate the standalone result and both decisions for all six additional scores and the twelve retained visual settings.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen evals/selection/memory-alone.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/memory-orders.json
```
