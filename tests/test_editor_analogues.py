"""Cross-trip matches from numerical fixtures only."""

import numpy as np
import pytest

from evals.selection import analogues as a


@pytest.mark.parametrize("storage,atol", [(np.float32, 3e-7), (np.float16, 4e-4)])
def test_reconstruct_with_independent_view_scales_and_rounding(storage, atol):
    rng = np.random.default_rng(216)
    inputs, expected, cosines = [], [], []
    for width, scale in [(9, 0.2), (7, 1.3)]:
        raw = rng.standard_normal((12, width)) + rng.standard_normal(width)
        raw /= np.linalg.norm(raw, axis=1, keepdims=True)
        centered = raw - raw.mean(axis=0)
        packed = scale * (
            centered / (np.linalg.norm(centered) / np.sqrt(len(raw))) + 0.3 * raw
        )
        inputs.append(packed)
        expected.append(raw)
        cosines.append(raw @ raw.T)
    packed = np.hstack(inputs).astype(storage)
    frozen = packed.copy()
    actual = a.restore(packed, np.array(cosines, dtype=storage), (9, 7))
    np.testing.assert_array_equal(packed, frozen)
    np.testing.assert_allclose(actual, np.hstack(expected) / np.sqrt(2.0), atol=atol)
    np.testing.assert_allclose(np.linalg.norm(actual, axis=1), 1.0, atol=2e-7)


def test_constant_view_has_no_role():
    x = a.restore(np.ones((4, 2)), np.ones((1, 4, 4)), (2,))[None]
    look, role, mix = dict(a.blocks(x, x)).values()
    np.testing.assert_array_equal(role, 0.0)
    np.testing.assert_allclose(look, 1.0, atol=1.0e-7)
    np.testing.assert_allclose(mix, 0.5 * look)


def test_both_directions_match_individually_centered_albums():
    rng = np.random.default_rng(5)
    x = rng.normal(size=(3, 5, 11))
    y = rng.normal(size=(2, 6, 11))

    def unit(v):
        return v / np.linalg.norm(v, axis=-1, keepdims=True)

    x, y = unit(x), unit(y)
    result = dict(a.blocks(x, y))
    for j, left in enumerate(x):
        for k, right in enumerate(y):
            look = left @ right.T
            role = unit(left - left.mean(0)) @ unit(right - right.mean(0)).T
            for key, expected in zip(
                a.MEASURES, [look, role, (look + role) / 2], strict=True
            ):
                z = result[key]
                np.testing.assert_allclose(z[j, :, k, :], expected, atol=1.0e-12)
                for data, ref, i, h in [
                    (z, expected, j, k),
                    (z.transpose(2, 3, 0, 1), expected.T, k, j),
                ]:
                    pos, high = a.closest(data)
                    np.testing.assert_array_equal(pos[i, :, h], ref.argmax(1))
                    np.testing.assert_allclose(high[i, :, h], ref.max(1), atol=1.0e-12)


def test_ties_and_exclusions_are_resolved_before_reading_any_votes():
    similarity = np.array(
        [
            [
                [[1.0, 1.0], [0.2, 0.2], [1.0, 1.0], [0.1, 0.2], [0.1, 0.2]],
                [[1.0, 1.0], [0.1, 0.2], [1.0, 1.0], [0.1, 0.1], [0.3, 0.3]],
            ]
        ]
    )
    ix, sim = a.closest(similarity)
    sources = np.array([False, True, False, True, True])
    sim[0, 0, 0] = np.nan
    ix[0, 1, 2] = 100
    trips, picks = a.neighbors(sim[0], ix[0], sources, 2)
    np.testing.assert_array_equal(trips, [[1, 3], [4, 1]])
    np.testing.assert_array_equal(picks, [[0, 1], [0, 1]])
    with pytest.raises(ValueError):
        a.neighbors(sim[0], ix[0], sources, 4)
    with pytest.raises(ValueError):
        a.neighbors(sim[0], ix[0], np.ones(5, dtype=bool), 2)


def test_offsets_are_regularized_and_control_ignores_prior():
    choices = np.array([[0.5, 1.0], [0.0, 0.0]])
    prior = np.array([[0.5, 0.5], [0.25, 0.25]])
    adjustment, control = a.offsets(choices, prior)
    np.testing.assert_allclose(adjustment, [0.5 / 2.5, -0.5 / 2.375])
    np.testing.assert_allclose(control, np.log([2.5 / 9.5, 1.0 / 11.0]))
    assert np.isfinite(a.offsets(np.ones_like(prior), np.zeros_like(prior))).all()


def test_invalid_or_missing_data_fails():
    with pytest.raises(ValueError):
        a.restore(np.zeros((2, 2)), np.ones((1, 2, 2)), (2,))
    with pytest.raises(ValueError):
        a.restore(np.ones((2, 2)), np.ones((1, 2, 2)), (1,))
    with pytest.raises(ValueError):
        a.offsets(np.ones((4, 2)), np.full((4, 2), 1.1))
    with pytest.raises(ValueError):
        a.closest(np.full((4, 3, 4, 3), np.nan))
