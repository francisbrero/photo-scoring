# How far can changing a weight move the shortlist?

## Plan before combining the scores · 21 December 2026

A single-photo rating does not know which other pictures are in the folder. The travel editor also estimates which frames a reviewer would choose from this trip, then lowers the priority of views that repeat earlier choices. Quantify how much this distinction matters, and how much of the remaining gap one slider could plausibly close. **This is a hindsight bound.** No fitted weights, new reviews, image measurements, app changes or claims on the held-out test trips.

Use the same 142 development and 288 training trips, regional exclusions and exact first two reference edits. Start with the released [Scene coverage](COVERAGE.md) ranking and actual first 15. Use the existing estimates for each photo, the two repetition costs and the original order of the file hashes to break ties. Also count descending single-photo AestheticSigLIP ratings and unadjusted coverage scores across all 100 photos separately, without protecting the opening. The SigLIP rating is one of the model inputs. It is not the Apple Vision score or the slider in the library.

### Three separate questions for positions 16–30

For each remaining photo, write `S` for its saved coverage estimate and `C` for the current penalty. Update both parts of `C` after every choice as the [live ranking](../../photo_score/triage/coverage.py) does. In each comparison try every real `t` from zero to one, including endpoints and exact ties. Change one parameter at a time.

1. **Repetition.** Maximize `(1 − t) S − t C`. The middle reproduces the app. This includes every finite nonnegative multiplier on the two penalties taken together. At one, use the penalties alone as an extra extreme case.
2. **Learned estimates.** Write `D` for half of the relative network estimate minus half of the linear estimate, from the [checked numerical controls](EDIT-STAGES.md). Maximize `S + (2t − 1) D − C`. This changes their proportions while preserving the original production score at the midpoint, including small differences due to storage precision.
3. **Single-photo rating.** Maximize `(1 − t) S + t R − C` with `R` the saved SigLIP rating standardized within the album. Start from the app at zero. Keep the repetition costs unchanged.

Round each scalar `S`, `D`, `R` and the current total cost `C` to the nearest multiple of 10⁻⁸, rounding ties to even. Verify the app positions at the specified control point on every trip. Use exact integer comparisons and rational intersections thereafter. For each fixed prefix, find the whole interval on which each next frame wins. Split at every change, including isolated ties, and continue each surviving prefix independently to 30. Verify that every point is covered once. Check small synthetic cases by exhaustive enumeration. Lock the resulting intervals before counting choices.

### What can the bound tell us?

Compare the best **single** setting, a different best setting per trip and a different setting for each edit after seeing the answers. Maximize total hits, number of edits reaching nine and number of trips reaching nine on both edits separately. Include a further upper bound that chooses which of the three sliders to adjust for each trip or edit. Count how many of the 181 previously unreachable choices could enter at all. Count every exact match under the same 30-slot limit. Keep the 288 other trips separate. These are bounds only for the specified one-dimensional families and the stated numerical precision. They cannot establish that some other ranking is impossible.

## Results at 30

A shared setting gained at most five choices. Even picking which slider to adjust and how far separately on each trip, with the correct answers visible, tops out at **2,538 / 2,840 (89.37%)**. That is 18 choices short of 90% overall. At most 82 of 142 trips could reach nine on both edits. The trip and choice maxima can require different settings.

Without any protected opening, the first 30 by individual SigLIP rating found 1,267/2,840 (44.61%) and no edits reached nine. Sorting by the learned coverage estimate alone found 2,372 (83.52%) and 137 edits reached nine. Full triage found 2,410 (84.86%) and 155 reached nine. The coverage estimate already compares frames from the trip. The last difference also includes reserving the opening, so it cannot be attributed entirely to the repetition penalties.

| Variable | Best shared choice count | Best per trip | Edits ≥9 per trip | Trips passing twice | Best per edit | Edits ≥9 per edit |
|---|---:|---:|---:|---:|---:|---:|
| Current | 2410 | 2410 | 155 | 53 | 2410 | 155 |
| Repetition | 2415 | 2504 | 185 | 69 | 2525 | 187 |
| Learned estimates | 2412 | 2477 | 176 | 64 | 2483 | 176 |
| Single-photo rating | 2413 | 2474 | 184 | 68 | 2487 | 187 |
| Choose any one of these | 2415 | 2538 | 207 | 82 | 2567 | 210 |

No shared setting improved either the 155 or the 53. One setting reaching the largest total corresponds to `t ≈ 0.50565` for repetition, a penalty multiplier of about 1.023. A different setting per edit could clear 90% in aggregate, but it would give the same trip different shortlists after seeing the answers. Even this would leave 74 edits below nine.

