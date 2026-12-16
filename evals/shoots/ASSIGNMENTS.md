# Does the photographer's intent help on new shoots?

**The primary test fell short.** On three independent photographers, adding a short description to Curator helped on one shoot. It found two more picks across all 133 review slots and needed 30 additional reviews in total to reach 90% on each shoot. We set a [two-shoot minimum](../../docs/plans/keeper-recall.md#can-an-editing-brief-help) after trying multiple prompts and weights on [six other projects](README.md#can-a-short-description-of-the-assignment-help).

## Results

Each method ranked 449 photographs with no skips. A uniform random ranking would find 7.99 of 27 selections on average. A hit means the exact exposure chosen for the published series. Each shoot uses its own floor(0.30 × size) budget. The last column gives the number of photos needed to recover at least 90%, counting from the start of each order.

| Starting method | Project | Slots | Picks | Unguided | Matched brief | Median of six unrelated briefs | Prefix to 90%, unguided → matched |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Curator | Les Junies | 55 | 9 | 3 | 3 | 3 | 128 → 147 |
| Curator | River walk | 33 | 8 | 3 | 5 | 3 | 79 → 99 |
| Curator | Cottage | 45 | 10 | 5 | 5 | 4.5 | 94 → 85 |
| Apple Vision + Curator | Les Junies | 55 | 9 | 2 | 2 | 2 | 137 → 156 |
| Apple Vision + Curator | River walk | 33 | 8 | 5 | 6 | 4 | 80 → 70 |
| Apple Vision + Curator | Cottage | 45 | 10 | 8 | **9** | 6 | 58 → 45 |

Curator alone rose from 11/27 to 13/27. The secondary Mac method went from 15/27 to 17/27, including **9/10 at 45/152** for the cottage. It still missed seven of nine selections in Les Junies. The Mac result suggests a [separate confirmation](../../docs/plans/keeper-recall.md#confirming-the-mac-result). Three series with different purposes provide limited evidence for a new user.

The cottage was unusually amenable to technical selection. When we later checked the app's Technical quality order, it recovered **10/10** there, including nine in the first 24, but only 2/9 in Les Junies and 2/8 on the river walk. Choosing a ranking after seeing which method won a particular shoot would overstate what it can do on a new collection.

### How the app ranks the same 449 photos

These are retrospective checks without a description. Quick and Qwen Portfolio agreed on 121 of 133 photos, including exactly the same ten picks. Neither recovered any of the eight selections on the river walk. Apple Vision + Curator found five picks missed by Curator and lost one that Curator found.

The first three columns count exact submissions at the same 55, 33 and 45 slots. “To 90%” sums the shortest qualifying prefixes for the three projects. The last two columns repeat the test with **Show one per burst first**. All 449 Qwen reviews completed.

| Offline ranking | Les Junies /9 | River /8 | Cottage /10 | Hits /27 | To 90% | Grouped hits | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 2 | 5 | 8 | 15 | 275 | 15 | 300 |
| Apple Vision | 2 | 5 | 7 | 14 | 288 | 15 | 301 |
| Curator | 3 | 3 | 5 | 11 | 301 | 11 | 258 |
| Qwen · Portfolio | 2 | 0 | 8 | 10 | 333 | 12 | 313 |
| Qwen · Standout | 2 | 0 | 5 | 7 | 385 | 7 | 369 |
| Quick · Portfolio | 2 | 0 | 8 | 10 | 337 | 10 | 318 |
| Quick · Standout | 2 | 0 | 6 | 8 | 369 | 7 | 358 |
| Technical quality | 2 | 2 | 10 | 14 | 293 | 15 | 279 |

## How we separated the inputs from the answers

A separate reviewer identified unmarked sheets, checked all published selections and supplied a summary of the intent. The ranking evaluator chose one short description per photographer from that summary without inspecting the gallery. No final image, title, caption, timestamp, file path or camera number reached the models. The authors’ accounts are retrospective and could reflect their final choices. In particular, we cannot establish what each author would have written before editing.

- **Les Junies.** [Jo Clarke](https://joannaclarkeexpressingyourvision.wordpress.com/2017/11/13/assignment-1-a-square-mile/) paired six sheets containing 184 photographs with nine displayed selections. Two illustrations of exclusions appear separately. The source pages are sideways. We fixed orientations from the unmarked candidate set. Printed camera IDs matched all nine exports. Each match also held against the full pool at four image sizes. One check required allowing for minor straightening, consistent with the author’s process. Scoring used the supplied orientation only.
- **River walk.** Martyn Rainbird [outlined an idea](https://ocamartynrainbird.wordpress.com/2016/04/22/square-mile-honing-idea/) before the walk and updated the post afterward. His [five unmarked sheets](https://ocamartynrainbird.wordpress.com/2016/04/29/square-mile-contact-sheet/) show 114 renderings of 113 exposures. For the one repeated camera ID we used the larger printed area. The sixth sheet shows the submission. All eight [submitted photos](https://ocamartynrainbird.wordpress.com/2016/04/29/submission/) matched both that sheet and their source cells at four sizes, with matching camera captions.
- **Cottage.** [Alison Zoe Wright](https://scottishzoe.blog/2017/10/23/outside-inside-assignment-4/) published four initial sheets of 152 frames, two intermediate sheets and the ten final photos. Use only the initial four for scoring, with uniform conversion from Adobe RGB to sRGB. Each gallery preview matched one distinct candidate independently in six comparisons at different resolutions or color spaces.

For each study the reviewer checked correspondence against every possible candidate at each size, including similar frames. For the main checks, resize the whole photographic area and the gallery preview to square grids with bilinear interpolation. Require the luminance of the absolute RGB difference to fall below the corresponding limit at 97% or more of sample points. Accept only the same unique match at every size.

| Project | Grid widths | Corresponding limits on 0–255 | Additional checks for identity only |
| --- | --- | --- | --- |
| Les Junies | 20, 32, 48, 72 | 20, 24, 28, 32 | Include both the original and a 1° counterclockwise rotation with 1.5% trim on each side, requiring uniqueness across both |
| River walk | 16, 20, 32, 48 | 15, 18, 24, 30 | Check the submission cells, the gallery and the input sheets pairwise |
| Cottage | 20, 32, 48, 72 | 12, 16, 24, 40 | In sRGB, require channel-wise mean absolute errors ≤5 and ≤6 at widths 20 and 32 |

The checks establish which published exposure was selected. They cannot establish original file identity or coverage of unpublished captures. All scorers use identically encoded, unmarked PNGs, with a two-pixel inset and names set to content hashes. The [candidate manifest](assignment-sheets.json) and [answer key](assignment-picks.tsv) contain only references to public material and checksums. No right to redistribute the photos was verified.

## Reproduce

1. Install [Curator](../../README.md#shortlist-a-folder) and the [pinned text encoder](README.md#can-a-short-description-of-the-assignment-help). Prepare the inputs outside the app library. This downloads 15 published sheets, about 35 MB. The gallery links are for independent verification only.
2. Run the study offline. `--freeze` emits a digest covering eight complete orders per project without consulting the reference. Omit it for aggregate results. The [published digests](assignment-orders.json) were committed in `6fdd653` before revealing the selections. A different platform can produce different predictions. Check `reproduced` before comparing numbers.
3. For the secondary test, add `--with-vision` to the last two commands on macOS 15+. Our run used native arm64, `vision-v1b-26.7.3-arm64`, `curator-v1`, Pillow 12.0.0 and LittleCMS 2.17. Failures to cover the complete input set abort the study.

```sh
assignments="$(mktemp -d)"
uv run --frozen python -m evals.shoots.assignments "$assignments" --prepare
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.shoots.assignments \
  "$assignments" --weights "$text_weights" --freeze
uv run --frozen --offline --extra curator --with tokenizers==0.22.2 python -m evals.shoots.assignments \
  "$assignments" --weights "$text_weights"
```

For the app's other methods without a description, use the standard [shoot comparison](README.md#reproduce) with the flag `--assignments`. For example, `uv run --frozen --offline python -m evals.shoots --data "$assignments" --assignments --backend quick --criteria quality` reproduces the technical control.

## Mac confirmation

**No project gained a hit from adding the brief.** We took the first three eligible new photographers. The [rule](../../docs/plans/keeper-recall.md#confirming-the-mac-result) required gains over both controls on at least two projects and five percentage points overall. We fixed the phrases in `36fe578`, the [260 inputs](confirmation-sheets.json) in `c660c19` and [all 48 order digests](confirmation-orders.json) in `9212a33`. A separate agent withheld the [26 submission IDs](confirmation-picks.tsv) until those commits were pushed. All digests reproduced. No inputs were skipped.

| Starting method | Project | Slots | Picks | Unguided | Matched brief | Median of six unrelated briefs | Prefix to 90%, unguided → matched |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | Local portraits | 38 | 8 | 4 | 4 | 5 | 123 → 99 |
| Apple Vision + Curator | Remembered places | 20 | 8 | 3 | 3 | 3 | 57 → 43 |
| Apple Vision + Curator | Malvern Hills | 19 | 10 | 3 | 3 | 3 | 47 → 60 |
| Curator | Local portraits | 38 | 8 | 4 | 3 | 4.5 | 97 → 73 |
| Curator | Remembered places | 20 | 8 | 5 | 5 | 4.5 | 55 → 28 |
| Curator | Malvern Hills | 19 | 10 | 6 | 6 | 5 | 35 → 55 |

With the same 77 reviews, the primary Mac method missed 16/26 in both conditions. Curator missed 11 unguided and 12 with the brief. A random order would recover 7.69 on average. Reaching 90% on each project required 227 reviews in total with the Mac blend and 202 after adding the brief. These totals use the retrospective minimum for each project. None met the target. On the same photos without a brief, Apple Vision found 9 and Quick Portfolio found 7. The earlier improvement did not generalize. The app has no new text model to install.

### Offline rankings on the 260 confirmation photos

These comparisons use the existing app methods with no brief. All Qwen reviews completed. Curator found 15 of 26 submissions across the three shoots. At the same budgets of 38, 20 and 19 photos, Quick Portfolio found seven and Qwen Portfolio six. They shared five of the photographer picks. Neither Qwen method found a portrait submission in the first 38 photos.

| Offline ranking | Portraits /8 | Places /8 | Hills /10 | Hits /26 | To 90% | Grouped hits | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 4 | 3 | 3 | 10 | 227 | 11 | 187 |
| Apple Vision | 4 | 3 | 2 | 9 | 239 | 9 | 191 |
| Curator | 4 | 5 | 6 | 15 | 187 | 13 | 169 |
| Qwen · Portfolio | 0 | 2 | 4 | 6 | 238 | 7 | 226 |
| Qwen · Standout | 0 | 2 | 3 | 5 | 236 | 7 | 227 |
| Quick · Portfolio | 2 | 2 | 3 | 7 | 241 | 6 | 245 |
| Quick · Standout | 2 | 2 | 3 | 7 | 243 | 6 | 243 |
| Technical quality | 3 | 2 | 3 | 8 | 240 | 5 | 213 |

### Input and identity checks

- [Sharon Cromie’s portraits](https://sharoncromiephoto.wordpress.com/assignments/assignment-1-the-square-mile/) appear on five unmarked sheets with 128 distinct sequential print IDs. We used the photographic area of every cell, applying the embedded Adobe RGB profile before conversion to sRGB. Both the individual gallery images and a separate final sheet confirmed all eight identities. We checked luminance at four sizes from 24 to 48 pixels square. One exhibit was cropped slightly, so we checked every candidate in full and with a 95% crop at each of 25 positions. The alternative crops were used for matching only.
- [Bethea Baskerville-Muscutt](https://betheabaskervillemuscutt.wordpress.com/2017/11/17/the-square-mile-final-photographs-and-analysis/) published two unmarked digital sheets with 67 unique camera IDs and five gaps in the numbering. All eight linked originals had matching camera captions. Visual checks at 16, 24, 32 and 48 pixels square corroborated the matches. Several dark frames are visually similar, so we used the unique camera IDs to disambiguate them. Both this and Cromie’s project describe the intent retrospectively.
- Kevin Davis published a [planning post](https://learninglog780.wordpress.com/2017/09/26/collections-brief-initial-thoughts/) before the [contact sheets](https://learninglog780.wordpress.com/2017/10/10/collections-contact-sheets/) and [submission](https://learninglog780.wordpress.com/2017/10/15/collecting-submission/). The post has a later edit date. Use the original October series and exclude the rework. The four PDFs contain 65 JPEGs with consecutive camera numbers. Poppler 26.03.0 verified each embedded stream in page order. The manifest records the original byte ranges, including the photographic Adobe RGB profile. We normalized both native sizes to 546 × 364 with Lanczos, rotated 90° clockwise and removed two pixels from each edge. Every published selection matched exactly one frame across seven grayscale sizes and two color checks.

These are complete *published* pools. No shutter logs were available. All 260 metadata-free crops matched a separate extraction pixel for pixel. We scored only the opaque PNGs, excluding print labels, gallery files and individual camera numbers. Use a new directory and add `--confirmation` to each of the three commands above to repeat this trial. The first command downloads about 35 MB of JPEGs and PDFs. Add `--with-vision` when ranking for the primary test. For the other app methods, use `--confirmation` in place of `--assignments` in the shoot comparison.
