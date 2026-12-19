# Calibration and blind travel albums

Use the [Hacettepe Visual Storygraphs summary set](https://hucvl.github.io/visual-storygraphs/) for local evaluation. Each of the five available albums contains 100 photographs from one contributor. We excluded the Flickr Paris album because the first, middle and last URLs tested returned 404. The Paris night shoot below comes from a different source. Keep all photographs, per-photo IDs, decisions, rankings and caches local. The photos are already a selection from a trip. A blind review here measures editing preferences on someone else's pictures. A fresh personal shoot remains the test of personal recall.

## Prepare the photos

From the repository root, run the first command once to download the three albums (about 60 MiB). The second command checks them offline at any time. If the numbered folders are already present, only the check is needed.

```sh
uv run --frozen python -m evals.selection.albums
uv run --frozen --offline python -m evals.selection.albums --verify-only
```

Each folder under `calibration_photos/` has 100 photos. Open **01-Amsterdam** first. The [installer](albums.py) reads only the city lists in the pinned [study archive](https://hucvl.github.io/visual-storygraphs/summary-set.zip). It retrieves the original JPEG bytes at the listed size from Flickr, checks the complete set of content hashes and publishes each album only after verification. If a link expires or the bytes change, keep any previously verified copy. The installer leaves existing folders alone and rejects changed sets. It never scores photos or reads the app database.

Append `--public` to either command for the separate Tokyo and Venice inputs in `build/recall-lab/public/`. The installer supplies only travel photographs. The Paris crops, keeper folders, reports and local start page are separate research artifacts.

## Personal workflow

1. In the [desktop app](../../packages/desktop/README.md#check-a-shortlist-against-your-picks) open **Check my picks** before seeing any rankings. Choose **Browse**, select **01-Amsterdam** and start **Blind review**. Use **K** to keep, **P** to pass or **Backspace** to reconsider. Pick the photos you genuinely want, with no quota. Finish with **Seal choices** before scoring. The blind pass creates the reference and costs a full review.
2. Start Amsterdam with Apple Vision on supported Macs, burst grouping off, and **Top 30%**. Leave the built-in comparisons enabled. Use **Compare saved rankings** to choose a single method, criterion and burst setting. Record them before opening either test. Each set has 30 slots, with no transfer between albums.
3. Repeat the blind pass and use those same settings on Istanbul and New York separately. Save each test summary after all 30 previews load. Only initial matches count. An extra frame costs a review. A passing test requires at least ceil(0.90 × number kept) exact original matches on **each** album in budget. Keep any infeasible or failed tests in the results.

No ranking or external pick lists are supplied for these three albums. They were checked for file integrity, duplicate content and cross-album overlap. Filenames are three-digit numbers assigned in ascending SHA-256 order without using selections.

## Independent comparison

The other two albums have published summaries. Each person chose ten representative photos. Score every person separately with no consensus label. We previously used the answers alone to [study disagreement](../../docs/plans/keeper-recall.md#can-one-list-meet-the-goal-for-different-people). Use Tokyo to choose one of five offline settings. Evaluate that choice on Venice. This is a new application of the rankings to previously studied public data.

Also evaluate the fixed choice against the photographer's published edit of a new [Paris night project](https://sixsnailsfromburgundy.wordpress.com/2014/12/10/contact-sheets/). Use every individual exposure on the four distinct sheets from three outings, with one budget for the project. Exclude the repeated last sheet, the separate edit of 5630 and the second copy of 5726. This gives 185 candidates and 55 slots. Crop away borders and captions and restore upright orientation before ranking. Screen resolution, visible processing and unavailable originals limit the comparison.

Use Photo Scorer 0.5.8 on arm64 macOS 26.7.3. The settings in priority order are Apple Vision, Travel highlights, Quick Portfolio at 60% aesthetic weight, Quick Standout and Technical quality. Grouping stays off. Apple Vision is the fixed control. Choose by total hits after 30 reviews on Tokyo, breaking ties by more summaries with at least nine matches, then fewer total reviews to reach nine per person, then priority order. Report each test separately. If a photographer match is ambiguous, give bounds and withhold a passing verdict.

### Commitments before scoring the rankings against the answers

Each digest covers all five complete orders for one public collection. No personal trials enter this table.

| Collection | Inputs | Slots | SHA-256 of order file |
| --- | ---: | ---: | --- |
| Tokyo | 100 | 30 | `fc68c0f4218214e7f371243ed04d965a4468edebcca88ac0bedfa2f0b856c89c` |
| Venice | 100 | 30 | `42fc0363f5f9a0d145392a0e1f58a10ee431279884721dfc176a6855421cfd6a` |
| Paris night | 185 | 55 | `ab2fe5d7ea831209e39a0c6af754dd03110328448f8c366af0710d11177dabc4` |

The Paris night order was fixed before opening the photographer's chosen sheet. Collection identity uses the hash of sorted content IDs joined by a newline without a trailing newline. Serialize a JSON object with fields `collection`, `rankings` and `os_version` in that order. The rankings map uses the method order above with the app's display names. Use Python `json.dumps(value, indent=2, ensure_ascii=False)`, one trailing newline and UTF-8.

### Calibration decision

On Tokyo, each of 20 people chose ten photos. The 200 choices can include the same photograph many times. The numbers below count matches with each person's choices in the same 30 frames. No setting reached nine matches for any of the 20 people.

| Setting | Matches out of 200 | Recall | Mean frames to reach nine |
| --- | ---: | ---: | ---: |
| Apple Vision | 82 | 41% | 72.40 |
| Travel highlights | 82 | 41% | 72.40 |
| Quick Portfolio | 57 | 28.5% | 83.50 |
| Quick Standout | 52 | 26% | 81.55 |
| Technical quality | 87 | 43.5% | 83.95 |

The rule selects **Technical quality** (Quick, quality criterion, no grouping) for both tests. Keep Apple Vision as the control. This decision applies only to the public experiment. Personal calibration is separate. The local decision file has SHA-256 `b97078e7d12c81d2769145e21f0568babe56ab350a9f3a86ed8f3bafdc9cfcd0`.

### Results on the other two collections

**Neither method reached the goal consistently.** On Venice, Technical quality recovered more of the reviewers’ choices. On Paris, it missed 40 of the photographer’s 47 selections. A uniformly random ordering would average 30% recall in Venice and 29.73% in Paris.

| Collection and method | Reviews | Hits | Misses | Recall | Precision | Reviews to 90% | People reaching 90% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Venice · Technical quality | 30/100 | 124/200 | 76 | 62% | 20.67% | 61.8 | 1/20 |
| Venice · Apple Vision | 30/100 | 58/200 | 142 | 29% | 9.67% | 75.25 | 0/20 |
| Paris night · Technical quality | 55/185 | 7/47 | 40 | 14.89% | 12.73% | 171 | 0/1 |
| Paris night · Apple Vision | 55/185 | 8/47 | 39 | 17.02% | 14.55% | 170 | 0/1 |

For Venice the review count is per person. Hits sum across 20 ten-photo summaries of one album. Precision and reviews to 90% are means across people. The primary method recovered between four and nine photos per person. For the other settings, Travel highlights matched 58 choices, Quick Portfolio 85 and Quick Standout 92. None passed for any reviewer. The task in the [original study](https://hucvl.github.io/visual-storygraphs/) was to summarize a trip.

For Paris the [photographer’s working selection](https://sixsnailsfromburgundy.wordpress.com/category/assignments/assignment-1-square-mile/assignment-1-resources/) shows 48 labeled thumbnails. One is a second treatment of a selected exposure. All 48 captions agree with the closest of the 185 inputs by grayscale correlation after undoing rotation. The lowest match was 0.9947. That leaves 47 distinct choices and a target of 43. Travel highlights found 8, Quick Portfolio 13 and Quick Standout 15. Motion blur features prominently in these choices. Technical quality is a poor guide to this edit. The 315 × 209 pixel crops include processing and cannot measure full-resolution focus.

### Local replay

On the machine with the prepared research files, open **Check my picks**, then **Browse** for the input folder and **Choose keeper folder** for the matching reference below. All paths are relative to `build/recall-lab/`. Select **Local estimates**, **Technical quality**, **Top 30%**, with **Show one per burst first** off. Repeat with Apple Vision to check the control.

| Input | Keeper folder | Technical quality | Apple Vision |
| --- | --- | ---: | ---: |
| `public/Tokyo` | `keepers/Tokyo-reviewer-01` | 2/10 | 4/10 |
| `public/Venice` | `keepers/Venice-reviewer-01` | 7/10 | 2/10 |
| `public/Paris-night` | `keepers/Paris-night` | 7/47 | 8/47 |

The two ten-photo replays use the first person in each source file for convenience. The main results use all 20. On all six replays, the packaged desktop app loaded every shortlisted preview in the frozen order. The CLI returned the same files, hits and minimum review length. No input went unscored. The following example replays Venice with an independent cache and a new output directory.

```sh
work=$(mktemp -d)
lab="$PWD/build/recall-lab"
HOME="$work" ./build/arm64-cli/bin/photo-score triage \
  -i "$lab/public/Venice" --keepers "$lab/keepers/Venice-reviewer-01" \
  --backend quick --criteria quality --top 30% \
  -o "$work/shortlist" --test-summary "$work/summary.txt"
cat "$work/summary.txt"
```

To check the complete public experiment on that machine, run `./build/arm64-cli/bin/python build/recall-lab/replay.py`. It checks the input and answer digests, reads all 41 selections from the three public collections and recomputes results from the saved rankings. Add `--rerank` to regenerate all five rankings in an empty temporary cache. It flags changes in order before comparing with the answers. On the original Mac, a second run reproduced all 15 orders exactly.

After inspecting these results, use Tokyo, Venice and Paris for regression tests. Fresh independent selections are still required to measure personal recall.
