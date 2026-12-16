# Two projects by one landscape photographer

José Souto published all the contact sheets for two assignments and an individually identifiable gallery for each. These bring one new photographer to the [first four cases](README.md). The [protocol](../../docs/plans/keeper-recall.md#second-photographer-check) was fixed at `e27962e`, before computing scores. The primary method recovered **five of 22** prints within 302 reviews. A uniform random order would average 6.54 at the same limits.

| Project | Published frames | Chosen | Slots | Required hits for 90% | Reference hits | Prefix for 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [At night](https://stoneintheway.wordpress.com/2022/01/23/assignment-one-final-selection/) | 126 | 8 | 37 | 8 | 2 | 114 |
| [Six walks](https://stoneintheway.wordpress.com/2022/04/16/assignment-two-final-selection-and-presentation-ideas/) | 885 | 14 | 265 | 13 | 3 | 686 |

The first assignment uses monochrome night photography. The second includes all 823 digital frames and 62 film frames. The photographer eventually decided to present a consistent medium. The model sees only the unmarked image pixels. It has no information about that editorial decision. Final prints are a demanding proxy for the many shots someone might keep.

## Verifying the picks

[landscape-sources.json](landscape-sources.json) fixes the three PDFs and 22 gallery previews by size and SHA-256. The preparation step extracts native image objects with Poppler, applies the published orientations, then stores identically encoded RGB PNGs under content hashes. All 1,011 inputs are distinct. Captions, ordinal numbers, gallery files, timestamps and page context never reach the ranking process.

For each gallery preview require exactly one matching exposure independently at 48 × 32, 144 × 96 and 320 × 210 pixels. Use Lanczos resampling and the grayscale value of the absolute RGB difference. At least 97% of pixels must be below 12, 24 and 30 respectively on a 0–255 scale. Require the same match at all three sizes. A repeated or ambiguous match rejects the project. This identifies the exposure in the published sheets. We cannot verify camera-original byte equality.

## Experimental results

The two **Standout** rankings each recovered nine exact selections at the fixed 37 and 265 slots. They agreed on 197 photos including seven keepers. Each found two keepers the other missed. Reviewing both would have cost 407 reviews for 11 of 22 choices. Grouping helped Curator find ten keepers but increased the number of photos needed to find 90%. No ranking met the goal on either project.

The last two columns repeat the test with **Show one per burst first**. Each “To 90%” value adds the two shortest prefixes needed to find at least eight and thirteen choices respectively. The additional Qwen and grouping results are retrospective. All 1,011 local Qwen reviews completed.

| Offline ranking | Night /8 | Walks /14 | Hits /22 | To 90% | Grouped hits | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 2 | 3 | 5 | 800 | 6 | 632 |
| Apple Vision | 2 | 3 | 5 | 886 | 5 | 696 |
| Curator | 4 | 3 | 7 | 705 | 10 | 808 |
| Qwen · Portfolio | 2 | 3 | 5 | 869 | 6 | 876 |
| Qwen · Standout | 3 | 6 | 9 | 891 | 8 | 912 |
| Quick · Portfolio | 2 | 3 | 5 | 834 | 6 | 889 |
| Quick · Standout | 4 | 5 | 9 | 824 | 10 | 935 |
| Technical quality | 2 | 1 | 3 | 830 | 5 | 661 |

### Transfer and alternate views

- The reference combines ranks with 75% Apple Vision and 25% Curator. Equal ranks across native Vision, mirrored Vision and Curator also recovered 2/8 and 3/14. Its required prefixes fell to 112 and 627. The reflected control recovered 2/8 and 3/14, requiring 112 and 685. None of the three reached the goal.
- Equal ranks across the three views had previously found 24/42 on the four known shoots, up from 20/42. It found 94/143 on the remaining owner-rated albums, up from 92, and 51/152 on the test bursts, down from 52. This failed two conditions for promotion.
- Reusing the earlier eight keep decisions through [binary ridge regression](../selection/PERSONALIZATION.md) changed the result for Six walks from 3/14 to 5/14 and increased the required reviews from 686 to 689. The 999 shuffled controls averaged 3.11 hits. **175** recovered at least five, so the real history tied the 95th percentile. We cannot rely on this improvement.

These summary counts describe two collections with different briefs and small final galleries. We now treat them as regression data. No gallery was used for training or ranking in the native or mirrored comparisons.

## Reproduce

Use the [local Curator setup](../../README.md#shortlist-a-folder), an Apple silicon Mac with macOS 15+ and Poppler’s `pdfimages` on PATH. The verified preparation used Poppler 26.03.0 and Pillow 12.0.0. Byte checks reject a changed source or different pixel conversion. Preparation downloads about 52 MB to the temporary directory. No redistribution grant was verified. Keep all source files, images, local IDs and caches outside version control.

```sh
landscapes="$(mktemp -d)"
uv run --frozen python -m evals.shoots.landscapes "$landscapes"
uv run --frozen --offline python -m evals.shoots.landscapes "$landscapes" --offline
uv run --frozen --offline --extra curator python -m evals.shoots \
  --data "$landscapes" --landscapes --backend apple-curator
uv run --frozen --offline --extra curator python -m evals.shoots.transfer \
  --data "$landscapes" --study landscapes
```

The other comparison flags are listed in the [shoot instructions](README.md#reproduce). To check the view experiment on the other sets, use their individual roots with `--study dev`, `--study holdout`, `--study shoots` or `--study bursts` after caching the two initial models.
