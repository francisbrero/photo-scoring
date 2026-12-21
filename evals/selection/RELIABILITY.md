# How stable is an AI reference edit?

## Plan before collecting the new answers · 20 December 2026

The [replay on 53 trips](VISUAL.md#results-across-three-edits-of-each-trip) found that changing the AI editor changes the measured recall even if the app shows the same photos. One of the repeat editors saw the photographs in a different order. This development study holds the display order fixed.

1. Choose 16 of the [112 expansion development albums](EDITOR-EXPANSION.md) by sorting their keys on the SHA-256 digest of `repeatability-v1/` followed by the key. Use the first 16. The keys, in order, are x008, x052, x051, x084, x005, x018, x070, x098, x072, x094, x020, x044, x101, x026, x032 and x107. All belong to separate regions. Do not select by content, agreement or rankings.
2. Collect twelve new independent AI edits per album in fresh contexts. Each editor sees the same 100 photographs on two numbered sheets in file hash order. Keep the [original brief](EDITOR.md#protocol-fixed-before-reviewing-photos) and choose ten, strongest five first. Hide scores, prior choices, identities, dates and locations. Lock all ten before requesting twenty more choices. Keep those later choices separate.
3. For each of the 16 albums, compare every new ten-photo edit with every other new edit. Count exact overlap at five and ten. Count full recall and the fraction reaching nine against the other editor’s thirty. Repeat both comparisons against the original first ten. The original answers remain fixed. The new ballots do not enter any model fit.
4. Calculate the highest possible pooled agreement in 30 slots, given all twelve new edits in advance. Count the minimum slots needed to cover at least nine of every edit simultaneously on each trip. This calculation has access to the answers. It measures the compatibility of the responses and cannot be used to claim prospective performance.
5. Compare the existing 0.6.3 development predictions, made with each album’s entire fold withheld, against these new answers. Also check how often the top 30 photos ranked by votes from the other eleven editors recover the left-out editor’s choices. Count one vote per top-ten pick. Break ties with the app order. Check that rule against the original first edit using all twelve new votes. These votes require seeing the entire album and are for diagnosis only.
6. Treat whole trips as the units of comparison. The many pairings share photos and answers. Keep this study separate from the [release criteria](../../docs/plans/keeper-recall.md#what-remains-after-063). The goal remains nine of ten exact frames in the first 30 photos on each new trip.

## Results on 16 development trips

**At the same size, two independent edits shared 6.98 of ten photographs on average. With 30 slots, one recovered 92.95% of the other’s picks. The app recovered 79.38%.** The first result puts a ten-against-ten comparison in context. The second shows why a budget of 30 is worth pursuing. The per-trip goal remains harder. Even another independent edit reached nine in only 84.33% of comparisons.

We used fresh contexts of the same AI assistant. All saw the same images and brief. Each new edit provided ten locked choices, then twenty alternatives. Comparisons among new edits examine both directions of every pair. The first ten serve as the reference and the other edit supplies the shortlist. At five slots the reference contains only the five strongest choices.

| Reference | Shortlist | Strongest in 5 | In 10 | In 30 | Edits with 9+ |
| --- | --- | ---: | ---: | ---: | ---: |
| Each new edit | Another new edit | 7,234/10,560 | 14,748/21,120 | 19,632/21,120 | 1,781/2,112 |
| Each new edit | App | 344/960 | 845/1,920 | 1,524/1,920 | 69/192 |
| Each new edit | Other eleven votes | 626/960 | 1,460/1,920 | 1,875/1,920 | 185/192 |
| Original | Each new edit | 620/960 | 1,343/1,920 | 1,778/1,920 | 158/192 |
| Original | App | 31/80 | 73/160 | 125/160 | 6/16 |
| Original | All twelve votes | 51/80 | 120/160 | 158/160 | 15/16 |

The app row uses the released ranking recipe trained separately with each trip’s fold withheld. The average fresh edit beat that ranking on all 16 albums. The gap was 13.58 percentage points. A paired bootstrap resampling whole albums 20,000 times with seed 20261220 gave a 95% interval of 9.91–17.75 points. The 2,112 comparisons share the same 16 albums. They cannot establish generalization to new albums or photographers.

Voting shows how repeatable the choices could be with extra editors. A vote counts only when the editor chose the photo in the first ten. The person or model being predicted contributes no votes. Break ties with the app’s withheld ranking. The other eleven recovered 97.66% of the left-out choices. That requires eleven entire album reviews and is a diagnostic only. The offline app receives no votes.

### Can one shortlist satisfy all twelve edits?

Yes on this sample, given the answers in advance. On every trip the union of the twelve ten-photo edits fit in 30 slots. The smallest possible shortlist that could meet nine for all twelve simultaneously took between 12 and 19 photos. We computed the minimum by integer programming and checked it independently by finding the largest set of photos we could omit without omitting two choices from any edit.

Across the 1,600 photos, twelve editors unanimously chose 54 frames. The app found 47 in 30 slots per trip. It showed 236 of the 336 distinct photos anyone picked, leaving 244 of its 480 slots for photos outside the twelve top tens. Those photos can still be good alternatives. This measurement counts only exact matches.

| Trip | Distinct picks | Minimum slots for 9 each | App hits /120 | App passes /12 | Other eleven hits /120 | Other eleven passes /12 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| x008 | 18 | 13 | 93 | 2 | 119 | 12 |
| x052 | 25 | 19 | 90 | 1 | 116 | 11 |
| x051 | 20 | 14 | 105 | 9 | 119 | 12 |
| x084 | 18 | 12 | 115 | 12 | 119 | 12 |
| x005 | 21 | 16 | 87 | 1 | 118 | 12 |
| x018 | 20 | 15 | 103 | 6 | 117 | 11 |
| x070 | 20 | 13 | 106 | 10 | 118 | 12 |
| x098 | 25 | 19 | 97 | 2 | 114 | 10 |
| x072 | 20 | 15 | 99 | 6 | 117 | 12 |
| x094 | 21 | 14 | 91 | 1 | 115 | 12 |
| x020 | 23 | 17 | 74 | 0 | 117 | 12 |
| x044 | 22 | 17 | 102 | 6 | 117 | 11 |
| x101 | 16 | 13 | 111 | 12 | 120 | 12 |
| x026 | 23 | 17 | 88 | 1 | 116 | 11 |
| x032 | 23 | 16 | 75 | 0 | 115 | 11 |
| x107 | 21 | 14 | 88 | 0 | 118 | 12 |

### Do new shortlists hold up across editors?

We replayed the [changes to slots 16–30](CONTEXT.md) against all twelve locked edits on each of the same sixteen trips. None of the twelve edits entered a fit. The app here uses the earlier withheld rankings. We verified that the first thirty photos were the same set as in the study of replacements before applying any changes.

| Last 15 slots | Changed out of 480 | Matches gained / lost | Matches / 1,920 | Edits with 9+ / 192 | Trips with 9+ on all 12 / 16 | Unanimous photos found / 54 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| App | 0 | 0 / 0 | 1,524 | 69 | 2 | 47 |
| Condition on the first 15 | 49 | 81 / 36 | 1,569 | 88 | 3 | 49 |
| Sequential and album predictions with three extra models | 45 | 80 / 30 | 1,574 | 83 | 3 | 49 |
| Two album models with a smaller similarity penalty | 52 | 92 / 23 | 1,593 | 92 | 3 | 50 |
| [Scene coverage](COVERAGE.md) | 75 | 136 / 64 | 1,596 | 94 | 2 | 51 |

One new frame can recover up to twelve matches. We count a match only when the editor chose that exact frame in the first ten. The released Scene coverage method still missed three unanimous choices and fewer than half of the edits reached nine. Some experimental variants matched more of these picks. These are repeated measurements on familiar development albums. Choosing the best result here can overstate performance on new trips.

Run `uv run --offline --frozen --with scipy==1.17.1 python -m evals.selection.reliability --context` to check every variant. The replay uses the fixed membership changes and needs no photos or model files.

## Reproduce

The [192 edits](reliability-edits.json) and [16 rankings](reliability-orders.json) contain only one-based photo numbers. Run the first command for the counts without any images or model weights. The last two commands regenerate the five withheld folds from the [local development features](VISUAL.md#how-it-works) and repeat the comparison. The orders file must be new.

We refitted all five folds locally and checked all 14,200 positions against the earlier development run. They matched exactly. An independent count using photo positions reproduced the six comparisons on all 16 trips.

```sh
uv run --offline --frozen --with scipy==1.17.1 python -m evals.selection.reliability
VECLIB_MAXIMUM_THREADS=1 uv run --offline --frozen --extra siglip --with scipy==1.17.1 python -m evals.selection.fit_visual --validation-orders build/validation-orders.json
uv run --offline --frozen --with scipy==1.17.1 python -m evals.selection.reliability --orders build/validation-orders.json
```

With the development albums available locally, add `--gallery build/recall-lab/editor/AGREEMENT.html` to the first command. In that private file, choose **View 7 shared misses** at 30%. Use the arrow keys to step through the seven photographs and **Open this trip** to see a photo alongside the other selections. Switching between all twelve AI edits changes which photos count as matches. The app order stays fixed.

## Can changing the ranking reliably recover the missed choices?

### Plan before replay · 21 December 2026

Use the twelve fixed edits above only for measurement. Start with the [Scene coverage](COVERAGE.md) control on the same withheld folds. Take the other decisions from precisely the 23 files in the [recurring miss study](PERSISTENT-MISSES.md). This set predates the new detail experiments. Include each stored selection even if it performed poorly on the two original edits. Check every ranking on all 142 trips, then restrict each one to the same 16 trips for this analysis. Collapse repeated membership decisions over those 16 trips. Never combine the opening test and coverage test into one ranking.

1. For the control, measure exact choices at five, ten and thirty. For the other decisions, report the range covered by **one** method and the ceiling from choosing a different method for every album in hindsight. Give all twelve edits the same shortlist within each trip.
2. At 30 measure separately the maximum number of matches among the 1,920 choices, edits reaching nine, trips passing for all twelve, unique chosen frames recovered and number of unanimous choices found. These maxima need not come from the same run. Count the choices missed by every method. Trace these to how many of the twelve reviewers selected each frame.
3. Next pool every frame that any run shortlisted. This exceeds the review budget. Report the resulting costs and how many matches are possible even if an oracle could pick the best 30 from the pool. Check whether any feasible choice of 30 from the pool could meet nine on every edit. Each of the 16 trips had at most 30 distinct choices among the twelve reference edits. This lets us include all possible hits simultaneously in the hypothetical best set of 30.
4. Calculate how the measured result of Scene coverage could vary if only one of these twelve edits were used on each trip. Treat each trip’s twelve answers as an empirical distribution. Enumerate the exact distribution of pooled hits, number of passing trips and the chance of all 16 passing, assuming an independent uniform draw on each trip. This measures sensitivity to the selection of reference answers on a **fixed** collection of trips. It does not estimate uncertainty from changing trips or briefing a different AI.

Use no new AI reviews, new photo inference, private photos or test albums. These are limits on recombining earlier answers. No earlier ranking can become eligible for release through this exercise.

### Repeated decisions on the same 16 trips

**Picking the most favorable earlier ranking separately for each trip still falls short of 90% overall.** It recovers 1,689 of 1,920 choices (88.0%). It would take 1,728 to reach 90% across these edits. Only four trips have a single recorded decision that passes on all twelve edits. The pattern of misses leaves room to improve *which frames enter consideration*.

The 230 recorded runs and the control produced 195 distinct membership decisions at 30 on these trips. For each measure the range uses one method for all trips. The next column permits a different run on each trip. The last column also permits combining frames from several runs within a trip using the answers. Each measure gets its own best case. None of the choices with hindsight count as a product result.

| Measure | Scene coverage | Range with one method | Best per trip | Best 30 from the pool |
| --- | ---: | ---: | ---: | ---: |
| Strongest in 5, of 960 | 353 | 353–422 | 485 | — |
| Matches in 10, of 1,920 | 826 | 826–885 | 934 | — |
| Matches in 30, of 1,920 | 1,596 | 1,508–1,611 | 1,689 | 1,748 |
| Edits at nine, of 192 | 94 | 66–102 | 139 | 151 |
| Trips passing all 12 edits, of 16 | 2 | 0–4 | 4 | 6 |
| Different chosen photos recovered, of 336 | 242 | 230–249 | 266 | 287 |
| Unanimous choices recovered, of 54 | 51 | 49–51 | 52 | 52 |

The full pool contains 682 photos, against a budget of 480. It ranges from 38 to 47 per trip with a median of 42. The oracle can keep every possible match while staying at 30 because at most 30 distinct photos got a vote per trip. It needs all the reference answers to do so. Even this gives only six trips passing all twelve edits.

Of the 94 different choices Scene coverage missed, 49 never appeared in any of the earlier shortlists. They account for 172 misses. Of these 49, 21 received one vote each and 12 received at least seven. The two unanimous cases were in the strongest five of all twelve edits.

| Missed by every ranking | App rank | Score alone | Remove penalties after 15 |
| --- | ---: | ---: | ---: |
| x020 frame 79, three players at the dugout rail | 51 | 53 | 53 |
| x032 frame 68, a surfer turning beside the pier | 50 | 58 | 58 |

On x020, the visually closest shortlisted frame was number 24, where another player obscures a face. None of the twelve edits chose it. Replacing it with frame 79 would raise the total from 84 to 96 of 120. On x032 the nearest frame was number 8, a surfer falling away from the board. All twelve chose that photo too. Swapping them would leave the total unchanged. The closest frame here has the highest mean of the six image cosines. The comparisons use the [withheld rankings and penalty controls](SUPPORT.md#did-the-penalties-for-similar-frames-hide-the-unanimous-picks). They do not prove why the model missed either frame.

### Would a different reference change the conclusion?

For each trip draw an edit uniformly from the twelve, independently across trips. The central 95% of outcomes for the app is **128–138 matches out of 160** and **5–11 trips passing out of 16**. The expected count is 133 matches (83.1%). Exactly 4,743,163,287,144 of the 184,884,258,895,036,416 draws reach at least 144. That is about **0.0026%**. No draw can pass every trip. On x020 and x032 none of the twelve edits reached nine.

The [replay](repeat_panel.py) convolves the sixteen histograms with integer counts. A separate calculation using the full development rankings, binary membership arrays and polynomial multiplication gave the same results. These are repeated votes on the same pictures and in the same display order. Generalization still requires fresh albums.

```sh
uv run --offline --frozen python -m evals.selection.repeat_panel
```
