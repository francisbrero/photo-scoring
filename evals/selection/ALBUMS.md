# Calibration and blind travel albums

Use the [Hacettepe Visual Storygraphs summary set](https://hucvl.github.io/visual-storygraphs/) for local evaluation. Each of the five available albums contains 100 photographs from one contributor. We excluded the Flickr Paris album because the first, middle and last URLs tested returned 404. The Paris night shoot below comes from a different source. Keep all photographs, per-photo IDs, decisions, rankings and caches local. The photos are already a selection from a trip. A blind review here measures editing preferences on someone else's pictures. A fresh personal shoot remains the test of personal recall.

## Personal workflow

1. Open **Check my picks** on Amsterdam before seeing any rankings. Choose **Blind review**. Keep the photos you would want from the trip, with no quota. Seal the complete set of decisions before scoring. The blind pass creates the reference and costs a full review.
2. Use Amsterdam to choose a single method and burst setting. Record both before opening either test. Use **Top 30%**. Each set has 30 slots, with no transfer between albums.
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
