# Comparing a frame to its closest match

Photographers often make several attempts at one shot. We tested whether comparing each frame with its nearest visual match helps find the exact keepers. This [experiment](neighbors.py) uses the [fixed rule](../../docs/plans/keeper-recall.md#can-head-to-head-preferences-improve-the-shortlist) from `a6c93c9`. It leaves the scores and photographs in the app unchanged.

## Screening results

Each shoot has its own budget of floor(30% × size). The reference order is the app’s 75/25 Apple Vision + Curator blend. Each column counts exact hits or the minimum review count for 90%. Every frame received a rating. We selected the comparison rule after many experiments on the first four shoots, development albums, burst development data and marked frame pilot. We then applied it once to the other eight known shoots and the remaining albums and bursts. These are regression results.

| Shoot | Slots | Keepers | Reference | Comparison | Reference to 90% | Comparison to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bicycles | 45 | 9 | 6 | 7 | 102 | 130 |
| Pavement | 95 | 8 | 5 | 5 | 269 | 277 |
| Lully | 15 | 11 | 3 | 5 | 41 | 40 |
| Gallery | 71 | 14 | 6 | 8 | 199 | 219 |
| **First four** | **226** | **42** | **20** | **25** | **611** | **666** |
| At night | 37 | 8 | 2 | 2 | 114 | 117 |
| Six walks | 265 | 14 | 3 | 7 | 686 | 718 |
| Les Junies | 55 | 9 | 2 | 2 | 137 | 140 |
| River walk | 33 | 8 | 5 | 6 | 80 | 77 |
| Cottage | 45 | 10 | 8 | 7 | 58 | 82 |
| Local portraits | 38 | 8 | 4 | 5 | 123 | 127 |
| Remembered places | 20 | 8 | 3 | 3 | 57 | 60 |
| Malvern Hills | 19 | 10 | 3 | 3 | 47 | 49 |
| **Other eight** | **512** | **75** | **30** | **35** | **1,302** | **1,370** |

The comparison recovered 60 of 117 submissions across the twelve shoots. No individual project reached 90%. The combined prefix required for 90% on each project **increased** by 123 reviews. A small gain at one cutoff can hide the cost of pushing individual keepers much further down.

| Other check | Choices | Reference | Comparison |
| --- | ---: | ---: | ---: |
| Owner-rated development | 205 | 142 | 142 |
| Owner-rated second split | 143 | 92 | 92 |
| Marked contact sheet pilot | 10 | 2 | 4 |
| Crowd burst development | 60 | 16 | 21 |
| Crowd burst test | 152 | 52 | 54 |

Every owner album had a median nearest similarity at or below 0.91. With so few close matches, the rule leaves the order alone. Performance outside comparable collections remains unproven.

## Reproduce

Use the [shoot instructions](../shoots/README.md), [owner albums](README.md), [burst instructions](../bursts/README.md) or [pilot](../frames/README.md). Run Quick and Apple Vision + Curator for the entire collection first. The command below uses the offline ratings and generates [Apple Vision feature prints](https://developer.apple.com/documentation/vision/vngenerateimagefeatureprintrequest) for the unmarked candidates, stored only in the benchmark cache. We used macOS 26.7.3 on arm64, feature print revision 2 with scale fill, and the same Curator vectors and technical ratings as the app.

```sh
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study shoots --data "$shoots"
```

Choose `landscapes`, `assignments`, `confirmation`, `dev`, `holdout`, `burst-dev`, `bursts` or `frames` with the respective prepared directory to run the other checks. `--freeze` emits a digest of all complete orders before accessing any answer keys. All frames must have scores. No photo may be dropped to complete a run.
