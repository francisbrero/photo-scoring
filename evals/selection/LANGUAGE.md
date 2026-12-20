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
