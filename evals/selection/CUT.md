# Which photograph would an editor cut?

## Plan before decoding preferences · 21 December 2026

A reviewer can object to seeing two similar pictures in five slots. To reduce repetition it also matters which one is removed. Use existing grades to ask whether the earlier frame in the app is the one the reviewers would keep. Check this separately against decisions made while looking at a whole trip.

### Inputs

Use the [released positions](ALTERNATIVES.md) and the two original edits on 142 development trips, including Amsterdam. Do not fit anything from the grades. The [pair review](STORIES.md) stores raw L, R and T answers with the smaller and larger frame numbers. The left photo is **not** necessarily the smaller number. Rebuild the first display order from the first SHA-256 byte of `story-test/v1/{trip}/{i}/{j}/side`, reversing the pair for a value below 128. For the additional pairs seen only in the [reference review](story-references.json), substitute `reference-test` for `story-test`. The second reviewer saw the opposite order. Check both procedures against the original display records before comparing decisions.

### Measurements

- Report the 1,420 pairs in the app’s opening and each original opening separately. For the app, split out the pairs both reviewers would avoid repeating and those both called near substitutes. Also report disagreements over the repetition grade. Pairs can occur in more than one opening. Count once per opening, with separate totals over all 3,788 unique judgments. The extra judgments include two alternative development methods. Leave training and test trips out.
- Where both reviewers would publish the same photograph, count how often it was higher in the app. Separately count individual non-tie decisions agreeing with that ordering. For each original edit, report whether it took both photos, neither photo, just the higher or just the lower from the app. If it took only one, check how often it agreed with the two reviewers when they agreed with one another. Do this for both five and ten. No preference can change the reference edit.
- For each original opening, check how often the existing app showed the preferred photograph alone, the other alone, both or neither by 30 slots, given agreement on which to keep. Describe these patterns without attributing differences to position alone. Reference editors chose a whole sequence. The pair graders had only two options.
- Preserve the fixed exact-frame budget. These comparisons diagnose how much a repetition rule could rely on the current order. An after-the-fact preference cannot improve the reported recall.

### Matched comparison

The first count gave the primary editor 54 higher-ranked choices out of 69 repeated pairs with one survivor. When both pair reviewers agreed, the primary editor kept their favorite 50 times out of 56. Those denominators are different. As a secondary check, count **on those same pairs** how often the app ranked the survivor higher. Separate cases where the pair reviewers and app agreed from the cases where they preferred opposite frames. Report this for each edit and budget. Never add those overlapping pairs to the recall total.

## Results

**Both full edits kept the lower-ranked picture in the two clearest duplicate pairs in the app’s opening.** Both pair reviewers called these frames near substitutes. On x007 the app ranked portrait 14 first and portrait 100 fourth. The pair reviewers split. Both full edits kept 100. On x050 frame 40 was first and frame 29 fourth. Both pair reviewers and both full edits preferred 29. These two examples are too few to estimate the general effect of removing near duplicates.

Across the broader set of **124 repeated pairs**, the pair reviewers agreed on their favorite 93 times. The app put that frame first in 68 cases and second in 25. They split on another 31. The app's order is useful, but a rule that always removes the lower-ranked photo would discard some strong choices.

### When a full edit included just one photograph

Among repeated pairs with a shared preference and exactly one survivor in the first full edit’s **five**, the pair reviewers’ favorite survived **50/56** times. The higher-ranked photo survived **44/56** times. The corresponding figures for the second edit were **44/50** and **40/50**. On the first edit there were just fourteen disagreements between the two predictions. The pair reviewers were right ten times, the app four. On the second edit it was seven to three. At ten, the first edit chose the reviewers’ favorite 42/52 times against 37/52 for the app. On the second it was 46/57 against 42/57.

These are deliberately restricted comparisons. They require two extra judgments and exclude pairs where the reviewers disagree. The same photographer, photo and scene can appear in more than one pair, and both reference edits see the same albums. This suggests testing a local preference predictor on plausible alternatives. It gives no extra credit to the current ranking and does not justify removing every repeat.

### How often was the higher-ranked photo preferred?

The last column counts pairs where both reviewers preferred the earlier photograph out of all the pairs where they preferred the same one. All 7,576 answers chose a side. Different grades include a difference between the two levels of repetition. The second and third rows are nested subsets of the first.

