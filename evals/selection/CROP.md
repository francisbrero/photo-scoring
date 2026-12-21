# Does the original frame need a crop?

## Feasibility check before any model answers · 21 December 2026

A reviewer can prefer a strong composition as shot. A picture that needs cropping might also be the only one with a great subject or a decisive moment. This experiment asks whether the composition model sees anything that improves the choice of **original** photographs. Never change, rewrite, replace or generate a crop of a source file. Do not count a crop as an extra keeper.

Use the [FrameLite](https://arxiv.org/abs/2610.17639) [adapter and merger](https://huggingface.co/zlab-sjtu/FrameLite/tree/5c3c9aa1387ed2492f7e7816934167a720df8842) with the [Qwen3.5-0.8B base](https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17), outside the product. Read the [inference specification](https://github.com/JianzeLi-114/FrameLite/blob/e0f28dd2b6e137264a0a5a9996c1cca17c330657/framelite/model.py). Run offline with local code, public model parameters and the installed libraries. The checkpoints list Apache 2.0. Their pretraining images may include public pictures.

- Use the twelve training examples already fixed in the [region experiment](REGIONS.md), beginning with the first portrait and the first landscape view. Use the same small input shapes as the [six-domain rating experiment](LENS.md), 64 to 70 merged tokens, determined by aspect ratio. Use upright RGB previews, no metadata and no other pictures in the prompt. No rankings or votes in this check. Resizing here differs from running the original model on a full-size photograph.
- Check every adapter target and all six separately stored vision merger tensors. Verify the prompt including the single image span, thinking disabled, the end-of-turn token specified by the tokenizer and the model's rotary positions. Check the original decoder layers in float32 with the two low-rank projections kept separate against an implementation for the Mac.
- Use the released instruction, one answer, greedy decoding and at most 32 new tokens. Check whether each response parses as exactly one legal box in normalized image coordinates. Keep invalid answers invalid. Inspect what the valid boxes retain and remove, including faces or subjects touching an edge. Show what happens when the numerical implementations disagree.
- This step determines the answer format and feasibility only. Before testing any selections, fix the score, comparison with a generic image representation, training-only sample and decision rule. No private collection, development, previous test or reserved images in this feasibility check. No use in the app without passing the [existing decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) and a new trial.

## What the small model actually framed

The three groups of four original photographs produced twelve valid boxes and twelve end-of-turn tokens. The model left six frames alone. The following observations compare the boxes with notes made on the twelve originals before loading the predictions. No new image files were produced by applying the boxes.

| Example | What the model kept | My reading |
| --- | --- | --- |
| Runner | Left 71.1% | Keeps the runner, the edge of her trailing shoe and the cyclist. Loses a stretch of empty pavement. |
| Concert | Upper 75% | Cuts through an audience member’s phone and leaves little room below the performer. I'd keep the crowd in this shot. |
| Party | Upper 71.1% | Keeps the face and blue cup. The person entering the frame at right is still partly visible. |
| Shelter | Upper 84.4% | Clears most of the foreground handrail, keeps the peak and the supports. |
| Bowl | Lower 84.4% | Drops some background, keeps the food and the far rim. |
| Train | From 9.9% to 84.8% of the height | Keeps the engine and overhead wires, leaves some foreground railing. |

The full frames were the crane, gate, book, masked figure, tree and harbor portrait. Full framing on the book says little about its value in a travel essay. The method cannot straighten the tilted harbor, either.

On the first portrait and landscape, independent float32 CPU implementations picked the same token at all 44 positions, including two extra tokens computed after the portrait response was complete. Checking the full vocabulary took all 248,320 logits at every step. Minimum cosine exceeded 0.99999 for both the vision merger and the decoder outputs. Each forward used all 845 active tensors with no merging of the low-rank updates. The distributed model configuration calls for bfloat16. This experiment uses float32 to check agreement.

## Training-only pilot before predicting any choices · 21 December 2026

Use the same 32 training trips and regional holdouts as [Rivals](RIVALS.md#pilot-decision). These trips contain 3,200 distinct photographs. Keep all other albums, additional votes and app features out of the fit. Use the same one-image processing and adapter as the feasibility check. Fix the following scoring rule before seeing any results against independent choices.

1. For the primary direct score, take the total log probability of exactly `{"crop":[0.0,0.0,1.0,1.0]}` and the end-of-turn token. This is the response format seen in all six unchanged examples. Include all 20 tokens and normalize over the entire vocabulary at each position. Feed the preceding correct tokens for this calculation. A different spelling of the full rectangle does not contribute. This score measures one response and is **not** a probability of being a keeper.
2. As a second direct score, use the lowest conditional log probability over the four decimal digits of the full rectangle, one per edge. These are the sixth, tenth, fourteenth and eighteenth tokens, numbered from one.
3. Compare a fit from all twenty conditional log probabilities and the twenty differences between the desired token's logit and the strongest other token. For a general visual control, separately fit the mean of the last vision patch states before the crop merger. Compare it with the mean after that merger.
4. Separately fit three language summaries at the outputs of blocks 8, 16 and 24. Take the average over the photo tokens, the final prompt token, or the average of the four states used to predict those decimal digits. Combine all three layers of each kind with equal weight. For each visual or language vector normalize each frame to unit length first. For every learned input subtract its mean over the trip. Include a negative control by permuting the targets within each training trip for the decimal-digit summary.
5. Use the [same ridge procedure, control permutation, targets and measurements](RIVALS.md#pilot-decision). To justify a wider study, require a direct or adapted input to recover at least 352 of the 640 choices or at least 288 including 40 of the app’s 98 misses. For any learned input also require 15 more total hits than the general visual control or at least 10 more of those misses without fewer total hits. The negative control and unadapted vision control cannot qualify. Record the first five and ten as well as both edits at 30. A larger study will need its own plan and the usual [criteria](ALTERNATIVES.md#how-to-check-a-candidate).
