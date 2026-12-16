# Comparing a frame to its closest match

Photographers often make several attempts at one shot. We tested whether comparing each frame with its nearest visual match helps find the exact keepers. This [experiment](neighbors.py) uses the [fixed rule](../../docs/plans/keeper-recall.md#can-head-to-head-preferences-improve-the-shortlist) from `a6c93c9`. It leaves the scores and photographs in the app unchanged.

## Screening results

Each shoot has its own budget of floor(30% × size). The reference order is the app’s 75/25 Apple Vision + Curator blend. Each column counts exact hits or the minimum review count for 90%. Every frame received a rating. We selected the comparison rule after many experiments on the first four shoots, development albums, burst development data and marked frame pilot. We then applied it once to the other eight known shoots and the remaining albums and bursts. These are regression results.

| Shoot | Slots | Keepers | Reference | Comparison | Reference to 90% | Comparison to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bicycles | 45 | 9 | 6 | 7 | 102 | 130 |
| Pavement | 95 | 8 | 5 | 5 | 269 | 277 |
| Lully | 15 | 11 | 3 | 5 | 41 | 40 |
| Gallery | 71 | 14 | 6 | 8 | 199 | 219 |
| **First four** | **226** | **42** | **20** | **25** | **611** | **666** |
| At night | 37 | 8 | 2 | 2 | 114 | 117 |
| Six walks | 265 | 14 | 3 | 7 | 686 | 718 |
| Les Junies | 55 | 9 | 2 | 2 | 137 | 140 |
| River walk | 33 | 8 | 5 | 6 | 80 | 77 |
| Cottage | 45 | 10 | 8 | 7 | 58 | 82 |
| Local portraits | 38 | 8 | 4 | 5 | 123 | 127 |
| Remembered places | 20 | 8 | 3 | 3 | 57 | 60 |
| Malvern Hills | 19 | 10 | 3 | 3 | 47 | 49 |
| **Other eight** | **512** | **75** | **30** | **35** | **1,302** | **1,370** |

The comparison recovered 60 of 117 submissions across the twelve shoots. No individual project reached 90%. The combined prefix required for 90% on each project **increased** by 123 reviews. A small gain at one cutoff can hide the cost of pushing individual keepers much further down.

| Other check | Choices | Reference | Comparison |
| --- | ---: | ---: | ---: |
| Owner-rated development | 205 | 142 | 142 |
| Owner-rated second split | 143 | 92 | 92 |
| Marked contact sheet pilot | 10 | 2 | 4 |
| Crowd burst development | 60 | 16 | 21 |
| Crowd burst test | 152 | 52 | 54 |

Every owner album had a median nearest similarity at or below 0.91. With so few close matches, the rule leaves the order alone. Performance outside comparable collections remains unproven.

## Independent check on four more photographers

**Keep this method in the benchmark.** The comparison recovered 17 of 36 choices (47.2%). The existing blend found 16 (44.4%). The difference of 2.8 percentage points falls short of the [five-point threshold](../../docs/plans/keeper-recall.md#independent-check-of-nearest-neighbor-comparisons) set before the test. Only the promenade improved, and its prefix for 90% became 15 frames longer. Neither ranking met the goal on any project.

| Published project | Frames | Slots | Choices | Blend | Comparison | Blend to 90% | Comparison to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Decisive moment | 56 | 16 | 7 | 3 | 3 | 45 | 45 |
| B · Promenades | 217 | 65 | 8 | 3 | 4 | 144 | 159 |
| C · Square mile (Burns) | 109 | 32 | 9 | 5 | 5 | 98 | 89 |
| E · Square mile (Virginia) | 62 | 18 | 12 | 5 | 5 | 46 | 46 |
| **Total** | **444** | **131** | **36** | **16** | **17** | **333** | **339** |

The [orders](../shoots/neighbors-orders.json) commit to all six rankings of every exposure. An independent AI editor working in a fresh context saw all 20 numbered grids in content-hash order. It received [one editing instruction](../shoots/editor.py) and the project sizes and budgets. It had no access to the photographer, brief, galleries, filenames, code, scores or any answers. The [editor's choices](../shoots/editor-picks.json) are one-based grid positions. We published both predictions at `7ed4564` before releasing the [36 photographer choices](../shoots/neighbors-picks.tsv). All 24 complete orders reproduced from a second download of the unmarked sources. No method skipped a frame.

| Method | A | B | C | E | Found / 36 | Total to 90% | Shortlist shared with editor / 131 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 3 | 3 | 5 | 5 | 16 | 333 | 47 |
| Neighbor comparison | 3 | 4 | 5 | 5 | 17 | 339 | 43 |
| Apple Vision | 3 | 2 | 4 | 5 | 14 | 367 | 48 |
| Curator | 1 | 5 | 5 | 6 | 17 | 345 | 45 |
| Quick Portfolio | 1 | 8 | 4 | 5 | 18 | 236 | 42 |
| Technical quality | 3 | 7 | 6 | 3 | 19 | 266 | 46 |
| Independent AI editor | 3 | 4 | 7 | 6 | 20 | — | — |

The editor had no full ranking, so it has no prefix result. Quick Portfolio met the goal on B alone (8/8 by review 63). A uniform shuffle would recover 10.5 of the photographer picks and share 38.7 frames with the editor on average. For the blend, 10 of the 47 shared photos were actual submissions. Even the independent editor missed 16 submissions. One reviewer, a few small assignments and low-resolution sheets cannot establish the best model for a new photographer.

### Replay with the eight desktop rankings

This follow-up includes methods and grouping settings tried after opening the answer key. The four project columns use the plain order. Each **To 90%** counts the total number of photos needed to reach 90% separately in A, B, C and E. Every method had all 444 scores.

| Ranking | A | B | C | E | Found / 36 | To 90% | Grouped / 36 | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 3 | 3 | 5 | 5 | 16 | 333 | 16 | 312 |
| Apple Vision | 3 | 2 | 4 | 5 | 14 | 367 | 15 | 334 |
| Curator | 1 | 5 | 5 | 6 | 17 | 345 | 19 | 303 |
| Qwen · Portfolio | 1 | 8 | 5 | 3 | 17 | 236 | 17 | 243 |
| Qwen · Standout | 1 | 8 | 3 | 5 | 17 | 240 | 17 | 240 |
| Quick · Portfolio | 1 | 8 | 4 | 5 | 18 | 236 | 20 | 216 |
| Quick · Standout | 1 | 7 | 2 | 3 | 13 | 294 | 13 | 261 |
| Technical quality | 3 | 7 | 6 | 3 | 19 | 266 | 20 | 238 |

Both Qwen options found all eight promenade submissions, but each missed six of the seven picks on project A. Qwen Portfolio shared 50 of its 131 choices with the independent AI editor. Eleven of those shared photos were actual submissions. Qwen Standout shared 46, including ten submissions. Grouped Quick Portfolio and grouped Technical quality both matched the editor’s overall count. The [interactive report](REPORT.md) shows exactly how much the lists overlap.

### Input and reference checks

The first four eligible projects came from coursework. The study includes every distinct exposure on the published sheets. Some authors processed images before publication or have gaps in camera numbering. We cannot confirm that every shutter press appears. Each target is the **same exposure** as the published print. Resolution, crop or processing may differ. The app uses the stricter byte-identity check for personal originals.

- **A** · [Laura Caldwell’s photos](https://lauraslearninglog1.wordpress.com/2018/07/18/the-decisive-moment-photos/) and [unmarked PDF](https://lauraslearninglog1.wordpress.com/wp-content/uploads/2018/07/contact-sheet.pdf). Each frame uses two embedded JPEG sections with a clockwise turn. Four scales of whole-frame comparison agree. Two distinct scenes share camera number 0021. The marked choice corresponds to the second scene.
- **B** · [Dawn Tomlin’s project](https://dawntomlincreativeartist.wordpress.com/2021/07/04/the-indecisive-moment-workflow/). Use the unmarked v1 sheets and the eight final gallery photos. Treat the adjacent JPEG and RAW renderings of P1088954 as one exposure, retaining the first. Printed camera IDs identify the choices. Four image scales confirm those correspondences after adjusting for gallery crops.
- **C** · [John Burns’s original submission](https://eyvlearninglog.wordpress.com/2018/07/15/assignment-1-submission/) and [seven sheets](https://eyvlearninglog.wordpress.com/2018/07/15/assignment-1-contact-sheets/). Use the full row height even for very bright skies. Convert Adobe RGB to sRGB before stripping metadata. High-pass luminance registration confirms all nine choices at five resolutions.
- **D** · Excluded [an earlier candidate](https://alanlarsenocablog1.wordpress.com/2017/06/04/assignment-5-photography-is-simple/) before ranking. The author had deliberately removed landscape-oriented photos.
- **E** · [Virginia’s submission](https://virginiaocalearningblog.wordpress.com/2014/09/28/assignment-1/), [mixed PDF](https://virginiaocalearningblog.wordpress.com/wp-content/uploads/2014/09/contact-sheets1.pdf) and [12 prints on pages 2–13](https://virginiaocalearningblog.wordpress.com/wp-content/uploads/2017/02/virginia-513413-square-mile-20140922-assignment-1.pdf). The 89 renderings include 27 suffixed edits. Only the two uninterrupted sequences of 25 and 37 unsuffixed originals entered scoring. We received the 62 streams in isolation before predictions. Afterward we verified the exact byte ranges and the printed counter and date for each exposure against the PDF. Luminance and high-pass checks at 20, 24, 32 and 40 pixels agreed on the matching exposure for each exhibit. One comparison required accounting for rotation and cropping. The smallest candidate is only 151 × 98 after inset. These checks are specific to this source.

The [source manifest](../shoots/neighbors-sheets.json) fixes the JPEG or PDF hashes, byte ranges, cell bounds and normalized collection digests. The answer file records the published rendering URL and its SHA-256, using the embedded JPEG for each gallery PDF page. The gallery alignment checks took place separately. No photographs are redistributed. Respect each photographer’s rights.

## Would perfect choices among retakes be enough?

**No, under the tested definition of a retake.** The Mac blend missed 87 submissions from the 16 published shoots. Only 27 had a shortlisted photo at or above 0.85 similarity. Even with the answers, at most 26 could replace a similar non-keeper. That would raise 66/153 to 92/153 and meet the 90% goal on just two shoots. Reaching the separate per-shoot targets still requires 55 more exact picks.

The [swap diagnostic](swaps.py) starts from the original ungrouped 30% shortlist. Protect every exact hit. Give each missed choice an edge to every eligible non-keeper slot on that list. A maximum bipartite matching assigns at most one incoming frame per slot and one slot per incoming frame. No chains or additions are allowed. The four rightmost columns below give **additional** recoverable picks for four separate definitions of eligibility. These are optimistic limits that use the answers.

| Starting ranking | Hits / 153 | Same detected group | Similarity ≥0.90 | ≥0.85 | ≥0.80 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 66 | 2 | 13 | 26 | 45 |
| Apple Vision | 61 | 3 | 13 | 27 | 47 |
| Curator | 69 | 1 | 18 | 29 | 43 |
| Quick Portfolio | 51 | 2 | 17 | 31 | 56 |

The first rule uses the app’s conservative burst detector. The three thresholds use the mean Vision and Curator cosine similarities from the neighbor study. On the [152 labeled test bursts](../bursts/README.md), 0.85 connected 449 of 573 true within-series pairs and 10 unrelated pairs. Relaxing to 0.80 connected 514 true pairs and 45 unrelated ones. The small public contact sheets may behave differently. Similarity alone cannot determine whether two images show the same moment.

On the seven owner albums, even perfect 0.85 swaps would recover only two more five-star photos (94/143). On the test bursts the blend reached 52/152 and the same hypothetical swaps added 13. The next ranking experiment needs to bring different moments into the shortlist as well as choosing better frames within them.

Run the diagnostic separately on each directory prepared for the [offline report](REPORT.md#recompute-from-the-source-material). The command below uses the populated caches and returns only counts. The first run may compute local Apple feature prints. Use `holdout` with `"$work/owners"` for the seven owner albums.

```sh
for study in shoots landscapes assignments confirmation neighbors bursts; do
  uv run --frozen --offline --extra curator python -m evals.selection.swaps \
    --study "$study" --data "$work/$study"
done
```

## Switching rankings when retakes are frequent

The [next experiment](../../docs/plans/keeper-recall.md#can-we-tell-when-to-use-a-different-combination-of-scores) changes the starting score as well as the comparison. If median nearest similarity is above 0.91, average the percentiles for Vision, Curator and Technical quality. Add the same adjustment as before, round the final value to 12 decimal places to remove numerical tie noise and apply the app’s single-photo-per-burst pass. Otherwise return the ungrouped Apple Vision + Curator ranking unchanged.

These are **retrospective checks**. The first four shoots, development owners and development bursts were used to choose the method. Each result shows exact hits in the same 30% budget. The last three columns count photos needed for 90%, summed across shoots.

| Study | Switched | Picks | Blend | Grouped Curator | Switch | Blend to 90% | Grouped to 90% | Switch to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First four | 4/4 | 42 | 20 | 22 | 24 | 611 | 488 | 544 |
| Landscapes | 2/2 | 22 | 5 | 10 | 9 | 800 | 808 | 611 |
| Assignments | 3/3 | 27 | 15 | 11 | 14 | 275 | 258 | 321 |
| Follow-up assignments | 3/3 | 26 | 10 | 13 | 12 | 227 | 169 | 197 |
| Four more photographers | 2/4 | 36 | 16 | 19 | 20 | 333 | 303 | 266 |
| **All 16** | **14/16** | **153** | **66** | **75** | **79** | **2,246** | **2,026** | **1,939** |

No shoot reached the goal using the switch. No owner album triggered it. It ranked 76/152 crowd burst winners first versus 68 for the blend and 77 for Curator alone. The pooled burst budget of 148 frames contained 57, 52 and 53 winners respectively. This is a reason to run a [separate confirmation](../../docs/plans/keeper-recall.md#confirmation-on-new-photographers).

Add `--adaptive` to the neighbor command below to run this experiment. It reports the switch decision on each collection and the grouped Curator control. With `--freeze` the digest covers all eight complete orders **and** the decision. Omitting `--adaptive` retains the original six-order digest.

## Confirmation with four new photographers

**Keep the switch out of the app.** It recovered 15/38 submitted exposures in 299 reviews, one more than the Mac blend. The [predeclared rule](../../docs/plans/keeper-recall.md#confirmation-on-new-photographers) required a gain of five percentage points, gains on at least two shoots and at least as many hits as grouped Curator. The gain was 2.6 points on one shoot. Grouped Curator recovered 17. The switch helped the cost of reaching 90%, reducing it from 762 to 676 reviews. That would still require seeing 67.5% of the photos and knowing where to stop.

| Published shoot | Photos | Budget | Picks | Switched | Blend | Grouped Curator | Switch | AI editor | Blend to 90% | Switch to 90% |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Walthamstow | 261 | 78 | 7 | Yes | 4 | 4 | 4 | 7 | 176 | 158 |
| B · Bournemouth | 389 | 116 | 7 | Yes | 2 | 4 | 3 | 4 | 365 | 297 |
| C · The Valley and Prideaux | 155 | 46 | 12 | No | 2 | 5 | 2 | 7 | 110 | 110 |
| D · Gloucester to Cardiff | 197 | 59 | 12 | No | 6 | 4 | 6 | 9 | 111 | 111 |
| **Total** | **1,002** | **299** | **38** | **2/4** | **14** | **17** | **15** | **27** | **762** | **676** |

Across the four shoots, the switch found two picks the blend missed and lost one it had found. The independent editor saw all 42 numbered grids without photographers’ names, assignments, ratings or answers. It could distribute each shoot’s budget freely across those grids. It agreed with the switch on 123 of the 299 photos, including 12 submitted frames. Only the editor reached the target on a project, with 7/7 on A. It supplied a shortlist, so we cannot measure the cost of a longer prefix for the editor.

The [source manifest](../shoots/dense-sheets.json) covers all cells on the 34 unmarked sheets in the four published pools. These are coursework submissions. They may omit other exposures that the photographers kept. For each artist we used the original submission before later rework. We published the [eight full orders and switch decision per shoot](../shoots/dense-orders.json) in `f1e580b`, the [editor’s selections](../shoots/dense-editor.json) in `cd8139b` and the [64 desktop orders](../shoots/dense-desktop.json) in `641db44`, storing hashes for the orders. Only then did we open the [38 matches](../shoots/dense-picks.tsv). The key matched the SHA-256 digest recorded in advance. All 38 image IDs matched a separate extraction. The full [desktop comparison](REPORT.md#four-new-shoots) is separate from the earlier 16.

### Matching the submitted photographs

An independent reviewer used the posted galleries only to identify the exact exposures. The model inputs are sRGB crops with borders and metadata removed. For 33 submissions, luminance and high-pass correlations at 16, 24, 32 and 48 pixels all matched the same exposure. For five harder matches the reviewer also aligned the gallery image with the candidates and checked distinctive regions across scales. None of the edited gallery images were scored.

- **A · Emma Leonard.** [A Day in Walthamstow](https://emma519041.wordpress.com/2019/03/25/assignment-1-square-mile/) includes 13 sheets of 20 and a final frame. After alignment, the rowers and paddles in the third submission matched frame 93 over 92. A detail check on the bus distinguished 156 from 155.
- **B · Ed Lloyd.** The [seven Bournemouth submissions](https://edlloydphotography.wordpress.com/2018/03/06/assignment-3-the-decisive-moment/) come from three outings on [eleven street sheets](https://edlloydphotography.wordpress.com/2018/03/06/contact-sheets-decisive-moment/). The separate abandoned timer experiment was excluded. There are 339 crops at 110 × 71 pixels and 50 at 46 × 71. A wall alignment excluding the shadow in the seventh image confirmed frame 19 over 18 using the shadow itself. This resolution limits conclusions about full-size images.
- **C · Heather Wade.** The [original Square Mile series](https://heatherwadeocablog.home.blog/assignment-1/) comprises 95 Valley and 60 Prideaux frames. The IDs continue across the two sets. The contact sheets stretch some images. Registration confirmed frames 37, 81 and 87 despite cropping or aspect changes.
- **D · Anne Bryson.** All 197 exposures on the [outbound journey](https://annebrysonland.wordpress.com/2018/11/16/assignment-2-preparation-contact-sheets/) count, including overexposed and motion-blurred frames. The [final selection](https://annebrysonland.wordpress.com/2018/11/18/assignment-2-preparation-the-final-selection/) and [submission for feedback](https://annebrysonland.wordpress.com/2018/11/22/assignment-2-a-journey-draft-for-tutor-feedback/) use identical files in the same order. A later revision covers a different journey.

This is a convenience sample. For example, two other photographers had bracketed exposures or close crops that could not be separated reliably. Those collections were excluded before scoring.

### Replay the confirmation

Prepare the pinned projects, reproduce the order digests and compare against the answers. Apple Vision can give different results across OS or CPU revisions. A mismatch means the reproduced order differs from the original experiment. See the [full replay](REPORT.md#recompute-from-the-source-material) to check Qwen and the desktop digests as well.

```sh
data="$HOME/.cache/photo-score-dense"
uv run --frozen --extra curator python -m evals.shoots.projects "$data" --study dense
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study dense --data "$data" --adaptive --score --freeze > "$data/orders.json"
diff -u evals/shoots/dense-orders.json "$data/orders.json"
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study dense --data "$data" --adaptive
uv run --frozen --offline --extra curator python -m evals.shoots.editor --study dense --data "$data"
```

## Reproduce

Use the [shoot instructions](../shoots/README.md), [owner albums](README.md), [burst instructions](../bursts/README.md) or [pilot](../frames/README.md). Run Quick and Apple Vision + Curator for the entire collection first. The command below uses the offline ratings and generates [Apple Vision feature prints](https://developer.apple.com/documentation/vision/vngenerateimagefeatureprintrequest) for the unmarked candidates, stored only in the benchmark cache. We used macOS 26.7.3 on arm64, feature print revision 2 with scale fill, and the same Curator vectors and technical ratings as the app.

```sh
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study shoots --data "$shoots"
```

Choose `landscapes`, `assignments`, `confirmation`, `dev`, `holdout`, `burst-dev`, `bursts` or `frames` with the respective prepared directory to run the other checks. `--freeze` emits a digest of all complete orders before accessing any answer keys. All frames must have scores. No photo may be dropped to complete a run.

For the new check, install the optional Curator runtime and weights first. The first command downloads 57,520,882 bytes of unmarked inputs and mixed source material into a separate directory. Subsequent commands can run offline. Use `--offline` on the first command to repeat verification from saved sheets.

```sh
data="$HOME/.cache/photo-score-neighbors"
uv run --frozen --extra curator python -m evals.shoots.projects "$data" --study neighbors
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study neighbors --data "$data" --score --freeze > "$data/orders.json"
diff -u evals/shoots/neighbors-orders.json "$data/orders.json"
uv run --frozen --offline --extra curator python -m evals.selection.neighbors --study neighbors --data "$data"
uv run --frozen --offline --extra curator python -m evals.shoots.editor --data "$data"
```

To see precisely what the editor saw, append `--panels "$data/panels"` to the last command, choosing a new directory. That command reads candidates alone and prints the budgets and instruction. A new review can give a different result. Only the frozen selections above are part of this test.
