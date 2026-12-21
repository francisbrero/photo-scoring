# Which picks do other editors notice?

## Plan before analysis · 20 December 2026

[More independent edits](VOTES.md) improved the predicted probability of a pick but made the shortlist slightly worse. An average vote gives more weight to a unanimous favorite than to a frame that only one editor wanted. The latter can matter at the cutoff for 30. Test whether learning to distinguish the two cases separately helps.

1. Assemble four blind edits per trip. Use the original first and repeat edits and the two independent longer edits on each of the 141 non-pilot development trips. On the other 288 training trips use [the existing four longer edits](VOTES.md#what-independent-editors-recover). Exclude single-sheet and group votes, Amsterdam, the twelve-editor panel, all 91 earlier test trips and personal photos. Keep these pools separate.
2. On each trip hold the first edit aside and count how many of the other three chose each of its ten exact frames in their first ten. Repeat with the second edit held aside. Count what the [released model with each region held out](COVERAGE.md#development-decision--20-december-2026) found in 30 for each vote count on the 141 trips. For a diagnostic, combine the other three sets of ten. Also count what happens if we fill their remaining slots up to 30 with the released ranking. Keep that diagnostic separate from app performance. The app has no editor votes on new trips.
3. For learning, use only the 429 eligible albums outside each [held-out fold](TRAIN-COVERAGE.md#what-is-learned). Reuse the image and similarity inputs, hint normalization, data order, three seeds, shared dropout, optimizer, 22 epochs and loss weights of that model. Keep the 30-photo target equal to the fraction of all available long edits that selected each frame. Keep the linear estimates fixed. Evaluate all results on the original two edits of all 142 development trips, including Amsterdam in evaluation only.
4. For the five- and ten-photo targets compare a direct model of vote fractions with four fits for the events that at least one, at least two, at least three, or all four editors chose the frame. A count from zero to four equals the sum of those four indicators. Average the four predicted probabilities to estimate the chance of a vote. Check how often the separate estimates violate their expected ordering. Measure log loss at ten on both trip pools. Also compare ranking by the first event alone and by the second event alone to see what one vote or corroboration contributes.
5. Average probabilities across seeds for loss. For ranking keep the original standardization of each seed's logits within a trip before averaging. For the four estimates together convert the mean probability back to log odds before standardizing. Compare each method on its own and averaged with the original three-network prediction in the [same two comparisons](VOTES.md#is-there-a-signal-in-a-second-vote). Report five, ten and thirty along with both references, edits at nine and trips reaching nine twice. The [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) stay fixed.

## Where the app missed

On 141 development albums and two reference edits per album, the app missed **430 of 2,820 exact picks**. For 182 of these frames none of the other three editors chose that frame in their first ten. The remaining 248 misses had at least one other vote. In particular, 50 misses had every other editor’s vote. A unanimous choice contributes once for each of the two edits under test.

| Other editors choosing the same frame | Reference picks | Found in 30 | Missed | Exact recall |
| --- | ---: | ---: | ---: | ---: |
| None | 462 | 280 | 182 | 60.61% |
| One | 536 | 416 | 120 | 77.61% |
| Two | 614 | 536 | 78 | 87.30% |
| Three | 1,208 | 1,158 | 50 | 95.86% |
| All picks | 2,820 | 2,390 | 430 | 84.75% |

For each reference, the three **other** edits had 11 to 21 distinct choices together, averaging 15.85. Giving those choices priority and filling the remaining slots in app order recovered 2,604/2,820 (92.34%). That still fell short on 46 edits. It required three fresh editors to see the entire trip and cannot count toward the offline goal.

| Shortlist | Primary matches | Repeat matches | Edits at nine of 282 |
| --- | ---: | ---: | ---: |
| App alone, 30 slots | 1,206 | 1,184 | 153 |
| Other editors’ first ten combined | 1,185 | 1,173 | 135 |
| Combined choices filled to 30 by the app | 1,310 | 1,294 | 236 |

On the separate 288 training trips, the three other editors recovered 4,740 of 5,760 reference picks in 16.30 distinct frames on average. No app ranking enters this count. In both sets an editor can miss a photo all the others value, or value a photo the rest overlook. The goal retains the original ten, including each editor's unique choices.

The [replay](support.py) uses the [actual order of positions 16–30](coverage-development-tail.json) to fill the spare slots. The earlier validation summary retained only their membership. We checked all 4,260 shortlisted positions against the production ranking with each fold withheld. Run the following check without images, votes from new editors or downloaded models.

```sh
uv run --offline --frozen python -m evals.selection.support
```

## Did the penalties for similar frames hide the unanimous picks?

Only one of the 25 missed photos reentered the first 30 when we kept the same first 15 and removed both similarity penalties for the rest. Eleven other unanimous choices dropped out. All four editors chose the frame of a bird feeding a chick in x092. The app put it at position 65. Removing both penalties pushed it back to 71. A bird portrait ranked third in both versions.

| Ranking on 141 trips | Unanimous frames found out of 604 | Exact matches out of 2,820 | Edits at nine out of 282 |
| --- | ---: | ---: | ---: |
| Scene coverage | 579 | 2,390 | 153 |
| Same first 15, remaining slots by score | 569 | 2,354 | 137 |

Each unanimous frame counts once in the first column and twice in the next. Across all choices the change gained 30 matches and cost 66. The [saved positions 16–30 without penalties](coverage-no-penalties.json) are in descending order of the held-fold estimate before adjusting for repetition, skipping the first 15. The `support` command above verifies these counts. We checked the original calculation against the production order on all 14,200 positions, including the pilot, before making this comparison. The [next study](CONTRAST.md) asks whether distinctive details are lost before we compare similar frames.

## Do separate estimates help the shortlist?

No. In 75 fits across five held-out folds, the best change to the set of 30 **lost ten matches** against the two development edits. It also left eight fewer edits at nine. Blending all four thresholds with the released estimates tied the [experimental opening](ALTERNATIVES.md#results-on-development-trips) at five and lost four at ten. Neither change qualified.

At five and ten the control uses that experimental opening within the original 30. At 30 the control uses the released order and each alternative retains its first fifteen. These are separate comparisons. The first 142 trips give 1,420 choices at five and 2,840 at ten and thirty. The final two columns use the 288 other training trips with 2,880 and 5,760 choices respectively. Each prediction excludes the entire trip's fold.

| Trial | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice | Other trips in 5 | Other trips in 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Released networks | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 | 1,309 | 4,879 |
| Vote fractions | 659 | 337 + 322 | 1,425 | 2,388 | 1,199 + 1,189 | 143 | 48 | 1,320 | 4,875 |
| Vote fractions + control | 673 | 342 + 331 | 1,429 | 2,394 | 1,207 + 1,187 | 146 | 51 | 1,314 | 4,874 |
| At least one | 654 | 332 + 322 | 1,423 | 2,395 | 1,207 + 1,188 | 141 | 45 | 1,293 | 4,869 |
| At least one + control | 667 | 338 + 329 | 1,424 | 2,400 | 1,209 + 1,191 | 147 | 49 | 1,302 | 4,884 |
| At least two | 647 | 326 + 321 | 1,420 | 2,383 | 1,198 + 1,185 | 144 | 48 | 1,308 | 4,891 |
| At least two + control | 662 | 333 + 329 | 1,421 | 2,390 | 1,205 + 1,185 | 147 | 51 | 1,314 | 4,886 |
| All four thresholds | 663 | 334 + 329 | 1,423 | 2,390 | 1,203 + 1,187 | 141 | 47 | 1,309 | 4,876 |
| All four thresholds + control | 678 | 343 + 335 | 1,427 | 2,399 | 1,208 + 1,191 | 147 | 49 | 1,308 | 4,878 |

| Log loss at ten | 142 development trips | 288 other training trips |
| --- | ---: | ---: |
| Released networks | 0.236506 | 0.231853 |
| Vote fractions | 0.233041 | 0.229249 |
| All four thresholds | 0.237168 | 0.233843 |

For these losses we averaged the three predicted probabilities for each photo before computing log loss. The [earlier comparison](VOTES.md) averaged log odds. Here the direct fraction reduced loss by 0.003465 on the development trips. Resampling paired trips 20,000 times with seed 20261220 gave a 95% interval of −0.005316 to −0.001617 for the change. The four thresholds changed it by +0.000662 (−0.001751 to +0.003141). Lower loss on individual photographs did not yield better recall.

A frame cannot have a higher probability of three votes than of two. We checked all three consecutive pairs of thresholds after averaging seeds. At least one estimate broke this ordering for 4,199 of 14,200 photographs at five and 4,718 at ten. On the other 28,800 photographs the corresponding counts were 8,297 and 9,353. Separate fits do not guarantee consistent probabilities.

Check all eight pairs of [proposed orders](support-orders.json) without the images or weights.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/support-orders.json
```

## Which misses would another editor have put in 30?

The two additional edits give us an independent check at the app's review budget. Both editors locked ten favorites before extending their own shortlists to 30. One saw the original layout and one saw a different order. Set aside Amsterdam, which lacks this pair. Keep the two original ten-photo edits as the only targets. A frame on both reference edits contributes two choices. This counts exact frames.

| Independent lists of 30 containing the frame | Reference choices | App found | App missed | Of those, strongest five | Distinct missed photos |
|---|---:|---:|---:|---:|---:|
| Neither | 80 | 29 | 51 | 6 | 50 |
| One | 325 | 206 | 119 | 28 | 105 |
| Both | 2,415 | 2,155 | 260 | 62 | 211 |
| Total | 2,820 | 2,390 | 430 | 96 | 366 |

**Both independent editors would have reviewed 260 of the 430 misses.** Of those 260, both placed 78 in their own first ten, one placed 97 there and neither placed 85 there. A photograph can be a sensible candidate for review even if few editors would put it among their favorites. The two other lists both recovered nine or more on 59 of the 129 reference edits where the app fell short. On 55 of these edits one did so, on 15 neither did.

A separate check of the saved development ranks places 122 of the 260 in positions 31–40, 66 in 41–50 and 72 below 50. Only 27 would rank in the first 30 by the unadjusted coverage score. In the [earlier comparison](PERSISTENT-MISSES.md#all-frozen-comparisons--21-december-2026), 91 of the 181 misses outside every shortlist were in both independent lists of 30.

Reproduce the table from seven fixed position files with the Python standard library. The [test](../../tests/test_editor_edit_tiers.py) independently verifies the inputs against the existing development loaders.

```sh
python3 -S -m evals.selection.edit_tiers
```
