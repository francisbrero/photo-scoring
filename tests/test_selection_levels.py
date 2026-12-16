"""Exercise the five-word protocol without local weights or public photos."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from evals.selection import levels
from photo_score.ingestion.discover import discover_images


@pytest.mark.parametrize("bad", [[], [3], [3, 5]])
def test_require_distinct_single_tokens(bad):
    tokenizer = Mock()
    tokenizer.encode.side_effect = [[0], [1], [2], [3], bad]
    with pytest.raises(ValueError, match="distinct single tokens"):
        levels.token_ids(tokenizer)


def test_freeze_and_replay_five_word_ratings(tmp_path, monkeypatch):
    folder = tmp_path / "photos"
    folder.mkdir()
    for i in range(10):
        Image.new("RGB", (20, 20), (i, 1, 2)).save(folder / f"{i}.png")
    records = sorted(discover_images(folder), key=lambda r: r.image_id, reverse=True)
    ids = [r.image_id for r in reversed(records)]
    monkeypatch.setattr(levels, "inputs", lambda *args: {"album": records})
    # Two top ties use content order. The last keeper is outside the budget.
    ratings = [
        levels.Rating(score=s, mass=0.25)
        for s in [1, 0, 1, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]
    ]
    predict = Mock(side_effect=[*ratings[:3], InterruptedError()])
    monkeypatch.setattr(levels, "predict", predict)
    factory = Mock(return_value=nullcontext(SimpleNamespace(_device="cpu")))
    monkeypatch.setattr(levels, "create_inference_client", factory)
    labels = Mock(return_value={"album": [ids[0], ids[4]]})
    monkeypatch.setattr(levels, "answers", labels)

    with pytest.raises(InterruptedError):
        levels.run(tmp_path, "shoots", freeze=False, cache_only=False)
    factory.assert_called_once_with(backend="local")
    with pytest.raises(ValueError, match="Incomplete"):
        levels.run(tmp_path, "shoots", freeze=False, cache_only=True)
    factory.assert_called_once()
    labels.assert_not_called()

    predict.side_effect = ratings[3:]
    frozen = levels.run(tmp_path, "shoots", freeze=True, cache_only=False)
    assert predict.call_count == 11
    labels.assert_not_called()
    order = [ids[0], *ids[2:], ids[1]]
    assert frozen["album"] == {
        "total": 10,
        "mean_mass": 0.25,
        "sha256": levels.commitment({"levels": order}),
    }
    factory.reset_mock()
    replay = levels.run(tmp_path, "shoots", freeze=False, cache_only=True)
    factory.assert_not_called()
    labels.assert_called_once()
    assert replay["album"] == {
        **frozen["album"],
        "budget": 3,
        "keeper_count": 2,
        "hits": 1,
        "min_review_for_90": 4,
        "passed": False,
    }
    with pytest.raises(ValueError, match="five-word experiment"):
        levels.run(tmp_path, "dense", freeze=True, cache_only=False)
