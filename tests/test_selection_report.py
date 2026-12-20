"""Reproduce the review budget and keep the aggregate report self-contained."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from evals.selection import report, snapshot


def test_curve_matches_every_floored_prefix_and_exact_crossing():
    inputs = [str(n) for n in range(19)]
    order = inputs[::-1]
    result = snapshot.curve(inputs, ["18", "13", "8"], order)
    assert result["hits"] == [0] + [1] * 5 + [2] * 5 + [3] * 9
    assert result["needed"] == 11


@pytest.mark.parametrize(
    ("labels", "order"),
    [([], ["a", "b"]), (["a"], ["a"]), (["a"], ["b"])],
)
def test_curves_cannot_conceal_incomplete_runs(labels, order):
    with pytest.raises(ValueError, match="complete rankings"):
        snapshot.curve(["a", "b"], labels, order)


def test_logged_failure_stays_in_every_denominator_even_at_full_budget():
    ids = list("abcdefghij")
    failures = frozenset("a")
    orders = {"plain": {"Qwen · Standout": ids[1:], "Curator": ids}}
    row = snapshot.snapshot(ids, list("ab"), orders, qwen_failures=failures)
    stats = row["plain"]["Qwen · Standout"]
    assert stats["hits"][5] == stats["hits"][-1] == 1
    assert stats["needed"] is None
    assert stats["unscored"] == 1
    assert row["plain"]["Curator"]["hits"][-1] == 2
    assert row["union"]["plain"]["hits"][5] == 2
    assert json.loads(snapshot.serialize(row)) == row
    for wrong in [ids, ids[:-1], ids[2:]]:
        with pytest.raises(ValueError, match="logged failures"):
            snapshot.curve(ids, list("ab"), wrong, failures)


def test_render_offline_escapes_script_end():
    payload = {"name": "</script><script>unexpected()</script>"}
    html = report.render(payload)
    assert "__BENCHMARK__" not in html
    assert html.count("</script>") == 1
    assert "default-src 'none'" in html
    assert "https://" not in html
    data = html.split("const data = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(data) == payload


def test_no_database_is_created_for_an_unprepared_collection(tmp_path: Path):
    with pytest.raises(ValueError, match="offline benchmarks"):
        snapshot.rank(tmp_path, [])
    assert not list(tmp_path.iterdir())


def test_desktop_order_digest_precedes_both_answer_keys(tmp_path):
    photos = [SimpleNamespace(image_id=i) for i in "abc"]
    table = {
        mode: {name: list("abc") for name in snapshot.METHODS}
        for mode in ("plain", "grouped")
    }
    with (
        patch.object(snapshot, "inputs", return_value={"sample": photos}) as inputs,
        patch.object(snapshot, "rank", return_value=table),
        patch.object(snapshot.editor, "saved_choices", side_effect=AssertionError),
        patch.object(snapshot, "answers", side_effect=AssertionError),
    ):
        frozen = snapshot.collect(freeze=True, dense=tmp_path)
        assert frozen == {"dense": {"sample": snapshot.commitment(table)}}
        inputs.assert_called_once_with(tmp_path, "dense")
        # A reversal below the first review still changes the commitment.
        table["grouped"]["Technical quality"] = list("acb")
        assert frozen != snapshot.collect(freeze=True, dense=tmp_path)
    with pytest.raises(ValueError, match="all study directories"):
        snapshot.collect(dense=tmp_path)
    with pytest.raises(ValueError, match="known study"):
        snapshot.collect(freeze=True)


def test_combining_shortlists_charges_for_distinct_frames():
    ids = list("abcdefghij")
    orders = {"plain": {"one": ids, "two": list("bcdefghija")}}
    row = snapshot.snapshot(ids, list("acdh"), orders)
    assert row["plain"]["one"]["hits"][5] == 2
    assert row["plain"]["two"]["hits"][5] == 2
    intersection = row["shared"]["plain"]["one"]["two"]
    assert intersection["reviewed"][5] == 2
    assert intersection["hits"][5] == 1
    assert intersection["hits"][-1] == 4
    assert intersection["reviewed"][-1] == 10
    assert (
        snapshot.snapshot(
            ids, list("acdh"), {"plain": dict(reversed(list(orders["plain"].items())))}
        )["shared"]
        == row["shared"]
    )
    pooled = row["union"]["plain"]
    assert pooled["reviewed"][5] == 4
    assert pooled["hits"][5] == 3
    assert pooled["reviewed"][-1] == 10
    assert pooled["hits"][-1] == 4


def test_independent_editor_agreement_is_separate_from_photographer_recall():
    ids = list("abcdefghij")
    orders = {"plain": {"method": ids}, "grouped": {"method": ids[::-1]}}
    keepers = list("ach")
    row = snapshot.snapshot(ids, keepers, orders, editorial=set("abh"))
    assert row["plain"]["method"]["hits"][5] == 2
    assert row["editor"] == {
        "hits": 2,
        "plain": {"method": {"shared": 2, "common_hits": 1}},
        "grouped": {"method": {"shared": 1, "common_hits": 1}},
    }
    for bad in [set("ab"), set("abcd"), set("abx")]:
        with pytest.raises(ValueError, match="same budget"):
            snapshot.snapshot(ids, keepers, orders, editorial=bad)


def test_saved_public_curves_match_each_collection_budget_and_reference():
    data = json.loads((report.HERE / "results.json").read_text(encoding="utf-8"))
    studies = ("shoots", "landscapes", "assignments", "confirmation", "neighbors")
    projects = [row for key in studies for row in data[key].values()]
    assert len(projects) == 16
    assert sum(row["total"] for row in projects) == 2924
    assert sum(row["total"] * 3 // 10 for row in projects) == 869
    assert sum(row["picks"] for row in projects) == 153
    assert (
        sum(row["plain"]["Apple Vision + Curator"]["hits"][5] for row in projects) == 66
    )
    assert sum(row["editor"]["hits"] for row in data["neighbors"].values()) == 20
    assert (
        sum(row["plain"]["Curator"]["hits"][5] for row in data["owners"].values()) == 81
    )
    assert data["frames"]["pilot"]["plain"]["Quick · Portfolio"]["hits"][5] == 4
    assert data["bursts"]["series"]["plain"]["Qwen · Portfolio"]["hits"][5] == 50

    held_out = list(data["dense"].values())
    assert len(held_out) == 4
    assert sum(row["total"] for row in held_out) == 1002
    assert sum(row["total"] * 3 // 10 for row in held_out) == 299
    assert sum(row["picks"] for row in held_out) == 38
    assert sum(row["editor"]["hits"] for row in held_out) == 27
    assert (
        sum(row["plain"]["Apple Vision + Curator"]["hits"][5] for row in held_out) == 14
    )
    assert set(data) == {"versions", *snapshot.STUDIES}

    for study in snapshot.STUDIES:
        for collection, row in data[study].items():
            total, picks = row["total"], row["picks"]
            for mode in ("plain", "grouped"):
                assert tuple(row[mode]) == snapshot.METHODS
                union = row["union"][mode]
                assert union["reviewed"][-1] == total
                assert union["hits"][-1] == picks
                for name, result in row[mode].items():
                    missing = result.get("unscored", 0)
                    failure_key = (
                        "holdout" if study == "owners" else study,
                        collection,
                    )
                    expected = (
                        len(snapshot.QWEN_FAILURES.get(failure_key, ()))
                        if name.startswith("Qwen")
                        else 0
                    )
                    assert missing == expected
                    assert len(result["hits"]) == 20
                    needed = result["needed"]
                    seen = hits = 0
                    for i, count in enumerate(result["hits"]):
                        budget = min((i + 1) * total // 20, total - missing)
                        assert 0 <= count - hits <= budget - seen
                        assert count <= union["hits"][i] <= picks
                        assert budget <= union["reviewed"][i] <= total
                        assert (count * 10 >= 9 * picks) == (
                            needed is not None and needed <= budget
                        )
                        seen, hits = budget, count
                    assert picks - missing <= hits <= picks


def test_each_pair_can_explain_the_difference_at_every_review_budget():
    from itertools import combinations

    data = json.loads((report.HERE / "results.json").read_text(encoding="utf-8"))
    data.pop("versions")
    for study in data.values():
        for row in study.values():
            total = row["total"]
            for mode in ("plain", "grouped"):
                union = row["union"][mode]
                for a, b in combinations(sorted(snapshot.METHODS), 2):
                    first, second = row[mode][a], row[mode][b]
                    shared = row["shared"][mode][a][b]
                    for i in range(20):
                        same = shared["reviewed"][i]
                        common = shared["hits"][i]
                        limit = total * (i + 1) // 20
                        left = min(limit, total - first.get("unscored", 0))
                        right = min(limit, total - second.get("unscored", 0))
                        gain = first["hits"][i] - common
                        loss = second["hits"][i] - common
                        assert 0 <= common <= same
                        assert 0 <= gain <= left - same
                        assert 0 <= loss <= right - same
                        assert gain + loss + common <= union["hits"][i]
                        assert left + right - same <= union["reviewed"][i]


def test_five_slot_agreement_preserves_within_edit_priority():
    photos = [str(n) for n in range(100)]
    order = photos[5:] + photos[:5]
    row = snapshot.travel_snapshot(
        photos, photos[:10], {"plain": {"A": order}, "grouped": {"A": photos}}
    )
    assert row["plain"]["A"]["hits"][0] == 5
    assert row["plain"]["A"]["five_best_in_five"] == 0
    assert row["grouped"]["A"]["five_best_in_five"] == 5
    with pytest.raises(ValueError, match="ten ordered picks"):
        snapshot.travel_snapshot(photos, photos[:5], {})


def test_travel_report_contains_only_frozen_curves_and_includes_both_editors():
    from evals.selection.editor_report import METHODS
    from photo_score.triage.comparison import RANKERS

    trips = json.loads(
        (report.HERE / "editor-results.json").read_text(encoding="utf-8")
    )
    html = report.render({})
    assert "__TRAVEL__" not in html
    assert "AI travel edits" in html
    expected = {
        "ist": (5, 9, 22, 2),
        "nyc": (5, 9, 23, 2),
        "audit-ist-1": (4, 8, 39, 4),
        "audit-ist-2": (5, 7, 56, 4),
        "audit-ist-3": (4, 7, 46, 4),
        "audit-nyc-1": (6, 9, 28, 2),
        "audit-nyc-2": (3, 7, 44, 5),
        "audit-nyc-3": (5, 8, 52, 2),
    }
    assert trips.keys() == expected.keys()
    for name, row in trips.items():
        assert set(row) == {"total", "picks", "shared", "union", "plain", "grouped"}
        assert (row["total"], row["picks"]) == (100, 10)
        for group in ("plain", "grouped"):
            assert list(row[group]) == [RANKERS[m] for m in METHODS]
            for curve in row[group].values():
                assert 0 <= curve["five_best_in_five"] <= curve["hits"][0] <= 5
                assert curve["hits"] == sorted(curve["hits"])
                assert len(curve["hits"]) == 20
                assert curve["hits"][-1] == 10
        result = row["plain"][RANKERS["apple-siglip"]]
        assert (
            result["hits"][1],
            result["hits"][5],
            result["needed"],
            row["plain"][RANKERS["apple"]]["hits"][5],
        ) == expected[name]


def test_new_trips_replay_the_two_releases_on_the_same_budget():
    from evals.selection.reserve import CANDIDATE, CONTROL, EARLIER

    trips = json.loads((report.HERE / "reserve-results.json").read_text())
    assert "__RESERVE__" not in report.render({})
    assert list(trips) == [f"z{n:03}" for n in range(1, 17)]
    _check_study(
        trips,
        {
            CANDIDATE: (69, 126, 4, 642),
            EARLIER: (66, 123, 4, 750),
            CONTROL: (28, 67, 0, 1164),
        },
    )


def test_second_pass_keeps_all_unseen_trips_and_equal_review_budgets():
    from evals.selection.contender_audit import BASELINE, CANDIDATE, CONTROL, manifest

    trips = json.loads((report.HERE / "contender-results.json").read_text())
    assert "__CONTENDERS__" not in report.render({})
    assert list(trips) == list(manifest())
    _check_study(
        trips,
        {
            BASELINE: (73, 126, 6, 648),
            CANDIDATE: (74, 128, 7, 577),
            CONTROL: (28, 70, 0, 1183),
        },
    )


def test_visual_comparison_uses_the_locked_13_trips_and_equal_review_budgets():
    from evals.selection.visual_audit import BASELINE, CANDIDATE, CONTROL, manifest

    trips = json.loads((report.HERE / "visual-results.json").read_text())
    assert "__VISUAL__" not in report.render({})
    assert list(trips) == list(manifest())
    for label, top, any_pick in [(CANDIDATE, 33, 39), (BASELINE, 32, 40)]:
        rows = [r["plain"][label] for r in trips.values()]
        assert sum(r["five_best_in_five"] for r in rows) == top
        assert sum(r["hits"][0] for r in rows) == any_pick
    _check_study(
        trips,
        {
            CANDIDATE: (65, 106, 4, 539),
            BASELINE: (61, 104, 4, 557),
            CONTROL: (23, 55, 0, 989),
        },
    )


def test_opening_comparison_preserves_the_same_photos_from_fifteen_onward():
    from evals.selection.opening_audit import BASELINE, CANDIDATE, CONTROL, manifest

    trips = json.loads((report.HERE / "opening-results.json").read_text())
    html = report.render({})
    assert "__OPENING__" not in html
    embedded = html.split("data.opening = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(embedded) == trips
    assert list(trips) == list(manifest()) == [f"z{n:03}" for n in range(46, 69)]
    _check_study(
        trips,
        {
            CANDIDATE: (111, 184, 7, 830),
            BASELINE: (107, 184, 7, 830),
            CONTROL: (104, 173, 7, 909),
        },
    )
    for label, top, any_pick in [
        (CANDIDATE, 49, 66),
        (BASELINE, 48, 65),
        (CONTROL, 41, 57),
    ]:
        rows = [r["plain"][label] for r in trips.values()]
        assert sum(r["five_best_in_five"] for r in rows) == top
        assert sum(r["hits"][0] for r in rows) == any_pick
    for trip in trips.values():
        assert set(trip) == {"total", "picks", "plain", "grouped", "shared", "union"}
        for mode in ("plain", "grouped"):
            shared = trip["shared"][mode][BASELINE][CANDIDATE]
            assert shared["reviewed"][2:] == list(range(15, 101, 5))
            for label in (CANDIDATE, BASELINE):
                assert shared["hits"][2:] == trip[mode][label]["hits"][2:]


def _check_study(trips, totals):
    for row in trips.values():
        assert (row["total"], row["picks"]) == (100, 10)
        for mode in ("plain", "grouped"):
            assert list(row[mode]) == list(totals)
            for curve in row[mode].values():
                assert 0 <= curve["five_best_in_five"] <= curve["hits"][0] <= 5
                assert len(curve["hits"]) == 20
                assert curve["hits"] == sorted(curve["hits"])
                assert curve["hits"][-1] == 10
                assert not curve.get("unscored", 0)
                assert (curve["hits"][5] >= 9) == (curve["needed"] <= 30)
    for name, expected in totals.items():
        rows = [r["plain"][name] for r in trips.values()]
        assert (
            sum(r["hits"][1] for r in rows),
            sum(r["hits"][5] for r in rows),
            sum(r["needed"] <= 30 for r in rows),
            sum(r["needed"] for r in rows),
        ) == expected


def test_scene_coverage_comparison_replays_primary_edit_at_every_budget():
    from evals.selection import coverage_audit as audit

    trips = audit._read("results")
    embedded = report.render({}).split("data.coverage = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(embedded) == trips
    assert list(trips) == list(audit.manifest())
    _check_study(
        trips,
        {
            audit.CANDIDATE: (77, 126, 8, 478),
            audit.BASELINE: (77, 123, 6, 577),
            "SigLIP": (69, 116, 5, 631),
            "Apple Vision": (19, 52, 0, 1132),
        },
    )
    edits, orders = audit._read("edits"), audit._read("orders")
    for key, trip in trips.items():
        picks = edits[key]["primary"]
        assert orders[key][audit.CANDIDATE][:15] == orders[key][audit.BASELINE][:15]
        for method, row in trip["plain"].items():
            order = orders[key][method]
            assert row["five_best_in_five"] == len(set(picks[:5]) & set(order[:5]))
            assert row["hits"] == [
                len(set(picks) & set(order[:n])) for n in range(5, 101, 5)
            ]


def test_report_replays_three_edits_of_the_same_91_trips_from_positions_alone():
    from evals.selection import coverage_audit, travel_regression

    html = report.render({})
    assert "__HISTORY__" not in html
    saved = json.loads(html.split("const replay = ", 1)[1].split(";\n", 1)[0])
    assert saved == travel_regression.run(frozen=True, curves=True)
    latest = coverage_audit._read("results")
    assert set(saved) == {"primary", "same", "shuffled"}
    for editor, totals in {
        "primary": (208, 447, 770, 46, 769),
        "same": (211, 437, 759, 48, 759),
        "shuffled": (201, 434, 752, 39, 749),
    }.items():
        trips = saved[editor]
        assert len(trips) == 91
        assert list(trips) == list(saved["primary"])
        control = [row["plain"]["Scene coverage"] for row in trips.values()]
        grouped = [
            row.get("grouped", row["plain"])["Scene coverage"] for row in trips.values()
        ]
        assert (
            sum(row["five_best_in_five"] for row in control),
            sum(row["hits"][1] for row in control),
            sum(row["hits"][5] for row in control),
            sum(row["needed"] <= 30 for row in control),
            sum(row["hits"][5] for row in grouped),
        ) == totals
        for key, row in trips.items():
            assert row["total"] == 100 and row["picks"] == 10
            assert list(row["plain"]) == list(coverage_audit.METHODS)
            for mode in ("plain", "grouped"):
                name = mode if mode in row else "plain"
                if key in latest and editor == "primary":
                    assert row[name] == latest[key][mode]
                    for field in ("shared", "union"):
                        assert row[field][name] == latest[key][field][mode]
                ref = saved["primary"][key]
                assert row["union"][name]["reviewed"] == ref["union"][name]["reviewed"]


def test_replay_rejects_repeated_members_across_groups(monkeypatch):
    from evals.selection import coverage_audit, travel_regression

    groups = {"trip": [[1, 2], [2, 4]]}
    monkeypatch.setattr(coverage_audit, "_read", lambda _: groups)
    with pytest.raises(ValueError, match="distinct"):
        travel_regression.replay_curves({"trip": []}, {}, {}, {"trip": {}}, None)
