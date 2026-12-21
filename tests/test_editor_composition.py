import numpy as np
import pytest
from PIL import Image, ImageDraw

from evals.selection.composition import (
    COLUMNS,
    GROUPS,
    SMALL,
    _cells,
    _layout,
    _lines,
    _preview,
    _rays,
    _reflection,
    _repetition,
    measure,
)


def _named(image, view="large"):
    return dict(zip(COLUMNS[view], measure(image)[view], strict=True))


def _random_image(width, height):
    pixels = np.random.default_rng(954).integers(
        0, 256, (height, width, 3), dtype=np.uint8
    )
    return Image.fromarray(pixels)


def test_groups_control_and_deterministic_measurement_without_mutation():
    image = _random_image(461, 303)
    original = image.tobytes()
    result = measure(image)
    repeat = measure(image)
    assert tuple(result) == GROUPS == tuple(COLUMNS)
    for key, a in result.items():
        assert a.dtype == np.float32
        assert a.shape == (len(set(COLUMNS[key])),) == (len(COLUMNS[key]),)
        assert np.all(abs(a) <= 1)
        np.testing.assert_array_equal(a, repeat[key])
    assert image.size == (461, 303)
    assert image.tobytes() == original
    large, small, survival, shuffled, excess = result.values()
    np.testing.assert_array_equal(survival[:20], np.minimum(large, small))
    np.testing.assert_array_equal(survival[20:40], small - large)
    np.testing.assert_array_equal(excess, small - shuffled)
    np.testing.assert_array_equal(excess[:7], 0)
    assert np.any(excess[7:] != 0)
    cells, profile = _cells(_preview(image, SMALL))
    indices = np.random.default_rng(20261221).permutation(256)
    expected, _ = _layout(cells[indices], profile, _rays(image.size))
    np.testing.assert_array_equal(shuffled, expected)


@pytest.mark.parametrize("size", [(1, 1), (300, 1), (3, 500), (160, 122), (621, 199)])
def test_flat_images_have_no_structure(size):
    for group in measure(Image.new("RGB", size, (221, 130, 58))).values():
        np.testing.assert_array_equal(group, 0)


def test_no_upscale_and_identical_maps_agree():
    image = _random_image(125, 163)
    assert _preview(image, SMALL) is image
    result = measure(image)
    np.testing.assert_array_equal(result["small"], result["large"])
    np.testing.assert_allclose(result["survival"][-4:], 1, atol=1e-6)
    assert _preview(_random_image(400, 200), SMALL).size == (196, 98)
    assert _preview(_random_image(200, 400), SMALL).size == (83, 166)
    with pytest.raises(ValueError):
        measure(image.convert("L"))


def test_fine_stripes_lose_strength_below_the_thumbnail_sampling_limit():
    # A four-pixel cycle in 384 pixels becomes less than two pixels at 166.
    row = np.tile(np.array([0, 0, 255, 255], dtype=np.uint8), 96)
    image = Image.fromarray(np.tile(row, (384, 1))).convert("RGB")
    result = measure(image)
    i = COLUMNS["large"].index("edge_strength")
    j = COLUMNS["survival"].index("delta_edge_strength")
    assert result["large"][i] > 0.65
    assert result["survival"][j] < -0.3
    assert result["survival"][i] == result["small"][i]


def test_centered_and_offset_reflections_exchange_axes_on_transpose():
    left = _random_image(80, 160)
    image = Image.new("RGB", (160, 160))
    image.paste(left)
    image.paste(left.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (80, 0))
    a = _named(image)
    assert a["vertical_midline"] > 0.99
    assert a["horizontal_mirror"] < 0.5
    assert _named(image, "shuffled")["vertical_mirror"] < 0.5
    b = _named(image.transpose(Image.Transpose.TRANSPOSE))
    assert b["horizontal_midline"] == pytest.approx(a["vertical_midline"])
    off_center = _named(image.crop((0, 0, 128, 160)))
    assert off_center["vertical_mirror"] > off_center["vertical_midline"] + 0.4


def test_reflection_uses_orientation_and_never_credits_an_axis_cell_itself():
    field = np.random.default_rng(25).normal(size=(16, 16, 3))
    scores = []
    for axis in range(7, 24):
        overlap = sum(
            np.sum(field[i] * field[j] * [1, 1, -1])
            for i in range(16)
            for j in range(16)
            if i + j == axis and i != j
        )
        scores.append(max(0, overlap / np.sum(field**2)))
    np.testing.assert_allclose(_reflection(field), [scores[8], max(scores)])


