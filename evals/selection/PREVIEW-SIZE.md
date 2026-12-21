# Does the size of the editor’s preview matter?

## Plan before collecting altered views · 21 December 2026

The [independent editor](EDITOR.md#protocol-fixed-before-reviewing-photos) sees an upright picture small enough to fit a contact sheet. Detail that is clear at a larger size can disappear. The [earlier grid experiment](CONTACT.md) added a new predictor from small pictures shown separately and together. Here we keep the trained ranker fixed and **substitute different views of the same photograph** into one of its existing inputs. This tests the effect of the visual presentation without learning another readout. [Averaging predictions across transformations](https://arxiv.org/abs/2011.11156) can change a correct decision as well as an incorrect one.

Use only the original 430 development and training trips. Keep all test, reserve, additional, and personal pictures out. Reuse the fixed [five regional folds](TRAIN-COVERAGE.md#what-is-learned) and existing weights, including the exclusion of Amsterdam from training. Neither earlier measurements of editor locations nor choices between pairs or groups will enter this comparison.

### Four views

Use [Qwen Vision](../../photo_score/inference/local/_qwen_image.py) for all altered images. It preserves the aspect ratio up to patch rounding and does not normally enlarge a small photo to its maximum size. Retain the three measured vectors on the original as the reference. Read the original upright photo, convert to RGB and make three versions in memory.

- Mirror the image horizontally.
- Fit the image within **196 by 166** pixels with Lanczos, keeping its aspect ratio and never enlarging it. Use the same image footprint as the [desktop blind review sheets](../../photo_score/triage/blind.py) for a 100-photo trip. No text, borders, numbers, JPEG recompression or other photographs are present. This controls the size alone. It does not duplicate the viewing conditions exactly.
- Mirror that small image horizontally.

Mirroring preserves the scene but may harm readability or a particular composition. Use it as a control for prediction instability. No altered version can be exported or earn independent credit. Preserve all original identities. Do not mix the altered views into the app cache.

### Readouts

For each whole-album substitution reproduce the same measurements, projections and attention readouts in [Scene coverage](COVERAGE.md). Keep SigLIP, Apple Vision, PE-Core and FGAesQ unchanged. Recompute the album inputs that depend on Qwen, including their within-album normalization. Use a matched pass through the same code with all original measurements as a control.

- At 30 measure the change in the final pre-penalty coverage score. Apply this change to the original score, preserving the first fifteen, all similarity costs and the number of slots. Keep both original edits separate.
- For five photos measure the change in the standardized average strongest-five neural prediction, multiplying by its existing weight of 0.5. Add it to the [alternative opening](ALTERNATIVES.md) without changing either linear component, the follow-up ordering rule or the 30 eligible photos. Report both sequential and [joint](FIVE.md) openings and their effect at ten. Keep the existing protection against newly introduced similar pairs.
- Compare each of the three versions alone, the average of each size across horizontal orientations and the average of each orientation across sizes, and the equal mean of all four. The primary method is the half-and-half mean across sizes without mirroring. Average the output changes. Separately compare the equal mean of the input vectors across all four versions after normalizing each to unit length and renormalizing the mean. This gives nine variants for each decision.

### Checks and outcomes

Before ranking, verify the transformed pixels and file order. Reproduce the original measurements on training photos and compare individual and batched passes on all three versions. Require the minimum vector cosine to exceed 0.99 in this check. Check the original readout against production and recover all control rankings. Verify scores, changes and eligibility independently. Measure the effect on exact frame matches, especially [recurring misses](PERSISTENT-MISSES.md). Report changes on the other 288 trips with their fold excluded separately. Apply the [same two screens](ALTERNATIVES.md#how-to-check-a-candidate) to the original 142 trips. No held-out trial without a qualifying change. A prospective trial would also require reporting the additional computation on the laptop.
