# Selecting one frame from a similar sequence

This is a stress test of [exact selection](../../docs/plans/keeper-recall.md). People compared pairs from the same series. The [data notes](SOURCES.md) cover the provenance, research-only handling, split selection, checksums and download process. The crowd selected the best frame in **every** series. A photographer could reject an entire series or keep multiple exposures.

## Evaluation protocol

Pool all unmarked images within a split and rank them **once** in the application’s normal order. Break ties in ascending opaque filename order. The scorer sees neither known groups nor any preference. Verify the input set before scoring. Open the independently checksummed answers only after ranking. Count unscored frames against every applicable denominator.

| Split | Frames | Series | Pairs | Strict review slots | Hits needed for 90% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 195 | 60 | 226 | 58 | 54 |
| Test | 494 | 152 | 573 | 148 | 137 |

1. The primary metric counts exact rank-one frames in the first 30% of the pooled list, with the budget rounded down. Also report how many scenes are represented in that prefix. One series can consume multiple places. Picking the right scene earns no credit without the preferred frame.
2. For each series, take the earliest occurrence in the **full** order. Report how often that frame matches the crowd winner, giving one vote to each series. Also compute [length-weighted best accuracy](https://github.com/yzc-ippl/FG-IAA/blob/7ca11ef980237ad2bba4cffd78c6512834681b8f/FGAesQ_Inference/evaluate_fgaesthetics.py#L241-L269), which gives a series with four frames four votes. A completely unscored series is a miss. These are diagnostics and may use frames beyond the review budget.
3. Count all pairs within each series that occur in the preferred order. A pair with either frame missing earns no credit. A uniform random permutation gets half the pairs right on average, with about 30% expected pooled recall.

## Reproduce

After [preparing the development and test directories](SOURCES.md#preparation), run from the repository root using a matching working directory variable.

```sh
uv run --frozen --offline python -m evals.bursts --data "$WORK/dev" --split dev --backend quick
uv run --frozen --offline python -m evals.bursts --data "$WORK/test" --split test --backend quick
```

Use `--criteria standout` for the visual-only variant and `--group-similar` for the near-duplicate pass. Substitute `--backend apple` on macOS 15+ or [install a local model](../../README.md#shortlist-a-folder). Choose `--extra curator` with `uv run` for `--backend curator` and `--backend apple-curator`, or `--extra local` for `--backend local`. The cache stays in each evaluation directory. An incomplete frame set or a changed answer key fails the check.
