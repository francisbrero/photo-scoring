# Can a choice between two photos help teach selection across an album?

## Development plan · 21 December 2026

The [independent pair reviews](STORIES.md) tell us something the top-ten choices cannot. If two photos miss the list, which was stronger? If both make the list, which does a better job? Applying a separate adjustment at ranking time did not improve exact matches. Test instead whether learning from those choices changes what the existing network notices.

Only the original 288 additional training trips have pair labels. Use [their 5,760 pairs](story-votes.json), accounting for exchanged sides. A voter choosing a tie contributes no gradient. All original labels and inputs stay unchanged. Neither the 142 development trips’ later repetition checks nor any of their reference-pair reviews can enter this auxiliary task. Omit Amsterdam from fitting. Withhold entire regions from both losses in the original five folds. Keep test and private images out.

1. Reproduce the current [Scene coverage](TRAIN-COVERAGE.md#what-is-learned) network’s weights and scores. Keep the 22 epochs, seeds, shuffle, dropout, inputs, optimizer and three original losses unchanged. At inference still require only the image features.
2. On annotated pairs, estimate the probability of choosing the first photo by applying the sigmoid to the difference between the two photos’ average logits over the three budgets. Use the same dropout masks that produce the album scores. Add binary cross entropy averaged over the 40 possible votes in an annotated trip, counting ties and missing votes as zero contributions. Take the average across the entire batch including unannotated trips. Check invariance to exchanging the two photos and correctness against a numerical gradient.
3. Compare four additions. Use all votes with a multiplier of 0.1, then 0.4. Use only the judgments where that voter also saw repetition with a multiplier of 0.2. Finally use 0.2 on all votes where the two photos have equal support at ten in the original training targets. Each trial keeps the denominator unchanged. Discard these labels before computing any ranking.
4. Use the existing [five- and thirty-photo checks](ALTERNATIVES.md#how-to-check-a-candidate) including a comparison with an equal mixture of the changed and original network estimates. Include the separate [exhaustive selection](FIVE.md) of five among all thirty, with only the base pair cost. Use the same weight for every trip, no extra penalty at scoring time and no change to the original 30 in either opening. Report held-out accuracy on the added pair task, log loss at ten, development counts, agreement on both original edits and recovery of the [604 unanimous choices](SUPPORT.md).

## Results

The extra training improved choices **between two photographs**. On the 288 training trips with each comparison's whole region withheld, the best accuracy rose from 7,993 to 8,325 of 11,506 votes (69.5% to 72.4%). Where both judges saw repetition it rose from 4,911 to 5,115 of 7,402. These comparisons ask which image the network scores higher, before any shortlist rules. The original reviews included fourteen tied votes. We excluded them from this comparison. The denominator counts both votes when neither reviewer tied.

| Trial | Votes matched | Log loss | Votes on repeated stories | Log loss on repeats |
| --- | ---: | ---: | ---: | ---: |
| Released networks | 7,993 | 0.672958 | 4,911 | 0.680134 |
| All × 0.1 | 8,231 | 0.601507 | 5,057 | 0.624695 |
| All × 0.4 | 8,325 | 0.641967 | 5,115 | 0.655679 |
| Repeat | 8,229 | 0.658214 | 5,093 | 0.661792 |
| Equal votes | 8,258 | 0.626060 | 5,080 | 0.643007 |

**No variant improved exact recall in thirty.** The higher weight on all votes also improved log loss for individual inclusion in the ten. The change on the 142 trips was −0.011501, with a paired 95% interval of −0.014293 to −0.008719 from 20,000 trip resamples. On those same trips, it displaced a net 26 editor choices at thirty. Even the best blend lost four. A good probability estimate over all 100 photos can still put the wrong frame on the other side of a cutoff.

The opening columns change only the order of the first thirty using the [alternative opening](ALTERNATIVES.md). The thirty-photo comparison preserves the released first fifteen and replaces the next fifteen. The two comparisons are separate. The remaining training trips also exclude each trip's entire fold. The unanimous count covers only the 141 non-pilot development trips.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| All × 0.1 | 655 | 331 + 324 | 1,431 | 2,405 | 1,207 + 1,198 | 146 | 50 | 1,314 | 4,874 |
| All × 0.1 + control | 669 | 337 + 332 | 1,430 | 2,405 | 1,213 + 1,192 | 154 | 53 | 1,315 | 4,887 |
| All × 0.4 | 661 | 335 + 326 | 1,429 | 2,384 | 1,196 + 1,188 | 138 | 42 | 1,303 | 4,877 |
| All × 0.4 + control | 672 | 340 + 332 | 1,428 | 2,406 | 1,211 + 1,195 | 147 | 48 | 1,308 | 4,886 |
| Repeat | 651 | 330 + 321 | 1,428 | 2,395 | 1,201 + 1,194 | 136 | 42 | 1,283 | 4,881 |
| Repeat + control | 661 | 335 + 326 | 1,423 | 2,401 | 1,208 + 1,193 | 149 | 51 | 1,298 | 4,889 |
| Equal votes | 661 | 338 + 323 | 1,426 | 2,378 | 1,195 + 1,183 | 139 | 43 | 1,290 | 4,874 |
| Equal votes + control | 669 | 338 + 331 | 1,427 | 2,393 | 1,209 + 1,184 | 149 | 49 | 1,294 | 4,871 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.239583 | 0.235076 |
| All × 0.1 | 0.236471 | 0.234992 |
| All × 0.4 | 0.228082 | 0.228528 |
| Repeat | 0.236486 | 0.234617 |
| Equal votes | 0.234562 | 0.233848 |

| Trial | Of 604 unanimous choices | Gained | Displaced |
| --- | ---: | ---: | ---: |
| Released networks | 579 | 0 | 0 |
| All × 0.1 | 578 | 4 | 5 |
| All × 0.1 + control | 576 | 1 | 4 |
| All × 0.4 | 577 | 3 | 5 |
| All × 0.4 + control | 579 | 1 | 1 |
| Repeat | 575 | 3 | 7 |
| Repeat + control | 574 | 2 | 7 |
| Equal votes | 574 | 2 | 7 |
| Equal votes + control | 574 | 1 | 6 |

Searching over all sets of five gave 684/1,420 with the original networks. The four new fits reached 655, 659, 653 and 663, respectively. Their blends reached 670, 679, 665 and 672. The closest of these found 341 and 338 in five, 1,431 in ten and 15 similar pairs. None introduced a new flagged pair. No new test photos were used. All 60 fits passed input checks. The unmodified control reproduced the original weights and predictions exactly.

Replay the eight independent opening and coverage comparisons from [the saved positions](preferences-orders.json).

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/preferences-orders.json
```
