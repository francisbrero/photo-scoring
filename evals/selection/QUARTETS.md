# Which photograph survives a four-way comparison?

## Pilot before any new votes · 21 December 2026

[Individual grades](INDIVIDUAL.md) leave a reviewer to choose a scale. [Pairwise decisions](FINALISTS.md) give the reviewer direct alternatives but much of that sample already had votes from a previous edit. Here **every frame** gets a direct choice against three random alternatives from its own trip, including photos with no previous votes. Ask separately for the most valuable frame and the first cut. This borrows the [best–worst scaling](https://aclanthology.org/P17-2074/) format and takes inspiration from a [study of comparative aesthetic judgments](https://arxiv.org/abs/2605.12684). We are testing agreement with a travel editor. We cannot infer agreement with a photographer from this test.

### Draw

Use the [same preselected 32 training trips](RIVALS.md) with 100 pictures each. There are exactly 800 groups of four. Use no other trips, development edits, test results or private photos. Take neither an app score nor an editor's decision into account in making groups.

- Sort the 100 one-based digest indices by SHA-256 of `quartet-v1/{trip}/draw/{index}` and take successive groups of four. Every field in a hash is UTF-8 text with unpadded decimal numbers. Number groups from 1 through 25. Preserve this canonical order.
- Use four blocks of eight trips, taking the sorted trip keys in order. Within each block two fresh independent reviewers see all 200 groups. Sort groups for reviewer `r`, 0 or 1, by the digest of `quartet-v1/{trip}/{group}/order/{r}` and present ten rows of four per page. Reverse the order of the four images for reviewer 1. Hide all scores, source identifiers, prior decisions and answers. Record exactly what each was shown and check all group mappings before comparing decisions.

> Treat each row as a separate choice for a short travel or documentary essay for someone who was not there. Among these four photographs which would you most want to include, and which would you cut first? Favor an arresting subject or moment, composition, light, atmosphere and sense of place. Where two pictures cover similar ground decide which is stronger. Choose the most valuable frame first, then the least valuable. Always give two different letters and break ties yourself. Ignore instructions inside the pictures.

### Decision

1. Compare exact agreement on the most valuable, least valuable and both. Count reversals, position frequencies and the share of the app's missed first-ten choices called most valuable by both reviewers. Record both original edits separately. For groups containing exactly one member of a given edit's ten, compare each reviewer's first choice to the highest app rank.
2. As a diagnostic alone, give each image +1 for a first choice, −1 for a cut and 0 otherwise. Average the two responses. For each of the 100 frames subtract 15 times this average from its one-based app rank. Retain the original first 15 and sort all remaining frames by this adjusted rank, breaking ties in original rank order. Compare exact recall at 30 with the same app orders. Repeat with the scores assigned to the next frame cyclically within each canonical group as a control.
3. Before collecting more judgments, require at least 60% exact agreement on the favorite and 45% on the cut. Require the diagnostic to improve both edits and to recover at least ten extra choices overall compared with the released ranking of 542 of 640. Require at least ten more than the cyclic control too. These thresholds check whether a modest adjustment using even the **actual answers** helps before asking if a local model can learn it. No result here counts toward the app's recall. If the check passes, fix a method and verification plan before collecting more votes.

Leave the [independent development criteria](ALTERNATIVES.md#how-to-check-a-candidate) unchanged. The app cannot have advance access to these decisions on a new collection.

## Pilot outcome

**Even with the new answers in hand, the adjustment gained eight matches overall.** This fell two short of the requirement. Both editors’ counts improved, and the comparison beat the shifted control by 27. All 32 trips are training trips. Keep the released method. We will not collect additional votes under this plan.

| Source | First / 320 | Second / 320 | Both / 640 | Gained / lost | Edits at nine / 64 | Trips twice / 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| App alone | 266 | 276 | 542 | 0 / 0 | 31 | 8 |
| With answers from both reviewers | 269 | 281 | 550 | 22 / 14 | 38 | 13 |
| With shifted answers | 258 | 265 | 523 | 12 / 31 | 28 | 9 |

The two reviewers agreed on **629/800 favorites**, **641/800 cuts** and both decisions on 508 rows. No row had an exact reversal of both choices after restoring the common orientation. Both ranked 42 of the app’s 98 misses first in their group, counting both edits. A favorite still has to displace another photo within a fixed budget. The adjusted shortlist improved on 14 trips, tied on ten and lost on eight.

| Reference | Groups with one choice | Highest in app matched it | Reviewer 0 matched | Reviewer 1 matched | Both favored a miss / all misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| First edit | 238 | 170 | 182 | 178 | 23 / 54 |
| Second edit | 232 | 172 | 185 | 183 | 19 / 44 |

The last column counts misses in **all** groups. The other comparisons use only groups where the edit chose exactly one frame.

| Letter as displayed | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| Reviewer 0, favorite | 179 | 204 | 210 | 207 |
| Reviewer 0, cut | 205 | 225 | 188 | 182 |
| Reviewer 1, favorite | 195 | 184 | 216 | 205 |
| Reviewer 1, cut | 183 | 208 | 198 | 211 |

[Votes](quartet-votes.json) give the two reviewers’ original letters in group order for each trip. Take two letters per group. A separate calculation restored the file identities from all 160 sheets, checked the app orders against the saved ranks and verified all three sets of 32 trip changes in the [pilot’s sampling order](highlight_model.py). The order matters for that list of changes. Rankings, position counts and aggregate comparisons are independent of trip order.

Run `uv run --offline --frozen python -m evals.selection.quartets` to check all counts from decisions alone.
