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
