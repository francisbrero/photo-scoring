# Which part of a familiar scene changed?

## Plan before matching · 21 December 2026

A reviewer can pick a bird feeding a chick and skip a different pose of the same bird. The [regional model](REGIONS.md) lets several areas match the same patch of any of four other photos. Instead, compare two photographs at a time and **use each part exactly once**. Measure how much one area changed given that the rest of the scene matches well. This also distinguishes a picture with new content from one that just moves the subject.

### Inputs and correspondences

Use the 16 unit vectors per photo from the [frozen spatial measurements](REGIONS.md#measurements) on 430 development and training trips. Preserve the same file identities, five regional folds and two original edits. Use no other albums, annotations, private pictures or test results. No reference choices inform the matching or the choice of neighbors. As before, Amsterdam is excluded from fitting.

1. Within each album subtract the mean vector of all 1,600 areas and normalize each result. Compute the cosine of every cell with each cell from a different photo. For each of 4,950 pairs find a [linear assignment](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html) maximizing the sum of those cosines. This equal-mass calculation is related to [matching regions for image comparison](https://arxiv.org/abs/2003.06777). Apply no distance penalty. Use ascending digest order for the two frames and row-major order for their cells. Use the inverse assignment for the opposite comparison.
2. The mean matched cosine ranks the other 99 frames. Use the nearest four, resolving exact ties by file digest. Separately compare the same neighbors by matching each cell to its original position, and by letting each cell choose its closest match without any restriction. Hold the neighbors fixed across all three variants.
3. For each neighbor let `s` be the vector of sixteen matched cosines and `m` its mean. Give that neighbor a weight proportional to `exp(m / 0.08)`. Within it weight the local changes in proportion to `exp((m − s) / 0.08)`. Each neighbor’s sixteen area weights sum to one. Use the original restored, uncentered unit vectors for the summaries below.

For each correspondence rule measure three vectors per photo. First take the weighted mean of the candidate's cells that changed. Second subtract the weighted mean of the matched cells of the neighbors. Third subtract the corresponding difference with equal weights on the sixteen cells within each neighbor. This last vector isolates changes beyond a general difference between photos. Include a fourth comparison giving the three vectors equal weight after scaling. As separate controls compare the average of all candidate cells and the difference between average candidate and neighbor cells under the one-to-one pairing.

### Decisions and checks

Use the [same residual fit](EVIDENCE.md) with one held region at a time. Center each vector across the trip and scale to unit root mean square length. Use the three previously defined target combinations and both correction weights. The primary proposal is the one-to-one difference after subtracting the equal-area contrast, weight 0.06, with the short and tall combinations for five and thirty respectively.

- At five, keep every released set of thirty. Recompute the [alternative opening](ALTERNATIVES.md) with each correction. Also run the [joint five-photo search](FIVE.md) using the same updated merit. Retain the corresponding sequential order among each group. Count close pairs. Separately keep the first fifteen unchanged and apply the correction after place fifteen with existing scene penalties.
- Before ranking, verify the assignment on small examples by exhaustive search. Check real pair optima against a separate algorithm, including examples with tied matches. Check orientation, weights, cell and frame order, the meaning of the equal-area contrast and every saved identity. Verify controls and independently check results. Inspect a few real matches to understand the measurements.
- Report the two original edits separately, changes, [recurring misses](PERSISTENT-MISSES.md), edits at nine, trips passing twice, and results on the 288 additional training trips with folds excluded. Follow the [same decision criteria](ALTERNATIVES.md#how-to-check-a-candidate). Only a qualifying method with no new close opening pair can justify a prospective test. No ranking changes on the strength of the visual examples.

## Findings

**The largest visual change can miss the decisive detail.** For the photograph of a bird feeding a chick, the area with the beaks received 25% of the weight against the closest frame. A section with the branch and the lower part of the bird received 35%. For a baseball photo where a player's face becomes visible, the square with that face received 11%. The square just above it received 34%. These weights compare the measurements in two images. They do not measure where an editor looked.

The one-to-one condition materially changed the matching. Over 172,000 comparisons to the nearest four neighbors, the unrestricted rule reused a location in 171,720. On average, it used 9.59 distinct locations of 16 on the other photo. Its average matched cosine was 0.054 higher. The extra constraint did little for selection.

- The primary thirty-photo decision found **2,401 of 2,840**, down nine. It recovered 20 choices but lost 29. At five the primary sequential decision found 658 of 1,420 (329 + 329), the joint one 660 (328 + 332). Their respective counts at ten were 1,422 and 1,423. The two openings had 15 and 14 close pairs.
- Among 84 variants, the best count at thirty was 2,408. Eleven of the [206 recurring misses](PERSISTENT-MISSES.md) ever came back, ten from below rank 40. Only one of the six unanimous misses did. In x056, a photograph of a column fragment in a field rose from rank 46 to 30 with `closestdifference-short-0.16`. The area with the grooves on the stone received 43% of the weight across the four comparisons. A photograph of a statue at rank 25 dropped out. All four editors picked the column, two of them also picked the statue. This method recovered 55 choices and displaced 62 across the development trips.
- No rule passed. We retained the app ranking. These are exploratory development measurements on existing data.

### Best results within each group

The opening comparison reorders the same 30 photos and counts exact matches at five and ten. Its unmodified [control](ALTERNATIVES.md) has 678 of 1,420 at five and 1,431 of 2,840 at ten. The coverage comparison keeps the first fifteen fixed. Its control is [the release](COVERAGE.md), with 2,410 of 2,840, 155 edits reaching nine and 53 trips reaching nine on both edits.

Each row shows the setting with the most matches at five and separately the setting with the most at 30. The columns from “Thirty” on describe that second setting. The last two columns check it on the other 288 training trips, with the corresponding region withheld. Those trips have 5,760 reference choices and 576 edits. The setting names give the input, the [target combination](CONTACT.md#results--21-december-2026) and the weight. The first table uses sequential selection. The joint search in the second table has an unmodified control of 684 at five and 1,433 at ten. Its separate coverage checks are identical to the first table.

| Measurements | Opening setting | Five / ten | Coverage setting | Thirty (first + repeat) | Gained / lost | Edits at nine | Trips twice | Other trips at 30 | Other edits at nine |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Controls | `plain-tall-0.06` | 666 / 1,426 | `plain-short-0.06` | 2,408 (1,215 + 1,193) | 18 / 20 | 149 | 47 | 4,868 | 308 |
| One to one | `assigneddifference-focus-0.06` | 663 / 1,426 | `assignedcontrast-tall-0.06` | 2,401 (1,212 + 1,189) | 20 / 29 | 151 | 50 | 4,867 | 309 |
| Same position | `positionarea-tall-0.06` | 657 / 1,423 | `positionarea-focus-0.06` | 2,408 (1,213 + 1,195) | 25 / 27 | 155 | 52 | 4,881 | 306 |
| Closest | `closestdifference-tall-0.06` | 663 / 1,424 | `closestdifference-short-0.06` | 2,407 (1,214 + 1,193) | 21 / 24 | 151 | 49 | 4,868 | 310 |

| Group | Joint opening setting | Five (first + repeat) | Ten | Close pairs | Other trips at five |
| --- | --- | ---: | ---: | ---: | ---: |
| Controls | `plain-tall-0.06` | 668 (338 + 330) | 1,428 | 15 | 1,309 |
| One to one | `assigneddifference-tall-0.06` | 664 (334 + 330) | 1,421 | 15 | 1,312 |
| Same position | `positionjoint-tall-0.06` | 661 (333 + 328) | 1,424 | 14 | 1,309 |
| Closest | `closestdifference-short-0.06` | 664 (335 + 329) | 1,426 | 15 | 1,312 |

### Checks

The [correspondence code](changed_areas.py) needs SciPy for the assignment. [Small exhaustive checks](../../tests/test_editor_changed_areas.py) include conflicts, identical cells and permutations of the input. A second assignment algorithm agreed on the optimum for all 14,850 pairs across three training trips. On all 2,128,500 pairs, after permuting the columns to put the chosen assignment on the diagonal, the verifier found column prices such that no row gained by switching to another column after prices. This certifies the optimum because every possible assignment uses every column once. We also verified every reverse pairing.

Separate calculations checked the area, neighbor and equal-weight terms on the three training trips. An independent replay checked both openings and the coverage sets on all 430 trips for all 84 settings. For the joint decision it bounded each of the 142,506 sets using each photo’s highest observed merit over those settings, then calculated the exact utility under every setting for all potentially competitive sets.

Replay the retained comparisons, including both primary decisions, without images or models.

```sh
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/changed-areas-orders.json
uv run --offline --frozen python -m evals.selection.validation_screen --paired evals/selection/changed-areas-sets-orders.json
```
