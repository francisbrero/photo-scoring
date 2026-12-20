# Can a second ranking find missing scenes?

## Decision · 20 December 2026

Keep 0.6.5 unchanged. The strongest of these exploratory combinations found **2,389 of 2,840** choices in the first 30. It needed **2,408** to justify another prospective test. Both reference edits reached nine on just 45 of 142 development trips. With ten choices per editor, 90% pooled would require 2,556 hits. The [goal](../../docs/plans/keeper-recall.md#what-remains-after-065) applies to each new trip.

To reproduce the table without model weights or images, run `uv run --offline --frozen python -m evals.selection.context_audit`. The [frozen changes](context-changes.json) name the one-based ranks removed from places 16–30 and added from places 31–100 of the [development ranking](validation-orders.json). An omitted trip kept the same 30 photographs. The audit checks membership and exact matches, without retraining the models.

A [blind comparison](COMPLETION.md) suggested it could help to rank all 100 photographs independently, then combine the rankings. We fixed the first fifteen app suggestions and measured changes to the next fifteen. The opening still matched 657 of the strongest 1,420 choices at five slots and 1,419 of 2,840 at ten. An editor’s ten fixed picks are the denominator even when another editor chose a different frame.

### Development results

| Method for the last fifteen | Slots changed | Matches added | Matches lost | Total hits | Edits with 9+ | Trips with 9+ twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.6.5 | 0 | 0 | 0 | 2,351 | 136 | 43 |
| Attention across the album, 12 epochs | 342 | 67 | 58 | 2,360 | 132 | 44 |
| Attention across the album, 16 epochs | 376 | 80 | 60 | 2,371 | 136 | 46 |
| Attention across the album, 22 epochs | 387 | 88 | 78 | 2,361 | 136 | 41 |
| Fine-grained aesthetics | 214 | 38 | 38 | 2,351 | 135 | 44 |
| Perception Encoder | 201 | 44 | 30 | 2,365 | 140 | 45 |
| Perception Encoder and attention | 399 | 93 | 62 | 2,382 | 138 | 42 |
| Perception Encoder, aesthetics and attention | 375 | 81 | 47 | 2,385 | 139 | 45 |
| Perception Encoder, language features and attention | 404 | 94 | 57 | 2,388 | 141 | 43 |
| All four signals with stronger diversity penalty | 411 | 85 | 47 | 2,389 | 145 | 45 |

A changed slot is a replacement in one shortlist. A match counts separately for each editor. The last row gained 20 on the original edit and 18 on the repeat. Its five fold changes were +11, +13, +1, +1 and +12. The two edits together gained matches on 47 trips and lost matches on 22. Resampling whole trips with both edits together 20,000 times with seed 20261220 gave a 95% interval of +0.39 to +2.29 percentage points for the gain. This describes the observed differences. Many combinations were tried on these data and the interval does not account for that search.

### What changed

We excluded all 76 previous test trips, their regions, Amsterdam and all personal photographs from training. Amsterdam is still in the evaluation. We kept [the five development folds](supplement.py) and excluded an entire region at a time in the expansion data.

- **Attention across the album.** A small neural network predicts whether each frame makes the first five, ten and thirty. It uses pooled SigLIP, Apple Vision and two Qwen image vectors along with predictions made outside the album’s fold. Four attention heads use visual similarity and learned features to compare all 100 pictures. Train on up to 429 eligible albums with the validation fold removed. Use the mean choices over available independent edits. Average the standardized outputs of eight initializations, then standardize that average within the trip. Give this score and the other model equal weight before applying the existing coverage rule. The combined rows use 22 training epochs, except for Perception Encoder with aesthetics and attention, which uses 12.
- **Fine-grained aesthetics.** Use the last class token of [FGAesQ](https://github.com/yzc-ippl/FG-IAA) on previews resized to a 352-pixel long edge. The four reference images had absolute differences below 0.0011 between float32 PyTorch and half-precision MLX ratings. Ranking by the expected aesthetic grade itself recovered 1,570 of 2,840 choices.
- **Perception Encoder.** Use the pooled output of [PE-Core-L14](https://huggingface.co/facebook/vit_pe_core_large_patch14_336_timm/tree/efc7a02e408d4bfb1d0ba1c050a24ba4ecee79cd) on a 336-pixel square. All 19 intermediate and final summaries checked on three images had cosine similarity above 0.9999 between MLX and the float32 reference.
- **Language features.** Use the same [Qwen3.5-4B editorial prompt](LEARNING.md#editorial-prompts-on-individual-photos) and representation after its thirtieth language block. Each photo is seen in isolation.

For the three extra models, learn an additional projection of the trip-centered image or text vector and the existing SigLIP rating from both long edits. Fit on the original pool of 237 eligible trips. Exclude both the outer and inner fold when generating features to fit the final layer. Add the projected components, their sum, the standardized components and sum, score difference from the tenth picture, softmax probabilities and their logs and square roots to the [two readouts](VISUAL.md#how-it-works). Keep the existing quarter weight on the quadratic score. When combining models we fit one pair of readouts on all included features. The last row uses 0.55 instead of 0.4 as the coverage coefficient after place fifteen.

### Checks for instability

The three initial runs of the attention model averaged together at 12 epochs gained 17 matches. Increasing the average to eight runs reduced this to nine. The same eight-run model gained 100 hits on the 288 additional training trips when withholding their folds, from 4,707 to 4,807 out of 5,760. These two groups remain separate. Only the original 142 count for the screen.

On the 141 non-pilot development trips, positions 26–30 contained 178 of the two editors’ choices and positions 31–35 contained only 85. The difference in the fraction of reviewed pictures that were picks was 6.60 points. On the 288 additional albums the corresponding difference was 2.47 points. The sharp drop at 30 was less pronounced outside the group used to choose the previous ranking. Keep reporting results at nearby budgets to check whether gains are specific to the cutoff. The official review budget remains 30.

### Showing ten pictures at once

In a 30-trip pilot the four-bit Qwen3.5 model reviewed shuffled groups of ten in a two-by-five grid. It separately picked one lead image and answered whether each photo belonged among the three strongest. We reused the same visual context for each question. We compared the first and last questions with two independent full passes. The log odds of yes over no matched for both on the probe.

The highest inclusion score landed in the fourth cell 95 times out of 300 and in each of the seventh and eighth cells just once. At 30 slots, inclusion scores found 265 of 600 editor choices. Centering within groups and correcting for each position from other folds raised it to 311. Combining these corrected scores with the corrected lead-image logits found 321, compared with 523 for the existing visual model. This method also stays out of the app.
