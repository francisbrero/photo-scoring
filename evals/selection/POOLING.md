# Which parts of a photo matter for an edit?

## Development plan before extracting features · 20 December 2026

[Measuring detail across an image](ALTERNATIVES.md#can-local-detail-help) did little for selection. Another possibility is that the encoder can already identify an interesting gesture, interaction or subject but gives too little weight to that part of the picture. The [existing Perception Encoder](https://huggingface.co/facebook/vit_pe_core_large_patch14_336_timm/tree/efc7a02e408d4bfb1d0ba1c050a24ba4ecee79cd) uses a learned query to combine patches into one representation. Test whether the editors’ choices can teach it to look in different places.

- Use the 430 existing albums. Fit only on the 429 eligible albums outside each validation fold. Keep the same [development decision](ALTERNATIVES.md#how-to-check-a-candidate), original two ten-photo edits, short edit comparison, and secondary checks on the 288 training trips. Include Amsterdam only for evaluation. Exclude all private and test albums, the additional 224 trips, the new sizes and the extra pairs of votes. Start with the same targets as the three [Scene coverage networks](TRAIN-COVERAGE.md#what-is-learned).
- Keep all 24 visual blocks frozen. Group the final 24 × 24 patches into a grid of 4 × 4 regions, keeping the class token separate. For each of the eight heads, save the attention mass and the weighted mean key and value in each region. With no change to the query this reproduces the original weighted mean. Each learned change affects relative attention between regions. Within each region the original attention weights remain fixed.
- Check that the unmodified calculation reconstructs the existing pooled image directions before fitting. Check the compressed version separately against uncompressed calculations on development data. Keep the original ranking and measurements as the control.
- Fit a fixed-pooling control and a variant with trainable attention using the same inputs and loss. Also test varying attention with the content of the frame. Use a held-fold fit in every case. Report the two editors separately. Track log loss for individual inclusion in ten alongside the main counts. Compare both independent predictions and combinations with the existing models. For the short comparison keep the same set of 30. For the 30-photo comparison keep the first 15 fixed.
- Do not use any new checkpoint or app download. An exploratory improvement requires verification from the original photos and must pass the [previously fixed criteria](../../docs/plans/keeper-recall.md#what-remains-after-067) before a new test.

### Comparison settings

For each frame scale the keys in each head by the root mean square of their variation between regions. Add the dot product of those keys and a learned vector to the log attention mass, then normalize across the 17 regions. The fixed control keeps the vector at zero. The second version learns one vector per head. The last version adds a change predicted from the original weighted average of all eight heads through a 16-unit hidden layer. Start all three with the original attention.

Use the pooled values before the final projection, normalized to unit length both as a whole and after subtracting their trip average. Supply them in place of the usual six image vectors to the [album network](fit_coverage_network.py). Keep the existing hints, four similarity matrices, three targets and loss weights. Match the optimizer, masks, data order and random seed between the three comparisons. Check that the trainable versions change the attention on previously unseen frames, even if the rankings stay similar.

Combine the three seeds at 22 epochs in each fold. Compare the resulting prediction alone and averaged equally with the release network prediction before the existing linear estimates and scene penalties. Use the same opening and coverage comparisons as in the [training vote study](VOTES.md#is-there-a-signal-in-a-second-vote).

## Results on development trips · 21 December 2026

**Changing the attention weights changed what the model saw, but lost exact matches.** Across 43,000 held-fold frames and three seeds, the learned query moved an average 25.9% of the attention between regions. The image-dependent version moved 58.3%. These are means of the total variation distance for each attention head, averaged over the batches used in prediction. Yet the best of the six comparisons found only 2,396 of the 2,840 choices, down 14. None qualified.

The fixed, learned and adaptive trials use the same local image encoder. Each row marked “+ control” averages its predictions with those of the released networks. All counts at five and ten use the alternative opening within the original thirty. The 30-photo comparison instead preserves the first fifteen. The last two columns check whether changes carry over to the 288 other training trips with their own folds held out.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Fixed | 655 | 334 + 321 | 1,430 | 2,382 | 1,198 + 1,184 | 142 | 49 | 1,293 | 4,871 |
| Fixed + control | 666 | 338 + 328 | 1,427 | 2,392 | 1,204 + 1,188 | 143 | 46 | 1,312 | 4,885 |
| Learned | 647 | 330 + 317 | 1,430 | 2,389 | 1,202 + 1,187 | 143 | 48 | 1,292 | 4,853 |
| Learned + control | 662 | 338 + 324 | 1,430 | 2,394 | 1,206 + 1,188 | 143 | 48 | 1,314 | 4,884 |
| Adaptive | 653 | 326 + 327 | 1,422 | 2,377 | 1,192 + 1,185 | 141 | 48 | 1,270 | 4,848 |
| Adaptive + control | 668 | 337 + 331 | 1,429 | 2,396 | 1,205 + 1,191 | 144 | 47 | 1,291 | 4,868 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Original | 0.239583 | 0.235076 |
| Fixed | 0.227690 | 0.225878 |
| Learned | 0.228494 | 0.225825 |
| Adaptive | 0.240195 | 0.239675 |

The strongest probability improvement came from the fixed readout alone. On the 142 trips its log loss at ten fell by 0.01189 (paired 95% interval 0.00851 to 0.01529). That version recovered 28 fewer choices at 30. A loss change across all 100 photographs can hide worse decisions near the boundary.

### Checks

The compressed representation reconstructed the initial direction with cosine similarity above 0.99998 in every frame. All 45 runs checked training targets against their fold. I recomputed each trip’s log loss from both reference edits and the saved predictions, then compared every short and full count with the [recorded orders](pool-orders.json). Replay with `uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/pool-orders.json`. No change to desktop or CLI ranking.
