# Do nearby reframes show up twice?

The opt-in **Show one per burst first** setting promotes the highest rated frame in each group. A useful group should contain closely related photographs and offer the rest for inspection. This test measures grouping. The [exact selection test](README.md) measures whether a photographer’s preferred frame appears in budget.

## Protocol

Use the [verified burst splits](SOURCES.md) and their fixed content order. These data have already been used for other ranking experiments. The prepared files have no EXIF. Give every frame the **same simulated capture time**, even across unrelated series. This deliberately gives every possible pair a chance to trigger the timing rule. It tests a failure case in which the clock cannot help distinguish scenes. It cannot measure how often this happens in a camera roll.

Compare the previous edge, tone, aspect and color checks with the additional reframe check. Apply the same grouping algorithm to both. A candidate has to match every member to join a group. Count all pairs in each resulting group. A stack of four contributes six pairs. Report pairs from the same series, pairs from different series, and groups that span more than one series. Count every pair in the reference series in the denominator, even where an input is too flat to fingerprint.

- On 60 development series with 195 exposures and 226 within-series pairs, the previous rule joined 21 correct pairs. The new one joined 61. Neither returned any cross-series pairs.
- We evaluated several color resolutions, spatial layouts and thresholds on development data, including examples of nearby reframes. We considered both wrong links and missed retakes. Development performance is optimistic.
- On the 152 test series, require at least twice as many correct pairs and at least 95% of the returned pairs to be from one series. If the check fails, keep the old behavior for release. No changes to ungrouped orders are allowed.
- The [group predictions](grouping.py) have SHA-256 digest `317b1a69e79487d4b13f9a2a0c87cce5a0a25c094d91b7cf90382c49c8276c53` on the test split, recorded before comparing with the reference. Only the digest is stored here.

## Results

The groups fixed in `11dcae8` matched the test digest. The new rule linked three times as many pairs within a series. Of the 182 links it made, **180 belonged to the same series (98.9%)**. One group crossed a series boundary, accounting for both mistakes. The additional check passed both conditions. It still missed 393 of 573 related pairs.

| Split | Rule | Same-series links | Cross-series links | Groups mixing series |
| --- | --- | ---: | ---: | ---: |
| Development · 195 photos | Edges and tones | 21 / 226 | 0 | 0 |
| | With reframes | 61 / 226 | 0 | 0 |
| Test · 494 photos | Edges and tones | 60 / 573 | 0 | 0 |
| | With reframes | 180 / 573 | 2 | 1 |

These are links between frames, independent of which one is ranked first. The photographer may want both. A different photograph appearing in the first 30% can also displace a keeper. Keep grouping optional and charge every extra frame the reviewer opens.

## Rule in 0.5.6

Keep every match from the original pairwise test. Also consider photos made at most 15 seconds apart, using the original EXIF camera time. Require the existing aspect and regional chroma checks. Skip the additional check if either photograph lacks a camera time.

For a 48 × 48 preview, count luminance and chroma bins in a grid of two columns by three rows. Use eight levels per channel with chroma centered on neutral and a step of 24. A color must cover at least 2% of the full preview to count toward palette size. Require at least seven substantial colors in both frames. The Bhattacharyya coefficient of the two tiled histograms must be at least 0.84, relaxed to 0.82 if both have at least ten substantial colors. This allows limited movement within each tile. A shared palette can still hide changes in pose, subject or expression.

## Reproduce

Prepare both splits as described in [Sources](SOURCES.md#preparation). With `WORK` set to the parent of the two directories, run

```sh
uv run --frozen --offline python -m evals.bursts.grouping "$WORK/dev" --split dev
uv run --frozen --offline python -m evals.bursts.grouping "$WORK/test" --split test --freeze
uv run --frozen --offline python -m evals.bursts.grouping "$WORK/test" --split test
```

The freeze step reads no reference. The benchmark never writes image metadata or modifies the score cache.
