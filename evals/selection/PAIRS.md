# Can an image comparison model break close ties?

## Plan before scoring pictures · 20 December 2026

A [general-purpose vision model](LEARNING.md#can-a-local-language-model-settle-close-calls) often chose whichever photo came second. A separate [project on paired aesthetic judgments](https://github.com/HQuanShaWu/pairwise-aesthetic-supervision/tree/dbdab2221004eaaba8a6b9174d21231d8ae3ad2c) reports greater consistency after training on pairs. Aesthetic preferences may still differ from an editor’s decisions about a trip. Test both position sensitivity and the effect on exact selections.

- Try the [seed 42 pairwise adapter](https://huggingface.co/HQSW/pairwise-aesthetic-supervision/tree/0c3b52a1bd2978ba31f4d4afa1eaea2b37f4a72b/adapters/seed_42/pairwise) on the [specified Qwen3.5 2B checkpoint](https://huggingface.co/Qwen/Qwen3.5-2B/tree/15852e8c16360a2fea060d615a32b45270f8a8fc). Keep the [two-image prompt and labels](https://github.com/HQuanShaWu/pairwise-aesthetic-supervision/blob/dbdab2221004eaaba8a6b9174d21231d8ae3ad2c/src/iaa/model.py). Disable thinking. Use the difference between the first-token logits for A and B. Present each pair in both orders. Subtract the reversed difference and divide by two. Keep all inference local.
- In the opening use the first 16 of the [678-match alternative](ALTERNATIVES.md#what-the-alternative-model-measures). For coverage use photos 16 to 45 of Scene coverage. Treat the two changes independently. Use the same five withheld folds as the existing rankings. No model sees the reference decisions for the trip being ranked. No test or private album can enter this experiment.
- For each window compare the first half with the second half. First find a one-to-one pairing with the highest total similarity. Then find the most dissimilar pairing of remaining edges. Finally pair for comparable rank within the two halves, still without repeating a pair. This gives each image three opponents. Measure similarity by averaging the Apple Vision and SigLIP cosines. The partners come from the ranking and image features alone.
- Use the first 24 additional training albums after the original 142 to check the procedure. Record agreement under swapping, answer format and preference for the chosen picture when one of the two received more votes. Use both original votes for the first five or the first ten as appropriate. These checks are descriptive. Carry a comparison to the 142 trips only if the output is valid A or B at least 95% of the time, the preferred photo stays the same at least 70% of the time and the model favors the photo with more votes more often than chance on the pilot.
- For each photograph take the average of `tanh(difference / 4)` over its three opponents. Also try the closest pairing alone. Standardize within the window, add 0.05, 0.125, 0.25 or 0.5 times that correction to the respective original estimate and keep other estimates unchanged. Reapply the same scene penalties. This gives eight comparisons at each budget. For the opening, change only the estimate used through place five. Keep the 30 photographs unchanged. For coverage leave the first 15 untouched.
- Keep the [decision criteria](ALTERNATIVES.md#how-to-check-a-candidate) including exact identities, both reference sets and the fixed review budget. No model or adapter from this experiment is required by the app. A new prospective test would still require an eligible candidate and a separate, frozen plan.

## Pilot on 24 training albums

The model kept the same preference after swapping on **1,442 of 1,656 pairs (87.1%)**. It passed the three checks for both windows. The original ranking was a stronger guide than the model when the two editors gave one photo more votes. The next comparison tests the model as a small adjustment to that ranking.

| Comparison | Valid responses | Same photo after swap | Different votes | Model wins | Model ties | Earlier rank wins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First 16 | 1,152/1,152 | 507/576 | 288 | 173 | 1 | 220 |
| Positions 16–45 | 2,160/2,160 | 935/1,080 | 298 | 171 | 2 | 215 |

The validity check uses the highest logit over the full vocabulary. Stability requires strictly opposite signs for the two margins. Count a tie after subtracting the reversed margin as half a win against the reference. These are comparisons among candidates at different ranks, with repeated photos. They do not measure shortlist recall.

We ran the model locally in bfloat16 with the adapter merged into 186 projections. After upright resizing to about 74,000 pixels per image, we checked the input IDs, mask and grid against the original processor on twelve pairs. The largest pixel difference was below 0.000001. Evaluating each image alone introduced small numerical changes that sometimes grew across layers. We encoded each pair together and checked that a reversed pass gave the same visual tokens in reverse image order. Evaluating the language model in groups of four or eight layers to save memory gave identical final vectors on the twelve probe prompts.

Run `uv run --offline --frozen python -m evals.selection.pair_pilot` to reproduce the decision without photos or models. Each [saved record](pair-pilot.json) contains the two photo numbers in digest order starting at one, the A minus B logit difference for each presentation, and a mask with one bit per valid response. The three rounds use different opponents. Only the original two votes in the [training edits](training-edits.json) decide which photo received more votes.

## Results on all 142 development trips

The model returned A or B **19,596 times in 19,596 attempts**. Reversing the images preserved the preferred photo in 8,613 of 9,798 pairs (87.91%). Where the original two editors gave one photo more votes, the adjusted margin agreed with them 61.50% of the time in the opening and 54.90% around the boundary for 30. Following the previous rank alone gave 80.51% and 74.06% respectively. Each tie is worth half a win for these percentages.

| Window | Pairs | Same after swap | Unequal votes | Model wins | Model ties | Earlier rank wins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1–16 | 3,408 | 3,014 | 1,791 | 1,094 | 15 | 1,442 |
| 16–45 | 6,390 | 5,599 | 1,866 | 1,015 | 19 | 1,382 |

The [experimental opening](ALTERNATIVES.md#results-on-development-trips) gave the first 16. The [released Scene coverage model](COVERAGE.md) supplied the separate comparison at 30. Each trial kept the same 30 for the opening and the same first 15 for coverage. “One opponent” uses only the closest of the three assignments. The two editor columns give primary and repeat exact matches. The totals cover 1,420 strongest choices and 2,840 full choices. The last column counts trips where both edits reached nine.

| Comparison | Weight | In 5 | Editors at 5 | In 10 | In 30 | Editors at 30 | Edits at nine | Trips twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Controls | 0 | 678 | 342 + 336 | 1,431 | 2,410 | 1,216 + 1,194 | 155 | 53 |
| Three opponents | 0.05 | 671 | 337 + 334 | 1,427 | 2,395 | 1,207 + 1,188 | 147 | 50 |
| Three opponents | 0.125 | 657 | 334 + 323 | 1,424 | 2,394 | 1,202 + 1,192 | 149 | 48 |
| Three opponents | 0.25 | 644 | 326 + 318 | 1,424 | 2,368 | 1,186 + 1,182 | 135 | 42 |
| Three opponents | 0.5 | 617 | 308 + 309 | 1,414 | 2,335 | 1,174 + 1,161 | 126 | 36 |
| One opponent | 0.05 | 674 | 338 + 336 | 1,428 | 2,393 | 1,207 + 1,186 | 146 | 48 |
| One opponent | 0.125 | 661 | 331 + 330 | 1,422 | 2,386 | 1,197 + 1,189 | 142 | 47 |
| One opponent | 0.25 | 639 | 319 + 320 | 1,421 | 2,357 | 1,179 + 1,178 | 129 | 42 |
| One opponent | 0.5 | 628 | 314 + 314 | 1,415 | 2,316 | 1,156 + 1,160 | 118 | 41 |

Every adjustment lost matches at both limits. At 30 the best of eight was 15 picks below the control. Giving aesthetic preferences more weight generally reduced agreement with the travel edits. The app does not download the additional model. We checked the recorded opponent assignments and margins for every trip, then replayed [the 16 changes of order](pair-orders.json) directly against both edits.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/pair-orders.json
```
