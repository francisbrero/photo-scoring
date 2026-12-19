# Selecting one frame from a similar sequence

This is a stress test of [exact selection](../../docs/plans/keeper-recall.md). People compared pairs from the same series. The [data notes](SOURCES.md) cover the provenance, research-only handling, split selection, checksums and download process. The crowd selected the best frame in **every** series. A photographer could reject an entire series or keep multiple exposures.

## Evaluation protocol

The [separate grouping test](GROUPING.md) checks whether the app links related frames without mixing different series. It gives all photos the same synthetic camera time. The selection tests below retain the original prepared files with no added times.

Pool all unmarked images within a split and rank them **once** in the application’s normal order. Break ties in ascending opaque filename order. The scorer sees neither known groups nor any preference. Verify the input set before scoring. Open the independently checksummed answers only after ranking. Count unscored frames against every applicable denominator.

| Split | Frames | Series | Pairs | Strict review slots | Hits needed for 90% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 195 | 60 | 226 | 58 | 54 |
| Test | 494 | 152 | 573 | 148 | 137 |

1. The primary metric counts exact rank-one frames in the first 30% of the pooled list, with the budget rounded down. Also report how many scenes are represented in that prefix. One series can consume multiple places. Picking the right scene earns no credit without the preferred frame.
2. For each series, take the earliest occurrence in the **full** order. Report how often that frame matches the crowd winner, giving one vote to each series. Also compute [length-weighted best accuracy](https://github.com/yzc-ippl/FG-IAA/blob/7ca11ef980237ad2bba4cffd78c6512834681b8f/FGAesQ_Inference/evaluate_fgaesthetics.py#L241-L269), which gives a series with four frames four votes. A completely unscored series is a miss. These are diagnostics and may use frames beyond the review budget.
3. Count all pairs within each series that occur in the preferred order. A pair with either frame missing earns no credit. A uniform random permutation gets half the pairs right on average, with about 30% expected pooled recall.

## Test results

The strongest single-image rating at choosing between retakes was Curator. It put the winner first in **77 of 152 series** but found only **53 of 152** in the pooled 148-photo budget. Its shortlist covered only 62 scenes. Even replacing each represented scene's highest-rated photo with the true winner could add at most nine hits without changing which scenes receive review slots.

All eight product rankings scored all 494 frames. A random order would recover 45.5 winners in budget and place 47.6 first within their series on average. “To 90%” is the first position with 137 hits. The last column repeats the primary metric with the optional **Show one per burst first** setting. These groups are inferred from the images.

| Ranking | Hits in budget | Scenes seen | First in series | Length weighted | Pairs correct / 573 | To 90% | Hits with grouping |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Quick · Portfolio | 52 | 68 | 51 | 32.8% | 337 | 431 | 51 |
| Quick · Standout | 47 | 71 | 53 | 33.4% | 329 | 423 | 48 |
| Technical quality | 45 | 65 | 52 | 33.8% | 334 | 427 | 45 |
| Qwen · Portfolio | 50 | 73 | 59 | 37.9% | 336 | 426 | 51 |
| Qwen · Standout | 51 | 75 | 59 | 37.4% | 323 | 433 | 52 |
| Curator | 53 | 62 | 77 | 50.2% | 392 | 423 | 55 |
| Apple Vision | 48 | 66 | 63 | 41.5% | 337 | 407 | 49 |
| Apple Vision + Curator | 52 | 67 | 68 | 44.9% | 360 | 407 | 52 |

The [variety experiment](../selection/variety.py) covered 88 scenes instead of the blend's 67 but found only one more winner, 53. Qwen's three aesthetic judgments [without the pixel estimates](../selection/qwen.py) found 47 winners. The [nearest-neighbor experiment](../selection/NEIGHBORS.md) recovered 54. These are exploratory checks. No approach came close to 137 exact hits. The [public report](../selection/REPORT.md) lets you compare the product rankings at other budgets.

## Reproduce

After [preparing the development and test directories](SOURCES.md#preparation), run from the repository root using a matching working directory variable.

```sh
uv run --frozen --offline python -m evals.bursts --data "$WORK/dev" --split dev --backend quick
uv run --frozen --offline python -m evals.bursts --data "$WORK/test" --split test --backend quick
```

Use `--criteria standout` for the visual-only variant and `--group-similar` for the near-duplicate pass. Substitute `--backend apple` on macOS 15+ or [install a local model](../../README.md#shortlist-a-folder). Choose `--extra curator` with `uv run` for `--backend curator` and `--backend apple-curator`, or `--extra local` for `--backend local`. The cache stays in each evaluation directory. An incomplete frame set or a changed answer key fails the check.
