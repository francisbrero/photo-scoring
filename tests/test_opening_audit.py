"""Keep a better opening five and the primary recall goal separate."""

import hashlib

import pytest

from evals.selection import opening_audit as audit


def test_frozen_edits_and_inputs():
    trips = audit.manifest()
    assert len(trips) == 23
    rows = audit.answers(set(trips))
    assert rows.keys() == trips.keys()
    for key, row in rows.items():
        assert set(row) == {"primary", "same", "shuffled"}
        assert all(len(set(cells)) == 10 for cells in row.values())
        assert row["primary"] == audit._read("edits")[key]["primary"]
    with pytest.raises(ValueError, match="missing"):
        audit.answers(set(trips) - {"z046"})


def test_locked_weights_start_from_the_frozen_visual_order():
    from evals.selection import visual_audit

    pytest.importorskip("scipy")
    from evals.selection import fit_opening

    assert hashlib.sha256(visual_audit.MODEL.read_bytes()).hexdigest() == (
        "80df3ef66d0a1717bb19c069bbd18c302c0b558b04c4a8210eba59dfbf5dc393"
    )
    assert hashlib.sha256(fit_opening.MODEL.read_bytes()).hexdigest() == (
        "c0c54c0f144a0fe091a75d1f9ccc1a2099b662781aa4b9c13d7bc44b954e65b7"
    )
    model = fit_opening.Opening.load(fit_opening.MODEL)
    assert [v.shape for v in vars(model).values()] == [(6145,)] * 3 + [(381, 2)]


@pytest.mark.parametrize("field", ["region", "credit", "collection", "rows", "license"])
def test_opening_rejects_reuse_or_ineligible_sources(monkeypatch, field):
    trips = audit.manifest()
    earlier = next(iter(audit.scale.manifest().values()))
    trips["z046"][field] = "unknown" if field == "license" else earlier[field]
    monkeypatch.setattr(audit, "_read", lambda name: trips)
    with pytest.raises(ValueError):
        audit.manifest()


@pytest.fixture
def trial():
    before, after = audit.BASELINE, audit.CANDIDATE
    ids = {k: [str(i).zfill(3) for i in range(1, 101)] for k in ("a", "b")}
    edits = {
        k: {"primary": list(range(1, 11)), "same": list(range(6, 16))} for k in ids
    }
    orders = {name: {k: v.copy() for k, v in ids.items()} for name in (before, after)}
    close = {name: dict.fromkeys(ids, 0) for name in orders}
    for model in orders.values():
        # One trip has only eight hits in thirty. The pooled rate is exactly 90%.
        row = model["b"]
        row[8:10], row[31:33] = row[31:33], row[8:10]
    row = orders[before]["a"]
    row[0], row[5] = row[5], row[0]
    return ids, orders, edits, close


def test_primary_improves_despite_disagreement_but_recall_fails(trial):
    result = audit.compare(*trial)
    assert result["passed_short_edit_checks"]
    assert not result["met_recall_goal"]
    assert result["scores"][audit.CANDIDATE]["primary"]["total"]["hits"] == 18
    assert result["scores"][audit.CANDIDATE]["primary"]["total"]["passed"] == 1


def test_paired_resampling_counts_whole_trips(trial):
    pytest.importorskip("numpy")
    changes = audit.changes(audit.compare(*trial)["scores"])
    assert changes["five_best_in_five"] == {
        "percentage_points": 10.0,
        "interval_95": [0.0, 20.0],
        "better": 1,
        "same": 1,
        "worse": 0,
    }
    assert changes["hits_in_ten"]["interval_95"] == [0.0, 0.0]


@pytest.mark.parametrize("case", ["tie", "lost_ten", "pair"])
def test_short_edit_checks_are_independent(trial, case):
    ids, orders, edits, close = trial
    if case == "tie":
        orders[audit.CANDIDATE]["a"] = orders[audit.BASELINE]["a"]
    elif case == "lost_ten":
        row = orders[audit.CANDIDATE]["a"]
        row[8], row[12] = row[12], row[8]
    else:
        close[audit.CANDIDATE]["a"] += 1
    assert not audit.compare(*trial)["passed_short_edit_checks"]


@pytest.mark.parametrize("positions", [(14, 15), (16, 17), (29, 30)])
def test_protected_membership_at_every_budget(trial, positions):
    row = trial[1][audit.CANDIDATE]["a"]
    i, j = positions
    row[i], row[j] = row[j], row[i]
    with pytest.raises(ValueError, match="protected"):
        audit.compare(*trial)


def test_close_pairs_count_once_and_ignore_next_frame():
    np = pytest.importorskip("numpy")
    a, b = np.zeros((6, 6)), np.zeros((6, 6))
    a[1, 0] = b[1, 0] = 0.81
    a[2, 0] = b[2, 0] = 0.80
    a[3, 2], b[3, 2] = 0.72, 0.9
    a[5, 1] = 0.99
    assert audit.pairs((a, b), list(range(6))) == 2
