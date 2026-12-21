# Does a model trained for album highlights help?

## Protocol before scoring · 21 December 2026

The [recurring misses](PERSISTENT-MISSES.md) survived very different losses applied to similar model inputs. Test a new source of evidence. The authors of [Finding Highlight Images in Your Albums](https://github.com/naninasm/Finding-Highlight-Images-In-Your-Albums-From-Benchmark-To-MLLM/tree/5c663b576be57dc8a1fbec6b136b15908b6996d8) provide two adaptations of [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct/tree/0c351dd01ed87e9c1b53cbc748cba10e6187ff3b). Evaluate their [single-photo adapter](https://huggingface.co/suncongcong/AHR-PEC/tree/142c5fa53bff0809f8c15671700558089102685b/local) with a [four-bit MLX base model](https://huggingface.co/mlx-community/Qwen3-VL-8B-Instruct-4bit/tree/defcdea7cc7a4b0858fea563cbbce171d328e457). The adapter card marks its license as `other`. Keep this a local research comparison. Do not redistribute its weights or add it to the app.

### Measurement

Verify both model shards and the adapter against their published digests. Read tensors directly. Use all 36 language blocks, 27 visual blocks and all three deep visual inputs. Add the rank-16 updates to the seven projections in each language block at scale 2. Compare with the identical frozen base model without the adapter. Use no online inference or external code from the model repositories.

Resize upright previews with bicubic filtering to the closest aspect ratio in log space from 6×6, 5×7, 4×9 and 3×12 merged image tokens and the transposed rectangles. Each token spans 32 pixels on each side. Keep the whole scene, padding ratios beyond 4:1 with middle gray. Use one image at a time with the normal user and assistant markers. The [inference script](https://github.com/naninasm/Finding-Highlight-Images-In-Your-Albums-From-Benchmark-To-MLLM/blob/5c663b576be57dc8a1fbec6b136b15908b6996d8/test/infer.py) takes the exact local prompt from a dataset. This independent trial uses the following text after the image, including a literal image label.

> `<image>`
> Rate this photo as an album highlight from 0 to 5. Consider composition, light, clarity and emotional impact. Reply with the score only.

Use the expected value of the six digit logits at the next token, normalizing within the six possibilities with temperature one. Do not sample text. Verify token IDs, the visual tower, both language passes and intermediate outputs on a small collection of previews with a separate float32 reference. Require cosine similarity above 0.99 for each final vector and median absolute score error below 0.10. Check a change in batch order does not change choices. The numeric scale and preview sizes differ from the authors’ evaluation. We cannot infer whether the original training sets include any of the same publicly shared photos.

### Pilot decision

Use 32 of the 288 [training albums](VOTES.md), first by SHA-256 of `cover-study-v1/{key}`. Use none of the 142 development comparisons, additional seasons, reserved or private photos. Verify file digests. Sort all 100 photographs by descending expected value, breaking ties in ascending file digest order. Measure the strongest five in five slots and all ten in both ten and thirty slots for the original two editors. Compare with the offline app's ranking that excluded that trip's fold. Separately count any rescues among the choices missed by the app. No reference choices enter inference.

For a larger study require evidence on those 32 trips. Continue with a model that either recovers at least half the exact choices in 30 slots, or recovers at least 40% of the choices missed by the app at this budget. Record the time and memory cost. If warranted, specify a larger training comparison before testing it on the development trips. A new source of evidence still needs to pass the [same development checks](ALTERNATIVES.md#how-to-check-a-candidate) to justify a prospective trial. Neither this pilot nor training on the same albums can establish the product claim.
