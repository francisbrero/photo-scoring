# How often does a photo belong in a strong five?

## Development plan · 21 December 2026

[Choosing the strongest set of five](FIVE.md) can miss a photo that appears in many good sets. When two photos compete for the same slot, each may appear in only a fraction of those sets. Our measure rewards each exact frame separately. Estimate the chance of including each photo under a distribution over complete edits, and then choose five to maximize the expected number of agreements.

- Use the existing [development folds](ALTERNATIVES.md#how-to-check-a-candidate), two original edits, frozen 30, opening estimates, and base pair costs from [the previous search](FIVE.md). No new photos or annotations. Do not use any test results, private images or development repetition grades in this calculation.
- Give each admissible set of five a weight proportional to `exp(utility / T)`. Set utility is the sum of opening estimates less all ten pair costs. A forbidden pair has zero weight. Sum the normalized weights of sets containing each photo. These probabilities must sum to five, including when many sets tie.
- Select the admissible five with the largest sum of individual probabilities. Forbid the same pairs as in the original search. Use ascending file digests to resolve ties, then keep the previous opening order inside and outside the selected five. Do not change membership in the 30. Compare temperatures 0.15, **0.30** (primary), 0.60 and 1.20 in the same units as the standardized scores. Check the original maximizer and compare the probabilities, maximizer and decision with an independent, direct calculation on small albums.
- Report all four results at five and ten and the number of close pairs. Separately replace the original three fitted networks with the five [other initializations](ALTERNATIVES.md#results-on-development-trips) and then all eight. Keep the rest of the calculation unchanged. Report the other 288 training trips separately with their region excluded.
- This is a development study. For a fresh test keep the original [five-photo requirements](ALTERNATIVES.md#how-to-check-a-candidate), at most 21 flagged pairs and no new flagged pairs at five. Require a gain over the released five on both edits with the other five networks as well. This study cannot change recall at 30.

## Results

The primary setting found **672 of 1,420** in five places. It recovered 15 more choices than the released five, six fewer than the earlier [alternative](ALTERNATIVES.md) and twelve fewer than maximizing the utility of a single set. Relative to the release, 35 trips improved, 75 tied and 32 worsened. A paired 95% interval based on 20,000 trip resamples with seed 20261221 ranged from −11 to +42 matches. With five different networks the count fell to 656. No setting passed the development criteria.

All 15 results retained the same 2,410 of 2,840 in thirty. The 21 previous similarity flags fell to 9–16 with no new ones. The independent small examples agreed in all 180 checks of the probabilities and decision, including ties. The original maximum-utility search reproduced the previous ranking exactly. The last two columns check the 288 additional training trips with each trip's entire fold excluded.

| Networks | Decision or temperature | In 5 | Editors at 5 | In 10 | Close pairs | Other trips in 5 | Other trips in 10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original three | Best set | 684 | 343 + 341 | 1,433 | 16 | 1,300 | 2,959 |
| Original three | 0.15 | 677 | 341 + 336 | 1,434 | 15 | 1,302 | 2,961 |
| Original three | 0.30 | 672 | 335 + 337 | 1,432 | 16 | 1,310 | 2,961 |
| Original three | 0.60 | 658 | 331 + 327 | 1,433 | 14 | 1,308 | 2,961 |
| Original three | 1.20 | 636 | 323 + 313 | 1,431 | 11 | 1,259 | 2,962 |
| Five others | Best set | 664 | 336 + 328 | 1,436 | 15 | 1,305 | 2,957 |
| Five others | 0.15 | 658 | 333 + 325 | 1,436 | 16 | 1,299 | 2,958 |
| Five others | 0.30 | 656 | 331 + 325 | 1,435 | 15 | 1,306 | 2,956 |
| Five others | 0.60 | 644 | 326 + 318 | 1,435 | 16 | 1,295 | 2,961 |
| Five others | 1.20 | 623 | 319 + 304 | 1,434 | 9 | 1,256 | 2,962 |
| All eight | Best set | 669 | 338 + 331 | 1,432 | 16 | 1,309 | 2,956 |
| All eight | 0.15 | 669 | 336 + 333 | 1,431 | 16 | 1,304 | 2,958 |
| All eight | 0.30 | 662 | 332 + 330 | 1,430 | 15 | 1,307 | 2,956 |
| All eight | 0.60 | 651 | 328 + 323 | 1,427 | 15 | 1,303 | 2,958 |
| All eight | 1.20 | 628 | 320 + 308 | 1,431 | 11 | 1,257 | 2,962 |

Recompute the [15 opening comparisons](marginal-orders.json) with unchanged coverage.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/marginal-orders.json
```
