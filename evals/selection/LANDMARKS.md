# Finding shared details across a trip

## Plan before matching · 21 December 2026

The [earlier experiment](SUBSTITUTES.md) lost good choices when it removed every visually similar pair. Another two photos might show the same scene from different distances. A way to recognize the connection is to locate matching details in both and test whether several of them move together. This gives a separate check on the whole-image comparison. It can miss repetitions in smooth skies, moving subjects and scenes photographed from different angles. A stationary background can also match across different actions.

### Measurements

Use the same 430 public development and training albums, 100 photos apiece, and all 4,950 unordered pairs in each. Exclude private and test albums. Read only the original anonymous images in content order. Check digests and orientation, convert to grayscale and fit the longer side in 384 pixels without enlarging. Use [OpenCV SIFT and nearest-neighbor matching](https://docs.opencv.org/4.x/dc/dc3/tutorial_py_matcher.html) on the CPU.

1. Request up to 200 keypoints. Keep the 144 strongest distinct locations rounded to pixels, or all if fewer. Transform each descriptor by taking the square root after normalizing its sum. Keep only mutual nearest neighbors where the distance is strictly below 0.8 times the distance to the second neighbor in **each** direction. Require two alternatives on each side.
2. Normalize coordinates by the longer image side. In digest order, use every pair of matches separated by at least 0.04 in both photos to hypothesize a rotation, translation and uniform scale. Require scale from 0.4 to 2.5. Count matches with error at most 0.015 times the square root of that scale. Prefer more matches, then smaller mean squared error divided by scale, then the earliest two anchors. Require at least four consistent points.
3. Compare the number of consistent points, its fraction of the smaller set of detected locations and the spread of matched points on a 4 × 4 grid. The main strength is `1 − exp(−max(0, count − 3) / 6)`. For a second strength multiply by the geometric mean of the fractions of cells occupied on the two sides. Set both to zero without a verified match. Separately keep the number of mutual matches before verification.
4. Test synthetic translation, rotation, scaling, clutter, textureless images, exact copies, ties, rejected anchors and empty inputs. Verify nearest neighbors against direct squared distances and the alignment against an independent implementation. Check the original files again when identifying matches for inspection.

### Independent checks

- **Can this detect a repeat?** Use all [5,760 graded training pairs and 3,788 separate development pairs](STORIES.md). Report how often a repeat scores above a nonrepeat, giving half credit to ties. Pool the pairs and also compare only within the same trip. Require both judges to flag the repeat in the main analysis. Check each judge separately and repeat with the stricter near-substitute grade. Include the average of six image similarities, as in [the caption comparison](CAPTIONS.md). No fitting or threshold selection from these labels.
- **Does it improve the opening?** Start with the [joint search among 30](FIVE.md), using its original three fits. Penalize the sum of each strength across the ten pairs by 0.125, 0.25, 0.5 or 1. Keep the existing restrictions and restore the original alternative order after moving the winning five to the front. Check smaller pools by exhaustive enumeration. Report close pairs and matches across both edits at five and ten.
- **Does it improve recall?** Start with the unchanged released first fifteen. At each subsequent step subtract the same four multiples of the largest strength to any earlier choice. Use the existing costs as well. Check all 100 positions against a separate calculation. Pair each of these eight tests with its corresponding opening decision, [as before](ALTERNATIVES.md#how-to-check-a-candidate). Report the other 288 trips with their region excluded and count recovered [recurring misses](PERSISTENT-MISSES.md). Neither decision can use the other one's results.

No new trip, model installation or change to the app from a better repeat detector alone. Apply the existing qualification criteria to exact choices before considering a prospective test.

## Verification before scoring

The local comparison uses OpenCV 5.1.0, single-threaded, without OpenCL. The [matching code](landmarks.py) needs OpenCV only to locate keypoints. The nearest-neighbor and alignment calculations use NumPy. Neither dependency was added to the app.

On a synthetic textured picture the matcher kept all 134 locations for a copy, 38 after cropping, 48 after a 17° rotation and 105 after a 90° rotation. A blank had no matches. [Unit tests](../../tests/test_editor_landmarks.py) include unrelated points, tied distances, rotations with clutter and a separate fit in ordinary Cartesian coordinates. On three training trips, u001–u003, 2, 39 and 21 pairs respectively passed the geometry check. Direct double-precision distances and the separate fit reproduced 668 sampled comparisons, including every pair with four or more initial matches. Repeating u001 reproduced all 4,950 results. No grades entered these checks.

The joint search matched direct enumeration in 270 small examples. An initial cross-check of all ranking positions used 1,563 MiB at peak and hit the memory limit. Computing the independent check one trip at a time verified every position on the same pilot and reduced the peak to 528 MiB.

## What the alignments detected

We found at least four consistent points in **22,346 of 2,128,500 pairs**. Of these, 7,968 pairs aligned at twelve points or more. The number of matches varied sharply from trip to trip. The median development trip had 14 pairs with an alignment, the largest had 1,768. We checked 668 nearest-neighbor and alignment calculations on three training trips and verified the scores for all graded pairs by direct counts of wins and ties.

Among the 3,788 pairs selected for the [independent development check](CUT.md), only 16 aligned. They included just **7 of the 391** pairs both judges called a repeat. The earlier training sample included many close neighbors and 1,371 alignments, including 1,351 of its 3,708 agreed repeats. Among the ten pairs per trip in the released opening five, only two of 1,410 aligned. One showed a cyclist approaching the light at the end of a tunnel twice. The clearer view of the road placed fourth. The app put the blown-out exit first. The two pair reviewers and both full edits preferred the fourth frame. A second pair of portraits with the same subject and a different gesture had just three possible matches.

The table gives the fraction of times a repeated pair scored higher than a pair without a shared repeat judgment. Parentheses restrict comparisons to the same trip. Ties count half. Only three development pairs had two near-substitute votes, so small changes there can move the result substantially.

| Measurement | Training repeat | Development repeat | Training near | Development near |
| --- | ---: | ---: | ---: | ---: |
| Six whole-image cosines | .974 (.977) | .920 (.903) | .936 (.940) | .993 (1.000) |
| Mutual neighbors | .776 (.777) | .541 (.539) | .879 (.875) | .740 (.690) |
| Aligned points | .678 (.670) | .508 (.508) | .817 (.804) | .664 (.652) |
| Fraction of locations | .678 (.670) | .508 (.508) | .818 (.805) | .665 (.652) |
| Grid cells | .678 (.671) | .508 (.509) | .818 (.804) | .665 (.652) |
| Strength with spread | .678 (.671) | .508 (.509) | .818 (.805) | .664 (.652) |

Taking the reviewers separately gave .917 and .923 on development repeats for whole-image similarity, .508 and .507 for aligned points. Run `uv run python -m evals.selection.landmark_pairs` to reproduce every comparison from the [stored ranks](landmark-pairs.json) and original grades. The ranks preserve ties within each sample.

## Does this change the shortlist?

No weight improved exact coverage. At best the change brought two choices into the first 30 and pushed ten beyond it. Across all eight decisions **none** of the 206 recurring misses moved into the review budget. In the opening five two settings lost two choices each compared with the joint search and the others tied. All eight kept 16 close pairs and found 1,433 choices at ten.

| Penalty | Matches at five | Matches at 30 | Edits at nine | Trips with both at nine | Other 288 at five | Other 288 at 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Joint five / released 30 | 684 | 2,410 | 155 | 53 | 1,300 | 4,879 |
| Points × 0.125 | 684 | 2,396 | 146 | 48 | 1,300 | 4,879 |
| Points × 0.25 | 684 | 2,391 | 141 | 45 | 1,297 | 4,869 |
| Points × 0.5 | 682 | 2,380 | 134 | 42 | 1,297 | 4,840 |
| Points × 1 | 682 | 2,357 | 130 | 42 | 1,297 | 4,811 |
| Spread × 0.125 | 684 | 2,402 | 148 | 50 | 1,300 | 4,879 |
| Spread × 0.25 | 684 | 2,400 | 146 | 49 | 1,300 | 4,878 |
| Spread × 0.5 | 684 | 2,395 | 144 | 47 | 1,300 | 4,880 |
| Spread × 1 | 684 | 2,386 | 136 | 43 | 1,300 | 4,864 |

Run `uv run python -m evals.selection.validation_screen --paired evals/selection/landmarks-orders.json` to replay both decisions. The comparisons use separate orders for five and 30. The development sample has two edits for each of 142 albums. The pair gallery omits the pilot album. No new test trip was opened.
