# Do varied travel edits recover more keepers?

**The short edits have fewer similar frames. Exact keeper recovery is still low.** On 16 comparison shoots, both methods recovered 10 of 149 photographer selections at a 5% budget. At 30%, both recovered 57. Getting to 90% on each shoot would have required 2,537 reviews in total with either method, against a budget of 942. Neither reached 90% on any shoot. Use a short edit to browse, and keep the originals.

## What we measured

On the first four [development shoots](../shoots/README.md), keeping a strong penalty on scene similarity throughout the ranking recovered 14 of 42 photographer choices at 30%. The [0.5.2 rule](https://github.com/francisbrero/photo-scoring/blob/cd2d7e4/evals/selection/HIGHLIGHTS.md) eased the scene penalty and recovered 21. Version 0.5.3 also reduces the effect of capture time, repeated subjects and people after the opening 5%. It recovered 20 of 42 here. Apple Vision alone recovered 19.

We replayed both versions on 16 further shoots with 3,166 frames. This is a regression check on known data. The comparison covers [six assignments](../shoots/ASSIGNMENTS.md), [two landscape projects](../shoots/LANDSCAPES.md), and [two sets of four published projects](NEIGHBORS.md). These sets have been used for other research in the repository. The ranking function receives only the cached measurements. The audit computes full orders for each study before loading its reference keys. Both methods scored every exposure. We rounded the percentage down **within each shoot** and compared the ungrouped orders. No alternative frames were opened. These public crops have no camera timestamps, so this comparison tests the visual component. It does not measure a specific user's taste or the value of time information.

### Results across the 16 comparison shoots

| Budget | Method | Photos shown | Exact picks | Similar slots | Burst repeats |
| --- | --- | ---: | ---: | ---: | ---: |
| 5% | Apple Vision | 151 | 10 / 149 | 44 | 15 |
| 5% | Travel highlights | 151 | 10 / 149 | 0 | 0 |
| 10% | Apple Vision | 308 | 18 / 149 | 107 | 44 |
| 10% | Travel highlights | 308 | 25 / 149 | 37 | 7 |
| 20% | Apple Vision | 627 | 41 / 149 | 235 | 82 |
| 20% | Travel highlights | 627 | 40 / 149 | 211 | 76 |
| 30% | Apple Vision | 942 | 57 / 149 | 384 | 133 |
| 30% | Travel highlights | 942 | 57 / 149 | 377 | 133 |

- **Exact picks** count the precise exposures the photographers selected. A neighboring frame earns no credit.
- **Similar slots** count photos with a cosine similarity of at least 0.87 to any earlier photo in the same list. Each slot counts at most once. This diagnostic shares its visual features with the new ranking and can flag genuinely different photos.
- **Burst repeats** count all but the first shown member of each group from the separate [edge and tone detector](../../photo_score/triage/groups.py). Neither similarity diagnostic is human ground truth.

### What changed after the first 5%

The first 5% stayed identical to 0.5.2 in all 36 replayed collections. At 10%, 20% and 30%, the older method found 26, 45 and 56 exact picks on the 16 comparison shoots. The new method found 25, 40 and 57. At 30% it lets more retakes return, with 133 burst repeats compared with 91. It offers the most variety at small budgets. Neither version consistently improves keeper recall.

We separately replayed the [two later projects](HISTORY.md) and [owner ratings](README.md). At 30%, Travel highlights now matches the Apple Vision hit count on both later projects combined (6/16), seven development albums (134/205) and seven other albums (88/143). The previous rule recovered 5, 130 and 84 respectively. The owner albums use five-star ratings as a proxy for keeper choices. None of these 16 additional collections reached 90%.

<details>
<summary>Exact hits for each shoot at 5% and 30%</summary>

The first four rows are the development set. The remaining 16 rows form the comparison above.

| Study / shoot | Frames | Picks | Slots at 5% | Apple | Travel | Slots at 30% | Apple | Travel | Reviews to 90% Apple | Reviews to 90% Travel |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| shoots / bicycles | 153 | 9 | 7 | 0 | 1 | 45 | 6 | 7 | 83 | 83 |
| shoots / pavement | 318 | 8 | 15 | 1 | 1 | 95 | 5 | 5 | 280 | 280 |
| shoots / lully | 52 | 11 | 2 | 0 | 0 | 15 | 3 | 3 | 43 | 43 |
| shoots / gallery | 237 | 14 | 11 | 1 | 0 | 71 | 5 | 5 | 197 | 197 |
| assignments / clarke | 184 | 9 | 9 | 1 | 0 | 55 | 2 | 2 | 148 | 148 |
| assignments / rainbird | 113 | 8 | 5 | 2 | 1 | 33 | 5 | 5 | 76 | 76 |
| assignments / wright | 152 | 10 | 7 | 1 | 1 | 45 | 7 | 7 | 64 | 64 |
| confirmation / cromie | 128 | 8 | 6 | 1 | 1 | 38 | 4 | 4 | 125 | 125 |
| confirmation / baskerville | 67 | 8 | 3 | 0 | 0 | 20 | 3 | 3 | 59 | 59 |
| confirmation / davis | 65 | 10 | 3 | 0 | 0 | 19 | 2 | 2 | 55 | 55 |
| neighbors / case-a | 56 | 7 | 2 | 0 | 1 | 16 | 3 | 3 | 48 | 48 |
| neighbors / case-b | 217 | 8 | 10 | 0 | 0 | 65 | 2 | 2 | 162 | 162 |
| neighbors / case-c | 109 | 9 | 5 | 2 | 2 | 32 | 4 | 4 | 106 | 106 |
| neighbors / case-e | 62 | 12 | 3 | 0 | 0 | 18 | 5 | 5 | 51 | 51 |
| landscapes / night | 126 | 8 | 6 | 0 | 0 | 37 | 2 | 2 | 111 | 111 |
| landscapes / walks | 885 | 14 | 44 | 0 | 0 | 265 | 3 | 3 | 775 | 775 |
| dense / trial-a | 261 | 7 | 13 | 1 | 2 | 78 | 5 | 5 | 193 | 193 |
| dense / trial-b | 389 | 7 | 19 | 0 | 0 | 116 | 1 | 1 | 337 | 337 |
| dense / trial-c | 155 | 12 | 7 | 0 | 0 | 46 | 3 | 3 | 117 | 117 |
| dense / trial-d | 197 | 12 | 9 | 2 | 2 | 59 | 6 | 6 | 110 | 110 |

</details>

## Ranking assumptions

[Travel highlights](../../photo_score/triage/highlights.py) starts with Apple's visual appeal rating. A prominent people label or a detected person adds up to five points. Repeated compositions on a day receive a small, capped boost on the assumption that returning to a subject can indicate interest. Each subsequent slot discounts already represented days, nearby moments and scenes similar to prior picks. The first 5% (at least two frames) gets the full adjustment. After that, the overall adjustment is multiplied by the square of the opening size divided by the current one-based rank. A visual match without a nearby capture time fades faster still. Undated files share a single bucket and have no within-day clock signal. The algorithm never consults filenames, keeper choices or the requested budget.

The app caches a feature print, a scalar people confidence and a camera clock value locally, separately from the aesthetic rating. It discards detection boxes. Only a direct match within 30 seconds and at least 0.87 similarity, or a match at 0.97 with a missing clock, gets an automatic alternative link. Opening a linked frame costs a review. Standard burst grouping can add more links. A tighter crop or a change in expression can still move a preferred frame far down the list.

## Reproduce

Use the native arm64 CLI environment on macOS 15+ with the locked dependencies. The recorded run used macOS 26.7.3. Preparation downloads the pinned public sources. The landscape extractor requires Poppler. Scoring and reporting run offline.

```sh
base="$(mktemp -d)"
py=./build/arm64-cli/bin/python
"$py" -m evals.shoots.prepare "$base/shoots"
"$py" -m evals.shoots.landscapes "$base/landscapes"
for study in assignments confirmation neighbors dense later; do
  "$py" -m evals.shoots.projects "$base/$study" --study "$study"
done
for study in shoots dense assignments confirmation neighbors landscapes later; do
  for method in apple-highlights apple; do
    "$py" -m evals.shoots --data "$base/$study" --study "$study" \
      --backend "$method" --freeze > "$base/$study-$method.json"
    shasum -a 256 "$base/$study-$method.json"
  done
done
"$py" -m evals.shoots.highlights --data "$base" --studies shoots
"$py" -m evals.shoots.highlights --data "$base" --studies assignments confirmation neighbors landscapes dense
"$py" -m evals.shoots.highlights --data "$base" --studies later
```

For the owner replay, follow [the album preparation steps](README.md) with `$base/realcur` as the data directory. Run `evals.shoots` with `--backend apple-highlights --freeze` on that directory separately for `--study dev` and `--study holdout`. Then run `evals.shoots.highlights --data "$base" --studies holdout` or substitute `dev`.

<details>
<summary>SHA-256 of the Travel highlights order digests</summary>

```text
e5770f4908d62d6683dd4a0e2517c7f3465e19ef3d30544abfeea965a775db2c  shoots-apple-highlights.json
9979e30f3b188e4aef006c01fd354b66b69edea7236589ae555195235aded451  dense-apple-highlights.json
98079069a82b3e1053a90d3c80634599c6018f48ade153003f61405f5d9160c1  assignments-apple-highlights.json
ce3e8f412a0f4ce5e203c8ab4e65dfdf90b830fbbc002f57d1d4a431df9a47ed  confirmation-apple-highlights.json
a8dce94482f481bad9ad88a229b3253cee7aa7fbbac5b2b4a4620e59ebaa33cf  neighbors-apple-highlights.json
47a1d16f6f22367ef732b863309fd0e1e1faf47042d7d6eed2693ecd6efb61da  landscapes-apple-highlights.json
2dedaf03fe45529e9d2ae6dcce16ec505a4c5db24eb73b58d62cdb010963f9aa  later-apple-highlights.json
```

</details>
