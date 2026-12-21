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

## Pilot results

**Neither model cleared the pilot.** Scoring each image on its own with the album-highlight adapter recovered 304 of the 640 choices. The base model found 307. The offline app, which compares photographs within an album, recovered 542 on the same inputs. Each individual model lost to the app on all 32 albums when counting both edits together at 30. The research comparison ends here. These are training albums used for a pilot and cannot be substituted for a test result.

| Method | Strongest in 5 / 320 | In 10 / 640 | In 30 / 640 | First + second at 30 | Found / lost vs app | Edits at nine / 64 | Trips twice / 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Scene coverage | 134 | 313 | 542 | 266 + 276 | 0 / 0 | 31 | 8 |
| Qwen3-VL-8B | 46 | 129 | 307 | 158 + 149 | 36 / 271 | 1 | 0 |
| With the local AHR-PEC adapter | 46 | 111 | 304 | 157 + 147 | 35 / 273 | 0 | 0 |

To continue we required 320 matches or at least 40 of the 98 misses recovered at 30. The best change recovered 36 misses (36.7%). A model pointing to a few individual misses can also exclude hundreds of good choices. This comparison assesses the specified low-resolution prompt and digit rule. It does not evaluate the authors’ complete system or the effect of showing multiple pictures together.

### Verification

- We checked both base shards and the adapter, totaling 5,935,328,342 bytes. The local inference used 351 visual tensors, 907 base language tensors and 504 adapter tensors. Six preview shapes occurred among the 3,200 photos. We checked one photo of each shape under both settings against a separate float32 PyTorch calculation using the same quantized weights.
- GPU inference matched the reference token IDs exactly. The minimum cosine was 0.99911 across the visual comparisons and 0.999996 for the final language vectors. Median and maximum absolute differences in the expected score were 0.00054 and 0.01122 on the five-point scale. Reversing the inputs gave identical scores, logits and representations. Only these GPU runs supplied the rankings.
- A separate batched CPU check also preserved the ranking of all six photos in both configurations. It failed a tighter numerical check on raw logits after reversing the batch. Twenty of 72 values exceeded the tolerance. The largest change was 0.02636 for a logit and 0.00120 for the resulting score. Repeating the CPU check one image at a time eliminated the order dependence. We obtained identical scores, logits and representations in both orders, with a median score difference of 0.00126 and a maximum of 0.03121 from the float32 reference. Tiny gaps at the cutoff can change the order when switching hardware.
- The GPU runs for the first album and the remaining 31 took 79 and 2,303 seconds, including both settings. The largest reported MLX allocation was 387 MiB, and the peak resident process size was 339 MiB. The implementation read weights a layer at a time. Neither measurement includes the disk cache. In a separate calculation from the logits we reconstructed all 6,400 scores within 0.000001 and reproduced all 9,600 ranked positions, including the 3,200 control positions from the released model.
- The [independent replay](highlight_model.py) compares the [three saved orders](highlight-pilot.json) with the two original edits. It requires neither photos nor model weights.

```sh
uv run --offline --frozen python -m evals.selection.highlight_model
```