| Sample | Pairs | Both flag repeat | Both flag near | Different grades | Individual votes for higher | Shared choices for higher |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| App | 1420 | 124 | 2 | 55 | 1818/2840 | 766/1134 |
| App, both flagged a repeat | 124 | 124 | 2 | 2 | 167/248 | 68/93 |
| App, both flagged near substitutes | 2 | 2 | 2 | 0 | 1/4 | 0/1 |
| First edit | 1420 | 149 | 1 | 72 | 1854/2840 | 791/1148 |
| Second edit | 1420 | 138 | 0 | 68 | 1856/2840 | 785/1134 |
| All unique graded pairs | 3788 | 391 | 3 | 187 | 4853/7576 | 2063/3061 |

For the first edit’s five, the reviewers agreed on a favorite in 1,148 pairs. The app's shortlist of 30 included both frames in 988, only the favorite in 127, only the other in 27, and neither in six. For the second edit the corresponding figures were 986, 118, 27 and three out of 1,134. Many decisions here affect the opening sequence more than recall at 30.

### Matched counts

Higher and lower refer to the app’s order. The first four count columns cover the whole row. Matched requires exactly one survivor and agreement between the two pair reviewers. The last four columns split that subset by who predicted the survivor. An original edit always contains both pictures when the pairs were taken from its own five. The rows overlap.

| Pair sample | Edit and slots | Both | Higher only | Lower only | Neither | Matched | Both right | App only | Reviewers only | Both wrong |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| App | First 5 | 281 | 514 | 240 | 385 | 614 | 360 | 67 | 111 | 76 |
| App | First 10 | 571 | 427 | 227 | 195 | 538 | 271 | 86 | 92 | 89 |
| App | Second 5 | 295 | 458 | 264 | 403 | 597 | 335 | 57 | 137 | 68 |
| App | Second 10 | 567 | 420 | 246 | 187 | 546 | 277 | 78 | 104 | 87 |
| App, both flagged a repeat | First 5 | 18 | 54 | 15 | 37 | 56 | 40 | 4 | 10 | 2 |
| App, both flagged a repeat | First 10 | 36 | 48 | 18 | 22 | 52 | 33 | 4 | 9 | 6 |
| App, both flagged a repeat | Second 5 | 19 | 44 | 16 | 45 | 50 | 37 | 3 | 7 | 3 |
| App, both flagged a repeat | Second 10 | 31 | 48 | 20 | 25 | 57 | 38 | 4 | 8 | 7 |
| App, both flagged near substitutes | First 5 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| App, both flagged near substitutes | First 10 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| App, both flagged near substitutes | Second 5 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| App, both flagged near substitutes | Second 10 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| First edit | First 5 | 1420 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| First edit | First 10 | 1420 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| First edit | Second 5 | 473 | 521 | 197 | 229 | 601 | 362 | 87 | 83 | 69 |
| First edit | Second 10 | 767 | 415 | 147 | 91 | 463 | 257 | 92 | 54 | 60 |
| Second edit | First 5 | 473 | 526 | 192 | 229 | 590 | 359 | 79 | 78 | 74 |
| Second edit | First 10 | 783 | 382 | 152 | 103 | 436 | 229 | 85 | 46 | 76 |
| Second edit | Second 5 | 1420 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Second edit | Second 10 | 1420 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| All unique graded pairs | First 5 | 1420 | 1117 | 484 | 767 | 1313 | 767 | 165 | 225 | 156 |
| All unique graded pairs | First 10 | 2040 | 930 | 448 | 370 | 1138 | 579 | 201 | 173 | 185 |
| All unique graded pairs | Second 5 | 1420 | 1071 | 507 | 790 | 1318 | 762 | 159 | 241 | 156 |
| All unique graded pairs | Second 10 | 2014 | 956 | 453 | 365 | 1158 | 614 | 196 | 184 | 164 |

### Reproduce

The [replay](cut.py) reconstructs the first 30 with the [existing comparison](support.py) and appends the remaining 70 [held-out positions](cut-after-30.json) in case neither photo appears in the shortlist. The raw grades are unchanged. We verified all 7,576 decoded choices against the recorded display order, the checksums of the actual sheets and the original replies. An independent calculation using the full position arrays matched every count above, including the 24 comparisons with full edits. No images, downloads or app models are required for replay.

```sh
uv run --offline --frozen python -m evals.selection.cut
```
