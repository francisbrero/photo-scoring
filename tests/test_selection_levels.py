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


def test_context_cache_depends_on_ordered_alternatives(tmp_path, monkeypatch):
    keys = list("abcdef")
    records = [
        SimpleNamespace(image_id=k, file_path=tmp_path / k, require_current=Mock())
        for k in reversed(keys)
    ]
    monkeypatch.setattr(levels, "inputs", lambda *_: {"album": records})
    client = SimpleNamespace(_device="cpu")
    factory = Mock(return_value=nullcontext(client))
    monkeypatch.setattr(levels, "create_inference_client", factory)
    predict = Mock(return_value=levels.Rating(score=0.2, mass=0.95))
    monkeypatch.setattr(levels, "predict", predict)
    labels = Mock(return_value={"album": ["b"]})
    monkeypatch.setattr(levels, "answers", labels)
    stored = {}
    monkeypatch.setattr(levels, "saved_scores", lambda *_: stored)

    def run(mode, *, freeze=True, cache_only=True):
        return levels.run(
            tmp_path, "dev", freeze=freeze, cache_only=cache_only, mode=mode
        )["album"]

    with pytest.raises(ValueError, match="development"):
        levels.run(tmp_path, "holdout", freeze=True, cache_only=False, mode="context")
    with pytest.raises(ValueError, match="Curator"):
        run("context", cache_only=False)
    factory.assert_not_called()
    mac = {k: 100 - i * 20 for i, k in enumerate(keys)}
    stored["Apple Vision + Curator"] = mac
    direct = run("direct", cache_only=False)
    combined = run("combine")
    assert combined["sha256"] == direct["sha256"]
    assert predict.call_count == len(keys)
    with pytest.raises(ValueError, match="Incomplete"):
        run("context")
    predict.reset_mock()
    frozen = run("context", cache_only=False)
    assert frozen == run("context")
    labels.assert_not_called()
    assert predict.call_count == len(keys)
    for call, k in zip(predict.call_args_list, keys, strict=True):
        _, path, refs = call.args
        assert path.name == k
        assert [ref.image_id for ref in refs] == [x for x in keys if x != k][:4]
    assert run("context", freeze=False)["combined"]["hits"] == 0
    mac["b"], mac["a"] = mac["a"], mac["b"]
    with pytest.raises(ValueError, match="Incomplete"):
        run("context")
    predict.reset_mock()
    result = run("context", cache_only=False, freeze=False)
    assert result["hits"] == 0 and result["combined"]["hits"] == 1
    # Candidates a and b still see the same alternatives.
    assert [call.args[1].name for call in predict.call_args_list] == keys[2:]
    assert run("direct") == direct
    with pytest.raises(ValueError, match="four distinct"):
        levels.references(records[:4], records[0])


def test_five_word_combination_ties_use_content_order():
    ratings = {k: levels.Rating(score=i / 3, mass=1) for i, k in enumerate("dcba")}
    # Mac scores differ by exactly one third of the opposite gap in ranks.
    mac = {"d": 62.5, "a": 100 * 7 / 24, "c": 50, "b": 50}
    assert levels.combine(mac, ratings) == list("badc")
    with pytest.raises(ValueError, match="entire collection"):
        levels.combine({}, ratings)
