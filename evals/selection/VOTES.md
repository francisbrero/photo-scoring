# Would more edits of the same trips help?

## Plan before collecting further votes · 20 December 2026

[Adding more photos](SEASONS.md) did little for either edit. A different approach is to see the same training photos through the eyes of more independent editors. The [twelve-edit study](RELIABILITY.md) showed that combining several votes from the same model on the same trip can recover many individual selections. An offline app receives no such votes at prediction time. We want to know whether these examples teach it to recognize stronger photographs on a different trip.

### Is there a signal in a second vote?

1. Keep the 430 original albums and the [five folds, visual projections, similarity inputs and training settings](TRAIN-COVERAGE.md). Exclude Amsterdam and each validation fold from the corresponding fits. Use the same 142 development trips and two reference edits for the [decision](ALTERNATIVES.md#how-to-check-a-candidate). Keep all private photos, test trips, their regions, the longer-window albums and the twelve extra edits out of training.
2. On the other 288 training albums, which each have two long edits, compare giving the three album networks the first edit alone, the second alone, or the average of both. Keep all other inputs fixed, including estimates trained on other albums using both votes. This measures the effect of the labels on the final networks. It cannot measure the overall value of removing an edit from all training.
3. For each of the 142 trips and both original edits count exact matches at five, ten and thirty. Use the usual 678-match opening and 2,410-match coverage comparisons separately. Also check probability estimates against the primary and repeat ten-photo selections. Average the three networks’ unstandardized ten-photo logits before calculating binary log loss across the 100 images. Lower loss gives a better prediction. Check the same quantities separately on predictions for the 288 training trips with each whole fold excluded.
4. Proceed with more training labels if the two-edit version gives lower log loss than the average loss of the two single-edit versions on **both** samples, and at least as many total exact matches in either five or thirty on the 142 trips. Otherwise stop this study.

**Input check before the first fit.** The 96 trips in the first training group also have a [one-sheet edit](mosaic.py). That third vote enters the release fit. A direct check against the two long edits identified exactly those 96 differences. Retrain the two-edit version for this test using only the two long edits on all 288. Show the release separately as a control. If adding another pair, also check retaining that extra sheet alongside all four votes. The rule in step four still compares only the paired and single long edits.

### If the comparison warrants another pair of votes

- Make two more independent edits of each of the 288 training trips. One sees the original file digest order. The other sees a new shuffle by ascending SHA-256 of `more-edits-v1/{trip}/{j}` with the trip key and zero-based digest index substituted. Show the same two numbered sheets of 50 per trip, with the [existing brief](EDITOR.md#protocol-fixed-before-reviewing-photos), five strongest picks, five more and twenty alternatives. Hide names, captions, dates, scores, prior answers and rankings. Save both sets of choices before measuring their agreement.
- Refit the networks with equal weight on all four edits for those trips. Keep the rest of the design unchanged. Compare this with the two-edit version and with an average of both versions’ predictions. Use the original reference choices throughout. Record each reference separately and the number of edits and trips reaching nine. Check whether refitting the final linear models on the additional votes makes a difference.
- No edit observed during training can count as a prospective result. Only the [existing thresholds](../../docs/plans/keeper-recall.md#what-remains-after-067) can justify another trial on unseen albums.

## Result of the first comparison

The second vote helped predict which photographs a new editor would select. Averaging the two training votes lowered log loss by 0.0173 on the 142 development trips and 0.0179 on the other 288 trips compared with the mean of the separate fits. The paired fit also recovered 20.5 more of the strongest choices and eight more at 30 than that mean. It lost two at 30 against the stronger of the two single votes. This meets the [rule for collecting more edits](#is-there-a-signal-in-a-second-vote).

| Training labels on the 288 | Loss on 142 | Loss on 288 | In 5 of 1,420 | In 10 of 2,840 | First in 30 | Repeat in 30 | Total in 30 | Edits at nine | Trips twice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First alone | 0.256810 | 0.253222 | 650 | 1,427 | 1,211 | 1,192 | 2,403 | 149 | 51 |
| Second alone | 0.259996 | 0.254524 | 649 | 1,424 | 1,200 | 1,183 | 2,383 | 144 | 47 |
| Both long edits | 0.241071 | 0.236005 | 670 | 1,432 | 1,211 | 1,190 | 2,401 | 153 | 51 |
| Both and the extra sheet on 96 | 0.239583 | 0.235076 | 678 | 1,431 | 1,216 | 1,194 | 2,410 | 155 | 53 |

Five and ten use the [experimental opening](ALTERNATIVES.md#what-the-alternative-model-measures) inside the same 30. The columns for 30 use a separate ranking with the app’s first 15 held fixed. The last row uses the released networks for both comparisons. The released **opening** itself recovers 657 at five and 1,419 at ten. All counts in the table are on the 142 original trips. In the 288-trip sample the four rows recovered 4,875, 4,875, 4,881 and 4,879 of 5,760 at 30 respectively.

Replay the [positions on the 142 trips](vote-pilot-orders.json) without the photographs, training caches or fitted networks. The command reports separate development decisions for the opening and the 30 slots. Loss requires the raw model outputs.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/vote-pilot-orders.json
```
