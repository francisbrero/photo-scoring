# Can early decisions identify which ranking to trust?

The [earlier feedback test](PERSONALIZATION.md) made photos similar to previous keeps more attractive. Here the photographer’s choices change how much the system trusts different criteria during one shoot. This is an offline simulation. Photo Scorer does not learn from blind reviews.

[Repeat results](#repeat-results) · [Per-collection breakdown](#by-collection) · [Reproduce](#reproduce)

## What counts as a review

On each turn the policy commits to one unseen photograph. Only then can it ask the simulated reviewer whether that frame was a keeper. Every choice, including the first one, uses a slot. The policy never receives a count of the shoot’s keepers. Scoring uses exact content IDs and a separate floor of 30% of each collection. We replay the decisions a second time to measure how many reviews it would take to reach 90% recall. That longer replay must have the same initial shortlist. Its later hits receive no credit.

## Development

On 16 public student projects and seven owner-rated albums we tried 128 feedback rules. We varied the criteria, how strongly the policy trusted its prior, how much it learned per decision and whether it asked after one picture or a batch of 5%. Two criteria both used the name “portfolio” in a preliminary run. We separated the library score and the text criterion, repeated the entire screen and verified the selected rule against that corrected replay. The same rule led both screens. Five qualified after correction.

| Group | Policy | Exact hits | Total reviews to 90% | Collections passing |
|---|---|---:|---:|---:|
| 16 projects, 869 slots | Apple Vision + Curator | 66/153 | 2,246 | 0 |
| | Fixed mixture | 78/153 | 2,315 | 0 |
| | With decisions | 85/153 | 2,186 | 0 |
| 7 albums, 410 slots | Apple Vision + Curator | 142/205 | 851 | 0 |
| | Fixed mixture | 133/205 | 775 | 0 |
| | With decisions | 145/205 | 763 | 1 |

The screen required eight more submissions than the usual 75/25 Apple Vision and Curator blend, four more than the identical policy with feedback off, no fewer owner choices than either, and a lower total cost to reach 90% on each group than either. More projects had to improve than decline. We chose the qualifying rule with the highest sum of the two groups’ exact recall rates. The development results are optimistic.

## Policy fixed for the repeat

The [evaluation code](feedback.py) ranks each collection by 30 criteria. Six come from the blend, Apple Vision, Curator, Quick Standout, Technical quality and Quick Portfolio. The remaining 24 compare each Curator embedding with 17 pairs of generic descriptions and seven combinations. No descriptions name a project, place, object or photographer.

1. For each criterion, center the within-collection midrank percentiles at zero and scale by √12. Multiply by 0.8 divided by the greater of 0.25 and the population standard deviation. Fit the intercept of a logistic curve three times to get mean probabilities of 3%, 10% and 20%. These are possible overall keeper rates chosen in advance.
2. Give the usual blend a prior weight of 25% and distribute 75% equally among the other criteria. Split each weight equally among the three rates.
3. Choose the unseen frame with the highest weighted probability of a keep. Break exact ties in ascending content order. After the decision, multiply each weight by the probability it assigned to that observed outcome raised to 0.35. Normalizing the weights leaves the order unchanged.
4. Compare with the usual blend and the same mixture with weights fixed. Repeat 999 times with feedback shuffled within each shoot, including the same number of keeps. The shuffled decisions drive the policy while true choices determine the hits. Sum corresponding trials across collections within each group.

## Repeat criteria

These are previously studied data. They can rule out a change, and a successful result would still require an independent prospective test. Since the choices affect later turns, we freeze the policy and the [input score matrices](feedback-inputs.json) instead of a final ranking.

On the ten repeat projects from [dense shoots](NEIGHBORS.md), [later projects](HISTORY.md) and [profile pairs](PROFILE.md), require at least five more exact selections out of 88 than **both** controls and a greater number of projects improved than harmed against each. On the [seven reserve albums](README.md), require at least as many five-star photos as each control. Require fewer total reviews to reach 90% than either control in both groups. The exact matches in each group must exceed the 95th percentile of the 999 shuffled totals.

## Repeat results

**Keep the experiment out of the app.** In the first 30%, decisions recovered 47 of 88 submitted photos and 100 of 143 five-star photos. Every collection fell short of 90% recall with all three methods. Two checks also failed on the ten projects.

1. Reaching 90% on each project would have taken 1,106 reviews in total. The same mixture with feedback off needed 1,089, or 17 fewer. For example, on Dense B the policy found one fewer submission in budget and required 20 more reviews.
2. The 47 hits tied the 95th percentile of the shuffled-feedback trials. The mean was 43.14 and 57 of 999 equaled or beat the real decisions. On the owner albums the mean was 84.84, the 95th percentile was 91, and no shuffled trial reached 100.

The policy improved six projects and hurt three compared with the Apple Vision and Curator blend. Compared with the fixed mix it improved four and hurt one. On albums it improved five and hurt two versus the blend, and improved five with two ties versus the fixed mix. This is a replay on previously studied collections. Owner ratings are a proxy for keeper choices.

### At smaller budgets

The 5%, 10% and 20% checks are descriptive. A short review stops at the corresponding prefix of the same sequence. Each collection has its own cutoff rounded down. At 5%, feedback lost three five-star photos relative to the blend despite gaining eight at 30%.

| Group | Cutoff | Slots | Blend hits | Fixed hits | Feedback hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Projects | 5% | 71 | 5 | 5 | 7 |
| | 10% | 148 | 11 | 14 | 14 |
| | 20% | 300 | 24 | 30 | 31 |
| | 30% | 452 | 36 | 42 | 47 |
| Albums | 5% | 71 | 24 | 18 | 21 |
| | 10% | 145 | 36 | 39 | 41 |
| | 20% | 291 | 74 | 69 | 77 |
| | 30% | 438 | 92 | 85 | 100 |

### By collection

Each method shows **hits in the 30% budget / reviews needed for 90%**. The second number counts the entire prefix, including the initial review. We checked all 17 score digests against `ab95c04` before loading answers. A second implementation reproduced both the fixed and interactive orders in full.

| Collection | Photos | Picks | Slots | Blend | Fixed | Feedback |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense A | 261 | 7 | 78 | 4 / 176 | 2 / 159 | 2 / 156 |
| Dense B | 389 | 7 | 116 | 2 / 365 | 3 / 347 | 2 / 367 |
| Dense C | 155 | 12 | 46 | 2 / 110 | 6 / 104 | 6 / 106 |
| Dense D | 197 | 12 | 59 | 6 / 111 | 6 / 109 | 8 / 113 |
| Caldwell | 43 | 10 | 12 | 5 / 21 | 7 / 27 | 7 / 24 |
| Davis | 201 | 6 | 60 | 1 / 188 | 3 / 119 | 5 / 112 |
| Ballot | 96 | 10 | 28 | 3 / 83 | 5 / 69 | 5 / 69 |
| Shadow | 94 | 6 | 28 | 3 / 86 | 2 / 85 | 2 / 88 |
| Studio | 33 | 8 | 9 | 5 / 31 | 3 / 31 | 4 / 33 |
| Town | 54 | 10 | 16 | 5 / 36 | 5 / 39 | 6 / 38 |
| **Projects** | **1,523** | **88** | **452** | **36 / 1,207** | **42 / 1,089** | **47 / 1,106** |
| Album 02 | 200 | 11 | 60 | 8 / 92 | 5 / 122 | 9 / 68 |
| Album 04 | 200 | 22 | 60 | 14 / 132 | 13 / 90 | 17 / 77 |
| Album 08 | 214 | 15 | 64 | 10 / 135 | 12 / 89 | 13 / 71 |
| Album 10 | 222 | 23 | 66 | 17 / 120 | 16 / 131 | 18 / 112 |
| Album 11 | 217 | 22 | 65 | 14 / 150 | 16 / 161 | 16 / 143 |
| Album 12 | 213 | 27 | 63 | 14 / 197 | 13 / 191 | 13 / 176 |
| Album 14 | 200 | 23 | 60 | 15 / 101 | 10 / 127 | 14 / 100 |
| **Albums** | **1,466** | **143** | **438** | **92 / 927** | **85 / 911** | **100 / 747** |

## Reproduce

Use the verified, unmarked collections from the studies above. Prepare the Apple Vision, Quick and Curator caches using `--score` once on a compatible Mac with Curator installed. The [text encoder](../shoots/briefs.py) is the same pinned revision as the brief study. The download fetches the tokenizer and encoder only. The evaluation runs offline.

```sh
uv run --frozen --extra curator --with tokenizers==0.22.2 python -m evals.shoots.briefs --weights "$weights" --download
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.selection.feedback \
  "$work/dense" --study dense --weights "$weights" --freeze
```

Repeat with `later`, `profile` and `holdout`, using the REAL-CUR root for `holdout`. Check each digest, then omit `--freeze` to simulate the decisions. Each result includes the exact hits, reviews needed for 90%, a pass flag and the shuffled hit counts. Sum `by_cutoff` within each group for shorter budgets. For the control, sum the arrays of 999 shuffled hits elementwise across the group, then take the 95th percentile of those totals. Model or operating system changes can alter the input digests.
