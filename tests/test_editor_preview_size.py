import numpy as np
import pytest
from PIL import Image

from evals.selection import preview_size as p


@pytest.mark.parametrize(
    "w,h,small",
    [
        (784, 444, (196, 111)),
        (333, 664, (83, 166)),
        (155, 132, (155, 132)),
        (1000, 1, (196, 1)),
    ],
)
def test_review_size_and_mirror_are_in_memory_only(w, h, small):
    pixels = np.random.default_rng(265).integers(256, size=(h, w, 3), dtype=np.uint8)
    x = Image.fromarray(pixels)
    a, b, c, d = [p.preview(x, m) for m in p.VIEWS]
    assert x.size == a.size == b.size == (w, h)
    assert c.size == d.size == small
    np.testing.assert_array_equal(x, pixels)
    np.testing.assert_array_equal(a, pixels)
    np.testing.assert_array_equal(b, pixels[:, ::-1])
    np.testing.assert_array_equal(d, np.array(c)[:, ::-1])
    if w == small[0]:
        np.testing.assert_array_equal(c, pixels)
    with pytest.raises(ValueError):
        p.preview(x, "crop")


def test_mean_vote_is_independent_of_measurement_length_and_order():
    x = np.random.default_rng(21).normal(size=(4, 6, 3, 7))
    y = p.feature_mean(x)
    np.testing.assert_allclose(np.linalg.norm(y, axis=-1), 1.0, atol=2.0e-7)
    weights = np.linspace(0.3, 1.3, 4 * 6 * 3).reshape(4, 6, 3, 1)
    np.testing.assert_allclose(p.feature_mean((weights * x)[::-1]), y, atol=3.0e-7)
    with pytest.raises(ValueError):
        p.feature_mean(x[:, 0])
    x[:, 1, 1] = 0.0
    with pytest.raises(ValueError):
        p.feature_mean(x)


def test_changes_use_the_same_unmodified_anchor_and_half_the_opening_weight():
    scores = np.arange(4 * 2 * 6).reshape(4, 2, 6)
    d = p.shifts(scores, scores[0] + 50)
    assert len(d) == 9
    for label, step in [
        ("mirror", 12),
        ("small", 24),
        ("small-mirror", 36),
        ("orientations-full", 6),
        ("orientations-small", 30),
        ("sizes", 12),
        ("sizes-mirror", 24),
        ("all", 18),
        ("features", 50),
    ]:
        np.testing.assert_array_equal(d[label][0], step / 2)
        np.testing.assert_array_equal(d[label][1], step)
    base = np.repeat(scores[:1], 4, axis=0)
    assert not any(v.any() for v in p.shifts(base, base[0]).values())
    with pytest.raises(ValueError):
        p.shifts(base[:3], base[0])
    with pytest.raises(ValueError):
        p.shifts(base, base[0] * np.nan)
