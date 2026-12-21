import numpy as np
import pytest
from evals.selection.crop_pilot import direct, inputs, advance


def test_full_response_includes_terminator_but_only_four_decimal_digits_matter_to_weakest():
    q = -np.ones((5, 20))
    q[np.arange(4), [5, 9, 13, 17]] = -2
    q[-1, -1] = -8
    s = direct(q)
    np.testing.assert_equal(s["whole"], [-21] * 4 + [-27])
    np.testing.assert_equal(s["weakest"], [-2] * 4 + [-1])


@pytest.mark.parametrize(
    "a",
    [
        np.ones((2, 20)),
        np.empty((0, 20)),
        np.zeros((2, 19)),
        np.zeros((20,)),
        np.full((2, 20), -np.inf),
    ],
)
def test_bad_token_data(a):
    with pytest.raises(ValueError):
        direct(a)


def test_center_after_unit_normalization_no_inplace_updates():
    x = np.array([[3.0, 0], [0.0, 4.0]])
    fields = {"sides7": x, "sides15": x[::-1], "sides23": x * 10}
    y = inputs("sides", fields)
    np.testing.assert_allclose(y[0], [0.5, -0.5, -0.5, 0.5, 0.5, -0.5])
    np.testing.assert_array_equal(x, [[3.0, 0], [0.0, 4.0]])
    np.testing.assert_allclose(y.mean(0), 0)
    np.testing.assert_allclose(inputs("merged", {"merged": x[::-1]}), y[:, 2:4])


def test_token_inputs_keep_every_margin():
    data = {"ll": -np.ones((2, 20)), "gap": np.array([[2] * 20, [-3] * 20])}
    x = inputs("tokens", data)
    np.testing.assert_equal(x[:, :20], 0)
    np.testing.assert_equal(x[0, 20:], 2.5)
    np.testing.assert_equal(x[1, 20:], -2.5)
    with pytest.raises(ValueError):
        inputs("tokens", dict(data, gap=np.ones((2, 19))))
    with pytest.raises(ValueError):
        inputs("base", {"base": np.array([[0, 1], [0, 0]])})


def test_direct_uses_one_pilot_gate():
    assert advance("whole", 352, 0, 410, 40)
    assert not advance("whole", 351, 39, 300, 30)
    assert advance("weakest", 288, 40, 410, 50)
    assert not advance("weakest", 287, 75, 410, 50)


def test_an_adapted_input_has_to_add_information():
    assert advance("tokens", 395, 20, 380, 30)
    assert not advance("tokens", 394, 39, 380, 30)
    assert advance("sides", 380, 40, 380, 30)
    assert not advance("sides", 379, 50, 380, 30)
    assert not advance("picture", 350, 39, 310, 25)
    for k in ("app", "base", "control"):
        assert not advance(k, 500, 80, 360, 20)
    with pytest.raises(ValueError):
        advance("new", 500, 80, 360, 20)
