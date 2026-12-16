# Eric Kim exact-frame pilot

This small case series tests whether a fixed ranker surfaces the individual frames that photographer Eric Kim marked on his published contact sheets. The marks predate this experiment. Each marked tile was matched to the same exposure in the photographer's gallery of individual JPEGs. No model predictions or AI labels informed the choices.

The manifest was frozen on 2026-12-16 before scoring. Its SHA-256 is `9ca998f92a58ce517283742c8de86d6b252b5d100e467df0c032cdaa6d95f544`. Preserve the exact bytes, including line endings. There are 86 distinct photographs, nine scenes and ten marked exposures. The single pooled input has collection ID `034658da30841500abfe29d18a1af57d97d8ee5d68a52a1759bc37cf534a71f1`.

## Frozen measures

1. **Exact marked-frame recall at 25 reviews.** Treat all 86 frames as one collection. Use one complete display order from a fixed method. Count how many of the ten exact marked frame IDs occur in the first 25 positions, then divide by ten. The budget is the integer floor of 30% of 86, or 29.07% of the photos. Nine hits would reach 90% on this pilot. A neighboring exposure earns no credit. The expected recall of a uniformly shuffled order is 25/86.
2. **First choice in each single-mark scene.** Filter that same complete order to each of the eight scenes with one mark. Count a hit when the first frame from that scene matches the mark. Report the eight binary outcomes and their sum out of eight. Include the two three-frame scenes. Exclude the two-mark Texas case only from this measure. This diagnostic can use positions beyond 25. It does not award extra pooled hits or imply that more photos were shown.

Use a fixed input order by ascending opaque filename for score ties. Preserve the final display order if the method also groups visually similar frames. Record model and grouping settings before seeing the results. Supply every failed image as explicitly unscored and keep it in the denominator. A scene with no scored images misses. Freeze the same tests for every reported method and disclose any later tuning. Once results are inspected, treat these cases as regression examples for future changes.

## Results

All eight offline rankings scored all 86 photographs. No method reached nine exact hits in 25 reviews. Curator and Qwen Portfolio each placed the chosen frame first in four of eight eligible scenes, but spent the pooled review budget on just three and four scenes respectively. The highest exact hit count here came from Quick Portfolio with the optional **Show one per burst first** setting. It recovered six of ten. A random order would average 2.9 hits.

The first four metrics use the ordinary order. “To 90%” is the first position with nine hits. The last two columns use visual grouping. The grouping option has no access to the actual scene boundaries.

| Offline ranking | Hits /10 | Scenes /9 | First /8 | To 90% | Grouped hits | Grouped to 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Apple Vision + Curator | 2 | 4 | 1 | 74 | 3 | 67 |
| Apple Vision | 4 | 5 | 0 | 76 | 4 | 68 |
| Curator | 2 | 3 | 4 | 74 | 3 | 64 |
| Qwen · Portfolio | 3 | 4 | 4 | 55 | 3 | 49 |
| Qwen · Standout | 5 | 8 | 3 | 61 | 5 | 54 |
| Quick · Portfolio | 4 | 4 | 3 | 56 | 6 | 49 |
| Quick · Standout | 5 | 7 | 3 | 68 | 5 | 60 |
| Technical quality | 1 | 2 | 2 | 54 | 3 | 47 |

