"""Exercise the joint opening training math on tiny synthetic CPU batches."""

import numpy as np
import pytest

from photo_score.triage import opening_ensemble, opening_network

mx = pytest.importorskip("mlx.core")

from evals.selection import joint_network as joint  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def cpu():
    with mx.stream(mx.cpu):
        yield


def _inputs(trips=2):
    rng = np.random.default_rng(42)
    images = rng.normal(size=(trips, 6, 9)).astype(np.float16)
    sims = rng.random((trips, 4, 6, 6)).astype(np.float16)
    hints = rng.standard_normal((trips, 6, 132), dtype=np.float32)
    votes = rng.random((trips, 6, 3), dtype=np.float32)
    return images, sims, hints, votes


@pytest.mark.parametrize(
    "family,variant",
    [
        (family, variant)
        for family in ("represent", "context", "reason")
        for variant in joint.FAMILIES[family]
    ],
)
def test_training_scores_match_offline_inference(family, variant):
    x, s, h, _ = _inputs()
    rng = np.random.default_rng(74)
    w = joint._initialize(rng, x.shape[-1], h.shape[-1], family, variant)
    for key in sorted(opening_ensemble._EXTRA.keys() & w.keys()):
        assert not np.asarray(w[key]).any()
        w[key] = mx.array(0.1 * rng.standard_normal(w[key].shape, dtype=np.float32))
    scores, reasons = joint._scores(
        w, *(mx.array(a.astype(np.float32)) for a in (x, s, h)), variant
    )
    weights = {k: np.asarray(v) for k, v in w.items()}
    if family == "reason":
        assert reasons.shape == (*x.shape[:2], 8)
        if "routes" not in w:
            variant = "release"
    else:
        assert reasons is None
    expected = [
        opening_network.scores(weights, a, b, c, variant)
        for a, b, c in zip(x, s, h, strict=True)
    ]
    np.testing.assert_allclose(np.asarray(scores), expected, atol=3e-6)


def test_pair_loss_uses_mean_logit_correct_side_and_fixed_denominator():
    scores = mx.array([[[1.0, 2.0, 3.0], [1.0, 0.0, 2.0]], [[0.0] * 3, [0.0] * 3]])
    pairs = np.zeros((2, 20, 4), np.float32)
    pairs[0, :2] = [[0, 1, 0, 2], [1, 0, 1, 0]]
    pairs[1, 0] = [1, 0, 1, 1]
    expected = (3 * np.log1p(np.exp(-1)) + 2 * np.log(2)) / 80
    for variant, weight in (
        ("low", 0.1),
        ("high", 0.4),
        ("similar", 0.2),
        ("equal", 0.2),
    ):
        actual = joint._preference(scores, mx.array(pairs), variant)
        assert actual.item() == pytest.approx(weight * expected)


def test_reason_and_impact_have_separate_normalizers_and_a_control():
    scores = mx.zeros((2, 6, 8))
    labels = np.zeros(scores.shape, np.float32)
    labels[0, 0] = [0.5, 0, 0.5, 0, 0, 0, 1, 0]
    for variant, cost in (
        ("reason", np.log(5)),
        ("strength", np.log(3)),
        ("both", np.log(15)),
        ("experts", np.log(15)),
        ("extra", 0.0),
    ):
        actual = joint._reason(scores, mx.array(labels), variant)
        assert actual.item() == pytest.approx(cost * 0.08 / 48)


def test_original_trainer_receives_prepared_inputs_and_only_budget_losses(monkeypatch):
    inputs = _inputs()

    def capture(x, s, h, y, seed, *, extra_loss):
        assert all(a is b for a, b in zip((x, s, h, y), inputs, strict=True))
        assert seed == 280
        return extra_loss

    monkeypatch.setattr(joint.net, "_train", capture)
    monkeypatch.setattr(joint.fit_budget, "objective", lambda name: name)
    for family in ("release", "votes", "support", "budget", "contrast"):
        for variant in joint.FAMILIES[family]:
            loss = joint.train(*inputs, 280, family=family, variant=variant)
            assert loss == (variant if family == "budget" else None)


@pytest.mark.parametrize(
    "family,variant,shape",
    [("preference", "high", (20, 4)), ("reason", "both", (6, 8))],
)
def test_zero_labels_reproduce_release_with_streamed_partial_batches(
    monkeypatch, family, variant, shape
):
    x, s, h, y = _inputs(11)

    class Store:
        def __init__(self, data):
            self.shape = data.shape
            self.data = data
            self.reads = []

        def __len__(self):
            return self.shape[0]

        def __getitem__(self, rows):
            self.reads.append(rows.tolist())
            return self.data[rows]

    monkeypatch.setattr(joint.net, "_EPOCHS", 2)
    images, similarities = Store(x), Store(s)
    baseline = joint.net._train(x, s, h, y, 12, epochs=2)
    actual = joint.train(
        images,
        similarities,
        h,
        y,
        12,
        family=family,
        variant=variant,
        auxiliary=np.zeros((len(x), *shape), np.float32),
    )
    assert images.reads == similarities.reads
    assert list(map(len, images.reads)) == [10, 1, 10, 1]
    for key, value in baseline.items():
        np.testing.assert_array_equal(value, actual[key])


@pytest.mark.parametrize(
    "family,variant,key",
    [
        ("represent", "local", "comparison"),
        ("context", "strong", "context"),
        ("reason", "strength", "why"),
        ("reason", "experts", "routes"),
        ("reason", "extra", "routes"),
    ],
)
def test_extra_parameters_receive_gradients(monkeypatch, family, variant, key):
    monkeypatch.setattr(joint.net, "_EPOCHS", 2)
    args = _inputs()
    labels = None
    if family == "reason":
        labels = np.zeros((2, 6, 8), np.float32)
        labels[:, 1, [1, 6]] = 1
    w = joint.train(*args, 111, family=family, variant=variant, auxiliary=labels)
    assert all(v.dtype == np.float32 and np.isfinite(v).all() for v in w.values())
    assert w[key].any()
    if variant == "strength":
        assert not w["why"][:, :5].any()
    if variant == "experts":
        assert w["why"].any()


def test_reject_unknown_fits_and_misaligned_labels():
    args = _inputs()
    x, s, h, y = args
    with pytest.raises(ValueError, match="aligned"):
        joint.train(x, s[:, :3], h, y, 12, family="release", variant="release")
    with pytest.raises(ValueError, match="Unknown"):
        joint.train(*args, 12, family="reason", variant="local")
    for family, variant in (("preference", "low"), ("reason", "extra")):
        with pytest.raises(ValueError, match="auxiliary"):
            joint.train(*args, 12, family=family, variant=variant)
    with pytest.raises(ValueError, match="auxiliary"):
        joint.train(
            *args,
            12,
            family="release",
            variant="release",
            auxiliary=np.zeros((2, 20, 4), np.float32),
        )
