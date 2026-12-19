# Do varied travel edits recover more keepers?

**The short edits have fewer similar frames. Exact keeper recovery is still low.** On 16 comparison shoots, both methods recovered 10 of 149 photographer selections at a 5% budget. At 30%, Apple Vision found 57 and Travel highlights found 56. Neither reached 90% on any shoot. Use a short edit to browse, and keep the originals.

## What we measured

The first four [published shoots](../shoots/README.md) helped develop the method. With an undiminished penalty on scene similarity, the 30% shortlist recovered 14 of 42 photographer choices. Easing the penalty further down the ranking raised that to 21. Apple Vision alone recovered 19. These four shoots are development results.

We then held the rule fixed for 16 more shoots with 3,166 frames. The comparison covers [six assignments](../shoots/ASSIGNMENTS.md), [two landscape projects](../shoots/LANDSCAPES.md), and [two sets of four published projects](NEIGHBORS.md). These sets have been used for other research in the repository. We saved the full order digests for both methods before the evaluation step opened the reference keys. Both methods scored every exposure. We rounded the percentage down **within each shoot** and compared the ungrouped orders. No alternative frames were opened. These public crops have no camera timestamps, so this comparison tests the visual component. It does not measure a specific user's taste or the value of time information.

### Results across the 16 comparison shoots

| Budget | Method | Photos shown | Exact picks | Similar slots | Burst repeats |
| --- | --- | ---: | ---: | ---: | ---: |
| 5% | Apple Vision | 151 | 10 / 149 | 44 | 15 |
| 5% | Travel highlights | 151 | 10 / 149 | 0 | 0 |
| 10% | Apple Vision | 308 | 18 / 149 | 107 | 44 |
| 10% | Travel highlights | 308 | 26 / 149 | 8 | 2 |
| 20% | Apple Vision | 627 | 41 / 149 | 235 | 82 |
| 20% | Travel highlights | 627 | 45 / 149 | 99 | 23 |
| 30% | Apple Vision | 942 | 57 / 149 | 384 | 133 |
| 30% | Travel highlights | 942 | 56 / 149 | 279 | 91 |

- **Exact picks** count the precise exposures the photographers selected. A neighboring frame earns no credit.
- **Similar slots** count photos with a cosine similarity of at least 0.87 to any earlier photo in the same list. Each slot counts at most once. This diagnostic shares its visual features with the new ranking and can flag genuinely different photos.
- **Burst repeats** count all but the first shown member of each group from the separate [edge and tone detector](../../photo_score/triage/groups.py). Neither similarity diagnostic is human ground truth.

<details>
<summary>Exact hits for each shoot at 5% and 30%</summary>

The first four rows are the development set. The remaining 16 rows form the comparison above.

| Study / shoot | Frames | Picks | Slots at 5% | Apple | Travel | Slots at 30% | Apple | Travel |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| shoots / bicycles | 153 | 9 | 7 | 0 | 1 | 45 | 6 | 7 |
| shoots / pavement | 318 | 8 | 15 | 1 | 1 | 95 | 5 | 5 |
| shoots / lully | 52 | 11 | 2 | 0 | 0 | 15 | 3 | 3 |
| shoots / gallery | 237 | 14 | 11 | 1 | 0 | 71 | 5 | 6 |
| assignments / clarke | 184 | 9 | 9 | 1 | 0 | 55 | 2 | 1 |
| assignments / rainbird | 113 | 8 | 5 | 2 | 1 | 33 | 5 | 5 |
| assignments / wright | 152 | 10 | 7 | 1 | 1 | 45 | 7 | 5 |
| confirmation / cromie | 128 | 8 | 6 | 1 | 1 | 38 | 4 | 4 |
| confirmation / baskerville | 67 | 8 | 3 | 0 | 0 | 20 | 3 | 3 |
| confirmation / davis | 65 | 10 | 3 | 0 | 0 | 19 | 2 | 2 |
| neighbors / case-a | 56 | 7 | 2 | 0 | 1 | 16 | 3 | 3 |
| neighbors / case-b | 217 | 8 | 10 | 0 | 0 | 65 | 2 | 3 |
| neighbors / case-c | 109 | 9 | 5 | 2 | 2 | 32 | 4 | 4 |
| neighbors / case-e | 62 | 12 | 3 | 0 | 0 | 18 | 5 | 5 |
| landscapes / night | 126 | 8 | 6 | 0 | 0 | 37 | 2 | 2 |
| landscapes / walks | 885 | 14 | 44 | 0 | 0 | 265 | 3 | 5 |
| dense / trial-a | 261 | 7 | 13 | 1 | 2 | 78 | 5 | 5 |
| dense / trial-b | 389 | 7 | 19 | 0 | 0 | 116 | 1 | 1 |
| dense / trial-c | 155 | 12 | 7 | 0 | 0 | 46 | 3 | 2 |
| dense / trial-d | 197 | 12 | 9 | 2 | 2 | 59 | 6 | 6 |

