# Evaluating photo triage

The comparison asks how closely the local shortlist agrees with one AI editor’s independent reading of each photograph. It measures agreement with that editor’s taste. A photographer’s preferred subjects, sequencing, emotional context and tolerance for imperfect technique can all change the result.

## Results

### Holdout · 60 photos

**Local AI improved overall rank agreement, with the same five portfolio matches among 12 picks.** Estimates were much faster. For visual impact alone, Standout matched 3 of 12 with estimates, 4 with the app’s Local AI and 5 with the model’s unblended aesthetic ratings. For technical quality alone the two local modes are identical.

| Criterion | Method | Rank ρ | Pairs | MAE | Matches | Mean of picks |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Standout | Estimates | 0.3193 | 61.12% | 11.47 | 3/12 | 78.25 |
| Standout | Qwen aesthetics | 0.5174 | 68.46% | 9.97 | 5/12 | 79.92 |
| Standout | Local AI | 0.4687 | 66.11% | 9.44 | 4/12 | 81.5 |
| Quality | Estimates | 0.3343 | 61.62% | 9.28 | 2/12 | 79.42 |
| Quality | Qwen aesthetics | 0.3343 | 61.62% | 9.28 | 2/12 | 79.42 |
| Quality | Local AI | 0.3343 | 61.62% | 9.28 | 2/12 | 79.42 |
| Portfolio | Estimates | 0.2329 | 57.75% | 11.6 | 5/12 | 78.5 |
| Portfolio | Qwen aesthetics | 0.422 | 64.98% | 12.24 | 5/12 | 78.25 |
| Portfolio | Local AI | 0.3472 | 61.83% | 11.56 | 5/12 | 77.92 |

A random 12-photo selection would overlap the reference by 2.4 photos on average. For Portfolio, the full set averaged 71.63 and the editor’s 12 picks averaged 89.08. Both app selections scored above the full set. At the app’s tighter default of 10%, each mode matched only 1 of 6 portfolio picks. A shortlist still needs a photographer’s review.

Local AI improved rank correlation over estimates by 0.114 for Portfolio (paired 95% interval +0.031 to +0.205) and 0.149 for Standout (+0.046 to +0.266). Unblended Qwen had the strongest rank correlations on this holdout, despite the blend performing better on the development set. The production formula was left unchanged after seeing these scores.

A concrete miss was `0862.png`. The editor gave 96 to the alert eye and the curve of fur against snow. Neither app shortlist included it. Both preferred `0890.png`, a view of four spires where the editor marked down a busy foreground and haze. The reference notes and individual scores make it possible to disagree with the judge.

The cold scoring loops took 5.6 seconds with estimates and 374.1 seconds with Local AI on the test Mac. These are observed times, excluding downloads, file checksums and hardware detection. Other tests ran on the same machine. Replaying all three criteria from cache in both the packaged desktop backend and the CLI reproduced every holdout pick. Each CLI replay reported 60 cache hits.

### Damage checks

Both shipping methods ranked the intact frame above its damaged partner in all 24 cases for each criterion. The model-only Standout calculation preferred the intact version in 22 of 24, missing one darkened and one clipped frame. The older technical estimator also managed 22 of 24.

The 24 intact Kodak images tell a different story. For Portfolio the estimates had ρ of 0.151 and Local AI reached 0.304. Neither shipping method matched any of the editor’s top four. The shared technical score had ρ of −0.232. Detection of obvious damage is much more reliable here than choosing between good photographs.

## What was measured

[The reference file](reference.tsv) contains three 0–100 ratings and a short reason for each of 124 originals. The assistant doing this work visually reviewed previews of every original, without seeing the local predictions. The notes and ratings were fixed before scoring. The SHA256 is `48baf99f817c20c10a99243ccc4beb7853fcbf3cf5780f1b13c289332ed93991`. The ratings are subjective and the limited preview resolution makes fine focus and noise hard to judge. No paid judge or owner photographs were used.

| Set | Inputs | Purpose |
| --- | --- | --- |
| Development | DIV2K validation 0801–0840 | Diagnose failure cases and choose a scoring method |
| Holdout | DIV2K validation 0841–0900 | Compare the frozen methods on 60 additional photos |
| Damage checks | 24 Kodak originals and 24 generated variants | Check preference for an intact frame over a damaged version of the same subject |

The editor saw roughly 590-pixel DIV2K and 620-pixel Kodak previews. The scorers process the original files with the same preview preparation used by the app. A deterministic file order resolves ties. This is a fixed split of two public image-processing collections. It has no human consensus labels, near-duplicate burst series, or guarantee that a model has never seen these images during training. Treat future runs on these images as regression checks. Use new photos for further independent validation.

### Methods

