# Do earlier choices transfer to a later shoot?

This [diagnostic](history.py) uses a photographer’s earlier decisions to learn how much to trust five existing ratings. The app does not train on blind reviews. Our [earlier study](PERSONALIZATION.md) tested feedback within one album, and a [landscape pilot](../shoots/LANDSCAPES.md) transferred preferences using visual similarity. These tests use distinct projects separated in time.

### Method

Use one unmarked earlier shoot with known print selections. The initial ranking for the later shoot uses 75% Apple Vision and 25% Curator by rank. This is the reference.

- Use the within-shoot midranks of Apple Vision, Curator, Technical quality, Quick Standout and Quick Portfolio. Standardize each within its own shoot using the population standard deviation. Set constant columns to zero. Divide all five by √5.
- Fit [ridge regression with unit penalty](personalization.py) and a free intercept to the earlier keep/pass decisions only. Add 0.6 times the standardized prediction to the standardized reference on the later images. Break final ties by ascending content hash.
- Retain the original number of keeps and shuffle their assignments within the earlier shoot 999 times, using NumPy's default generator with seed 42. Do this separately for each photographer. Compare the observed hit count with the shuffled counts at the same later review budget. For two authors, add each of the first author’s 999 counts to each of the second author’s 999 counts.
- Each later shoot gets floor(30% × distinct exposures) review slots. Record the first position covering at least 90% of the submitted exposures. The command refuses overlapping input IDs and incomplete caches. It writes no training artifacts.

### Previously examined projects

We chose this rule after trying multiple variants on these data and the seven owner development albums. The three extra hits came from a single project. The combined result tied the 95th percentile of the 998,001 pairs of shuffled histories. The outcomes are exploratory.

| Earlier → later | Slots | Choices | Reference | With history | Reference to 90% | With history to 90% | Shuffles at least as good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Bicycles → Pavement](../shoots/README.md) | 95 | 8 | 5 | 5 | 269 | 225 | 848/999 |
| [At night → Six walks](../shoots/LANDSCAPES.md) | 265 | 14 | 3 | 6 | 686 | 654 | 54/999 |

Prepare the two data directories following the source links in the table. On a supported Mac with [Curator installed](../../README.md#shortlist-a-folder), run from the repository root.

```sh
uv run --frozen --offline --extra curator python -m evals.selection.history \
  --past shoots/bicycles --past-data "$shoots" --future shoots/pavement --future-data "$shoots" --score
uv run --frozen --offline --extra curator python -m evals.selection.history \
  --past landscapes/night --past-data "$landscapes" --future landscapes/walks --future-data "$landscapes" --score
```

`--score` fills missing Quick, Vision and Curator reviews locally. Omit it to use complete saved ratings. The `--freeze` option emits a single SHA-256 digest covering all 1,004 full orders before opening the later answer file. The previously examined cases keep both answer sets in a common source file and cannot be considered blind.