</details>

## Ranking assumptions

[Travel highlights](../../photo_score/triage/highlights.py) starts with Apple's visual appeal rating. A prominent people label or a detected person adds up to five points. Repeated compositions on a day receive a small, capped boost on the assumption that returning to a subject can indicate interest. Each subsequent slot discounts already represented days, nearby moments and scenes similar to prior picks. The visual penalty eases after the opening 5% (at least two frames). Similar photos taken seconds apart remain strongly discounted. Undated files share a single bucket and have no within-day clock signal. The algorithm never consults filenames, keeper choices or the requested budget.

The app caches a feature print, a scalar people confidence and a camera clock value locally, separately from the aesthetic rating. It discards detection boxes. Only a direct match within 30 seconds and at least 0.87 similarity, or a match at 0.97 with a missing clock, gets an automatic alternative link. Opening a linked frame costs a review. Standard burst grouping can add more links. A tighter crop or a change in expression can still move a preferred frame far down the list.

## Reproduce

Use the native arm64 CLI environment on macOS 15+ with the locked dependencies. The recorded run used macOS 26.7.3. Preparation downloads the pinned public sources. The landscape extractor requires Poppler. Scoring and reporting run offline.

```sh
base="$(mktemp -d)"
py=./build/arm64-cli/bin/python
"$py" -m evals.shoots.prepare "$base/shoots"
"$py" -m evals.shoots.landscapes "$base/landscapes"
for study in assignments confirmation neighbors dense; do
  "$py" -m evals.shoots.projects "$base/$study" --study "$study"
done
for study in shoots dense assignments confirmation neighbors landscapes; do
  for method in apple-highlights apple; do
    "$py" -m evals.shoots --data "$base/$study" --study "$study" \
      --backend "$method" --freeze > "$base/$study-$method.json"
    shasum -a 256 "$base/$study-$method.json"
  done
done
"$py" -m evals.shoots.highlights --data "$base" --studies shoots
"$py" -m evals.shoots.highlights --data "$base" --studies assignments confirmation neighbors landscapes dense
```

<details>
<summary>SHA-256 of the Travel highlights order digests</summary>

```text
1190e99ed03b123f7a8b010e18be9e69c92f832c3208c9c79e2014958979ea1a  shoots-apple-highlights.json
b1cdce71040478e75c212f757ce842b4ffad5b142f14da9f984a883cbb5f1629  dense-apple-highlights.json
dfa0882c14d531a6feddbaf2d563681c90e1ad76c735bd6f5d67740cbd16489c  assignments-apple-highlights.json
0b0470f7caed2ce30f7487814d2e978739a0b7177a6dfc8f257cc327561730eb  confirmation-apple-highlights.json
706d29abeae29437b4d6af96c7bb4cee1f768ad32a1d06c48591ed264cca9aa0  neighbors-apple-highlights.json
694d76f42baf48b029254c2147729299ec4b35ce714b6b958b9fcc5cea7f1ca1  landscapes-apple-highlights.json
```

</details>
