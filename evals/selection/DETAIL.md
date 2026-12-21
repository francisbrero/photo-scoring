# Which details persist when an editor zooms in?

## Plan before extraction · 21 December 2026

A reviewer can notice a landmark, expression or interaction in a thumbnail. Some details only become legible in a larger preview. Test the same image model at two scales. Also compare local regions between photos. The [existing scene model](TRAIN-COVERAGE.md) compares whole frames using several embeddings.

Use the [C-RADIOv4 SO400M checkpoint](https://huggingface.co/nvidia/C-RADIOv4-SO400M/tree/c0457f5dc26ca145f954cd4fc5bb6114e5705ad8) as a development experiment. The [project description](https://github.com/NVlabs/RADIO) lists SigLIP2, DINOv3 and SAM3 as teachers. Use the single student backbone and the two public summary tokens. The model stays separate from the desktop app. No installation or service is required to replay the results.

### Image measurements

- Exclude all private photographs, test collections, larger albums, extra seasons and new votes. Read only the 430 public training and development albums in the earlier [comparison](TRAIN-COVERAGE.md). Check every file digest and row order. Work from upright RGB. Select the rectangle with closest log aspect ratio among 20 by 20, 18 by 22, 16 by 24, 14 by 28, 12 by 32, 10 by 40 and their transposes. These count 16-pixel patches. For the smaller view halve both grid dimensions. Resize with bicubic filtering, padding images beyond 4 to 1 with middle gray. These sizes keep the whole scene in the frame but approximate its proportions.
- Take the first and second summary token, the mean patch vector and the channelwise deviation across unit-normalized patch vectors at each scale. Compare these four directions separately and compare the direction of their change across scales. Do not mix the two summary tokens. Check a reference implementation with the original float32 weights, separate position interpolation and standard PyTorch transformer blocks. Require a cosine of at least 0.99 for each of the four directions on the reference set at both scales.
- From the larger view, divide the patch grid into sixteen rectangles with each axis split as evenly as possible, giving earlier groups the extra cells. Average within each rectangle and normalize its vector. Also compute a version that first subtracts the mean regional vector across that album. Normalize again for cosine comparisons. Include every region, even those around the edges.
- For each photo, find its 12 closest other frames using the average of the two summary cosines. In each region find the maximum cosine over the sixteen regions in the neighboring image. Compute the maximum across the 12 neighbors and its difference from the average across neighbors. Weight each region of the candidate by one minus its maximum similarity, clipped to [0, 2], and separately by that difference. Average its own region vectors with these weights and normalize. This yields four representations across the two methods of centering. Compare each with the simple unweighted patch representations. Check these operations against direct calculation and under a permutation of the photo numbers.

### Selection

Use the twelve whole-frame and four regional measurements separately. Apply the same [fixed correction](CONTACT.md#results--21-december-2026) with 13 iterations, penalty 1.5, three target combinations and weights of 0.06 and 0.16. Use a single measurement per correction. Include Amsterdam only for evaluation. Each fit must exclude all albums sharing the held photo's region fold. Test the [alternative opening](ALTERNATIVES.md#what-the-alternative-model-measures) within the existing 30 and, separately, the scene ranking beyond its first fifteen. Compare both original edits at five, ten and thirty on all 142 development trips. Report separately on the other 288. Keep all [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) including exact identities. Any apparent advantage would need a separate trial before it could justify an optional download.

## Results · 21 December 2026

**The extra detail recovered a few difficult choices, but none of the 96 settings qualified.** The most successful change at 30 recovered 21 exact picks the app missed and displaced 18. It lost four on the first edit and gained seven on the repeat. This took 134 changes to the 4,260 review slots. On the other 288 trips it recovered 4,877 of 5,760 against 4,879 for the current model.

Across all 96 settings, 16 of the [206 recurring misses](PERSISTENT-MISSES.md) appeared at least once. Fourteen were originally below rank 40. The most any single setting found was four, using `dinodiff-focus-0.16`. It recovered 40 and displaced 67 choices overall. No setting found any of the six recurring misses that all four reviewers chose. The eight settings in the table found none of the 206.

For each group, the left side gives the most hits at five, breaking ties by ten. The right side independently maximizes hits at 30, then passing edits and trips. **In 5** counts the strongest choices out of 1,420. **In 10** and **In 30** count exact choices out of 2,840. Every prediction excludes its entire fold from fitting. The control at five uses the [alternative opening](ALTERNATIVES.md). The released first five recover 657.

| Input | Opening | In 5 | In 10 | Coverage | In 30 | First + repeat | Recovered / lost | Edits at nine | Trips twice |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Control | Opening alternative | 678 | 1,431 | Release | 2,410 | 1,216 + 1,194 | 0 / 0 | 155 | 53 |
| Larger | `siglarge-short-0.16` | 663 | 1,426 | `meanlarge-tall-0.06` | 2,408 | 1,215 + 1,193 | 17 / 19 | 150 | 49 |
| Smaller | `deviationsmall-short-0.06` | 672 | 1,424 | `dinosmall-focus-0.06` | 2,409 | 1,217 + 1,192 | 20 / 21 | 151 | 50 |
| Change across scales | `sigdiff-tall-0.06` | 662 | 1,422 | `meandiff-focus-0.06` | 2,413 | 1,212 + 1,201 | 21 / 18 | 155 | 53 |
| Regions | `match-focus-0.06` | 656 | 1,426 | `center-focus-0.06` | 2,412 | 1,217 + 1,195 | 25 / 23 | 154 | 51 |

The [correction names](CONTACT.md#results--21-december-2026) give the target combination and weight. `sig` and `dino` refer to the first and second summary. `mean` and `deviation` summarize patches. `match` uses the difference between the maximum and average regional matches. `center` weights the centered regions by one minus the maximum match.

### Checks

- Verified the digest of the original 1,724,986,512-byte archive and all 330 tensors. A smaller local copy of the parameters could reconstruct the original byte for byte. The new measurements and weights stay outside the release.
- Compared 22 views across 11 aspect ratios with a separate float32 PyTorch implementation. Ten ratios had a real preview. The last used a synthetic color ramp. The minimum cosine was above 0.99998 for the four summaries and 0.99990 for individual regions on both CPU and GPU.
- Verified all 86,000 image inputs in digest order. Checked regional splits, neighbor matching and permutation behavior separately. Recalculated exact gains, losses and passing counts for all 96 proposals with set comparisons. Hits ranged from 619 to 672 in five and 2,371 to 2,413 in thirty.
- Replay the eight retained decisions without weights or photographs. See [training with these inputs](DETAIL-NETWORK.md) for a separate experiment that lets the network change how it compares photos.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/scale-detail-orders.json
```
