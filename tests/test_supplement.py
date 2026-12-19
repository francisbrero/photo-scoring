"""Protect the fixed 142-trip comparison when more training data is available."""

from types import SimpleNamespace

import pytest

from evals.selection import contender_audit, editor, editor_albums, supplement
from evals.selection import expansion_albums as albums

IDS = [str(i).zfill(3) for i in range(1, 101)]


def test_extra_training_never_changes_the_validation_or_reserve_sets():
    trips = supplement.manifest()
    edits = supplement.choices()
    folds = supplement.folds(trips)
    assert list(trips) == [f"u{i + 1:03}" for i in range(len(trips))]
    assert 0 < len(trips) <= 96 and trips.keys() == folds.keys() == edits.keys()

    previous = albums.manifest()
    reserved = albums.manifest(reserve=True) | contender_audit.manifest()
    combined = [*trips.values(), *previous.values(), *reserved.values()]
    assert len({i for row in combined for i in row["rows"]}) == len(combined) * 100
    combined.extend(editor_albums.development().values())
    combined.extend(editor_albums.audit_trips().values())
    for key in ["credit", "collection"]:
        assert len({t[key] for t in combined}) == len(combined)

    # In particular, keep the full region out of each inner fit as well.
    by_region = {
        row["region"]: i % 5
        for i, row in enumerate(previous.values(), start=len(editor.choices()))
    }
    for key, row in trips.items():
        region = row["region"]
        assert int(region[:8], 16) % 5
        assert folds[key] == by_region.setdefault(region, int(region[8:16], 16) % 5)
        assert row["license"] in editor_albums.LICENSES.values()
        assert len(row["rows"]) == 100 and all(0 <= i < 14_825_233 for i in row["rows"])
        for picks in edits[key].values():
            editor.reference(IDS, picks[:10])
    with pytest.raises(ValueError, match="Reserve"):
        supplement.folds(reserved)


def test_supplement_never_counts_extended_choices_as_original_picks():
    a = list(range(1, 31))
    b = list(range(6, 36))
    assert supplement.agreement({"test": {"primary": a, "repeat": b}}) == {
        "trips": 1,
        "shared_five": 0,
        "shared_ten": 5,
        "shared_thirty": 25,
        "primary_ten_in_repeat_thirty": 5,
        "repeat_ten_in_primary_thirty": 10,
    }


def test_extra_training_only_appears_in_permitted_fits(monkeypatch):
    pytest.importorskip("scipy")
    from evals.selection import fit_contenders as fit

    edit = {"primary": list(range(1, 11)), "repeat": list(range(1, 11))}
    album = SimpleNamespace(ids=IDS)
    data = {
        "ams": fit.Example(album, edit, (), 0),
        "old": fit.Example(album, edit, (), 1),
        "added": fit.Example(album, edit, (), 1, training_only=True),
    }
    assert fit.training(data, {1}) == []
    assert fit.training(data, {0, 3}) == [data["old"], data["added"]]
    monkeypatch.setattr(fit, "projections", lambda _: None)
    model = SimpleNamespace(baseline=lambda _: IDS, order=lambda _: IDS)
    monkeypatch.setattr(fit, "fit", lambda *_: model)
    results = fit.run(data, None)
    for result in results.values():
        for label in edit:
            assert list(result[label]["trips"]) == ["ams", "old"]
            assert result[label]["total"]["hits"] == 20


def test_long_edits_condition_on_their_own_ten_without_double_counting():
    pytest.importorskip("scipy")
    import numpy as np
    from evals.selection import fit_contenders as fit

    sample = SimpleNamespace(vectors=lambda: ([1.0, 0.0],), vector=lambda: [1.0, 0.0])
    records = dict.fromkeys(IDS, sample)
    a = list(range(1, 31))
    b = list(range(71, 101))
    edit = {"primary": a[:10], "repeat": b[:10]}
    first = fit._choices(records, records, edit, a)
    both = fit._choices(records, records, edit, a, b)
    for before, after in zip(first, both, strict=True):
        assert np.array_equal(before[:20], after[:20])
    assert len(both[0]) == 60 and len(first[0]) == 40
    assert np.array_equal(both[0].argmax(1) + 1, a[:10] + b[:10] + a[10:] + b[10:])
    assert np.array_equal(np.flatnonzero(both[1][20]) + 1, a[:10])
    assert np.array_equal(np.flatnonzero(both[1][40]) + 1, b[:10])
    assert first[-1][20:].sum() == both[-1][20:].sum() == 10