In the ordinary order both Quick variants and Qwen Standout won scenes 01, 04 and 08. Qwen Portfolio also won 03. Curator won 01, 02, 03 and 08. Technical quality won 02 and 04. The blend won 01. Vision alone won none. See the [scene list](#evidence-and-exclusions) below. Later Qwen and technical-only comparisons reuse the known cases. Treat this small set as a regression check.

## Reproduction

Use Python 3.11 with the project's `httpx` and Pillow. Keep all downloads and derived files in a private folder outside the checkout. The first command downloads 123,760,981 bytes of individual JPEGs directly from the author's public HTTPS site. No account, external inference, annotations download or image archive is required. Later runs can use the separate cached originals.

```sh
WORK="$(mktemp -d)"
uv run --frozen python -m evals.frames.prepare "$WORK/dataset"
uv run --frozen --offline python -m evals.frames.prepare "$WORK/dataset" --offline
uv run --frozen --offline python -m evals.frames --data "$WORK/dataset" --backend quick
uv run --frozen --offline python -m evals.frames --data "$WORK/dataset" --backend quick --group-similar
```

Only `$WORK/dataset/opaque` is scorer input. The separate `$WORK/dataset/keepers` folder contains independent byte copies of the ten marked opaque files for the comparison step. Keep `raw`, `keepers`, `manifest.json`, any annotated sheets and any article text outside the scoring process. The manifest contains URLs, source hashes and sizes, dimensions, opaque IDs and the answer key. Neither the manifest nor the scripts contain embedded images.

To reproduce the other rows, change `--backend` to `apple` on macOS 15+, `curator`, `apple-curator` or `local`. For Curator or Qwen, [install the model](../../README.md#shortlist-a-folder) first and include `--extra curator` or `--extra local` in the `uv run` options. To evaluate another ranker, save its complete display order as a JSON array of 64-character opaque SHA-256 IDs, without filename extensions. The following command reads it after scoring.

```sh
uv run --frozen --offline python -m evals.frames.measure "$WORK/order.json"
```

If any photos failed decoding or inference, pass `--unscored "$WORK/unscored.json"` with a separate array of their IDs. The check rejects duplicates, omissions and unknown IDs. To audit pixel equality for the full set, run `PHOTO_SCORE_TEST_FRAMES="$WORK/dataset" uv run --frozen pytest tests/test_published_frames.py`.

## Evidence and exclusions

The entries below correspond to the frozen manifest. Count contact sheet positions from one, in reading order. Each scene entry records the article and marked sheet URLs, evidence hashes, individual unmarked candidate URLs and the reason for the mark. The candidate lists are in contact sheet order. Gallery HTML order sometimes differs. Candidate filenames in the offline input reveal only content hashes.

| Scene | Published evidence | Frames | Marked positions |
| --- | --- | ---: | --- |
| s01 | [Volume II](https://erickimphotography.com/blog/contact-sheets-2/), lesson 1, Melbourne portrait | 5 | 5 |
| s02 | Volume II, lesson 4, Istanbul bus | 3 | 3 |
| s03 | Volume II, lesson 6, San Francisco portrait | 12 | 2 |
| s04 | Volume II, lesson 8, Tokyo poster and pedestrian | 9 | 8 |
| s05 | Volume II, lesson 9, Tokyo poster eye | 14 | 3 |
| s06 | [Kyoto street scene](https://erickimphotography.com/blog/2018/04/29/how-to-work-the-scene-in-street-photography/), all photos | 24 | 24 |
| s07 | [Only in America](https://erickimphotography.com/blog/2018/06/19/how-i-took-these-photos-contact-sheets-of-my-only-in-america-project/), opening sheet and section 2, Texas restaurant | 7 | 4 and 7 |
| s08 | [How to Cull Your Photos](https://erickimphotography.com/blog/2018/12/16/how-to-cull-your-photos/), street advertisement | 3 | 3 |
| s09 | [How to Choose Your Best Photo](https://erickimphotography.com/blog/2018/12/21/how-to-choose-your-best-photo/), first scene, Santa Ana | 9 | 2 |

In Volume II, lessons 2, 3 and 7 each lack at least one individual file for a visible tile. Lesson 5 has no complete individual gallery. All four were excluded before scoring. Other articles and series showing only a featured image, composite, incomplete gallery, multiple conflicting preferences or third-party examples were excluded. Kyoto frame P8760142 is absent from both the numbered sheet and the gallery. The test covers every published tile, with no attempt to infer unseen shutter releases. The Tokyo pedestrian lead has a different JPEG encoding of the same numbered, boxed frame. Only its unmarked gallery JPEG enters the inputs.

## Leakage checks and limits

The source hashes pin the photographer's published JPEGs. The script stops if content changes, a candidate disappears or an opaque hash disagrees. It strips JPEG application and comment segments before scan data, along with known trailing bytes on six files. All 86 sources were visually checked against the sheets. Each opaque image was tested for identical dimensions and exactly equal decoded RGB pixels using Pillow. All orientations were already upright. No JPEG was recompressed or cropped. The clean files have identical modification times, one filesystem link each and no EXIF, XMP, comments, color profiles, embedded thumbnails or selection flags visible to Pillow.

Thirty-six public source JPEGs include EXIF exposure fields. No explicit embedded rating or pick flag was found. In the reviewed app paths, Quick computes exposure from decoded pixels, Curator embeds a decoded preview, and optional visual grouping can use capture time. Removing metadata ensures every case runs without EXIF and prevents shortcuts using exposure tags, timestamps, camera settings or author marks. Published dimensions, retouching and encoding differences remain possible cues. In particular, Texas frame 4 is the site's scaled individual JPEG. These are rendered photos, with no RAW comparison.

One photographer chose the scenes for teaching. The nine scenes span several occasions, but do not constitute a complete shooting day, a representative sample of unsuccessful shoots, a prior-preference training set, or a test of another photographer's preferences. Unmarked photos have no independent explicit rejection labels. Public photos may also have appeared in model pretraining. Report exact recovery of the **published marks** only. Ten targets mean each hit changes recall by ten percentage points. Neither a pass nor a failure establishes the product's 90% goal on a new user's held-out collections.

## Attribution and use

Eric Kim made and published the photographs. His [contact sheets page](https://erickimphotography.com/blog/contact-sheets/) expressly allows sharing and remixing his contact sheets. His [open-source statement](https://erickimphotography.com/blog/open-source/) and [photo reuse post](https://erickimphotography.com/blog/2018/07/14/please-steal-my-photos-opensource/) describe his intended reuse of his own photography. This is an author statement. No standard Creative Commons license or separate subject releases were verified. This protocol keeps photos local for evaluation and distributes source links and checksums only. Avoid republishing the subjects' images or extending the permission to examples credited to other photographers.
