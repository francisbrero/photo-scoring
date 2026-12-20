# Owner-rated album selection

For the [blind AI editor comparison](EDITOR.md), start with [Scene coverage on 15 new trips](COVERAGE.md#fresh-result--20-december-2026). In Photo Scorer 0.6.8 open **Selection benchmarks → Replay 91 trips** for the [historical comparison](COVERAGE.md#replaying-all-91-trips). The owner ratings on this page answer a separate question about personal preferences.

The [offline selection report](REPORT.md) covers these seven held-out albums, the first sixteen published shoots, four new shoots and two separate tests of frame preferences. It can also read counts exported by the desktop and CLI.

Can a 30% shortlist recover an album owner’s highest-rated photographs? In [REAL-CUR, Ren et al., ICCV 2017, section 3](https://openaccess.thecvf.com/content_ICCV_2017/papers/Ren_Personalized_Image_Aesthetics_ICCV_2017_paper.pdf#page=3), 14 people rated their own albums on a 1–5 scale. We use **every 5/5 photo** as a proxy keeper. The owners supplied aesthetic ratings. They may keep a lower-rated photograph for personal reasons. Measuring [personal recall](../../docs/plans/keeper-recall.md#original-photographer-benchmark) requires independent keep and pass decisions from the intended photographer.

**Research use only.** The [authors’ distribution page](https://github.com/alanspike/personalizedImageAesthetics) describes Creative Commons images and restricts the datasets to research. Keep these photos, labels and rankings outside the repository and app packages. Run inference locally. The preparation command downloads the authors’ [REAL-CUR ZIP](https://drive.google.com/drive/folders/1LR6trJhN4XbgTtqZo1zfe272cAkXqA7e) and verifies its SHA-256 before reading any image. If the download is unavailable, save that file as `realcur.zip` in the data directory and run preparation again.

## Frozen protocol

We fixed the split and the 5/5 threshold before running predictions. The input archive contains 2,871 images, all 256 × 256 pixels. Fourteen byte-identical groups carry inconsistent owner scores. We exclude all 29 entries belonging to those groups before calculating budgets. This leaves 2,842 unambiguous inputs. Each owner stays in a single split. A visual overlap check before scoring put albums 3 and 6 together, and albums 2 and 11 together. The check cannot rule out every near-duplicate.

| Split | Album numbers | Distinct images | Rated 5/5 | Review slots |
| --- | --- | ---: | ---: | ---: |
| Development | 1, 3, 5, 6, 7, 9, 13 | 1,376 | 205 | 410 |
| Holdout | 2, 4, 8, 10, 11, 12, 14 | 1,466 | 143 | 438 |

- Rank **one album at a time**. Use floor(0.30 × album size) slots, with no transfer between owners. Count exact content IDs. A missed 5/5 remains a miss if the scoring method fails to read it.
- Original folder names reveal the ratings. The [preparation code](dataset.py) writes each album to a flat directory with content hashes as filenames. The scorer sees the images in hash order. A separate verified label file is read during evaluation. Score ties preserve input order.
- Report each album, overall recall and the unweighted mean of owner recalls. `To 90%` gives the shortest prefix that contains at least 90% of the owner’s five-star photos. The random baseline sums the number of five-star images times the reviewed fraction within each album. ρ is Spearman correlation between displayed order and all five rating levels with average ranks for tied labels. Incomplete rankings omit ρ and show the unscored count.
- Freeze methods using development albums only. Open the holdout once for a final comparison. Once inspected, those owners serve as regression cases. Future independent claims need new albums. These small, resized photographs cannot establish full-resolution focus detection or performance on an unseen personal collection.

### Methods fixed before opening the holdout

The primary comparison uses Quick Portfolio (`quick-v3`), Qwen Portfolio (`local-review-v5`) and Curator (`curator-v1`). Each ranks by a single photo’s rating. No grouping, owner feedback, metadata boost or selection from another method enters those rankings. Quick and Qwen Standout are additional checks for the original UI settings. Measure grouping separately with the same cached scores.

On development albums we compared general visual embeddings, dedicated aesthetics heads and simple combinations. The candidate selected for evaluation is one [quantized CLIP ViT-L/14 encoder](https://huggingface.co/Xenova/clip-vit-large-patch14/tree/c307790166907339eed5a9a53a249af534102536) with the [AVA+Logos ReLU head](https://github.com/christophschuhmann/improved-aesthetic-predictor/tree/6934dd81792f086e613a121dbce43082cb8be85e). The [implementation](../../photo_score/inference/local/curator.py) pins both artifacts by SHA-256. It resizes the full upright frame to 224 × 224, applies CLIP normalization, normalizes the embedding, divides the output by ten and clips it to [0, 1]. Solid-color frames rank last. The result is a relative aesthetic rating. It cannot tell us the probability the owner would keep the photograph.

## Reproduce

From the repository root, prepare the data once and run offline. A clean preparation requires about 85 MB including the archive.

```sh
data="$HOME/.cache/photo-score-realcur"
uv run --frozen python -m evals.selection.dataset "$data"
uv run --frozen --offline python -m evals.selection --data "$data" \
  --split dev --backend quick --criteria portfolio --save "$data/quick-dev.json"
```

For the optional Qwen run, first follow the [local model setup](../../README.md). This uses a separate `eval.db` under the data directory. Each `--save` requires a new output file.

```sh
uv run --frozen --offline --extra local python -m evals.selection --data "$data" \
  --split dev --backend local --criteria portfolio --save "$data/qwen-dev.json"
uv run --frozen --offline python -m evals.selection --data "$data" \
  --split dev --rankings "$data/quick-dev.json" "$data/qwen-dev.json"
```

To evaluate a different method, save a JSON object with exactly one key per album in the split, e.g. `album_01`. Each value is the full ordered list of SHA-256 IDs, strongest first. Use `albums(split)` and `records(root, album)` from `evals.selection.dataset` for label-free inputs. Every omitted photo is counted as unscored. Foreign or duplicate IDs fail validation. Replay with `--rankings` to compare methods without loading weights.

## Results

All eight orders covered every distinct photo. We used 410 reviews on development and 438 on holdout. Uniform random orders would find 61.1 and 42.7 five-star photos respectively. No method in this table reached 90% on any owner’s album. The last column adds up the shortest review prefixes required to reach 90% **within each** of the seven holdout albums.

| Offline ranking | Development hits | Mean owner recall | Holdout hits | Holdout recall | Mean owner recall | Reviews to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Quick · Portfolio | 50/205 | 24.7% | 43/143 | 30.1% | 28.6% | 1,191 |
| Quick · Standout | 47/205 | 23.5% | 38/143 | 26.6% | 25.9% | 1,258 |
| Technical quality | 64/205 | 31.7% | 54/143 | 37.8% | 36.1% | 1,195 |
| Qwen · Portfolio | 74/205 | 37.4% | 54/143 | 37.8% | 37.9% | 1,151 |
| Qwen · Standout | 70/205 | 35.5% | 52/143 | 36.4% | 36.4% | 1,192 |
| Curator | 126/205 | 64.7% | 81/143 | 56.6% | 57.6% | 1,006 |
| Apple Vision | 134/205 | 67.7% | 88/143 | 61.5% | 62.6% | 955 |
| Apple Vision + Curator | 142/205 | 71.8% | 92/143 | 64.3% | 65.4% | 927 |

Quick Portfolio, Qwen Portfolio and Curator were the original primary comparison. The Apple methods and technical-only analysis are follow-ups on already inspected albums. Apple Vision uses the system aesthetics request. The blend uses 75% Vision rank and 25% Curator rank. Vision results below used the native arm64 build on macOS 26.7.3. We also [tested personalization](PERSONALIZATION.md) and [nearest-neighbor comparisons](NEIGHBORS.md).

### Results by owner at the same review budget

Quick and Qwen here use Portfolio. Entries are counts of the original five-star photos found. The blend lost to Vision alone on two albums and to Curator on one. No choice suits every owner.

| Album | Review | 5/5 | Quick | Qwen | Curator | Vision | Blend | Missed by blend |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 60/200 | 11 | 0 | 2 | 8 | 7 | 8 | 3 |
| 4 | 60/200 | 22 | 3 | 5 | 8 | 17 | 14 | 8 |
| 8 | 64/214 | 15 | 8 | 11 | 6 | 11 | 10 | 5 |
| 10 | 66/222 | 23 | 7 | 7 | 17 | 14 | 17 | 6 |
| 11 | 65/217 | 22 | 7 | 8 | 18 | 12 | 14 | 8 |
| 12 | 63/213 | 27 | 11 | 11 | 9 | 14 | 14 | 13 |
| 14 | 60/200 | 23 | 7 | 10 | 15 | 13 | 15 | 8 |

Even combining all eight 30% lists, counting a photo once per album, required **1,049 of 1,466** reviews to find 127 of 143 five-star photos. This exceeds the review allowance by 611 and still misses 16. Picking the highest-scoring method after seeing the answers or joining shortlists is insufficient evidence of keeper recovery for another owner.

### Qwen model contribution

The local review client mixes the model's three whole-number aesthetic ratings equally with three pixel estimates. Using the original Qwen ratings alone in the Standout ranking increased development hits from 70 to 101 and holdout hits from 52 to 69. The shortest prefixes for 90% summed to 1,016 and 1,056 reviews. All 2,842 sets of scores passed the [recovery checks](../triage/unblended.py). The smaller Curator download still recovered more keepers on each split.

Run Quick, Curator and Qwen for the same split first. The following diagnostic reads the precise paired attributes, never rounded CSV scores. It reports missing or non-recoverable model ratings separately. Use `--study dev` to repeat it on development.

```sh
uv run --frozen --offline python -m evals.selection.qwen --study holdout --data "$data"
```

### Direct five-word ratings

The [five-word experiment](../../docs/plans/keeper-recall.md#can-qwen-rank-photos-without-generating-a-critique) uses the same Qwen weights with a different prompt and a 448-pixel preview. This is a research command. It never writes library reviews or changes the desktop ranking. Each image takes one forward pass. The first run saves ratings under a separate version in the public study's `eval.db`, so interrupted runs can resume.

After [installing local Qwen](../../README.md#run-a-vision-model-locally) and preparing the public albums above, run these two steps from the repository root.

```sh
uv run --frozen --offline --extra local python -m evals.selection.levels --study dev --data "$data" --freeze
uv run --frozen --offline python -m evals.selection.levels --study dev --data "$data" --cache-only
```

The first command reports the digest of each order without opening the answer keys. The second requires complete scores and measures exact hits against the owners' choices. `mean_mass` is the average probability that the next token is one of the five rating words. It measures response format. Use `hits`, `budget` and `min_review_for_90` to assess selection.

Use `--study holdout` for the second set of owners. The [other public studies](REPORT.md#recompute-from-the-source-material) use their corresponding input directory and study name. For the 60 development bursts, use `--study burst-dev` and the separately prepared development directory. The four newest shoots stay out of this experiment.

On the development studies (`dev`, `shoots`, `burst-dev` and `frames`), prepare the [Apple Vision and Curator measurements](REPORT.md#recompute-from-the-source-material) first to reproduce the two additional modes. Use the same computer, local model and device for the entire study. Our runs used Metal on Apple Silicon. Pass the same mode to both commands above.

- `--mode combine` reuses the direct ratings. The `combined` result gives 75% weight to the Mac blend and 25% to the five-word rating’s rank in the collection. Tied ratings share the midpoint of their ranks.
- `--mode context` repeats the [experiment with four references](../../docs/plans/keeper-recall.md#can-the-rest-of-the-shoot-give-qwen-useful-context). The references are the highest-ranked other photos in the Mac blend. The candidate itself always comes last. Its cache key includes the ordered reference IDs, prompt and image sizes. Both the contextual rating and its combination with the Mac blend get their own order and digest.

<details>
<summary>Check the contextual ratings against the recorded run</summary>

Set `study` and `data` to the study name and its prepared directory. After the contextual run, this command hashes the exact JSON output produced from the saved ratings. It skips inference and keeps the answer key closed.

```sh
uv run --frozen --offline python -m evals.selection.levels \
  --study "$study" --data "$data" --mode context --freeze --cache-only | shasum -a 256
```

| Study | SHA256 |
| --- | --- |
| `shoots` | `8851d6ad4ca14fc656dc531fa36adf9013c3b9319aa7f316d9aa7f2d66a8718e` |
| `dev` | `ce57e9baed1297b454d2d86b6367626f447bc32e41adc02ddc65801b7c6f119b` |
| `burst-dev` | `44bdba4ae23449fc2ec8f6233013ad8e343b43859b69434ce056d2e76a537ad6` |
| `frames` | `d2eafc0f71f673c3322f338c3aa07396070e130d4109bacbe10e927e31df29e6` |

These are reproduction checks recorded after the analysis. They cover both ordered lists via their digests, the input counts and the mean probability mass. Small numerical differences can change the checksum. The [reported counts](../../docs/plans/keeper-recall.md#can-the-rest-of-the-shoot-give-qwen-useful-context) used native arm64 on macOS 26.7.3, Python 3.11.16, Torch 2.11.0, Transformers 5.3.0 and Pillow 12.0.0.

</details>

### Specialist ratings

The [ScoreLens comparison](../../docs/plans/keeper-recall.md#can-a-specialist-trained-on-several-kinds-of-ratings-do-better) tests the three aesthetic domains of the [six-domain checkpoint](https://huggingface.co/Ray2627/ScoreLens/tree/797e07684909e9e00b0e1b55db56a8e7fb5dc978/ScoreLens). It is an offline research experiment. The [loader](scorelens.py) verifies the two SHA256 values before loading any tensors. It uses no Python code from the checkpoint. The desktop app does not download this model.

On a native Apple Silicon Mac, prepare the [public inputs and Mac blend](REPORT.md#recompute-from-the-source-material) first. Use the same environment, OS and CPU architecture for replay. Put `config.json` and `model.safetensors` from the linked folder in a separate directory outside the checkout. The weights take about 768 MB. With `data` set to the prepared owner directory, run the following from the repository root.

```sh
checkpoint=/path/to/ScoreLens
uv sync --frozen --extra local --extra curator
uv run --offline --no-sync python -m evals.selection.scorelens \
  --study dev --data "$data" --checkpoint "$checkpoint" --freeze
uv run --offline --no-sync python -m evals.selection.scorelens \
  --study dev --data "$data"
```

The first run computes missing ratings and prints one digest per album without opening its labels. Omitting `--checkpoint` requires complete saved ratings. The [study](https://arxiv.org/abs/2612.18041) conditions a visual encoder on a rating domain. Following the [reference implementation](https://github.com/Ray2627/ScoreLens/tree/d2244187d26ed0855c79f815e53618690137d541), the local evaluator uses bfloat16 vision layers, float32 adapters, a per-domain offset before the first block and a 51-bin expectation. Each input is processed as a batch of three copies, one per domain. The local run used the repository's Torch 2.11 and Transformers 5.3. Other libraries, devices and batch sizes may change close scores.

The benchmark defaults to Metal (`--device mps`). For a separate CPU experiment, pass `--device cpu` to both commands. Metal and CPU have different cache keys so resuming a study always uses the same device.

Screening uses `shoots`, `dev`, `burst-dev` and `frames`. For `landscapes`, `assignments`, `confirmation`, `neighbors`, `holdout` and `bursts`, only the qualifying combination and its Mac comparator are evaluated. Both this command and the five-word check report `first_in_burst` separately from the number of winners in the pooled 30% shortlist.

### Input overlap

We checked separation across three groups of [pinned public inputs](public.py). Only the first two enter the five-word experiment.

| Group | Distinct images | Usable visual fingerprints |
| --- | ---: | ---: |
| Four initial shoots, development owners and bursts, nine-scene pilot | 2,417 | 2,383 |
| Other twelve shoots, second owner split and test bursts | 4,124 | 3,991 |
| Four new shoots | 1,002 | 983 |

All 7,543 SHA256 values were unique. We compared every available pair of [burst fingerprints](../../photo_score/triage/groups.py) across groups. None of the 15,776,195 pairs met the app's similarity rule. This conservative check can miss related frames, especially after editing or rescaling. It cannot establish independence of the photographers or rule out training overlap.
