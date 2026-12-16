# Finding the photographs a photographer would keep

## Success condition

Recover at least **90% of a photographer’s keepers while showing at most 30% of the collection**. The first release is for an offline desktop and CLI workflow. The photographer decides what counts as a keeper. Scores, file names, camera metadata and suggestions from the app cannot define the answer key.

For each collection, hash the contents of every supported file and count exact copies once. If there are N distinct inputs, the maximum budget is floor(0.30 × N). Freeze the reference set K before computing or revealing predictions. The numerator is the number of distinct IDs in K that are actually shown in that budget. A nearby burst frame earns no credit for a missed keeper. Never substitute a different number of keepers when changing the budget.

Report hits, misses, size of K, actual review fraction, precision, recall and the smallest prefix required for 90% recall. Count failed decodes in the denominator and report them. A collection with no labels or no positive examples is unmeasured. If the budget cannot hold ceil(0.90 × |K|) photos, flag the target as infeasible. A minimum-one shortcut can exceed the strict budget on fewer than four images. Such a run cannot pass.

## Plan

1. **Establish the baseline.** Reproduce the existing estimates and local Qwen rankings with a fixed set of keeper IDs and a separate review budget. On the 60-photo DIV2K regression set the AI editor’s top 12 Portfolio picks are fixed. Both shipping methods found 7 of those 12 in 18 picks. This is a regression test for editorial agreement.
2. **Collect independent labels.** Allow a photographer to mark keep or pass without seeing scores. Save progress locally by content hash. Compare a completed set with the actual shortlist and surface missed frames for inspection. Keep personal decisions separate from favorites generated from a shortlist. Allow the same check using a previously curated folder of exact originals.
3. **Improve selection.** Compare visually similar frames, prioritize the stronger frame within each group and spend the remaining budget across distinct moments. Keep alternatives available for manual review. Preserve the underlying ratings, opt-in local inference and cached results. Compare a dedicated aesthetic model with the generalist and pixel estimates using fixed inputs and budgets.
4. **Validate in stages.** Use public data for experiments, including difficult pairs and independently selected photos where available. Keep full shoots and bursts on one side of the split. Freeze changes before a new holdout. Test the real folder locally for file coverage, performance, duplicates and review count. Only score personal recall once independent decisions exist.
5. **Ship a testable build.** Verify that CLI and desktop return the same ordered IDs. Check cancellation, damaged input, tiny folders, exact copies, cache reuse, no paid requests, copying originals, and the packaged application. Record evidence and remaining gaps. Only promote a new default when the evidence supports it.

## Assumptions and safeguards

- No source photos are moved, deleted, tagged or uploaded. Private paths, IDs, labels, embeddings, previews, model weights and generated selections stay outside version control.
- Ground truth collection is a separate, one-time evaluation cost. A blind pass over a whole album does not count as a successful 30% review workflow. For everyday use the first shortlist must stand on its own. Count extra alternatives if a reviewer opens them.
- Use explicit past decisions for personalization only on separate collections. Never select using labels from the collection being evaluated. Report individual collection results so a large easy album cannot conceal a poor small one.
- Distinguish exact keeper recovery from helpful diagnostics such as rank correlation, exposure failure detection, group coverage, and time saved. Keep prior public results reproducible. Record unsuccessful experiments as well as improvements.

## Experiment log

- The first comparison was fixed in `9c82aa8`. On seven development albums, Curator found 126/205 five-star photos. On the other seven owners it found 81/143, against 43/143 for Quick Portfolio. Every Curator album fell short of 90%. The [album benchmark](../../evals/selection/README.md) records the protocol. Grouping cost 11 hits on development and gained none on the second split, so it remains optional.
- A follow-up test on macOS 15+ uses the [Vision image aesthetics request](https://developer.apple.com/documentation/vision/vncalculateimageaestheticsscoresrequest), revision 1. This is an exploratory comparison because the first results for these albums are already known. Development choices are the system’s overall score alone (134/205) and a blend of 75% Vision rank and 25% Curator rank (142/205). Ties use average ranks within each method, then stable input order. Neither method uses the owner’s choices. Test both unchanged on the remaining owners and on a new set of complete photographer-selected series before making a recommendation.
- For the additional series, test all eligible unmarked individual photographs as one collection at floor(30% × N) and report the fraction of single-choice series won at rank one separately. Include all exact selected frames in the pooled denominator. A best-of-burst check does not demonstrate recall in an ordinary shoot. No method is tuned on those series.
