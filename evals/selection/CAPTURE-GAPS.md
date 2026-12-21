# Would knowing the gaps between shots help?

## Scope and input check · 21 December 2026

This is a diagnostic on metadata, separate from the photo-only comparison. A camera clock may help distinguish two attempts at one photograph from a return to the same subject hours later. The reference editor saw no timestamps. The app can [read an embedded capture time](../../photo_score/ingestion/metadata.py) when available, but we have no such times in the saved app records for these trips. This experiment uses the clocks in the original **public source metadata**. A gain here cannot establish app performance. Never substitute file modification time, the photograph's position on the sheet or a guess from its filename.

The archive already had source records for the [original 29 trips](EDITOR.md), [112 more](EDITOR-EXPANSION.md), [96 training trips](TRAIN-COVERAGE.md) and [192 further contributors](SCALE.md). Match source URLs and file hashes to all 42,900 numeric records. Retain only seconds from the first shot on each trip. No coordinates, calendar dates or time of day enter the model. The pilot has no source clock and retains its exact original ranking. Among 42,471 adjacent intervals there are 733 ties, 2,516 gaps of at most five seconds and a median interval of 179 seconds. Two trips have only minute precision. Keep simultaneous frames tied. Time differences describe the source records and need not be perfectly accurate camera readings.

## Plan before combining intervals with choices

Keep the five held-out regional splits, training votes and calibrated ten-choice estimates from [the earlier comparison](CROSS-VIEW.md). For training album B in a comparison holding out A, these estimates already excluded both groups. Use no test albums, new photos, new reviews or encoder calls.

1. For each frame compare all other frames on the trip with weights `exp(−|gap| / scale)` for scales 5, 120 and 3,600 seconds. Exclude the frame itself. Measure weighted counts before and after the frame, total support, and the strongest weight. Count a time tie half in each direction.
2. Test the clock measurements alone and with comparisons to the neighbors. Use the mean of the six saved visual cosines. Compare by time and also by time multiplied by `exp((similarity − 1) / 0.075)`. Measure visual agreement, the amount of competition, and differences from the expected choices. Include a negative control using a single fixed permutation of the clocks within each trip (generator PCG64, seed 20261221).
3. Center each column within a trip and scale by its standard deviation with a floor of 0.00001. Clip to five standard deviations. Fit corrections to the saved log odds with an intercept matching ten choices per trip and penalties 200 and 1,600. Convert the adjustments to the coverage scale using the held fold’s fitted positive slope. Apply all or half of the change, leaving the first 15 positions and both repetition costs intact. The specified comparison uses the full set of comparisons, actual gaps, penalty 1,600 and full change.
4. Save all 12 rankings before counting. Use the [same development screen](ALTERNATIVES.md#how-to-check-a-candidate), report results on the 288 training trips separately and check the [181 earlier misses](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026). Check invariance to clock origin and input order, and verify calculations from the saved intervals.

## Results

The scheduled comparison recovered 14 choices while displacing 22. Its two-count advantage over shuffled times on development reversed on the 288 additional trips, where it recovered 21 fewer. No tested use of the clock improved the development result. No previously unreachable choice entered a shortlist. Keep capture intervals out of the ranking.

| Variant | In 30 / 2,840 | Edits ≥9 / 284 | Both / 142 | Changed slots | Gained / lost | Other 288 / 5,760 |
|---|---:|---:|---:|---:|---:|---:|
| Current ranking | 2410 | 155 | 53 | 0 | 0 / 0 | 4879 |
| Real intervals and visual competition | 2402 | 150 | 48 | 111 | +14 / −22 | 4861 |
| Shuffled intervals and visual competition | 2400 | 147 | 47 | 106 | +17 / −27 | 4882 |
| Intervals only | 2403 | 151 | 50 | 36 | +1 / −8 | 4876 |
| Real intervals and visual competition, half change | 2409 | 152 | 51 | 58 | +9 / −10 | 4871 |

All rows shown use penalty 1,600 and the full change except where marked. With penalty 200 the real intervals reached 2,400, or 2,409 at half weight. The best shuffled result was also 2,409.

The [tests](../../tests/test_editor_capture_gaps.py) cover simultaneous frames, changes of time origin, permutation, valid inputs and keeping the folds separate. A second implementation checked all 4,118,400 entries in the held-out fields with a maximum absolute discrepancy below 0.00000024. It verified the gradients of the 30 fits and all 516,000 positions, including the unchanged pilot. The SHA-256 of the fixed ranking manifest was `78267c5f60cf83506af4adcd1310ac9c3ea90e7e1a46928a657c31b8101e9656`.
