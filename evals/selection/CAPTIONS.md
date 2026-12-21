# Would the same caption describe both photos?

## Plan before captioning · 21 December 2026

A picture can be similar in color and composition to a second one that shows a different action. In a short edit we would like to recognize that difference. Test whether a caption written for one photo is also likely given a second. Treat this as evidence about content only. A caption can be wrong, omit a small gesture, or invent one.

### Inputs

Use the [Florence-2 base conversion for Transformers](https://huggingface.co/florence-community/Florence-2-base/tree/00921df66db728a9ceb750f5eca43e5c203a2051) of the [Microsoft model](https://huggingface.co/microsoft/Florence-2-base). Verify its 463,178,864-byte tensor archive and tokenizer. Use installed code and the data files only. Do not execute code from a model repository. Run locally on the original 430 development and training albums. Keep all test, private and new-season pictures out. Never supply answers, scores, names, album identifiers or an earlier caption from a different album to the model. The same setup can be used without the reference edits.

- Resize the full, upright frame to 384 × 384 with bicubic filtering and use the checkpoint normalization. This is half the normal side length and gives 145 visual positions including the summary. Use the ordinary `<CAPTION>` request. Start the decoder with token 2 followed by 0. Take the most likely token each time, stopping at token 2 or after 24 predictions, without sampling or a beam search.
- Test the implementation before scaling up. Use four pictures from each of the first twelve of the 288 training trips after sorting by the SHA-256 digest of `describe-v1/{trip}`. Within each, order by the digest of `describe-v1/{trip}/{file_digest}`. Inspect the resulting 48 caption pairs at 384 and 768 pixels without seeing any scores or previous choices. Record visible errors and the effect of resolution. Use the smaller size in the study. Use standard Transformers forwards as the reference for the visual inputs, encoder, decoder and token likelihoods. Check repetition with a different processing order. Freeze all captions before comparing selections.
- Find the five closest **other** images to each photo by the average of the [six stored image cosines](TRAIN-COVERAGE.md). Use file digest order only to break ties. Compare the probability of the photo’s own caption under its image and each neighbor. Separately evaluate those five neighbors’ captions on the original image, always using the same previous tokens for both images in each comparison. Measure average negative log probability over tokens after the fixed initial pair, and over the same sequence without the final stop token. Give a missing content token a weight of zero. Log empty and truncated captions.
- Record visual and word representations as controls. Use the normalized picture summary and mean patch vectors after projection and after the language encoder. Also test the mean decoder state predicting caption content, the final state, and the mean of the input word embeddings of the content. Use a zero vector for empty content.

### Decisions

For each photograph compare basic caption information (length, termination, confidence and word frequencies within the trip), and, separately, how well the caption transfers to and from other photos. For both definitions of caption probability use the differences from the source image, their mean in both directions and their absolute disagreement. Use the closest photo and the minimum, mean, maximum and standard deviation over all five neighbors. As an independent test of interpretation, measure how well the symmetric difference distinguishes repeated stories on the [training pairs](STORIES.md) that occur in the nearest-five graph. Check the same fixed measure on the separate development pairs. Neither set of grades trains a ranking.

Use the same [one-step correction](CONTACT.md#results--21-december-2026) on each representation, the basic caption measurements, the transfer measurements and their concatenation. Standardize scalar columns within a trip and center each vector. Scale each group to root mean square row length one. Use the same penalty 1.5, 13 conjugate gradient steps, three target combinations and two weights of 0.06 and 0.16. Use exactly the [same folds, two edits and development decisions](ALTERNATIVES.md#how-to-check-a-candidate). Keep Amsterdam out of fitting. Check the [recurring misses](PERSISTENT-MISSES.md) and report results separately on the 288 other training trips. A new test requires the existing criteria and a frozen deployable candidate.

### Implementation choices before the first caption

- Apply the neighbor sort to the stored six image cosine matrices in float64. Average before sorting. The four text similarities are excluded. If two pictures are neighbors in both directions, calculate their two cross probabilities once each and reuse them.
- Use seven vector controls individually, then three scalar sets (basic, transfer and both). The basic columns are the content token count, stop indicator, the two average negative log probabilities, the lowest and highest token log probability on content, the fraction of different words, the minimum, mean and maximum album document frequency of the words, and the number of matching captions in the album. Count case-folded Unicode words with punctuation removed. Count a word at most once per caption for document frequency. A blank caption contributes zeros for missing content. Do not remove common words. Each of the two definitions of transfer gives four measurements by five summaries for a total of 40 columns. A larger positive cross minus own difference suggests a different story.
- To test the meaning of this signal, count each annotated pair once wherever it has a directed edge in either direction. A pair is a repeat if both reviewers say so. Report each reviewer separately as a sensitivity check. Compare the symmetric difference, with and without the stop token, to plain visual similarity and a random ranking (area 0.5). Measure area under the receiver operating characteristic curve across all eligible pairs. Also check pairs from the same trip only. Credit tied predictions half. No pair grades enter fitting.

## What the captions describe

I recorded one visual description per picture on the app’s contact sheets before running the captioner. All 96 model captions ended with the stop token. The 384-pixel run generated 628 tokens, including the stop tokens, and the 768-pixel run generated 639. Eight of the 48 captions were identical. A ninth differed only in trailing whitespace. I reviewed every pair and rechecked details on individual previews. This is a qualitative check on 12 training albums.

- The smaller input often inflated counts. It described a second flying bird in frame 8, two butterflies in 12, and two people on the steps in 19. Only one of each was visible. All three counts improved at the larger input.
- At the bottom of frame 10 there is a small animal on a ridge. I wrote down a tiny figure against a cloudy valley. The smaller input described foggy mountains. The larger one recognized a goat but lost the fog. The larger input also picked out the fire station in 13, the lettering on the car in 27, the gauge in 35 and the earwig in 44.
- Extra detail can mislead. The two people in uniform in frame 22 are passing a wreath between them. The larger caption said someone was placing the wreath on another person. In 31 it mentioned a lighthouse that I could not verify. Both captions of 26 miss part of the scene. The smaller one notices the people, the larger one the car. Neither says the people are standing right beside the car on a narrow bridge.

The inputs can be smaller than either processing size. Enlarging them cannot reveal detail absent from the source. These observations refer to this sample and one decoding rule. They are separate from recall and never enter fitting.

### Additional check on the 12 groups

After testing the calculation on the first six examples, fix a simple way to read them. At each input size, offer all four photos in the group as possible sources of each generated caption. Keep the text fixed. Count a strict match when the source has higher average token probability on the log scale than all three other frames. Also report ties and check the same rule excluding the final stop token. Check both resolutions on the same images. Generation on the true source confers an advantage by construction. This measures whether the likelihood can distinguish photos within a group. It cannot tell us whether the description is faithful or which photo belongs in a shortlist. The 430-trip study remains fixed at 384 pixels.

### Source matching

The original photo ranked first in **48 of 48** at both sizes, with and without the final stop token. There were no ties. The closest comparison at both sizes was the caption of frame 9, a snowy mountain view. At 768 pixels the source had geometric mean token probability 0.816 and another snowy mountain in frame 11 had 0.689. A caption can match strongly even when it leaves out important details. The other photos here are random examples from the same album. Most are easy to tell apart.

The local reference calculation used the installed Transformers model in float32. The 96 generated sequences exactly matched the most likely tokens on a second pass that supplied the preceding text. The maximum absolute logit difference was under 0.000039. All 384 combinations of four images and four captions, over 12 groups and two resolutions, reproduced the original probabilities on the diagonal. The first six images at the smaller size also have a full 6-by-6 comparison. An independently implemented MLX CPU pass reproduced those six captions exactly, with a maximum absolute difference in conditional log probability of 0.000047. Every image input came from a verified file. The two most similar scenes in this exercise may be easy compared with five close neighbors selected from a hundred photos.

These comparisons stayed local. The original, full-size reference check on the first image used 1,331 MiB of resident memory and stopped at the memory check. Running the image and text components in separate passes reproduced the first result exactly and kept the later measurements below 965 MiB. Neither a source match nor a single text score earns any credit toward the selection goal.

## Distinguishing a repeated moment

**Pictures were more useful than captions here.** Within 38 development trips we could compare a pair both editors called a repeat with a pair from the same trip that at least one editor considered distinct. There were 106 such comparisons. Plain image similarity ranked the repeated pair higher in **93**, caption transfer in **82**. In 77 comparisons both got it right, in 16 only image similarity did, in five only caption transfer did and in eight neither did. No ties. Several comparisons can involve the same photograph.

Of the [previously judged pairs](STORIES.md), a pair is eligible when either picture is among the five nearest neighbors of the other. The 288 training trips contribute 4,058 eligible pairs out of 5,760. Both reviewers called 3,526 repeats. The 142 development trips contribute 246 pairs out of 3,788, with 98 called repeats by both. Sampling differed. The training exercise deliberately sought out close alternatives. The development pairs came from five-photo edits.

| Score | Training area | Within trips | Development area | Within trips | Development, first editor | Development, second editor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Six image similarities | .932 | .924 | .870 | .877 | .850 | .891 |
| Caption transfer | .844 | .825 | .809 | .774 | .803 | .805 |
| Without the stop token | .844 | .826 | .810 | .764 | .803 | .806 |

Area reports how often a repeat outranks a non-repeat, with half credit for ties and a chance level of .5. The last two columns use each editor's own binary label across development trips. Excluding the stop token changed one within-trip comparison on development. The [saved pair ranks](caption-pairs.json) preserve ties and include no images or text. We verified all counts against a second implementation using average ranks. This comparison alone says nothing about recovering an editor's exact picks.

The offline model processed all 43,000 photos. Of 552,704 predicted tokens, none changed when scored with the same preceding text in the second pass. Twelve captions reached the length limit without ending. None were empty. We verified 355,204 directed combinations of photos and captions including the originals, using both directions for every eligible pair. On a hundred photos processed separately on CPU and GPU all captions agreed. The maximum difference in individual token log probabilities was under 0.000062. For the mean negative log probabilities of the 822 combinations it was under 0.000024.

```sh
uv run --offline --frozen python -m evals.selection.caption_pairs
```

## Does this recover the right pictures?

**The best caption transfer result found 20 more exact choices and displaced 29.** Even the strongest of the 60 variations, using a picture representation from the encoder, came up three short of the current app on the 142 development trips. None passed the [criteria for a new trial](ALTERNATIVES.md#how-to-check-a-candidate). Leave the app and its downloads unchanged.

The opening comparison reorders the same 30 photos and counts exact matches at five and ten. Its unmodified [control](ALTERNATIVES.md) has 678 of 1,420 at five and 1,431 of 2,840 at ten. The coverage comparison keeps the first fifteen fixed. Its control is [the release](COVERAGE.md), with 2,410 of 2,840, 155 edits reaching nine and 53 trips reaching nine on both edits.

Each row shows the setting with the most matches at five and separately the setting with the most at 30. The columns from “Thirty” on describe that second setting. The last two columns check it on the other 288 training trips, with the corresponding region withheld. Those trips have 5,760 reference choices and 576 edits. The setting names give the input, the [target combination](CONTACT.md#results--21-december-2026) and the weight.

| Measurements | Opening setting | Five / ten | Coverage setting | Thirty (first + repeat) | Gained / lost | Edits at nine | Trips twice | Other trips at 30 | Other edits at nine |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Caption summaries | `basic-focus-0.06` | 664 / 1,426 | `basic-focus-0.06` | 2,396 (1,205 + 1,191) | 23 / 37 | 149 | 53 | 4,868 | 301 |
| Transfer | `transfer-focus-0.06` | 658 / 1,428 | `transfer-short-0.06` | 2,401 (1,211 + 1,190) | 20 / 29 | 150 | 50 | 4,888 | 317 |
| Summaries and transfer | `both-focus-0.06` | 659 / 1,428 | `both-short-0.06` | 2,400 (1,209 + 1,191) | 25 / 35 | 148 | 49 | 4,879 | 308 |
| Image and encoder vectors | `encoder-tall-0.06` | 674 / 1,426 | `encoder-tall-0.06` | 2,407 (1,211 + 1,196) | 24 / 27 | 150 | 51 | 4,885 | 312 |
| Decoder and word vectors | `words-tall-0.06` | 665 / 1,436 | `content-focus-0.06` | 2,402 (1,213 + 1,189) | 20 / 28 | 144 | 47 | 4,878 | 306 |

The mean word embedding reached 1,436 exact matches at ten, five more than the opening control. It gave up thirteen at five. The best setting for five matched 341 and 333 strongest choices, compared with the opening control's 342 and 336. The count at 30 ranged from 2,364 to 2,407. Every variant lost matches on the first edit. Together they recovered six of the [206 recurring misses](PERSISTENT-MISSES.md) at least once, five from below rank 40 and none of the six with four votes.

The fitted correction matched its numerical check within 0.00001 on the verification inputs. An independent tally checked the complete 60 decisions at each budget. Recompute the [eight settings](captions-orders.json) appearing in the table from the saved rankings.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/captions-orders.json
```