Of the [181 misses outside the earlier pool](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026), 45 entered at some repetition setting, two at some mix of learned estimates and 37 at some mix with the individual rating. Altogether 72 were reachable. The full union would require 50 to 70 reviews per trip.

**Other 288 trips.** The app recovered 4,879/5,760. The best single setting in each family reached 4,886, 4,884 and 4,884 respectively. Choosing a family and setting for each trip with hindsight reaches at most 5,158 (89.55%). At most 169 trips can reach nine twice.

### Verification

The [interval calculation](weight_range.py) reproduced all 12,900 app positions in the first 30 at the three control settings. The scan found 68,814 repetition intervals, 25,391 intervals for the mix of learned estimates and 61,044 for the individual rating, including 373 single points. A separate integer calculation checked all 2,328,735 decisions against all remaining alternatives at both ends of each interval. For each affine difference that suffices to prove it throughout the interval, including verification of the tie break. Another calculation used a separate cell for each breakpoint and each gap between breakpoints to verify the shared maxima. The SHA-256 of the interval manifest locked before counting was `20f1cb81c0b3175224b9cbcea4c104ad32670656a8b3d9ac13a6d8bd493421f7`.

[Small exhaustive tests](../../tests/test_editor_weight_range.py) check all pairwise intersections under every possible prefix, equal scores, isolated winners and intersections closer than double precision can distinguish.

## Follow-up before changing the opening

Do any of the first fifteen take up slots needed by stronger candidates? Check every protected prefix length from 0 through 15 at the released repetition strength. For each, fill the rest of the 30 by the usual coverage estimate minus the two live penalties at each position. The first unprotected pick with an empty prefix has zero cost. Use the same numeric records and rounding. Count the choices displaced as well as recovered. Report the first five and ten as well as thirty. The specified alternative protects ten, keeping both shorter edits exactly the same.

At prefix lengths zero, five and ten, also sweep the entire repetition range as above. Reuse the earlier sweep for fifteen. Compare the best shared setting at each length with the more optimistic choice of any of these four lengths and a repetition setting per trip or per edit. Keep the 288 training trips separate. Report the shared upper bound at thirty even if the opening would get worse. Only a fixed rule with acceptable performance at the smaller budgets can pass the [development screen](ALTERNATIVES.md#how-to-check-a-candidate). Keep new rankings separate from all earlier decisions.

### Opening results

Protecting ten photos changed 31 of 4,260 review slots. Four new matches came in and eight were lost. The first edit stayed at 1,216, the repeat fell to 1,190. A further 64 slots changed on the 288 other training trips, with seven gains and eight losses. No shorter opening improved the thirty-photo result.

| Reserved | Strongest in 5 / 1,420 | In 10 / 2,840 | In 30 / 2,840 | Edits ≥9 | Both | Changed slots | Gained / lost |
|---|---:|---:|---:|---:|---:|---:|---:|
| None | 669 | 1434 | 2406 | 150 | 51 | 31 | +4 / −8 |
| 5 | 657 | 1431 | 2406 | 150 | 51 | 31 | +4 / −8 |
| 9 | 657 | 1442 | 2406 | 150 | 51 | 31 | +4 / −8 |
| 10 (specified) | 657 | 1419 | 2406 | 150 | 51 | 31 | +4 / −8 |
| 11 | 657 | 1419 | 2407 | 152 | 52 | 28 | +3 / −6 |
| 12 | 657 | 1419 | 2409 | 154 | 52 | 23 | +2 / −3 |
| 13 | 657 | 1419 | 2409 | 154 | 52 | 20 | +1 / −2 |
| 14 | 657 | 1419 | 2409 | 154 | 52 | 15 | +1 / −2 |
| 15 (current) | 657 | 1419 | 2410 | 155 | 53 | 0 | 0 / 0 |

All lengths from zero through ten produced 2,406 at thirty. Without a protected opening the first five improved over the Scene coverage baseline but fell short of [Five together](RANK-FUSION.md).

**With a freely chosen repetition weight**, protecting zero, five or ten reached at most 2,412 each with one shared setting, compared with 2,415 at fifteen. Even allowing any of these four lengths and any common penalty multiplier **on each trip separately** could recover at most 2,513/2,840. At most 190 edits could reach nine and at most 71 trips could do so twice. A different length and multiplier for every reference would still reach only 2,537 choices and at most 193 passing edits. On the other 288 trips the corresponding trip and edit ceilings were 5,102 and 5,147 of 5,760.

The three additional sweeps produced 347,411 intervals. The separate integer verifier checked every new interval plus all 6,880 fixed openings, covering 8,982,670 unprotected decisions. A separate count verified both the short budgets and the aggregate maxima. The SHA-256 of the new interval manifest was `171a741f5f47342b92b36dcb2a6a5adfef00ff6e755b25835f713bec2c7b770c`.