def test_repeated_shapes_survive_reduction_and_outscore_a_single_shape():
    image = Image.new("RGB", (320, 320))
    draw = ImageDraw.Draw(image)
    for x in range(12, 320, 80):
        draw.polygon([(x, 165), (x + 24, 120), (x + 44, 165)], fill="white")
        if x == 12:
            solo = _named(image)
    a = measure(image)
    for key in ("large", "small"):
        row = dict(zip(COLUMNS[key], a[key], strict=True))
        assert row["repeat_x"] > row["repeat_y"] + 0.2
        assert row["repeat_twice"] > solo["repeat_twice"] + 0.1
    assert a["excess"][COLUMNS["excess"].index("repeat_x")] > 0.2
    assert a["survival"][COLUMNS["survival"].index("agreement_edges")] > 0.9


def test_repeat_peaks_match_direct_nonwrapping_displacements():
    field = np.random.default_rng(860).normal(size=(16, 16, 3))
    norm = np.sum(field**2)

    def correlation(y, x):
        a = field[y:, max(x, 0) : 16 + min(x, 0)]
        b = field[: 16 - y, max(-x, 0) : 16 - max(x, 0)]
        return np.sum(a * b) / norm

    def peak(y, x):
        sy, sx = np.sign(y), np.sign(x)
        flank = (correlation(y + sy, x + sx) + correlation(y - sy, x - sx)) / 2
        return max(0, correlation(y, x) - max(0, flank))

    expected = np.zeros(4)
    for y in range(8):
        for x in range(-7, 8):
            if max(y, abs(x)) < 2:
                continue
            k = 0 if y == 0 else 1 if x == 0 else 2
            value = peak(y, x)
            expected[k] = max(expected[k], value)
            expected[3] = max(expected[3], min(value, peak(y * 2, x * 2)))
    np.testing.assert_allclose(_repetition(field), expected, atol=1e-12)


def test_convergence_and_alignment_in_an_off_center_rectangular_scene():
    image = Image.new("RGB", (320, 192))
    draw = ImageDraw.Draw(image)
    target = (170, 78)
    for x in (0, 80, 160, 240, 319):
        for y in (0, 191):
            draw.line((x, y, *target), fill="white", width=4)
    for x in (0, 319):
        draw.line((x, 78, *target), fill="white", width=4)
    cells, profile = _cells(image)
    rays = _rays(image.size)
    _, convergence = _lines(cells, rays)
    assert np.unravel_index(convergence.argmax(), (16, 16)) == (6, 8)
    cells[:, 3] = 0
    cells[6 * 16 + 8, 3] = 1
    on, _ = _layout(cells, profile, rays)
    cells[:, 3] = np.roll(cells[:, 3], 90)
    off, _ = _layout(cells, profile, rays)
    i = COLUMNS["large"].index("convergence_at_focus")
    assert on[i] > off[i] + 0.1
    assert on[i] == pytest.approx(convergence.max())
    stripes = Image.new("RGB", image.size)
    for x in range(10, 320, 40):
        ImageDraw.Draw(stripes).line((x, 0, x, 191), fill="white", width=4)
    parallel = _named(stripes)
    assert parallel["parallel"] == pytest.approx(1)
    assert parallel["convergence_peak"] < 1e-6
    assert parallel["diagonal"] == 0
    assert _named(image)["diagonal"] > 0.2


def test_directional_votes_match_explicit_pixel_angles_and_pairwise_sines():
    rng = np.random.default_rng(2100)
    ids = rng.choice(256, size=34, replace=False)
    alpha = rng.uniform(-np.pi, np.pi, len(ids))  # tangent angles
    mass = rng.random(len(ids))
    cells = np.zeros((256, 4))
    cells[ids, 0] = mass
    cells[ids, 1] = -mass * np.cos(2 * alpha)
    cells[ids, 2] = -mass * np.sin(2 * alpha)
    lead, convergence = _lines(cells, _rays((360, 124)))
    threshold = np.cos(np.pi / 6)
    for p in (0, 63, 94, 212, 255):
        dx, dy = ids % 16 - p % 16, ids // 16 - p // 16
        beta = np.arctan2(124 * dy, 360 * dx)
        weight = (np.cos(2 * (alpha - beta)) - threshold) / (1 - threshold)
        votes = np.maximum(0, weight) * mass / mass.sum()
        votes[dx**2 + dy**2 < 4] = 0
        angle = alpha[:, None] - alpha
        score = np.sqrt(np.sum(2 * votes[:, None] * votes * np.sin(angle) ** 2))
        assert lead[p] == pytest.approx(votes.sum(), abs=1e-12)
        assert convergence[p] == pytest.approx(score, abs=1e-8)