- **Estimates** uses `quick-v3`. It measures structure, tonal concentration, local detail, noise and clipping on a 512-pixel preview.
- **Local AI** uses `local-review-v5`. [Qwen3-VL 2B Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct/tree/89644892e4d85e24eaac8bacfd4f463576704203) sees a preview up to 768 pixels across and returns integer points for framing, subject and visual appeal along with text feedback. Each aesthetic attribute averages the model points and the matching pixel estimate after normalization. Both local modes measure technique on the identical 512-pixel preview.
- **Qwen aesthetics** isolates the model’s judgment for analysis. [The diagnostic](unblended.py) recovers each model rating as `100 × (2 × local AI attribute − estimate)` from the full-precision SQLite values. It verifies integer points and matching technical attributes. A separate direct run using the final prompt on the 40 development photos reproduced the diagnostic TSV byte for byte. Only the two shipping modes appear in the app.
- **Standout** ranks aesthetic scores. **Quality** ranks technical scores. **Portfolio** uses 60% aesthetics and 40% technique with the default penalties for severe sharpness and exposure defects. The reference editor rated all three directly. The [rating functions](../../photo_score/triage/local.py) match the app. This historical comparison preserves file order on ties. The current [shortlist](../../photo_score/triage/selection.py) uses the content hash instead so renamed files and additional copies cannot affect a test.

### Reading the numbers

The main comparison keeps the top 20%, rounding down. Rank ρ is Spearman correlation with average ranks for tied scores. Pair agreement compares all pairs with different reference scores and awards half credit for a predicted tie. MAE is the mean absolute rating gap in points out of 100. Matches counts the intersection with the reference shortlist. Mean of picks is the average reference rating of the selected photos. Higher is better except for MAE.

The paired interval resamples whole photos with replacement 2,000 times using seed 42. Each replicate uses the same photo indices for both methods. We report the 2.5th and 97.5th percentiles of the change in rank correlation. This measures sensitivity to the photos in this collection. It does not account for different judges or capture conditions.

### Development findings

The previous pixel estimator often rewarded busy texture. On the 40 development images it had portfolio ρ of −0.3525 and picked 0 of the editor’s top 8. The original Qwen prompt produced only 9 distinct Standout scores. Its combined portfolio ranking had ρ of −0.0464 and 1 of 8 picks. Both older runs are preserved in [results](results).

On development photos the revised estimates reached ρ of 0.6018 and 4 of 8 picks. The new Qwen rubric with identical technical measurements reached 0.6194 and 6 of 8. An alternative based on the probabilities of five ordinal ratings reached only 0.2521. Equal contributions from the revised estimates and the new rubric reached 0.6858 and 6 of 8, motivating the choice for the app. The 60 holdout predictions were generated only after these choices were fixed.

## Reproduce the comparison

Run from the repository root with the Python environment installed. Read the stored ratings without weights, network access, photos or API keys.

```sh
uv sync --frozen --dev
uv run --frozen python -m evals.triage.compare
uv run --frozen python -m evals.triage.compare --split holdout --top 10
uv run --frozen python -m evals.triage --split holdout --report evals/triage/results/qwen-v5-holdout.tsv
uv run --frozen python -m evals.triage.report --out packages/release/Photo-Scorer-Triage-Eval.html
```

For a fresh run, choose a dedicated data folder. The first two commands below download public images, the optional libraries and weights. [The manifest](images.sha256) identifies every source. Each run uses `eval.db` under that folder, separate from the personal score cache. The script requires a complete split and writes no partial rankings.

```sh
data="$HOME/.cache/photo-score-eval"
uv run --frozen python -m evals.triage.dataset "$data"
uv run --frozen --extra local photo-score models download
for split in dev holdout stress; do
  uv run --frozen --offline --extra local python -m evals.triage \
    --backend quick --split "$split" --data "$data" --save "$data/results/quick-v3-$split.tsv"
  uv run --frozen --offline --extra local python -m evals.triage \
    --backend local --split "$split" --data "$data" --save "$data/results/qwen-v5-$split.tsv"
  uv run --frozen --offline --extra local python -m evals.triage.unblended \
    --split "$split" --data "$data" --save "$data/results/unblended-v5-$split.tsv"
done
uv run --frozen --offline --extra local python -m evals.triage.compare --results "$data/results"
uv run --frozen --offline --extra local python -m evals.triage.report \
  --results "$data/results" --data "$data" --out "$data/comparison.html"
```

The last command embeds verified public previews for offline inspection. Leave off `--data` to make a text-only report. Repeating a run reuses the benchmark cache. Use a fresh data folder for cold timing. The recorded model runs used Apple MPS, half precision and greedy decoding. Other devices and library versions may yield different judgments. Historical versioned tables let you recompute the old metrics without installing old code.

## Image sources

- [DIV2K](https://data.vision.ee.ethz.ch/cvl/DIV2K/) validation set, Eirikur Agustsson and Radu Timofte, *NTIRE 2017 Challenge on Single Image Super-Resolution: Dataset and Study*, CVPR Workshops 2017. Also Radu Timofte et al., *NTIRE 2017 Challenge on Single Image Super-Resolution: Methods and Results*, CVPR Workshops 2017.
- [Kodak Lossless True Color Image Suite](https://r0k.us/graphics/kodak/) hosted by Rich Franzen. The damage pairs rotate through Gaussian blur of radius 5, blending in 42% seeded RGB noise, multiplying intensities by 0.22, and multiplying by 2.1 then adding 20 with clipping. There are six pairs per defect. Only strict wins count.

Source photographs, model weights, downloaded libraries and generated galleries stay out of version control.
