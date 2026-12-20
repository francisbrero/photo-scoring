"""Audit the five-frame preferences without loading a model or any images."""

import json

import pytest

from evals.selection import opening


def test_reviewer_order_and_shared_pictures():
    pairs = opening.orders()
    assert len(pairs) == 430
    groups = opening.assignments(pairs)
    seen = set()
    for group in groups:
        assert len({key for key, *_ in group}) == len(group) == 160
        for key, repeat, methods, frames in group:
            assert (key, repeat) not in seen
            seen.add((key, repeat))
            assert sorted(methods) == [0, 1]
            for j, photos in zip(methods, frames, strict=True):
                assert set(photos) == set(pairs[key][j][:5])
    assert sum(repeat for _, repeat in seen) == 50


def test_frozen_five_picture_comparison():
    pairs = opening.orders()
    result = opening.report(pairs, opening.judgments(pairs))
    assert result["identical"]["preference"] == [0, 0, 109]
    assert result["different"]["preference"] == [123, 198, 0]
    assert result["development"]["preference"] == [35, 61, 46]
    assert result["all"]["original"] == [337, 86, 7]
    assert result["all"]["candidate"] == [341, 84, 5]
    assert result["repeat_trips"] == 50
    assert result["same_preference"] == 42
    assert result["same_repetition"] == 92


def test_decode_independent_of_left_right_assignment():
    assert opening.decode("A02", [0, 1]) == opening.decode("B20", [1, 0]) == (0, 0, 2)
    assert opening.decode("T12", [1, 0]) == (2, 2, 1)
    assert opening.decode("A12", [1, 0]) == (1, 2, 1)
    for code in ("X12", "A01 ", "B33", "", None):
        with pytest.raises(ValueError, match="choice"):
            opening.decode(code, [0, 1])


def test_reject_modified_sets_and_extra_reviews(tmp_path):
    pairs = opening.orders()
    path = tmp_path / "edit.json"
    before, after = pairs["ams"]
    after[-1] = next(j for j in range(1, 101) if j not in before)
    path.write_text(json.dumps(pairs))
    with pytest.raises(ValueError, match="fifteen"):
        opening.orders(path)
    pairs = opening.orders()
    rows = json.loads(opening.JUDGMENTS.read_text())
    rows["ams"].append("A00")
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="extra"):
        opening.judgments(pairs, path)
