"""Confirm the experimental order uses only scores and reusable embeddings."""

import base64
from struct import pack

import pytest

from evals.selection.ranking import rank_collections
from evals.selection.variety import signature, spread
from photo_score.inference.local import curator
from photo_score.storage.cache import Cache


def test_signature_uses_all_768_signs_and_current_revision(tmp_path):
    db = Cache(tmp_path / "eval.db")
    values = [1.0, -1.0] + [0.0] * 765 + [1.0]
    vector = base64.b64encode(pack("<768f", *values)).decode()
    db.store_inference(
        "x", curator.MODEL, curator.REVISION, {"embedding": vector, "score": 0.0}
    )
    assert signature(db, "x") == (1 << 767) + 1
    with pytest.raises(ValueError):
        signature(db, "other")


def test_soft_penalty_keeps_a_strong_second_choice_and_breaks_ties_stably():
    ratings = {"one": 1, "two": 0.9, "three": 0.8, "four": 0.7, "five": 0.6}
    opposed = (1 << 768) - 1
    signs = {"one": 0, "two": 0, "three": opposed, "four": opposed, "five": opposed}
    assert spread(ratings, signs) == ["one", "three", "two", "four", "five"]
    assert spread(dict.fromkeys(ratings, 1), dict.fromkeys(ratings, 0)) == list(ratings)
    assert spread({}, {}) == []
    with pytest.raises(ValueError):
        spread(ratings, {"one": 0})


def test_separate_interventions_and_offline_only(tmp_path):
    for arguments in [
        ("variety", "keepers", True),
        ("variety", "portfolio", False),
        ("cloud", "keepers", False),
    ]:
        with pytest.raises(ValueError):
            rank_collections(tmp_path, [], *arguments)
