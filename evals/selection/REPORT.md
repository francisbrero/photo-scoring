# Comparing offline shortlists

For short travel edits, see the [separate comparison of Travel highlights and Apple Vision](HIGHLIGHTS.md). Personal reports accept Travel highlights and custom library weights. The published curves below keep their original eight methods.

Use **Selection benchmarks** on the desktop welcome screen to see **how many keepers a ranking recovers at a fixed review budget**. The report also runs as a standalone HTML file in a browser. Both versions work entirely offline, including on machines without Python or any of the models.

Choose **AI travel edits** for the [latest 15 trips](COVERAGE.md#fresh-result--20-december-2026). Scene coverage found **126 of 150 AI picks** at 30%, with eight trips meeting the per-trip goal. The [saved travel curves](coverage-results.json) also include SigLIP + Qwen, SigLIP and Apple Vision. Use **Collection** to view the [previous 23 trips](OPENING.md#new-trips--20-december-2026) or earlier studies. The photographer studies below use separate references.

The recall curve uses the same ten reference photos per trip at every budget. At 5%, Scene coverage found **46 of 150**. The separate five-slot comparison uses only the editor’s five strongest photos per trip. There the app found **30 of 75**. At ten slots the two edits shared **77 of 150**. All three comparisons require exact frames.

**Replay 91 trips** compares the [same four rankings](COVERAGE.md#replaying-all-91-trips) across all test trips. The replay includes the latest 15. Switch among **Original picks**, **New edit · Same order** and **New edit · Shuffled** to check how sensitive the measured recall is to an independent edit. The ranking stays fixed. Under **Fewest matches first**, choose a trip to review its results individually. With the original picks and grouping off, Scene coverage reached nine on 46 of 91 trips at 30%. A single budget high enough to find nine everywhere would have required 87 reviews per trip.

To regenerate the standalone file from the [saved aggregate counts](results.json), run this command from the repository root.

```sh
uv run --frozen --offline python -m evals.selection.report --out packages/release/Photo-Scorer-Selection-Eval.html
```

Open the file in a browser. The default comparison uses a 30% budget on each of the latest 15 travel albums. Change the budget to see how quickly the exact picks enter the shortlist. On a given collection, **To 90%** is the smallest prefix containing at least 90% of the picks. The replay shows the largest required budget across the selected trips. Other studies show the sum of those lengths. Both describe the cost *after* learning the answers. An everyday ranking has no way to know when to stop.

## What did a 30% shortlist recover?

**No method met the goal consistently.** Fourteen photographers chose 153 exposures out of 2,924 across 16 shoots. Rounding down within each shoot gives 869 reviews. The blend was our original candidate. Grouped Curator recovered the most submissions in this retrospective comparison, 75/153. Its best individual shoot reached 75% recall. The seven owner albums use a different reference, 143 five-star photos among 1,466 candidates with 438 review slots.

| Ranking | Found on shoots | Shoots meeting goal | Photos to 90% | Found with grouping | Shoots meeting goal with grouping | Owner favorites |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 66/153 (43.1%) | 0/16 | 2,246 | 64/153 | 0/16 | 92/143 |
| Apple Vision | 61/153 (39.9%) | 0/16 | 2,383 | 62/153 | 0/16 | 88/143 |
| Curator | 69/153 (45.1%) | 0/16 | 2,086 | 75/153 | 0/16 | 81/143 |
| Qwen · Portfolio | 49/153 (32.0%) | 1/16 | 2,343 | 55/153 | 2/16 | 54/143 |
| Qwen · Standout | 48/153 (31.4%) | 1/16 | 2,442 | 51/153 | 1/16 | 52/143 |
| Quick · Portfolio | 51/153 (33.3%) | 1/16 | 2,318 | 52/153 | 1/16 | 43/143 |
| Quick · Standout | 47/153 (30.7%) | 0/16 | 2,420 | 47/153 | 0/16 | 38/143 |
| Technical quality | 59/153 (38.6%) | 1/16 | 2,259 | 61/153 | 2/16 | 54/143 |

Only the two grouping columns prioritize one photo per detected burst. The other columns use the plain ranking. **Photos to 90%** sums the 16 separate lengths. None of the eight rankings met the goal on any of the seven owner albums, with either setting. The [study notes](../../docs/plans/keeper-recall.md) separate development cases from tests with predictions frozen before opening the submissions.

- **A heavier model can miss different picks.** Qwen Portfolio and Quick Portfolio shared 44 correct submissions. Qwen found five more that Quick missed and lost seven that Quick found. Both missed 97. One [failed Qwen review](../../docs/refresh.md#memory-use-on-apple-silicon) stayed in the denominator. The Quick and Qwen technical measurements agreed on all 5,972 candidates across the five public tabs, including the pixel-only fallback for that frame.
- **Check what grouping changed.** On the 16 shoots, deferring similar photos changed 166 of Curator’s 869 slots, gaining 12 picks and losing six. With the Mac blend, 152 slots changed, gaining three and losing five. A keeper test with grouping enabled shows the affected picks at your chosen cutoff.
- **Changing methods can only go so far.** Even selecting the best ungrouped method separately on each shoot after reading the answers would find just 88/153. Allowing either grouping setting raises that to 91/153. Only two shoots would meet the goal.
- **Merging shortlists costs extra reviews.** The union of the eight ungrouped 30% lists covered 2,109 photos (72.1%) and still missed 32 submissions. With grouping, it showed 2,094 and missed 28.
- **The target applies per shoot.** On a shoot with eight keepers, all eight are needed for 90%. With eleven keepers, ten suffice. Adding the sixteen individual thresholds gives 147 required hits. Even perfect reordering of the combined ungrouped lists would need at least 27 additional submissions from outside them. Each shoot contributes the larger of zero and its own shortfall. Extra hits on an easier shoot cannot cancel misses elsewhere.

## Four new shoots

We recorded the [complete orders](../shoots/dense-desktop.json) before checking the photographers’ submissions in four [separate projects](NEIGHBORS.md#confirmation-with-four-new-photographers). The app’s eight rankings each had 299 reviews across 1,002 exposures. All eight scored every exposure. None reached the target on any of these shoots, with either burst setting.

| Ranking | Walthamstow | Bournemouth | Valley and Prideaux | Train journey | Total | To 90% | Total with grouping | To 90% with grouping |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 4/7 | 2/7 | 2/12 | 6/12 | 14/38 | 762 | 15/38 | 694 |
| Apple Vision | 5/7 | 1/7 | 3/12 | 6/12 | 15/38 | 757 | 15/38 | 686 |
| Curator | 3/7 | 2/7 | 5/12 | 4/12 | 14/38 | 851 | 17/38 | 825 |
| Qwen · Portfolio | 1/7 | 2/7 | 7/12 | 8/12 | 18/38 | 722 | 19/38 | 699 |
| Qwen · Standout | 1/7 | 3/7 | 7/12 | 8/12 | 19/38 | 769 | 18/38 | 695 |
| Quick · Portfolio | 2/7 | 3/7 | 4/12 | 8/12 | 17/38 | 872 | 17/38 | 776 |
| Quick · Standout | 1/7 | 3/7 | 4/12 | 7/12 | 15/38 | 862 | 16/38 | 769 |
| Technical quality | 1/7 | 3/7 | 4/12 | 8/12 | 16/38 | 814 | 16/38 | 806 |
| Independent AI editor | 7/7 | 4/7 | 7/12 | 9/12 | 27/38 | — | — | — |

Qwen Standout recovered eight submissions that Quick Standout missed, lost four and missed 15 in common. A uniform random shortlist would average 11.3 hits, with at least 95% of draws between six and 17. These figures describe the four shoots. Picking the highest count across many methods after the fact overstates how well that method may do next time.

Even choosing whichever app ranking and grouping setting worked best on each shoot after reading the answers would find just 24/38. The independent AI editor made 299 selections after viewing every frame and found 27. It saw the same small reproductions, including 46 × 71 pixel portrait crops. It could compare the entire shoot before choosing. This single comparison cannot isolate the effect of model size, context or editing strategy.

The eight plain lists together found 36/38 in 760 reviews. That pooled result exceeds 90%, but the work exceeds the 299-review budget, and Bournemouth still falls short with six of seven. Choose **New shoots** to inspect the costs and overlaps per project.

## Measure your own collections

1. Decide on a ranking, burst setting and budget before looking at suggestions. In the [desktop app](../../packages/desktop/README.md#check-a-shortlist-against-your-picks), choose **Check my picks** on a fresh collection. Supply a folder of unedited originals you chose independently, or make a blind keep/pass decision for every frame. This full pass is a separate evaluation cost.
2. Run the test. In **Compare saved rankings**, choose a reference to see how many keepers each alternative gains and loses at the 30% budget. Changing this reference leaves your original test unchanged. Select a gain or loss to step through the exact keepers. Each extra photo you view counts once. Choose **Explore results** to open the report on that test. For a permanent copy of the counts, choose **Export comparison**. Alternatively use `uv run --frozen --offline photo-score compare -i ./photos --check-blind --csv > comparison.csv` with the same cache and completed review. The [CLI instructions](../../README.md#shortlist-a-folder) include keeper folders and built-in comparisons.
3. In the report, choose **Your tests** and open one unedited comparison CSV per shoot. Only methods with complete rankings in every selected export enter the combined table. Compare like burst settings together. Use the collection menu to inspect individual results.
4. Evaluate your preferred setup on another independent shoot. Finding the best method after seeing outcomes is useful for exploration. Late or changed choices on the same device are marked exploratory, including when a new set contains previously ranked photos. A high combined percentage can hide a failure on one shoot.

The chart and imported files show **projections** from rank alone. In the desktop app the original result above the chart includes any extra photos opened and the preview status when you opened the report. A projection can reach 90% even when a preview failed or you went over budget. Check the original result before counting a test as a success.

These files contain counts, settings and method names. They contain no photo IDs, thumbnails, paths or per-frame choices. Consequently the report cannot identify repeated or overlapping shoots. It numbers the files in the order received. **Clear results** or close the page to forget the imported counts. Nothing is sent or saved by the report.

**Explore results** plots the current test in 5% increments from the ranks of your keepers. The desktop sends a count for each point to the report. Your per-photo ranks stay in the review window. Moving the slider never opens another photo or runs a model.

Exports from 0.5.3 and earlier have no 5% count. Select a newer collection to enable 5% when combining old and new exports. The CSV measures the initial order at 5%, 10%, 20% and 30%, with the budget rounded down separately on every collection. The report uses only those recorded budgets for imported files. It does not record your interactions with previews. Opening alternatives, missed frames or additional batches can exceed the review budget even when the initial ranking meets both thresholds. The desktop tracks those extra frames during the review.

## Read the public evidence

| Tab | Collections | Independent reference |
| --- | ---: | --- |
| AI travel edits | 16 and 8 | Ten exact choices per 100 photos in [16 new trips](EDITOR-EXPANSION.md) and a separate [eight-trip test](EDITOR.md) |
| Photographer picks | 16 | Submitted exposures on the [first four](../shoots/README.md), [two landscapes](../shoots/LANDSCAPES.md), [six assignments](../shoots/ASSIGNMENTS.md) and [four more shoots](NEIGHBORS.md#independent-check-on-four-more-photographers) |
| New shoots | 4 | Submissions on [four additional shoots](NEIGHBORS.md#confirmation-with-four-new-photographers) with every order frozen ahead of the labels |
| Owner ratings | 7 | Five-star ratings on the [second split of REAL-CUR](README.md) |
| Contact sheets | 1 | [Eric Kim’s marks](../frames/README.md) across nine scenes |
| Burst preferences | 1 | [Crowd winners](../bursts/README.md) in 152 series |

The report keeps these groups separate. A different frame from the same scene receives no credit. Every distinct published candidate counts even when a model fails. The eight product rankings share the same inputs and answer key. Grouping uses detected similarities only. Independent AI editors saw all images on two sets of four projects. Their shortlists are compared against the photographers’ submissions at the fixed 30% budget.

The plots use independent 5% increments from fixed full rankings. Random review gives the expected number of hits in a uniform sample of the same size within each collection. Combining lists counts each photo only once and can consume much more than the chosen budget. The hindsight comparison chooses the best of eight rankings independently for each shoot using the answers. Both are diagnostics. Only a fixed ranking with the agreed budget can qualify for the [goal](../../docs/plans/keeper-recall.md).

**How much can a lucky shortlist find?** At the 30% budget on the 16 shoots, independent random shuffles would recover 45.1 of the 153 chosen frames on average. At least 95% of shuffles would recover 35 to 56. This describes the variation in random review on those exact shoots. It cannot establish an expected range for a model on new work.

The [calculation](comparisons.mjs) counts all placements of K keepers in N positions. For a budget of B slots, exactly h hits can occur in `choose(B, h) × choose(N − B, K − h)` ways. Convolving those counts combines independent collections. The interval discards at most 2.5% of the probability from either end. All counts use exact integer arithmetic. For imports over 5,000 photos or a convolution step over 100,000 products, the report shows the mean alone to stay responsive.

Use **Which picks do two rankings share?** to see how many exact picks each method alone recovered, how many both missed and how much work it would take to review the two shortlists. For example, on the second split of REAL-CUR, Qwen Standout recovered 18 owner favorites that Quick Standout missed and lost four that Quick found. Both missed 87. The CSV exports contain no frame-level data, so the standalone report cannot reconstruct these overlaps for imported tests.

## Recompute from the source material

This optional research workflow downloads third-party data. Keep inputs, answer keys and caches outside the checkout and the packaged app. Check the source links, restrictions and prerequisites in the study notes above, including [burst preparation](../bursts/SOURCES.md). Use a native Apple silicon environment on macOS 15+ with `pdfimages` from Poppler and a RAR5-capable `bsdtar`. The measured run used macOS 26.7.3, Poppler 26.03.0 and the locked Python packages. Apple Vision depends on the system version and architecture. Local model output may also vary by hardware.

First [install both optional models](../../README.md#run-a-vision-model-locally). Prepare the nine directories with network access. The preparation commands verify the published inputs and separate labels from the photos exposed to the rankers.

```sh
work="$(mktemp -d)"
uv sync --frozen --extra curator --extra local
uv run --frozen --no-sync python -m evals.shoots.prepare "$work/shoots"
uv run --frozen --no-sync python -m evals.shoots.landscapes "$work/landscapes"
for study in assignments confirmation neighbors dense; do
  uv run --frozen --no-sync python -m evals.shoots.projects "$work/$study" --study "$study"
done
uv run --frozen --no-sync python -m evals.selection.dataset "$work/owners"
uv run --frozen --no-sync python -m evals.frames.prepare "$work/frames"
uv run --frozen --no-sync python -m evals.bursts.prepare "$work/bursts" --split test
```

Populate one `eval.db` per directory. `apple-curator` saves both component ratings. Each library review supplies multiple scoring criteria. Expect the Qwen run to take hours. Completed reviews are reusable if a run is interrupted.

```sh
score_public_photos() {
  uv run --frozen --offline --no-sync python -m "$@" --backend "$backend"
}
for backend in quick apple-curator local; do
  for study in shoots landscapes assignments confirmation neighbors dense; do
    score_public_photos evals.shoots --data "$work/$study" --study "$study" --freeze
  done
  score_public_photos evals.selection --data "$work/owners" --split holdout
  score_public_photos evals.frames --data "$work/frames"
  score_public_photos evals.bursts --data "$work/bursts" --split test
done
```

Check the original desktop commitments for **New shoots** with the following command. This reads the cached ratings alone. Each project digest covers the complete orders for all eight methods, with grouping both on and off. The same command accepts any of the study directories below.

```sh
uv run --frozen --offline --no-sync python -m evals.selection.snapshot --freeze --dense "$work/dense" > "$work/desktop.json"
diff -u evals/shoots/dense-desktop.json "$work/desktop.json"
```

Rebuild the curves with the [snapshot command](snapshot.py). It computes both group settings on the same stored ratings. Only failures recorded from the original run can be absent, even if a later retry recovers an image. An unexpected missing score aborts the comparison. The app’s comparison export always requires complete ratings.

```sh
uv run --frozen --offline --no-sync python -m evals.selection.snapshot \
  --shoots "$work/shoots" --landscapes "$work/landscapes" \
  --assignments "$work/assignments" --confirmation "$work/confirmation" \
  --neighbors "$work/neighbors" --owners "$work/owners" \
  --frames "$work/frames" --bursts "$work/bursts" \
  --dense "$work/dense" > "$work/results.json"
diff -u evals/selection/results.json "$work/results.json"
```
