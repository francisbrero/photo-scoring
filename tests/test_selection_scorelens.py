"""Reproduce the selection protocol with small synthetic ratings and no model."""

import hashlib
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from evals.selection import public, scorelens


def test_reject_checkpoint_before_loading_optional_libraries(tmp_path, monkeypatch):
    (tmp_path / "config.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="config.json"):
        scorelens.load(tmp_path)
    monkeypatch.setattr(scorelens, "CONFIG", hashlib.sha256(b"{}").hexdigest())
    (tmp_path / "model.safetensors").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="model.safetensors"):
        scorelens.load(tmp_path)


def test_ties_across_domains_and_opposing_rankings():
    positions = scorelens._percentiles({"a": 1, "b": 2, "c": 2, "d": 3})
    assert positions == {"a": Fraction(1, 8), "b": 0.5, "c": 0.5, "d": Fraction(7, 8)}
    # Each rise in the specialist ranking offsets one fall in the Mac score.
    ratings = {
        k: scorelens.Ratings(tad66k=i, ava=i, flickr=i) for i, k in enumerate("cadb", 1)
    }
    mac = {"c": 75.0, "a": 50.0, "d": 25.0, "b": 0.0}
    full = scorelens.rankings(ratings, mac, screen=True)
    assert full["specialist"] == list("bdac")
    assert full["combined"] == list("abcd")
    assert full[scorelens.BLEND] == list("cadb")
    assert scorelens.rankings(ratings, mac, screen=False) == {
        "combined": list("abcd"),
        scorelens.BLEND: list("cadb"),
    }
    with pytest.raises(ValueError, match="entire collection"):
        scorelens.rankings(ratings, {"a": 100.0}, screen=False)


def test_run_uses_separate_cache_and_keeps_reference_closed(tmp_path, monkeypatch):
    keys = list("abcdef")
    records = [
        SimpleNamespace(image_id=k, file_path=tmp_path / k, require_current=Mock())
        for k in reversed(keys)
    ]
    monkeypatch.setattr(scorelens, "inputs", lambda *args: {"album": records})
    mac = {k: i * 20 for i, k in enumerate(keys)}
    monkeypatch.setattr(scorelens, "saved_scores", lambda *args: {scorelens.BLEND: mac})
    predict = Mock(return_value=scorelens.Ratings(tad66k=3, ava=4, flickr=5))
    loader = Mock(return_value=predict)
    monkeypatch.setattr(scorelens, "load", loader)
    answers = Mock(return_value={"album": ["f"]})
    monkeypatch.setattr(scorelens, "answers", answers)
    with pytest.raises(ValueError, match="Incomplete ratings"):
        scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=False)
    loader.assert_not_called()
    held = scorelens.run(tmp_path, "holdout", checkpoint=tmp_path, freeze=True)
    loader.assert_called_once_with(tmp_path, "mps")
    assert predict.call_count == len(keys)
    answers.assert_not_called()
    assert len(held["album"]) == 64
    assert held == scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=True)
    measured = scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=False)
    assert set(measured["album"]) == {scorelens.BLEND, "combined"}
    row = measured["album"]["combined"]
    assert row["passed"] and row["hits"] == row["budget"] == 1
    assert predict.call_count == len(keys)
    with pytest.raises(ValueError, match="Incomplete ratings"):
        scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=True, device="cpu")
    loader.reset_mock()
    predict.side_effect = [
        scorelens.Ratings(tad66k=i, ava=i, flickr=i) for i in (1, 2, 3, 4, 6, 1)
    ]
    cpu = scorelens.run(
        tmp_path, "holdout", checkpoint=tmp_path, freeze=True, device="cpu"
    )
    loader.assert_called_once_with(tmp_path, "cpu")
    assert cpu != held
    assert cpu == scorelens.run(
        tmp_path, "holdout", checkpoint=None, freeze=True, device="cpu"
    )
    assert held == scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=True)
    with pytest.raises(ValueError, match="mps or cpu"):
        scorelens.run(tmp_path, "holdout", checkpoint=None, freeze=True, device="auto")
    with pytest.raises(ValueError, match="specialist experiment"):
        scorelens.run(tmp_path, "dense", checkpoint=tmp_path, freeze=True)


def test_pooled_slots_and_top_of_burst_are_different(tmp_path, monkeypatch):
    records = [SimpleNamespace(image_id=k) for k in "abcdef"]
    scenes = [
        {"candidates": [{"id": k, "rank": i} for i, k in enumerate(row, 1)]}
        for row in ("abc", "def")
    ]
    monkeypatch.setattr(public, "_series", lambda *_: scenes)
    row = public.counts(tmp_path, "bursts", records, ["a", "d"], list("abcdef"))
    assert row["first_in_burst"] == 2
    assert row["budget"] == row["hits"] == 1
    assert not row["passed"]
    with pytest.raises(ValueError, match="one rating"):
        public.counts(tmp_path, "bursts", records, ["a", "d"], list("abcde"))
