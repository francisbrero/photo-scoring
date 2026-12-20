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
