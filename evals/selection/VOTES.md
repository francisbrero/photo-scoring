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

## What independent editors recover

The [576 additional edits](more-edits.json) were frozen before comparison. Six fresh assistant contexts each edited 96 albums, seeing only two numbered sheets per album. Each editor chose the first ten before adding twenty alternatives. The first and third edits saw the same order. The second and fourth used different shuffles. The table counts exact photographs. In the last two columns, the first number uses the left editor’s ten as the reference and the right editor’s 30 as the shortlist. The second number reverses those roles.

| Edits | Shared in 5 of 1,440 | Shared in 10 of 2,880 | Shared in 30 of 8,640 | Found in 30 of 2,880 | Trips at nine of 288 |
| --- | ---: | ---: | ---: | ---: | ---: |
| First and second | 874 | 1,766 | 6,311 | 2,608 / 2,622 | 215 / 221 |
| First and third | 973 | 1,937 | 6,531 | 2,718 / 2,717 | 259 / 251 |
| First and fourth | 872 | 1,774 | 6,241 | 2,595 / 2,619 | 214 / 219 |
| Second and third | 830 | 1,719 | 6,161 | 2,597 / 2,593 | 208 / 216 |
| Second and fourth | 869 | 1,756 | 6,198 | 2,596 / 2,600 | 211 / 212 |
| Third and fourth | 886 | 1,730 | 6,253 | 2,609 / 2,605 | 210 / 221 |

With the same layout the two directions together recovered 5,435/5,760 (94.36%). The other five pairings together recovered 26,044/28,800 (90.43%). The per-trip rule is harder. The first comparison reached nine for 510/576 edits (88.54%), the other comparisons for 2,147/2,880 (74.55%). The same albums and some answers enter several comparisons. Order and editor both vary, so these numbers alone cannot isolate a layout effect.

Run `uv run --offline --frozen python -m evals.selection.votes` to reproduce these counts. There is no app prediction in this table. It compares independent applications of the same travel brief.

## Do four edits improve the next shortlist?

**No.** The extra votes made the predicted chances of inclusion more accurate. They reduced the number of matches inside the review budget. With four edits on the 288 training trips, the app found 2,388 choices at 30, down from 2,401 with two and 2,410 for the released method. No new method qualified at five or thirty.

The four-edit training reduced binary log loss on the 142 trips from 0.241071 to 0.234769. The paired change was −0.006302, with a 95% interval of −0.008011 to −0.004623 from resampling whole trips 20,000 times with seed 20261220. On the other 288 trips, the corresponding held-fold losses were 0.236005 and 0.230858. Including the earlier 96 single-sheet votes as fifth edits brought the losses to 0.234252 and 0.230201. Neither loss measures where the selected frames fall in the ranking.

| Additional training | In 5 of 1,420 | In 10 of 2,840 | First in 30 | Repeat in 30 | Total in 30 | Edits at nine | Trips twice | In 30 on the other 288 of 5,760 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Four edits | 658 | 1,425 | 1,201 | 1,187 | 2,388 | 141 | 46 | 4,883 |
| Four, averaged with two | 665 | 1,430 | 1,208 | 1,187 | 2,395 | 145 | 48 | 4,872 |
| Four plus 96 | 659 | 1,423 | 1,200 | 1,186 | 2,386 | 142 | 48 | 4,886 |
| Four plus 96, averaged with two | 669 | 1,430 | 1,208 | 1,187 | 2,395 | 147 | 49 | 4,868 |
| Four, refit linear models | 657 | 1,425 | 1,201 | 1,188 | 2,389 | 142 | 48 | 4,888 |
| Four, refit and average | 666 | 1,430 | 1,207 | 1,187 | 2,394 | 145 | 48 | 4,870 |
| Four plus 96, refit | 664 | 1,425 | 1,201 | 1,183 | 2,384 | 140 | 46 | 4,887 |
| Four plus 96, refit and average | 670 | 1,430 | 1,206 | 1,186 | 2,392 | 145 | 48 | 4,873 |

The first two columns of results test changes to the [experimental opening](ALTERNATIVES.md#what-the-alternative-model-measures) inside an unchanged set of 30. The remaining columns keep the released first 15. The last column uses the first two edits on the 288 trips with each trip’s fold excluded from the fit. In the last four rows the two main linear readouts also use the four long edits. The extra 96 votes affect the networks and opening features, while those two readouts keep the same targets. Averages give equal weight to the new predictions and the two-edit control.

We checked each training target against the locked votes, all 30 network fits against the training fold labels, and each set of counts against the [saved positions](vote-orders.json). Replay both decisions with `uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/vote-orders.json`. The [budget experiment](BUDGET.md) tests whether the training objective can address the gap between predicting individual choices and getting them into the shortlist.
