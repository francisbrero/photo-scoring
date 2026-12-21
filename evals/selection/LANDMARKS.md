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
