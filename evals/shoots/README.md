# Photographer selections on four complete published shoots

Which exact exposures would the photographers choose to print? Three photographers published contact sheets and their selections for coursework. Their decisions predate this app. Each shoot gets its own [keeper budget](../../docs/plans/keeper-recall.md) even when two shoots have the same author. The 42 targets are specific final selections from 760 published frames.

| Shoot | Photographer | Frames | Chosen | Review limit | Hits for 90% | Shortest edge |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Bicycles | Chas Bedford | 153 | 9 | 45 | 9 | 237 px |
| Pavement | Chas Bedford | 318 | 8 | 95 | 8 | 239 px |
| Lully | Darryl Godfrey | 52 | 11 | 15 | 10 | 649 px |
| Gallery | Holli Kalina | 237 | 14 | 71 | 13 | 151 px |

- **Bicycles.** Use Bedford’s [eight unmarked sheets](https://chasbedfordocablog.wordpress.com/2016/03/30/collecting-%e2%80%a2-drivetrains-contact-sheets/) and [nine April prints](https://chasbedfordocablog.wordpress.com/2016/04/13/collecting-%e2%80%a2-drivetrains-final-selection/), including the two substitutions. Bicycle drivetrain frame numbering has gaps. Use only the 153 captioned frames. Ignore the composite of the prints.
- **Pavement.** Bedford shot [318 frames of wet pavement at night](https://chasbedfordocablog.wordpress.com/2016/10/17/assignment-4-whittling-them-down/). Use only his first ten unmarked 1a sheets. His annotated 1b sheets corroborate the eight individual frames in his [original October submission](https://chasbedfordocablog.wordpress.com/2016/10/19/assignment-4-submission-and-reflection/), including duplicate-upload suffixes. The [November rework](https://chasbedfordocablog.wordpress.com/2016/11/12/assignment-4-rework-getting-crafty/) followed tutor feedback and changed format.
- **Lully.** Godfrey’s [walk](https://darrylgodfrey.wordpress.com/2015/09/22/assignment-1-contact-sheet/) has 52 consecutive frames on five sheets. Of the [eleven selected](https://darrylgodfrey.wordpress.com/2015/09/22/assignment-1-photos/), the edited file ending in `011-edit` corresponds to frame 011.
- **Gallery.** Use Kalina’s [five sheets and fourteen revised picks](https://holliwomble2.home.blog/2019/08/19/a1-2-revised-image-presentation/). Her [workflow](https://holliwomble2.home.blog/2019/08/19/from-250-to-14-images-my-selection-workflow/) describes approximately 250 exposures before deleting any failures. The published sheets number 237. Six of the first seven frames made the selection, so scoring in source order could leak information.

## Safeguards and limits

The [source list](sheets.json) fixes the 28 unmarked JPEGs by URL, byte length and SHA-256. Each entry gives the printed caption and half-open pixel bounds. A uniform two-pixel inset removes page edges. Captions, marks, page order, timestamps, gallery JPEGs and author comments never reach the model. The same lossless PNG encoding applies to every tile. Each photo takes its SHA-256 as filename and ties use that order. The [reference links](prints.tsv) identify the captions by each photographer’s published selection. The harness verifies all four collections, ranks each independently, then opens the separate answer key. Skips remain in the denominator. Credit only exact IDs within floor(0.30 × collection size).

Case selection required complete unmarked published sheets, a clear gallery with individually identifiable prints, and caption-to-image matches. Exclude marked-only sheets and sets with visible processing applied specifically to final selections. All 760 decoded crops were distinct. Resized thumbnails limit technical judgments, especially on the narrow portraits. The assignments have specific briefs, print counts and editorial feedback. A photo missing from a final presentation might still be a personal keeper. These four small studies cannot determine one person's recall on a different shoot.

No redistribution grant was verified. Keep sheets, extracted images, links to local files, individual predictions and caches outside version control. The preparation step downloads about 82 MB of public contact sheets. It does not retrieve the final gallery files. All inference is local.

## Results on four shoots

The [primary comparison](../../docs/plans/keeper-recall.md#four-shoot-comparison) used Apple Vision + Curator. It recovered **20 of 42 submissions** in 226 reviews, against an expectation of 12.4 for random order. Quick and Qwen Portfolio each recovered 11, with different strengths across projects. The blend needed at least 102, 269, 41 and 199 reviews respectively to recover 90% on each project. No method met the goal on any of the four.

Each cell under a project counts the exact choices in its individual budget. “To 90%” adds the four shortest prefixes needed to cross 90% in each project. The last two columns repeat the test with **Show one per burst first**. These photos were already known when we ran the additional Qwen and technical-only checks.

| Offline ranking | Bicycles /9 | Pavement /8 | Lully /11 | Gallery /14 | Hits /42 | To 90% | Grouped hits | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 6 | 5 | 3 | 6 | 20 | 611 | 16 | 594 |
| Apple Vision | 6 | 5 | 3 | 5 | 19 | 603 | 18 | 608 |
| Curator | 5 | 5 | 4 | 5 | 19 | 548 | 22 | 488 |
| Qwen · Portfolio | 3 | 1 | 4 | 3 | 11 | 667 | 13 | 596 |
| Qwen · Standout | 2 | 0 | 5 | 3 | 10 | 690 | 12 | 656 |
| Quick · Portfolio | 4 | 0 | 4 | 3 | 11 | 670 | 10 | 603 |
| Quick · Standout | 3 | 0 | 4 | 3 | 10 | 690 | 11 | 657 |
| Technical quality | 5 | 4 | 3 | 3 | 15 | 630 | 16 | 580 |

Qwen returned an invalid review for frame 106 of Gallery in ascending content order on all three inference attempts. It remained unscored and all 237 frames counted toward the budget. The photographer did not choose that exposure. The Qwen workflow also used its built-in estimates for Pavement frame 303, skipping model inference. This frame counts in the product ranking and stays unscored in the [model-only diagnostic](../selection/qwen.py). The other methods scored every photo. The separate [variety experiment](../selection/variety.py) recovered 18 of 42, two fewer than its starting ranking.

## Reproduce

Run from the checkout using the locked dependencies. The input and answer digests detect changes in the source files or pixel decoding. The verified build used Pillow 12.0.0.

```sh
work="$(mktemp -d)"
uv run --frozen python -m evals.shoots.prepare "$work"
uv run --frozen --offline python -m evals.shoots.prepare "$work" --offline
uv run --frozen --offline python -m evals.shoots --data "$work" --backend quick
```

For other methods, choose `--backend apple` on macOS 15+ or [install a model](../../README.md#shortlist-a-folder) and use `uv run --frozen --offline --extra curator` with `--backend curator` or `--backend apple-curator`. Qwen uses `--extra local` with `--backend local`. The Quick and Qwen default in this benchmark is Portfolio. Specify `--criteria standout` for the visual score. Add `--group-similar` for the optional visual grouping pass.

## Can a short description of the assignment help?

The [next test on three new photographers](ASSIGNMENTS.md) recovered two more picks with Curator across 27 published selections. Only one of the three shoots improved.

This is an exploratory test on all four known shoots and [two later landscape projects](LANDSCAPES.md). We wrote a short description for each based on the published assignments. Some information, including the photographer’s chosen theme for [Pavement](https://chasbedfordocablog.wordpress.com/2016/10/17/assignment-4-whittling-them-down/), [Lully](https://darrylgodfrey.wordpress.com/2015/09/22/assignment-1-photos/) and [Gallery](https://holliwomble2.home.blog/2019/08/19/a1-2-revised-image-presentation/), came from writing published during or after selection. These descriptions have the benefit of hindsight.

We tried six text encodings with weights of 0, 10, 25, 40, 60 and 100% on the Vision + Curator ranking. The strongest by total hits used the directional text similarity in [briefs.py](briefs.py) with 40% weight. Applying the same rule to Curator worked slightly better. Both methods increased the sum of the review counts needed to reach 90% on each project. No project reached the goal.

| Method | Bicycles | Pavement | Lully | Gallery | At night | Six walks | Total | Sum of prefixes to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Curator | 5 | 5 | 4 | 5 | 4 | 3 | 26/64 | 1,253 |
| Curator with brief | 6 | 5 | 5 | 8 | 6 | 6 | 36/64 | 1,300 |
| Vision + Curator | 6 | 5 | 3 | 6 | 2 | 3 | 25/64 | 1,411 |
| Vision + Curator with brief | 7 | 7 | 4 | 8 | 4 | 4 | 34/64 | 1,431 |

Reassigning the six phrases in all 720 possible ways, including the original pairing, found 30.0 picks on average for Curator and 27.7 for the blend. The matched assignment tied or lost to 8 other permutations for Curator and 13 for the blend. Allowing every permutation to choose its best blend configuration from the original sweep yielded 31 of 720 with at least 34 hits. The permutations reuse the same projects. They help check whether the wording matters. They cannot establish performance on an unseen shoot. The [next test](../../docs/plans/keeper-recall.md#can-an-editing-brief-help) fixes the rule before examining new work.

To reproduce the chosen rule, first cache Curator scores for both datasets in `$work` and `$landscapes`. This study also needs a [separate CLIP text encoder and tokenizer](https://huggingface.co/Xenova/clip-vit-large-patch14/tree/c307790166907339eed5a9a53a249af534102536) of about 127 MB. The download step verifies both artifacts. The app does not download them. For the second comparison, cache Apple Vision too and repeat the final command with `--with-vision`.

```sh
text_weights="$(mktemp -d)"
uv run --frozen --extra curator --with tokenizers==0.22.2 python -m evals.shoots.briefs \
  --weights "$text_weights" --download
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.shoots.briefs \
  --weights "$text_weights" --shoots "$work" --landscapes "$landscapes"
```
