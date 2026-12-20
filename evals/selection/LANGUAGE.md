# Does the subject change which moments matter?

## Plan before scoring · 20 December 2026

The [scene model](TRAIN-COVERAGE.md#what-is-learned) uses language to help identify the subject and style. The [four-editor review](SUPPORT.md#did-the-penalties-for-similar-frames-hide-the-unanimous-picks) suggests that a detail within a scene can matter more than the subject alone. An arresting moment in a crowd can look quite different from one in nature. Test whether the subject should affect the way we recognize such moments.

1. Reuse the [PE-Core text model](https://huggingface.co/timm/PE-Core-L-14-336) at the [same revision](fit_coverage_concepts.py) and the existing 566 topic descriptions. Exclude the 225 style descriptions from the topics. Insert each topic in each pair of phrases below and append a period. Check that the encoder reproduces the 1,582 original text embeddings before scoring any photo. The 20,376 new descriptions, with one line per phrase in table order, then by topic, first side before second, have SHA-256 `23da57311741d6b4bcd93039c8a822bed80627ef56470fc3ade9b6b09ce2abbd` without a final newline.
2. Normalize each text vector. Subtract the second from the first and normalize that difference. For each of 18 attributes, average its 566 directions and normalize to get a general direction. For a photograph, use the app’s locally distinctive topic distribution. Take the eight most likely topics and renormalize their probabilities. Weight the corresponding directions by these probabilities, sum and normalize. This produces a subject-specific direction for each attribute. The image is never sent to a language model.
3. Compare four groups of 18 extra inputs. The first is the dot product of the image vector and each general direction. The second uses its subject-specific directions. The third uses the difference between the two scores. For the last, compare the image with a weighted average of other photographs from the same trip using **the same subject-specific directions for both**. Weight each other photo in proportion to the exponential of its PE-Core cosine similarity to the photo divided by 0.04.
4. Like the existing hints, standardize each group within the training sample and separately within the current trip. Feed both sets of values, clipped to ±4, to the existing first layer through new weights initialized to zero. Use an independent dropout mask for these inputs with the original 20% rate. Hold all other inputs and masks, seeds, original labels and optimizer fixed. Check that the no-change control reproduces the original predictions.
5. Keep the 429 eligible albums outside each validation fold. Include Amsterdam only for evaluation. Exclude reserved regions, later votes, new trip samples and personal photos. Use the same [two comparisons](VOTES.md#is-there-a-signal-in-a-second-vote) on the 142 development trips and separately on 288 additional training trips. Report each method averaged over the three seeds, alone and mixed equally with the released network. Use the same [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). Report whether any of the new signals improve on the original 579 of 604 choices shared by all four editors. The experiment requires no new image inference or changes to the app.

| Attribute | First phrase | Second phrase |
| --- | --- | --- |
| Timing | a perfectly timed photograph of … | a routine photograph of … |
| Motion | a photograph of … caught in mid action | a photograph of … completely still |
| Interaction | a photograph of … showing a lively interaction | a photograph of … with no interaction |
| Emotion | a photograph of … full of emotion | an impersonal photograph of … |
| Story | a photograph of … that tells a story | a photograph of … for reference |
| Place | a photograph of … with a distinctive sense of place | a photograph of … in a generic setting |
| Atmosphere | an atmospheric photograph of … | a matter of fact photograph of … |
| Surprise | an unexpected view of … | an ordinary view of … |
| Perspective | a photograph of … from an unusual perspective | a photograph of … from a conventional angle |
| Depth | a layered photograph of … with foreground and background | a flat photograph of … |
| Geometry | a striking arrangement of shapes in a photo of … | a random arrangement of shapes in a photo of … |
| Clarity | a clear and simple photograph of … | a cluttered and confusing photograph of … |
| Frame | a carefully composed photograph of … | an awkwardly framed photograph of … |
| Lighting | a photograph of … with striking light and shadow | a photograph of … in flat light |
| Color | a photograph of … with striking colors | a photograph of … with dull colors |
| Detail | a photograph showing intricate details of … | a photograph showing very little detail of … |
| Focus | a sharply focused photograph of … | a blurry photograph of … |
| Choice | a standout travel photograph of … | an ordinary snapshot of … |

## Results on withheld development trips

The difference between subject-specific and general descriptions gave the highest count in 30. It found **2,419/2,840**, gaining 41 and displacing 32 across 190 changes in the 30. The primary edit gained one and the repeat gained eight. Across both edits, 23 trips improved, 101 tied and 18 lost matches. Resampling paired trips 20,000 times with seed 20261220 gave a 95% interval of −8 to +27 matches. This exploratory interval cannot account for choosing the best of eight variants.

The two comparisons are separate. At five and ten, rerank within the same 30. At 30, keep the first 15 fixed. The two editor columns give the primary and repeat counts. The last two columns check the 288 additional training trips with each trip’s fold excluded. A blend uses equal weights for the original and the new network estimates.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| General | 666 | 338 + 328 | 1,423 | 2,390 | 1,201 + 1,189 | 149 | 50 | 1,301 | 4,866 |
| General + control | 675 | 341 + 334 | 1,427 | 2,396 | 1,207 + 1,189 | 148 | 50 | 1,302 | 4,875 |
| Subject-specific | 668 | 344 + 324 | 1,430 | 2,399 | 1,209 + 1,190 | 149 | 51 | 1,308 | 4,872 |
| Subject-specific + control | 668 | 340 + 328 | 1,431 | 2,405 | 1,211 + 1,194 | 151 | 50 | 1,303 | 4,880 |
| Difference | 664 | 339 + 325 | 1,435 | 2,419 | 1,217 + 1,202 | 154 | 54 | 1,300 | 4,884 |
| Difference + control | 670 | 340 + 330 | 1,433 | 2,411 | 1,218 + 1,193 | 153 | 51 | 1,307 | 4,871 |
| Against neighbors | 659 | 338 + 321 | 1,426 | 2,389 | 1,205 + 1,184 | 144 | 47 | 1,307 | 4,878 |
| Against neighbors + control | 667 | 339 + 328 | 1,427 | 2,400 | 1,211 + 1,189 | 150 | 50 | 1,311 | 4,886 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.239583 | 0.235076 |
| General | 0.237137 | 0.235377 |
| Subject-specific | 0.237631 | 0.236197 |
| Difference | 0.239069 | 0.235850 |
| Against neighbors | 0.240395 | 0.236226 |

| Trial | Of 604 unanimous choices | Gained | Displaced |
| --- | ---: | ---: | ---: |
| Released networks | 579 | 0 | 0 |
| General | 572 | 0 | 7 |
| General + control | 575 | 0 | 4 |
| Subject-specific | 576 | 3 | 6 |
| Subject-specific + control | 577 | 2 | 4 |
| Difference | 578 | 3 | 4 |
| Difference + control | 577 | 0 | 2 |
| Against neighbors | 572 | 1 | 8 |
| Against neighbors + control | 574 | 0 | 5 |

The released networks use the [experimental opening](ALTERNATIVES.md#results-on-development-trips) in the first two comparisons. **No variant qualified.** The nine extra matches at 30 fell short of the required 57. One fewer edit reached nine, and the strongest-five comparison fell from 678 to 664. None of the four signals reduced log loss on both sets of trips. The text encoder reproduced every original description exactly. Independent checks of all 10,188 new directions agreed within 0.000001. The app and its downloads are unchanged.

To check the 142 trips from the [saved positions](language-orders.json), run the following command.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/language-orders.json
```
