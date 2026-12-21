# Can the image model itself learn from travel edits?

## Plan before extraction · 20 December 2026

The [detail comparison](ALTERNATIVES.md#can-local-detail-help) learned how to read an existing image representation. It left the features themselves unchanged. Here we will test whether part of a small visual network can learn from the choices an editor makes across a trip. A second question is how much information is available at the scale of a contact sheet. Work on development photographs only.

- Reuse the [DINOv2 small model with registers](https://huggingface.co/timm/vit_small_patch14_reg4_dinov2.lvd142m/tree/c04b5193082a8d5b0c4856c7937384a48136c5de). Center a thumbnail of the whole upright image in a 168 by 140 rectangle, preserving its proportions and filling unused space with the same dark color as the contact sheets. Do not include an index, a neighbor, metadata, or the image’s position on a sheet. Interpolate the position table to 12 columns by 10 rows. Check both the frozen model and the precision of the stored intermediate states.
- Use the first ten visual blocks unchanged. From the remaining two blocks, take the class token and the mean and variation of the patch representations after normalization. Train a readout on the three original inclusion targets at 5, 10 and 30 plus the first two votes at ten as in the detail study. Account for the information already available to the album model by using the existing linear estimates as offsets in the training loss. Fit every offset without the held fold. No Amsterdam answers, later ballots, larger trip sets, reserved test regions or personal photographs enter the fit.
- Compare that readout with one trained together with rank-eight updates to the query and value projections in the final two blocks. Start each update at zero. Keep the two original blocks frozen underneath the updates. Compare matched data order, initialization and loss. Verify that only trained parameters change and that the predictions remain finite. Compare early, middle and final predictions after two, four and eight passes through the training trips.
- Check exact counts at five, ten and thirty on both original edits of the 142 trips. Compare separately on the 288 other training albums. For the [opening](ALTERNATIVES.md#what-the-alternative-model-measures) use the mean of the standardized corrections for five, ten and the two original editors. For coverage use the mean of those for ten, thirty and the two original editors. Standardize the mean within each album. Add 0.06 or 0.16 times the result to the corresponding existing estimate. Keep the regular penalties and the [two development decisions](ALTERNATIVES.md#how-to-check-a-candidate).
- A result in a single training run is exploratory. Repeat any qualifying comparison with two additional seeds and require that the average predictions still qualify. Only a separate, prospective trial could justify installing another model. The current app does not load this checkpoint.

## Numerical pilot and optimizer choice

Before ranking any album, compare six frames with an independent float32 timm implementation. Check the first 16 albums for compression and run one training epoch on the eligible subset using a single holdout. Check predictions and intermediate states only. The first implementation reused an array when evaluating the final two blocks, which made the early-state check fail. Removing the in-place updates and preserving the earlier array fixed the check. The half precision path for the final blocks also yielded slightly different gradients on the readout in the two runs. Keep these final blocks in float32 for both inference and training. The pilot now matches the two initial losses and all readout gradients exactly. Minimum cosine similarity with the independent implementation is 0.99970 after ten blocks and 0.99972 at the end.

A shared learning rate of 0.001 moved the class token nearly perpendicular to its starting direction after just 120 updates. To limit that drift, fix the low-rank learning rate at 0.00002 before the full comparison. Use AdamW with decay 0.08 and a learning rate of 0.001 on the shared readout, batches of ten within a trip and dropout of 0.28 shared within the trip. Keep the first ten blocks unchanged in half precision and store each channel of the patch states with a per-frame scale. Check the compressed state by continuing through the frozen final blocks, comparing each of the three normalized output directions with the uncompressed result. Exclude the pilot album from training.

## Findings · 21 December 2026

**No adjustment qualified.** The closest comparison at 30 was the adapted model after eight passes at weight 0.06. It changed 117 of the 4,260 review positions, found 14 previous misses and displaced 15 choices. The first edit lost one while the repeat tied. It reached nine on 154 edits and on both edits of 52 trips, one short of the release for each measure. Larger corrections made the result worse. At five the two versions tied at 655 after eight passes, below both the released 657 and the alternative opening's 678.

The table reports two separate comparisons. The opening reorders the same 30, measured against 1,420 strongest choices in five slots and 2,840 choices in ten. The coverage comparison retains the first fifteen and measures 2,840 choices within thirty slots. The last two columns use the 288 other training trips with each whole fold excluded, out of 2,880 and 5,760.

| Final layers | Passes | Weight | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen | 2 | 0.06 | 651 | 327 + 324 | 1,424 | 2,400 | 1,213 + 1,187 | 153 | 50 | 1,319 | 4,871 |
| Frozen | 2 | 0.16 | 641 | 324 + 317 | 1,411 | 2,378 | 1,200 + 1,178 | 145 | 48 | 1,300 | 4,870 |
| Adapted | 2 | 0.06 | 652 | 327 + 325 | 1,424 | 2,401 | 1,213 + 1,188 | 153 | 50 | 1,323 | 4,874 |
| Adapted | 2 | 0.16 | 639 | 324 + 315 | 1,411 | 2,381 | 1,204 + 1,177 | 146 | 49 | 1,301 | 4,871 |
| Frozen | 4 | 0.06 | 650 | 326 + 324 | 1,426 | 2,402 | 1,212 + 1,190 | 151 | 51 | 1,321 | 4,879 |
| Frozen | 4 | 0.16 | 637 | 322 + 315 | 1,420 | 2,380 | 1,199 + 1,181 | 145 | 46 | 1,303 | 4,868 |
| Adapted | 4 | 0.06 | 652 | 328 + 324 | 1,426 | 2,402 | 1,212 + 1,190 | 151 | 51 | 1,321 | 4,881 |
| Adapted | 4 | 0.16 | 644 | 327 + 317 | 1,419 | 2,385 | 1,203 + 1,182 | 147 | 48 | 1,304 | 4,881 |
| Frozen | 8 | 0.06 | 655 | 330 + 325 | 1,428 | 2,406 | 1,214 + 1,192 | 151 | 49 | 1,322 | 4,871 |
| Frozen | 8 | 0.16 | 626 | 321 + 305 | 1,415 | 2,398 | 1,210 + 1,188 | 152 | 49 | 1,304 | 4,873 |
| Adapted | 8 | 0.06 | 655 | 329 + 326 | 1,429 | 2,409 | 1,215 + 1,194 | 154 | 52 | 1,323 | 4,884 |
| Adapted | 8 | 0.16 | 636 | 324 + 312 | 1,418 | 2,393 | 1,208 + 1,185 | 147 | 48 | 1,314 | 4,897 |

### Verification

All 43,000 image digests matched the public development and training manifests. Reconstructing the compressed state before continuing through the two frozen blocks gave minimum cosine similarities of 0.999947, 0.999975 and 0.999997 with the uncompressed summaries. On each of the five folds we checked the initial loss and all shared gradients before training. The original weights remained byte-identical. Every adapter changed from its zero initial update. Seed 12 was used with the same per-fold offset in both versions. None of the twelve results reached the threshold for repeating the experiment with additional initializations.

A separate NumPy calculation verified the training exclusions, offsets and means at each of the 30 saved checkpoints. It recomputed every fixed prediction, plus two deterministically sampled frames from each trip for each adaptive checkpoint. Across 129,000 fixed and 2,580 adapted predictions the largest absolute difference in any of four outputs was below 0.0000015. The official replay agreed on all gains, losses and editor counts. Run the following to check the [proposals](adapt-orders.json) without the checkpoint, training data or image models.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/adapt-orders.json
```
