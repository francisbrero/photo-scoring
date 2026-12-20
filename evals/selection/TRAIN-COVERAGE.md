# Rebuild the Scene coverage model

[The study](COVERAGE.md) compares lists of 30 photographs. The [training code](fit_coverage.py) uses the 142 development trips and 288 training-only trips. Amsterdam is the pilot and never enters a fit. The 429 eligible albums contain 42,900 photographs. The fitting process needs no personal photos, test edits, app history or network access.

## Prepare the development data

Start with [the first 238 albums](VISUAL.md#reproduce-the-development-comparison) and [the additional 192](SCALE.md#reproduce-the-training-comparison). Prepare their Apple Vision, SigLIP and Qwen caches as described there. The image caches live under `build/recall-lab/editor`. Leave the file order and trip identifiers unchanged. Restoring the original public photos can require a network connection. Some of those files may no longer be available.

Once the two [optional scene encoders](../../photo_score/inference/local/scene_models.py) are installed, cache the scene vectors from the project root on Apple silicon. The following commands assume Python 3.11 and the dependencies are already available locally. With an empty model cache, `uv run --frozen --extra siglip photo-score models download --scene-models` acquires the two checkpoints separately.

```sh
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run --offline --frozen --extra siglip python -m evals.selection.scene_features
```

Each scene cache file stores one PE-Core vector of length 1,024 and one FGAesQ vector of length 768 per photograph in half precision. The loader checks the image digests, encoder revision and vector norms. For exact numerical comparisons, preserve the original caches. Encoding the same pixels on a different runtime can yield slightly different coordinates.

## Fit or verify

The fit uses MLX 0.33.0 on CPU. The recorded experiment used NumPy 2.4.3 and SciPy 1.17.1. Set aside several GB of working memory. Verification fits the entire model separately for five held-out folds and also rebuilds the earlier quadratic model.

```sh
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_coverage --out build/coverage.npz
uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_coverage
```

The first command trains on all eligible albums and writes a new file. Existing files are protected. The second command checks the 15 retained positions and the exact membership at positions 16–30 against the [saved development changes](context-changes.json) for all 142 validation trips. Add `--fold 2` to either command to withhold just fold 2 for that run. Use `python -m evals.selection.context_audit` to replay the recorded development counts without image caches or training.

The packaged [numeric archive](../../photo_score/triage/_coverage.npz) has SHA-256 `2f97e90f28013035eeb9500210939f843997f1795061297d5e72dce7798cf054`. It includes no photos, filenames, ballots or per-photo feature cache. The existing [visual model](VISUAL.md) provides the initial score and [opening order](OPENING.md) used at inference. The archive contains only the additional components.

## What is learned

- Keep the [existing five folds](supplement.py) and hold out complete expansion regions. Every training example gets projections that excluded its own fold. During validation those projections also exclude the outer fold. The final projection fit can use all 429 training albums. The earlier quadratic model retains its original 237 eligible albums.
- Use the [opening model’s](fit_opening.py) 381 input columns. Fit one additional direction per scene encoder. In each of two ten-photo edits the first five decisions have weight 0.5 each and the next five have weight 0.4 each. In each 30-photo edit, condition on the ten already chosen and give each remaining decision weight 0.25. Two nuisance terms capture similarity to earlier choices. Preserve the float32 projections and float64 loss.
- Add the two new projections, their standardized values and comparisons to alternative photos sharing subjects or style. Fit two linear readouts of the 453 columns. One estimates membership in the original two ten-photo edits. The other compares votes within the same trip. Both use an L2 coefficient of 25.
- The [three networks](fit_coverage_network.py) predict inclusion at five, ten and thirty slots. A ballot votes only at budgets it covers. For 141 validation albums this gives five votes at five and ten, and three at thirty. The 96 supplemental albums have three votes at each budget. The last 192 have two. This includes only the original, extended and single-sheet edits. The later panel of twelve edits per trip stays out.
- Each model sees six image vectors and compares photos using four similarity matrices. The loss weights are 0.32, 0.42 and 0.26 for the three budgets. Train 22 epochs in batches of ten whole trips with AdamW, learning rate 0.0013 and weight decay 0.12. Mask 42% of the image coordinates and 20% of other inputs, using the same mask across photographs within a trip. Use seeds 12, 280 and 111. For a held-out fold add 171 times its zero-based index to each seed.

## Rebuild the text directions separately

By default the fit takes only the fixed text directions, group sizes and temperature from the packaged archive. No learned ranking weights from that file enter training. To rebuild those directions, supply a local directory containing `open_clip_model.safetensors` and `tokenizer.json` from [the pinned PE-Core OpenCLIP checkpoint](https://huggingface.co/timm/PE-Core-L-14-336/tree/8eff41b3f687e50a323662c2dda5eb3588c6dd35). The [encoder script](fit_coverage_concepts.py) verifies both file digests before loading the text tower.

Use a separate local Python environment with the project dependencies, SciPy, PyTorch 2.11.0, torchvision 0.26.0, timm 1.0.32, open-clip-torch 3.2.0, safetensors 0.8.0 and tokenizers 0.22.2.

```sh
python -m evals.selection.fit_coverage_concepts "$PE_CORE_DIRECTORY" build/coverage-words.npz
```

Supply `--concepts build/coverage-words.npz` to the fit or verification command. The encoder normalizes and averages two prompts per description, then normalizes each average. There are 566 topic descriptions in 16 groups and 225 style descriptions in eight groups. The regenerated vectors, group sizes and temperature matched the packaged values exactly on the original machine.

## Reproduction checks

The standalone recipe rebuilt the final model and all five withheld folds from the original feature caches. Each of the six archives matched the corresponding research file byte for byte, including all 22 arrays. The final file matched the SHA-256 above. The five-fold replay verified the 15 retained positions and the set of 15 additions on all 142 validation trips. Separately, the production ranker agreed with the archived research orders at every position on 430 development and training trips. Repeating a fit checks reproducibility. Only the [fresh trial](COVERAGE.md#fresh-result--20-december-2026) evaluated that model on previously unseen trips.
