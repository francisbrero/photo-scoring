# Do earlier choices transfer to a later shoot?

A [follow-up on four separate shoots](PROFILE.md) tested a model of exposure, people and appeal preferences. It tied the unpersonalized blend at 16 of 34 exact matches and hurt two of the three photographers.

This [diagnostic](history.py) uses a photographer’s earlier decisions to learn how much to trust five existing ratings. The app does not train on blind reviews. Our [earlier study](PERSONALIZATION.md) tested feedback within one album, and a [landscape pilot](../shoots/LANDSCAPES.md) transferred preferences using visual similarity. These tests use distinct projects separated in time.

## Method

Use one unmarked earlier shoot with known print selections. The initial ranking for the later shoot uses 75% Apple Vision and 25% Curator by rank. This is the reference.

- Use the within-shoot midranks of Apple Vision, Curator, Technical quality, Quick Standout and Quick Portfolio. Standardize each within its own shoot using the population standard deviation. Set constant columns to zero. Divide all five by √5.
- Fit [ridge regression with unit penalty](personalization.py) and a free intercept to the earlier keep/pass decisions only. Add 0.6 times the standardized prediction to the standardized reference on the later images. Break final ties by ascending content hash.
- Retain the original number of keeps and shuffle their assignments within the earlier shoot 999 times, using NumPy's default generator with seed 42. Do this separately for each photographer. Compare the observed hit count with the shuffled counts at the same later review budget. For two authors, add each of the first author’s 999 counts to each of the second author’s 999 counts.
- Each later shoot gets floor(30% × distinct exposures) review slots. Record the first position covering at least 90% of the submitted exposures. The command refuses overlapping input IDs and incomplete caches. It writes no training artifacts.

## Previously examined projects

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

## Two later projects

For an independent check, two photographers each had an eligible later project. The [plan](../../docs/plans/keeper-recall.md#can-an-earlier-shoot-teach-us-which-ratings-matter) and [implementation](history.py) were fixed at `026e643` and `114ff74`. We pinned the [unmarked inputs](../shoots/later-sheets.json) at `7afc6a0` and [all 2,008 full orders](../shoots/later-orders.json) at `fff1e4e`. An independent reviewer then released the [correspondence with the submissions](../shoots/later-picks.tsv). A second extraction and scoring run reproduced both order digests.

**Result.** History recovered one extra photograph at the fixed budget. It helped one photographer and hurt the other. The number of reviews required to reach 90% on each shoot rose from 209 to 218. Neither ranking passed on either shoot. We have kept this experiment out of the app.

| Ranking | Studio hits in 12 | Studio to 90% | Street hits in 60 | Street to 90% | Total hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 5/10 | 21 | 1/6 | 188 | 6/16 |
| Blend with earlier decisions | 4/10 | 33 | 3/6 | 185 | 7/16 |
| Apple Vision | 5/10 | 25 | 1/6 | 189 | 6/16 |
| Curator | 3/10 | 25 | 5/6 | 140 | 8/16 |
| Quick · Portfolio | 4/10 | 25 | 3/6 | 127 | 7/16 |

In the studio case, 837 controls did as well or better. In the street case, 133 did. Pairing every studio control with every street control gave a 95th percentile of nine hits. **465,036 of 998,001 pairs (46.6%)** matched or beat seven hits. These are combinations of the same two experiments. The number of independent photographers remains two.

### Which exposures count?

- **Laura Caldwell.** The [July project](NEIGHBORS.md) provided 7 choices among 56 photos. For [October’s studio lighting exercise](https://lauraslearninglog1.wordpress.com/2018/10/31/languages-of-light-photos/), all 43 [unedited exposures](https://lauraslearninglog1.wordpress.com/wp-content/uploads/2018/10/unedited-contact-sheet.pdf) were ranked. The [author estimated 40–45](https://lauraslearninglog1.wordpress.com/2018/10/31/languages-of-light-reflection/). All ten published images were identified from luminance and edge correspondence. One proof mark favored `f021`. The fourth submitted photograph matches `f020`, with signed gradient correlation 0.984 versus 0.773 on the unedited inputs. The published submission determines the answer.
- **Kevin Davis.** The [Malvern Hills project](../shoots/ASSIGNMENTS.md) provided 10 choices among 65 photos. The [next submission](https://learninglog780.wordpress.com/category/assignments/assignment-3/) used six photographs from a separate street session in Worcester. The photographer published the abandoned garden idea separately. The [street sheets](https://learninglog780.wordpress.com/wp-content/uploads/2018/05/dm-contact-sheets-7-18.pdf) contain 201 exposures across 219 camera numbers. Four prints match full frames. The second and sixth are crops of `f047` and `f194`. On the 608 × 404 inputs, approximate crop boxes (left, top, right, bottom) of (16, 57, 450, 346) and (90, 143, 443, 377) establish the matches. Ranking always used the full exposures.

All 244 later inputs were distinct and scored successfully. The earlier and later projects were checked for reused exposures. We used the entire published pools. We cannot verify that every shutter press appears. All inputs are contact sheet reproductions, including a losslessly encoded 256 × 171 street frame resized to the same grid as its neighbors. The published submissions reflect decisions for coursework. They cannot establish personal keeper recall. These projects are kept separate from the [16-shoot comparison](REPORT.md).

### Reproduce the comparison

Use native Apple Silicon on macOS with [Curator installed](../../README.md#run-a-vision-model-locally). Vision can change with system version or architecture. The original runs used macOS 26.7.3. Keep the downloaded sources outside this repository. Only preparation needs network access once dependencies and weights are available.

```sh
work="$(mktemp -d)"
for study in neighbors confirmation later; do
  uv run --frozen --extra curator python -m evals.shoots.projects "$work/$study" --study "$study"
done
test_history() {
  uv run --frozen --offline --extra curator python -m evals.selection.history \
    --past "$1/$2" --past-data "$work/$1" --future "later/$3" --future-data "$work/later" \
    --score "${@:4}"
}
test_history neighbors case-a caldwell --freeze
test_history confirmation davis davis --freeze
cat evals/shoots/later-orders.json
test_history neighbors case-a caldwell > "$work/studio.json"
test_history confirmation davis davis > "$work/street.json"
```

`--freeze` only reads the earlier answer key. Each digest covers the five rankings and all 999 controls, including every tail position. To reproduce the pooled comparison, multiply the frequencies of each combination of hits.

```sh
python3 - "$work/studio.json" "$work/street.json" <<'PY'
import json, sys
from collections import Counter
from pathlib import Path
pinned = json.loads(Path("evals/shoots/later-orders.json").read_text())
controls, observed = Counter({0: 1}), 0
for path in sys.argv[1:]:
    result = json.loads(Path(path).read_text())
    assert result["commitment"] == pinned[result["later"].split("/")[1]]
    observed += result["History"]["hits"]
    counts = Counter()
    for previous, n in controls.items():
        for hits, frequency in result["shuffled"]["histogram"].items():
            counts[previous + int(hits)] += n * frequency
    controls = counts
n = sum(controls.values())
print(observed, sum(c for hits, c in controls.items() if hits >= observed), n)
print("95th percentile", sorted(controls.elements())[95 * n // 100])
PY
```
