# Finding more of the editor’s picks in 30 reviews

The goal is to recover **at least nine of my ten independent picks on each 100-photo trip**. Each photo costs one review. Show the five strongest in five, ten in ten, and the number of reviews to find nine as separate checks. No credit for another frame of a scene. A pooled average alone cannot satisfy this goal.

## Development decision · 20 December 2026

Keep [the current opening](OPENING.md) and change the order after the first 15%. Two additional local image encoders, PE-Core L/14 and FGAesQ, provide a view of subjects and aesthetics. A linear model uses these features, including similarities to fixed text descriptions. Three small networks compare frames with other options in the trip. The final ranking uses both estimates and discounts subjects already well represented. Every review budget takes a prefix of one order. No user feedback or new generation is needed during ranking. The two optional downloads total 1,867,871,142 bytes, in addition to the existing SigLIP and Qwen models.

Use the [five fixed development folds](../../docs/plans/keeper-recall.md#what-remains-after-065), keeping each expansion region together. The 288 training-only albums help fitting. Never fit Amsterdam, the previous 76 test albums, new reserve trips or private photos. The 142 evaluation albums, each with two independent ten-photo edits, have been used repeatedly for model selection.

| Candidate | Exact in 30 | Edits at nine | Trips with both at nine |
| --- | ---: | ---: | ---: |
| 0.6.6 · SigLIP + Qwen | 2,351/2,840 | 136/284 | 43/142 |
| Topic estimates | 2,409 | 149 | 48 |
| More descriptors | 2,413 | 154 | 52 |
| Compare alternatives, five fits | 2,409 | 153 | 51 |
| Compare alternatives, eight fits | 2,394 | 143 | 46 |
| **Scene coverage, three fits** | **2,410** | **155** | **53** |

Prefer the three-fit candidate for the number of edits reaching nine, including both edits of a trip. It cleared the [2,408-pick screen](../../docs/plans/keeper-recall.md#what-remains-after-063) on the first and repeat references combined. Hits went from 1,172 to 1,216 and from 1,179 to 1,194. Fold gains were 15, 16, 6, 6 and 16. Of 570 changes to the first 30, the model gained 134 exact picks and displaced 75. At five and ten the results stayed at 657/1,420 and 1,419/2,840. The variation across fits and the small margin over the screen warrant a fresh test. The app code on cached vectors matched both research orders at every position across 430 trips, including the training-only albums.

## Protocol frozen before collecting the test photos

1. Use [the same 90-day sampling rules](SCALE.md#sampling-and-assumptions) in the 15 remaining reserve regions. Exclude all previously used contributors, the whole initial 378-candidate list and regions represented in z001–z068. In the fixed contributor order take up to two passes, one candidate per region per pass where possible, then stop. Keep every complete trip. Apply the existing file availability, size, license, duplicate and placeholder checks. Start numbering at z069. Do not select or replace a trip based on content or results.
2. Lock the trip manifest before viewing the photos. Use [the same travel essay brief](EDITOR.md#protocol-fixed-before-reviewing-photos), two numbered sheets and no filenames, metadata, rankings or other edits. I will pick ten in hash order, strongest five first. Have two fresh independent AI editors do the same, one in the same order and the other with the [predefined shuffle](EDITOR-EXPANSION.md#additional-development-trips--19-december-2026). Each repeat editor may nominate 20 more after locking ten. Keep these alternatives separate. Lock all edits before scoring. The primary ten are the sole reference for the main result. Keep these trips out of training and model selection.
3. Compare ungrouped **Scene coverage** against the shipped 0.6.6 **SigLIP + Qwen**, plus SigLIP alone and Apple Vision. Freeze `photo_score/triage/_coverage.npz` at SHA-256 `2f97e90f28013035eeb9500210939f843997f1795061297d5e72dce7798cf054` with the ranking code in this commit. Verify that every original opening is identical, and check offline CLI and desktop results against the replay. Never drop a failed prediction from the denominator.
4. Offer Scene coverage as an optional ranking if it finds more primary picks in 30 in total, reaches nine on at least as many primary trips, and preserves every opening. Otherwise keep it experimental. Preserve the existing default. This is a product decision distinct from the 90% goal. Report all trips including failures, both repeat edits separately and the change in exact hits at 30 with descriptive 95% intervals from 20,000 paired resamples of whole trips, seed 20261220. Regions can repeat.
