# Can Scene coverage make a better first five?

Use only the [development folds](../../docs/plans/keeper-recall.md#what-remains-after-067). Each of the 142 trips has two fixed edits. Compare the five strongest choices with the first five suggestions and the full ten choices with the first ten and the first 30. A choice earns credit only for that exact frame. The 288 other training trips can supply examples from outside each validation fold. Amsterdam can be scored but cannot enter a fit. The 91 test trips and personal photos are excluded.

## How to check a candidate

The [screen](validation_screen.py) reconstructs the released counts from the [first fifteen](opening-orders.json) and the [changes to the remaining fifteen](context-changes.json). Within that second group, the frozen control records membership only. The first command checks those control counts. The second checks a [proposed order](alternatives-orders.json). Neither needs photographs, scores or model downloads.

```sh
uv run --frozen --offline python -m evals.selection.validation_screen
uv run --frozen --offline python -m evals.selection.validation_screen evals/selection/alternatives-orders.json
```

A new file must map every development trip key to its proposed first 30 positions, from best to last. Each number runs from 1 to 100 in ascending file digest order. Each list must contain 30 distinct numbers. Always predict each trip using a fit that excludes its whole fold. The check validates the positions and the decision criteria. It cannot verify the provenance of a model.

- To change the first five alone, recover at least 686 of 1,420 at five, more on each reference, and at least 1,419 of 2,840 at ten. Keep exactly the current 30 photographs on each trip.
- To change the 30, recover at least 2,467 of 2,840, improve both editors’ counts and retain at least 155 edits reaching nine and 53 trips reaching nine on both edits. Keep at least 657 at five and 1,419 at ten.

These are thresholds for deciding whether to test a change on new photographs. The goal still requires nine of ten on each new trip within 30 reviews.

## Results on development trips

Reordering the first 30 with extra evidence about nearby alternatives reached **678 of 1,420 at five**. The first and repeat counts rose from 329 and 328 to 342 and 336. This gained 92 picks and displaced 71 in 145 changed slots. The five fold changes were −6, +17, +2, +6 and +2. The ten-photo edit gained 97 and displaced 85, for 1,431 exact matches. Membership of the 30 never changed. The new first fives contained 15 pairs over the existing similarity threshold, down from 21. A similarity flag alone cannot tell whether two photos repeat the same story.

The change at five helped 38 trips, tied on 73 and hurt 31. Resampling paired trips 20,000 times with seed 20261220 gave a 95% interval of −7 to +50 matches at five and −17 to +41 at ten. These intervals describe this comparison. They do not account for exploring many settings.

**Why keep the release unchanged?** The 678-match result used the three networks already in 0.6.7. Repeating the same calculation with five more fits in place of those three gave 661 matches. Averaging all eight gave 664. None reached 686.

### What the alternative model measures

1. Compare photographs within a trip at several layers of PE-Core and FGAesQ. Center the normalized vectors within each layer and measure similarity to other photos. Summarize nearest similarity, concentration of attention on a few neighbors, changes of nearest neighbor and the agreement of the neighborhoods across layers.
2. Add those measurements to the existing 453 inputs. Fit regularized logistic models separately for the strongest five, the first ten and the original two editors’ first ten. Use an L2 coefficient of 1,600 and average the standardized predictions. Give this estimate a quarter of the weight, a separate five-photo fit a quarter and the average strongest-five prediction of the three album networks half.
3. Choose within the released 30. Penalize repeated scenes as in Scene coverage, using the existing protection against newly introduced similar pairs at five. For positions six to ten, give equal weight to the second opening estimate and Scene coverage. Retain the relative order of the remaining twenty.

### Other development comparisons

The columns show the **highest** observed counts in exploratory searches. The strongest setting at five may differ from the strongest at 30. The counts at five compare the strongest five choices of each edit. The counts at 30 compare all ten. The number in parentheses is the number of settings tried for that column. Repeated settings can produce the same order.

| What changed | In five, out of 1,420 | In 30, out of 2,840 |
| --- | ---: | ---: |
| Released Scene coverage | 657 | 2,410 |
| Combine existing scores in the opening | 661 (100) | Fixed |
| Train the first five with scene features | 668 (48) | Fixed |
| Learn choices between pairs, with or without extra weight on similar pairs | 663 (27) | 2,406 (27) |
| Adjust for subject, style and competition | 673 (60) | 2,408 (60) |
| Change when the scene model takes over and the penalty on repeats | — | 2,407 (55) |
| Estimate the chance another likely pick covers the scene | 670 (72) | 2,411 (72) |
| Learn corrections from image and text features | 664 (66) | 2,414 (66) |
| Compare representations across layers | 678 (64) | 2,406 (64) |
| Add posture, gesture and face capture quality | 679 (112) | 2,406 (112) |
| Learn a correction from the [editorial prompt](LEARNING.md#editorial-prompts-on-individual-photos) | 669 (66) | 2,414 (66) |
| Compare competing candidates using eight kinds of similarity | 669 (16) | 2,405 (16) |
| Learn from similar images in the training folds | 679 (78) | 2,413 (78) |
| Reward or penalize disagreement across visual estimates | 667 (48) | 2,403 (64) |
| Measure detail, color, contrast and layout in small previews | 674 (41) | 2,410 (38) |

Letting Scene coverage choose from the start with its usual penalties recovered 669 at five and 1,434 at ten, but 2,406 at 30. It replaced just 31 slots at 30, with 150 passing edits and 51 trips passing twice. One four-pick improvement at 30, a small correction based on Perception Encoder features, gained seven choices on the first edit and lost three on the repeat. It reached nine on 154 edits and on both edits of 52 trips. That falls short on total matches, repeat hits and passing counts.

For posture and gesture, we ran Apple Vision locally on the 16,388 public development and training images with a positive person signal. We summarized the positions of limbs, framing and clarity, without identifying or tracking people. The best opening recovered only one more match than the 678-match version. Neither the new measurements nor the alternative rankings are required by the app.

The five subsequent experiments kept the same validation folds. For the prompt we used the first 314 albums with available features, including the 142 validation trips. Each fit omitted Amsterdam and every album in the evaluation fold. We tried a correction to the inclusion estimate from individual language layers and averages across layers. The largest observed gain at 30 was four picks. It improved both editors’ counts, reaching 1,219 and 1,195, but one fewer trip reached nine twice.

For the other four experiments we used the full pool of 429 eligible albums, excluding the held fold each time. The competition model compared six visual representations and two text-based descriptions of the subject and style. For similarity to other albums we weighted training errors and votes by products and powers of visual similarities. The best of those corrections at 30 gained four repeat choices and lost one primary choice. We also tested disagreement between projections and between separately fitted networks. Finally, we measured how much detail survives at three scales, where the strong edges occur, and how light and color vary across the preview. The best result at 30 tied the released count and one fewer edit reached nine.

## Can local detail help?

### Plan before fitting

The measurements of color, contrast, layout and detail did little to distinguish contested photographs. Try a model that can identify the subject and background in different parts of a frame. Use [DINOv2 ViT-S/14 with registers](https://huggingface.co/timm/vit_small_patch14_reg4_dinov2.lvd142m/tree/c04b5193082a8d5b0c4856c7937384a48136c5de) as a separate experiment. Keep the 429 eligible training trips, five folds, both original edits and [decision criteria](#how-to-check-a-candidate). Include Amsterdam only for evaluation. Leave the new training contributors, all test collections and personal photos out.

1. Use the whole image at 196 by 196 after correcting orientation. Compute image vectors and summaries of the 14 by 14 grid after blocks 4, 8, 10 and 12 and after final normalization. Keep the final grid to test predictions that depend on the layout of the photograph. Verify the encoder numerically against the published checkpoint.
2. Compare corrections from the whole-frame summaries with predictions that can also use the grid. Check the five- and ten-slot counts when only the first 30 change order. Separately, keep the first 15 fixed and try changing the next 15. Use only development measurements to decide whether to test further.
3. Keep the experiment out of the installation. Any additional model would require evidence on a prospective test and its own optional download.

### Results on the same 142 development trips

None of the changes qualified. With 30 slots, the strongest neural adjustment gained **36 choices and displaced 33**. Giving the network a grid of local features as well as a summary of the photograph brought the best observed result back to 2,410. The extra detail did little to distinguish the exact choices.

| Adjustment | Settings per column | Best five / 1,420 | Ten with that opening | Best 30 / 2,840 | First and repeat in 30 | Edits at nine | Trips at nine twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Scene coverage | 1 | 657 | 1,419 | 2,410 | 1,216 + 1,194 | 155 | 53 |
| Linear corrections | 240 | 669 | 1,425 | 2,412 | 1,214 + 1,198 | 155 | 55 |
| Network using whole-frame summaries | 24 | 668 | 1,431 | 2,413 | 1,217 + 1,196 | 156 | 53 |
| Network with summaries and a grid | 24 | 667 | 1,431 | 2,410 | 1,215 + 1,195 | 153 | 53 |

The two experiments in each row are separate. At five we adjusted the [678-match opening](#what-the-alternative-model-measures). At 30 we kept the released first fifteen fixed. The table shows the largest match count at each target, breaking ties at 30 by edits reaching nine. The 2,413 total came from 207 replacements. Its changes by fold were −1, −2, +5, +1 and 0. The best grid result made 106 replacements with 21 gains and 21 losses.

We verified the encoder on six development photos. All fifteen summary vectors and each of the 201 tokens per photo had cosine similarity above 0.99999 with the reference implementation. The compact eight-bit patch representation retained a minimum cosine of 0.99997. Each of the 43,000 images produced 31 summaries, including different ways of weighting regions of the photo. The linear comparison used individual summaries and nine combinations. The networks learned a correction to predicted inclusion at five, ten and thirty, plus inclusion in the two original ten-photo edits. Both versions averaged three initializations in each fold. One also used four attention heads over a seven-by-seven grid, with two-by-two pooling of the original patches. No extra model is installed by the app.

The [saved rankings](detail-orders.json) record the strongest observed opening and coverage changes independently. Each entry has the first ten positions after reordering the same 30, then fifteen positions to follow the original first fifteen. All numbers are one-based in file digest order. Run `uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/detail-orders.json` to check every entry against both edits without photos or models.

## More training or a different objective

The [longer windows](SEASONS.md), [extra independent edits](VOTES.md), [groups of 20](GROUPS.md) and [loss for the review budget](BUDGET.md) left the release unchanged. In two comparisons the probability estimates for individual photographs improved while the chosen sets got worse. The release decision continues to use exact matches at the user’s review limit.

Learning [how many editors support a frame](SUPPORT.md) and [how well it represents neighboring photographs](REPRESENTATIVES.md) also fell short. The released ranking found 579 of 604 choices shared by four editors. Dropping penalties for similar frames gained one of the other 25 and lost 11.

The next experiments change how the app sees each photo. Compare [contrasts before compression](CONTRAST.md), [descriptions of a moment](LANGUAGE.md), [pairs in both orders](PAIRS.md), [isolated and shared previews](CONTACT.md), [visual memorability](MEMORY.md), [attention within a frame](POOLING.md) and [learning changes to two image encoder blocks](ADAPTATION.md) on the same development trips. None of these experiments requires an app download.

## Does the choice depend on the kind of trip?

### Development plan before training · 20 December 2026

A close view of an animal might distinguish itself on a city tour. Among a hundred photographs of wildlife, timing and gesture might matter more. The [contrast comparison](CONTRAST.md) changed the relative strength of the visual inputs themselves. Keep those inputs intact this time. Let the model learn to adjust its hidden features just before computing its first scores and comparing the frames.

- Use the existing 32 values per frame just before the first activation. Divide by the square root of the mean of their squares plus 0.01. For each of these 32 channels calculate a weighted mean and a weighted standard deviation, adding 0.01 to the variance inside the square root.
- Compare four contexts. Average over the full album, or favor its strongest pictures. Separately, average over the visual neighborhood of each picture, or favor the strongest pictures in this neighborhood. For local estimates exclude the frame itself and use the mean of the four existing image similarity matrices divided by 0.04. For the strongest estimates use the preliminary logit for a top-ten choice from the unmodified direct path. Use softmax over frames, adding the two inputs in the combined case.
- Project the 64 summary values through one learned 64 × 64 matrix initialized at zero. Apply the hyperbolic tangent. Half of the first 32 outputs changes the gain on the original channel from 1 by up to ±0.5. Half of each remaining value is an additive change. Use these adjusted features in both the direct scores and the existing comparisons.
- Check zero initialization, direct calculation and invariance to shuffling the input. Verify the unchanged fit against saved weights and predictions. Keep the 429 original training trips, folds, exclusions, labels, optimizer, seeds and dropout unchanged. Compare each method and the equal mixture of its predictions with the released estimates. Use the same [checks for five and thirty](#how-to-check-a-candidate), log loss for ten and the number of the 604 unanimous picks recovered. Keep personal photos, extra votes and test trips out of training and model choice.

### Results · 21 December 2026

None of the eight variants improved on the control at five or thirty. The closest at both budgets combined the stronger-neighbor estimate with the released networks. It missed six additional choices at five and five at thirty. It lost four [unanimous](SUPPORT.md) choices without rescuing any. Keep the existing ranking.

The first line uses the released networks inside the experimental opening at five and ten and inside the released ranking at thirty. Each new network uses three starts for each of five folds, for 60 fits across the four changes. The unchanged training run reproduced the earlier weights and predictions exactly. The last two columns report withheld estimates from the 288 additional training trips. Each combination with the control averages the network estimates before ranking.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Whole trip | 655 | 331 + 324 | 1,433 | 2,392 | 1,205 + 1,187 | 144 | 50 | 1,292 | 4,867 |
| Whole trip + control | 660 | 332 + 328 | 1,428 | 2,403 | 1,212 + 1,191 | 151 | 52 | 1,307 | 4,882 |
| Stronger frames | 659 | 331 + 328 | 1,428 | 2,391 | 1,206 + 1,185 | 148 | 50 | 1,310 | 4,887 |
| Stronger frames + control | 664 | 334 + 330 | 1,430 | 2,397 | 1,210 + 1,187 | 147 | 51 | 1,310 | 4,890 |
| Neighbors | 651 | 330 + 321 | 1,425 | 2,389 | 1,200 + 1,189 | 142 | 50 | 1,302 | 4,880 |
| Neighbors + control | 663 | 336 + 327 | 1,427 | 2,398 | 1,206 + 1,192 | 147 | 51 | 1,308 | 4,881 |
| Stronger neighbors | 650 | 329 + 321 | 1,428 | 2,385 | 1,200 + 1,185 | 142 | 47 | 1,297 | 4,879 |
| Stronger neighbors + control | 672 | 340 + 332 | 1,432 | 2,405 | 1,213 + 1,192 | 149 | 52 | 1,310 | 4,879 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.239583 | 0.235076 |
| Whole trip | 0.241079 | 0.235030 |
| Stronger frames | 0.240988 | 0.235692 |
| Neighbors | 0.242257 | 0.235776 |
| Stronger neighbors | 0.240827 | 0.236064 |

| Trial | Of 604 unanimous choices | Gained | Displaced |
| --- | ---: | ---: | ---: |
| Released networks | 579 | 0 | 0 |
| Whole trip | 576 | 4 | 7 |
| Whole trip + control | 576 | 1 | 4 |
| Stronger frames | 575 | 3 | 7 |
| Stronger frames + control | 575 | 0 | 4 |
| Neighbors | 571 | 1 | 9 |
| Neighbors + control | 575 | 2 | 6 |
| Stronger neighbors | 573 | 4 | 10 |
| Stronger neighbors + control | 575 | 0 | 4 |

Recompute the exact-frame checks from the stored positions.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/modulation-orders.json
```
