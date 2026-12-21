# Which editor choices keep getting missed?

## Plan before combining the saved decisions · 21 December 2026

The [regular screen](ALTERNATIVES.md#how-to-check-a-candidate) tells us whether a single change warrants a new trial. It does not show whether any of the alternatives could have recovered a given missed choice. Count the choices that keep getting missed, then check whether the next experiments address them.

Take the frozen collection of 23 files listed below. Each contains anonymous decisions for all 142 development trips and uses the paired format from the [screen](validation_screen.py). Use the same two independent edits, and only the strongest five choices of each when checking five slots. Do not use any test results, private photos or additional votes for the main counts. Keep Amsterdam for evaluation only.

- For each named run reconstruct the proposed first five and, separately, the first thirty starting with the released fifteen. Verify the decision criteria, full album set, valid positions and preserved membership. Count each distinct whole-panel decision once at a given budget. Include the release. Where earlier explorations recorded only selected settings, restrict conclusions to those recorded.
- For each released miss, count how many of the 23 files contain at least one decision that recovers it. Count the misses on which the two original edits agree, counting each vote once. At thirty, repeat the count for the choices shared by all four editors on the 141 trips with two extra edits. The other editors do not change the official reference.
- Compare three ways of using hindsight. Pick a single recorded decision for each trip to maximize the sum of hits on both edits. Separately count how many edits and pairs of edits could meet nine with a favorable choice of run. Finally, combine the release and all alternatives without any budget and count the choices still absent. Report how many actual slots the union uses. This last number is an upper bound on what any rearrangement of this pool can find. No hindsight calculation or expanded pool can qualify as a shortlist.

The files under this directory have names ending in `-orders.json`, with the following prefixes.

```text
adapt budget completion contact contrast detail ensemble five language
marginal memory modulation nested pair pool preferences reasons
representatives story substitutes support vote vote-pilot
```

## Findings

**206 of 430 misses remained missing across the saved 30-photo shortlists.** These correspond to 187 distinct photographs. Nineteen were chosen by both original editors, of which six were also in both additional edits. Of the 206 missed choices, 49 were among an editor's strongest five.

None of the 230 saved pairs of comparisons qualified for a new trial. Picking a different run for each trip **with knowledge of both edits** would find at most 2,552 of 2,840 (89.86%), four below 90% in aggregate. For a separate, more lenient check, give priority to whether each edit passes. Even with hindsight, only 79 of 142 trips had any recorded 30-photo set that reached nine on both edits. These bounds apply to the stored decisions. Other rankings can select other frames.

| Choices measured on 142 trips | Strongest in five | Full edit in thirty |
| --- | ---: | ---: |
| Distinct decisions across all trips, including release | 223 | 202 |
| Possible matches on both original edits | 1,420 | 2,840 |
| Released | 657 | 2,410 |
| Best single recorded decision | 685 | 2,419 |
| Best per trip in hindsight | 815 | 2,552 |
| All photos ever selected, with no review limit | 901 | 2,634 |
| Reviews for that last comparison | 1,354 | 5,995 |
| Median reviews per trip for that comparison | 9 | 42 |
| Range of reviews per trip | 5–14 | 36–49 |

At 30, the release passes 155 of 284 edits. Choosing a different run per trip with hindsight can pass 204, or 208 if each editor gets their own run. Combining every option exceeds the review limit on **every trip**, yet still leaves 51 edits below nine. At five, 519 of 763 missed choices stay outside all the recorded first fives.

| Distinct missed photos | At five | Never seen at five | At thirty | Never seen at thirty |
| --- | ---: | ---: | ---: | ---: |
| In at least one original edit | 595 | 422 | 366 | 187 |
| In both original edits | 168 | 97 | 64 | 19 |
| In all four edits, excluding the pilot | 98 | 47 | 25 | 6 |

The [unanimous cases](SUPPORT.md#did-the-penalties-for-similar-frames-hide-the-unanimous-picks) give concrete examples. A separate check against the local, complete 100-frame rankings put the six persistent cases at positions 39, 45, 46, 50, 57 and 65. Of all 206 unrecovered choices, **200 ranked beyond 40**. Limiting challengers to the next ten frames after position 30 would exclude all 200.

The comparison uses exact choices and the two original edits throughout. It does not choose a run for deployment. Some files contain only the strongest variations of a previous study. The count of 230 covers saved entries, including repeated decisions, and does not count every parameter setting ever tested. In particular, the number of files that recover a choice is descriptive. These variations share training data, features and voting rules.

### Reproduce

Run `uv run --offline --frozen python -m evals.selection.miss_audit`. It checks every paired order, then reports the counts, exact pool sizes and distribution of missed votes by number of studies recovering them. An independent calculation with binary membership arrays and all 100 ranks reproduced the counts. The per-position breakdown above requires those local ranks.

## Follow-up plan before fitting · Can we learn to rescue a surprising choice?

Two hundred of the recurring misses ranked below 40. Train the original [album networks](TRAIN-COVERAGE.md#what-is-learned) to pay more attention to picks a first model underestimated, while still allowing any of the hundred frames to move. Keep all original labels and the 430 trips. Do not feed any information from the preceding miss audit into training. Continue to exclude Amsterdam as a fitting example, complete held folds, all test collections and personal photos.

Use the [nested inputs](NESTED.md#splits) for all estimates of how hard a choice is to predict. Use the alternative opening estimate for the strongest five, the nested combination of linear and network scores for ten, and the standardized average of the three networks’ third outputs for the thirty-photo votes. For each of these estimates fit one intercept and slope against the corresponding original training votes. As before, each training example's estimates come from a fit excluding its own fold and the evaluation fold. Only the outer training sample enters calibration.

Reproduce the original fit, then compare four variants, all with the same three seeds, 22 passes, input masks, task weights and optimizer as the release.

1. Give the network the calibrated log odds as a fixed offset. Start the bias for the learned correction at zero. Use ordinary logistic loss on the sum.
2. With the same offset, give weight 0.2 to each photograph inside the initial budget, 1.8 to each one outside it, and normalize to mean one per task. The budgets are five for the strongest choices and thirty for both remaining objectives. Weight the two outcomes equally for each photo.
3. With the same offset, give positives weight `w = min(4, sqrt(0.30 / p))` with a lower limit of one, where `p` is the first model's calibrated probability. Add `log(w)` to the log odds **only for computing training loss**. This adjustment keeps the population optimum at the original probability. Normalize the loss by mean expected weight on training inputs. Verify this property by differentiating examples at their known probabilities.
4. As a separate comparison, use the original network with no offset and a focal loss. Multiply each positive's logistic loss by the squared predicted probability of a negative, and vice versa. Apply this before averaging votes. Check derivatives of all four objectives against independent numerical calculations.

For each alternative use the sum of the correction and its offset, or the direct output for focal loss. Substitute the three standardized predictions at full weight and at half weight with the released networks. Keep the two existing linear scores, scene costs and [original decisions](ALTERNATIVES.md#how-to-check-a-candidate). Test the sequential and exhaustive openings without changing 30-photo membership. For coverage leave the released fifteen untouched. Count exact hits, gains, losses and the number of the 206 recurring misses recovered by each change. Keep the original references and denominators. No new test or app change without a qualifying result.

### What the changes recovered

**None of the eight rankings recovered any of the 206 recurring misses.** The closest one displaced 24 choices while recovering 17 other misses. It also lost five edits at nine and three trips that passed twice. No opening found any of the 519 recurring misses at five. We kept the released ranking.

At five the control is the [alternative opening](ALTERNATIVES.md) or an [exhaustive search](FIVE.md) of all five-frame subsets within the first thirty. The released ordering itself finds 657. Full refers to the new networks' share of the network term. Half gives the new and released networks equal weight. The two linear predictors are unchanged.

| Loss | Weight | Sequential five | Exhaustive five | In 30 | Found | Lost | Edits at nine | Trips twice |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | — | 678 | 684 | 2,410 | 0 | 0 | 155 | 53 |
| Offset | Full | 651 | 648 | 2,394 | 40 | 56 | 153 | 52 |
| Offset | Half | 656 | 655 | 2,398 | 23 | 35 | 150 | 52 |
| Outside budget | Full | 652 | 654 | 2,391 | 36 | 55 | 146 | 48 |
| Outside budget | Half | 667 | 670 | 2,387 | 11 | 34 | 143 | 49 |
| Rare positives | Full | 661 | 663 | 2,389 | 29 | 50 | 147 | 47 |
| Rare positives | Half | 663 | 667 | 2,403 | 17 | 24 | 150 | 50 |
| Focal | Full | 654 | 655 | 2,378 | 29 | 61 | 137 | 44 |
| Focal | Half | 657 | 668 | 2,388 | 17 | 39 | 144 | 46 |

Mean log loss for individual inclusion in the first ten also rose from 0.23958 to 0.24411, 0.24184, 0.24799 and 0.27115 respectively. This comparison uses each variant’s uncalibrated logits averaged across seeds. Focal loss in particular can change the probability scale. We checked the derivatives against finite differences, verified the nested estimates and training masks, and reproduced the 60 new and 15 original prediction sets with NumPy to within 0.000006. The original control fit reproduced the weights exactly.

Replay the sequential and coverage choices, including the combined gains and losses and each reference's exact matches.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/rescue-orders.json
```

## All frozen comparisons · 21 December 2026

The original 23-file comparison above remains reproducible. Including the 36 later files in the same format gives 680 experiments across 59 files, with 541 distinct sets of decisions at 30 including the control. This follow-up is descriptive. All models and choices were already fixed. A replay checks the [archived records](frozen.sha256) and compares identifiers. It never opens a photograph, calls an editor or runs inference.

```sh
uv run --offline --frozen python -m evals.selection.miss_audit --all-frozen
```

| Rule on the 142 development trips | Edits reaching nine out of 284 | Trips passing on both edits out of 142 |
| --- | ---: | ---: |
| Scene coverage | 155 | 53 |
| Choose a recorded shortlist separately for each trip after seeing both edits | 220 | 88 |
| Choose a different recorded shortlist for each edit after seeing it | 225 | — |
| Review the union of every shortlist, 39 to 53 frames per trip | 244 | 108 |

Each row with hindsight is an upper bound for that rule. Maximizing matches on both edits per trip gives 2,583/2,840. Maximizing the number of passing edits instead gives the 220 above. Neither decision is available before seeing the answers. The best **single** recorded method reached 2,419/2,840. Five [opening changes](RANK-FUSION.md) cleared the short-edit screen. None passed the screen for replacing photos in the 30.

Even with an independent choice of shortlist per edit, 59 edits could never reach nine. Taking every shortlist together would require 6,375 reviews (median 45 per trip), leaving 40 edits below nine. Of the 430 misses in Scene coverage, 181 votes on 164 distinct photos were absent from the entire union. Both original editors chose 17 of those photos. All four editors chose five. Choosing among existing whole shortlists alone cannot meet the per-trip goal.
