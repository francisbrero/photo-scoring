# Can another editor fill the last fifteen slots more effectively?

## Plan · 20 December 2026

Keep the first fifteen [app suggestions](opening-orders.json) fixed. Compare two ways of choosing the next fifteen on the original 141 development trips, excluding the pilot. Use the existing [application order](validation-orders.json) from a model trained outside each trip’s fold. This test measures how much room there is to improve the rest of the shortlist. An assistant looking at all 100 photographs is an experimental comparison. The app must still do its own selection offline.

Earlier, filling the slots with the first fifteen unused frames from each of three independent thirty-photo edits found 2,574, 2,562 and 2,520 of the 2,820 reference picks. The app found 2,333. Those editors did not know which pictures were already included. This time a new assistant sees the fifteen included photographs and chooses only the additions.

### Editor instructions

> Complete a travel or documentary shortlist for someone who was not there. The fifteen pictures with green borders marked IN are already included. Keep those fixed. Pick exactly fifteen additional photos from the numbered candidates (1–85), forming one strong set of thirty. Look for an arresting subject or moment, strong composition, distinctive light, atmosphere and a sense of place. Favor distinct scenes over repetitions. An exceptional expression, gesture or mood can outweigh a technical flaw. Avoid repeating a picture already included unless this one makes a distinct contribution.

Three fresh editors each see 50 independent, anonymous sheets. Use [the frozen assignment](completion.py) to shuffle trips among reviewers. Give nine trips to a second reviewer for agreement only. Shuffle the fifteen fixed images separately from the other 85, independently for each sheet. Fill a ten-by-ten grid in reading order. Show no scores, filenames, trip names, previous decisions or ranks within either group. Store anonymous candidate numbers only. Finish all sheets before measuring the results.

### Measurement

Count each of the two previous [ten-photo edits](repeatability.py) separately, including when both chose the same frame. The main comparison is the change in exact hits at 30 between the app and the edit completed by the first assigned reviewer. Report both reference totals, how many of 282 edits reach nine, how many of 141 trips reach nine twice, and exact hits gained and lost. Use a paired 95% percentile interval for the recall difference, resampling whole trips with both edits together 20,000 times using NumPy’s default generator with seed 20261220. For the nine secondary reviews report overlap between the additions and the change in hits.

This is a development diagnostic. Keep all prospective test trips and personal photographs out. Do not fit or tune a ranker on these new answers. The fifteen fixed suggestions already reflect training on other folds. Keep the original ten-photo references and all review budgets unchanged.

## Results · 20 December 2026

The [new reviewers](completion-edits.json) recovered **2,394 of 2,820** independent choices. They added 254 exact matches and displaced 193 matches from the first 30. The net gain was **2.16 percentage points** with a paired interval of +0.46 to +3.83 points. On the nine trips shown twice, the two completions shared 86 of 135 additions. The secondary readings recovered two more matches on those trips. Only first readings enter the table.

| Filling the remaining slots | Original picks | Repeat picks | Combined recall | Edits with 9+ of 10 | Trips with 9+ twice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stop at 15 | 862 | 872 | 61.49% | 13 | 0 |
| Next 15 from app | 1,164 | 1,169 | 82.73% | 135 | 43 |
| New editor sees first 15 | 1,196 | 1,198 | 84.89% | 151 | 53 |
| Independent edit in original order | 1,325 | 1,249 | 91.28% | 219 | 90 |
| Independent edit in shuffled order | 1,272 | 1,290 | 90.85% | 215 | 87 |
| Independent edit on one new sheet | 1,272 | 1,248 | 89.36% | 201 | 78 |

In the last three rows the editor first chose ten standouts and then twenty more without seeing any app suggestions. We took the first fifteen pictures they chose outside the fixed set. The layout, brief and editors also differed, so these rows cannot isolate the effect of showing prior selections. Even the strongest result still missed the per-trip goal on 51 trips for at least one of the two edits. This supports trying a separate ranking of the whole trip before combining suggestions. These comparisons require an external editor and do not change the app’s measured recall.

The [plan and scoring code](https://github.com/francisbrero/photo-scoring/commit/b84a726) preceded the new reviews. Reproduce the counts from the anonymous ballots with `uv run --offline --frozen python -m evals.selection.completion`. Each reviewer has one array of 50 pages, each with fifteen one-based positions among the 85 candidates.

## Do the five edits fit in 30 slots?

**Yes, with advance knowledge of the answers.** On each of the 141 non-pilot development trips, keeping the app’s first 15 left room to include nine picks from each of five independent edits. Even the hardest trip needed only 27 slots in total. The app actually reached nine on all five edits on **21 of 141 trips**.

Keep the two original edits as the evaluation targets. For each of their ten choices, count how many of three additional editors chose the same frame in their first ten. The additional edits used [two presentation orders](LEARNING.md#two-independent-long-edits) and [one shuffled sheet](mosaic.py). A photograph chosen by both targets contributes twice.

| Other editors choosing the frame | Original picks | Found in 30 | Missed | Recall |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 454 | 271 | 183 | 59.69% |
| 1 | 539 | 384 | 155 | 71.24% |
| 2 | 649 | 558 | 91 | 85.98% |
| 3 | 1,178 | 1,120 | 58 | 95.08% |
| **Total** | **2,820** | **2,333** | **487** | **82.73%** |

The app found 502 of the 522 distinct photos chosen by all five. Even recovering every missed pick with two or three additional votes, without losing a single existing match, would raise pooled recall only to **88.01%**. To reach nine on every original edit, at least **130** misses with zero or one additional vote must also be recovered. The ranking needs to recognize pictures that appeal to some editors and slip past others.

The [offline calculation](compatibility.py) starts with the first 15 and the union of all five sets of picks. A frame outside the opening can be omitted if every editor choosing it still has their one allowed miss. Try both keeping and omitting each frame, retaining the largest saving for each set of editors who have used that allowance. We checked every trip against a separate integer program. This measures feasibility given the answers. It supplies no choices to the app.

Run `uv run --offline --frozen python -m evals.selection.compatibility` to reproduce the table without photos or models.
