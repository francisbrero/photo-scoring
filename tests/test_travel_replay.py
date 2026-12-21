"""Replaying stored counts must not start triage or depend on a photo library."""

import json
from itertools import combinations
from pathlib import Path

import pytest
from typer.testing import CliRunner

from evals.selection import joint_audit, joint_replay, joint_snapshot, report
from photo_score.cli import app
from photo_score.triage import replay


def test_same_verified_aggregate_in_package_standalone_report_and_source():
    data = replay.read()
    assert data == joint_snapshot.render()
    html = report.render({})
    assert "__TWELVE__" not in html
    assert html.split("const twelve = ", 1)[1].split(";\n", 1)[0] == data
    assert '"orders"' not in data and '"ids"' not in data
    assert ".jpg" not in data.lower() and "http" not in data


def test_every_slot_and_comparison_matches_the_frozen_photos():
    saved = json.loads(replay.read())
    keys = {f"z{i:03}" for i in range(84, 96)}
    rankings = joint_replay.orders(keys)
    answers = joint_audit.answers(keys)
    assert set(saved) == {"primary", "same", "shuffled"}
    for edit, trips in saved.items():
        assert trips.keys() == keys
        for key, row in trips.items():
            assert row.keys() == {"total", "picks", "shared", "plain", "union"}
            assert row["total"] == 100 and row["picks"] == 10
            picks = answers[key][edit]
            assert list(row["plain"]) == [
                "Five together",
                "Scene coverage",
                "SigLIP + Qwen",
                "SigLIP",
                "Apple Vision",
            ]
            for name, result in row["plain"].items():
                ranking = rankings[name][key]
                assert result["five_best_in_five"] == len(
                    set(picks[:5]) & set(ranking[:5])
                )
                assert (
                    result["needed"] == sorted(ranking.index(v) + 1 for v in picks)[8]
                )
            for i, n in enumerate(range(5, 101, 5)):
                lists = {m: set(t[key][:n]) for m, t in rankings.items()}
                union = set.union(*lists.values())
                assert row["union"]["plain"]["reviewed"][i] == len(union)
                assert row["union"]["plain"]["hits"][i] == len(
                    union.intersection(picks)
                )
                for m, images in lists.items():
                    assert row["plain"][m]["hits"][i] == len(images.intersection(picks))
                for a, b in combinations(sorted(lists), 2):
                    pair = row["shared"]["plain"][a][b]
                    shared = lists[a] & lists[b]
                    assert pair["reviewed"][i] == len(shared)
                    assert pair["hits"][i] == len(shared.intersection(picks))


def test_cli_runs_without_a_library_cache_or_connection(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A fixed comparison only needs the packaged counts.")

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    for name in (
        "sqlite3.connect",
        "socket.socket.connect",
        "PIL.Image.open",
        "photo_score.cli.discover_images",
    ):
        monkeypatch.setattr(name, forbidden)
    runner = CliRunner()
    result = runner.invoke(app, ["replay"])
    assert result.exit_code == 0, result.output
    assert "102/120" in result.output and "8/12" in result.output
    assert "85.0%" in result.output and "30/60" in result.output
    result = runner.invoke(
        app, ["replay", "--top", "5%", "--travel-edit", "all", "--json"]
    )
    assert result.exit_code == 0, result.output
    active = json.loads(result.output)
    assert active["within_budget"] and active["reviewed"] == 60
    assert active["picks_per_edit"] == 120
    methods = [e["Five together"] for e in active["edits"].values()]
    assert [m["five_in_five"] for m in methods] == [30, 30, 28]
    assert [m["found"] for m in methods] == [37, 41, 34]
    assert [m["ten_in_ten"] for m in methods] == [62, 67, 59]
    assert not list(tmp_path.iterdir())


def test_single_trip_and_budgets_over_limit():
    result = replay.compare("30", "shuffled", 87)
    assert result["trips"] == [87] and result["picks_per_edit"] == 10
    assert list(result["edits"]) == ["shuffled"]
    row = result["edits"]["shuffled"]["Five together"]
    assert row["found"] == 6 and row["reviews_for_nine_on_every_trip"] == 41
    final = replay.compare("100%", "all")
    assert not final["within_budget"] and "Over the 30%" in replay.table(final)
    assert all(
        m["found"] == 120 and m["trips_at_nine"] == 12
        for ranks in final["edits"].values()
        for m in ranks.values()
    )


@pytest.mark.parametrize(
    "args",
    [
        ["--top", "0"],
        ["--top", "3%"],
        ["--top", "105"],
        ["--top", "5%%"],
        ["--travel-edit", "bad"],
        ["--trip", "83"],
        ["--trip", "96"],
    ],
)
def test_bad_arguments(args):
    result = CliRunner().invoke(app, ["replay", *args])
    assert result.exit_code == 2 and "Choose" in result.output


def test_missing_or_damaged_records_stop_the_replay(tmp_path: Path, monkeypatch):
    original = replay.DATA
    local = tmp_path / original.name
    monkeypatch.setattr(replay, "DATA", local)
    result = CliRunner().invoke(app, ["replay"])
    assert result.exit_code == 2 and "missing" in result.output
    local.with_suffix(".sha256").write_bytes(
        original.with_suffix(".sha256").read_bytes()
    )
    local.write_bytes(original.read_bytes().replace(b"\n", b"\r\n"))
    assert replay.compare()["reviewed"] == 360
    local.write_bytes(original.read_bytes().replace(b'"total":100', b'"total":99', 1))
    result = CliRunner().invoke(app, ["replay", "--json"])
    assert result.exit_code == 2 and "changed" in result.output
