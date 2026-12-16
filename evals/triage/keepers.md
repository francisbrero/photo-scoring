# Keeper recall at a fixed review budget

The [product goal](../../docs/plans/keeper-recall.md) is to find at least 90% of a photographer’s keepers while reviewing at most 30% of the collection. The [saved scores](results) let us test agreement with one AI editor using the same calculation. Personal keeper recall requires independent choices from the photographer.

## Reproduce the baseline offline

From the repository root, run these commands in the installed environment. They read the frozen reference and score tables. No models, images, downloads or API keys are needed.

```sh
uv run --frozen --offline python -m evals.triage.keepers
uv run --frozen --offline python -m evals.triage.keepers --review 30 --json
```

By default the reference is the AI editor’s top 12 Portfolio photos from the 60-photo DIV2K holdout. Changing `--review` changes the number of predictions inspected. Those same 12 photos remain the target. For a different experiment, set `--keepers` to an integer percentage or choose a different `--split` or `--criteria`. The criterion changes the reference and the library rankings. Curator always uses its one aesthetic order. On `stress`, the ranking covers the 24 intact originals. The [damage checks](README.md#damage-checks) evaluate the generated variants separately.

| Method | Hits in 18 picks | Misses | Recall | Precision | Photos needed to reach 90% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Estimates | 7/12 | 5 | 58.3% | 38.9% | 48/60 |
| Local AI | 7/12 | 5 | 58.3% | 38.9% | 40/60 |
| Unblended Qwen aesthetics | 7/12 | 5 | 58.3% | 38.9% | 40/60 |
| Curator | 7/12 | 5 | 58.3% | 38.9% | 28/60 |

Each method misses the target. With 12 keepers, reaching 90% requires at least 11 hits. The last column reports the first position in each ranked list where the eleventh keeper appears. The JSON form includes individual missed IDs.

Curator reached 11 hits earlier but recovered the same seven out of twelve by count at the agreed budget. Its rank correlation with the AI editor was 0.672 on the 60 originals. It preferred the intact Kodak original in all 24 damage pairs. These public references were available during development of Curator, so these results are regression checks. The [separate album benchmark](../selection/README.md) includes held-out human ratings.

To replay the Curator correlations and damage checks, run `uv run --frozen --offline python -m evals.triage.curator`. After [installing Curator](../../README.md#shortlist-a-folder) and preparing the [public images](README.md#reproduce-the-comparison), regenerate its three tables in a fresh directory.

```sh
uv run --frozen --offline --extra curator python -m evals.triage.curator \
  --data "$data" --results "$data/curator-tables"
```

## Evaluate a complete set of independent choices

Call [`evaluate_keepers`](../../photo_score/triage/keepers.py) with the distinct input IDs, the positive IDs from the photographer’s completed selection, and all successfully scored IDs in display order. Use content hashes for real photos. Exact copies count once. Include failed decodes in the input list. The report preserves those IDs under `unscored_ids`, and an unscored keeper counts as a miss.

The default review count rounds 30% down and stops at the last available ranked photo. An explicit `reviewed` count describes the actual prefix shown. A result over budget always fails, even with perfect recall. If the required number of hits exceeds the budget, the target is mathematically infeasible. A missing or empty reference cannot establish success. Keep partially labeled collections out of this check.
