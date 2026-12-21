"""Exercise the development replay with original frozen answers and no photos."""

import json
import math
import subprocess
import sys

import pytest

from evals.selection import (
    frozen_inputs,
    repeatability,
    scale,
    signal_replay as replay,
    supplement,
    validation_screen,
)


def test_all_trips_signals_and_folds_match_the_original_studies():
    additions, more = scale.training(192)
    regions = supplement.VALIDATION_FOLDS | supplement.folds(
        supplement.manifest() | additions
    )
    full = repeatability.development_edits() | supplement.choices() | more
    answers = replay.edits()
    original = validation_screen.reference_order()
    assert len(answers) == len(regions) == 430
    assert len(original) == 142
    seen = set()
    for trip in replay.trips():
        assert trip.key not in seen
        seen.add(trip.key)
        assert trip.fold == regions[trip.key]
        assert list(trip.values) == list(replay.SIGNALS)
        assert answers[trip.key] == tuple(
            full[trip.key][k][:10] for k in ("primary", "repeat")
        )
        for values in trip.values.values():
            assert len(values) == 100 and all(math.isfinite(x) for x in values)
        assert sorted(trip.values["position"]) == list(range(1, 101))
        assert trip.group == ("development" if trip.key in original else "additional")
        if trip.key in original:
            order = trip.order("position")
            reference = original[trip.key]
            assert order[:15] == reference[:15]
            assert set(order[:30]) == set(reference)
    assert seen == regions.keys()


def test_no_optional_packages_network_database_or_images(tmp_path):
    # Copy just the necessary modules and data. A local installation, a cache,
    # and access to the rest of the original project would mask a regression.
    isolated = tmp_path / "evals" / "selection"
    isolated.mkdir(parents=True)
    for name in (
        "signal_replay.py",
        "signal-scores.jsonl.gz",
        "frozen_inputs.py",
        "frozen.sha256",
        "editor-choices.json",
        "editor-repeat.json",
        "editor-extra-edits.json",
        "training-edits.json",
        "scale-edits.json",
    ):
        (isolated / name).write_bytes((frozen_inputs.ROOT / name).read_bytes())
    program = """
import runpy, sys
def check(event, args):
    if event.startswith(('socket.', 'sqlite3.', 'subprocess.')):
        raise RuntimeError(event)
    if event == 'open' and str(args[0]).lower().endswith(('.db','.sqlite','.jpeg','.png','.heic','.jpg','.npz')):
        raise RuntimeError(args[0])
sys.addaudithook(check)
sys.argv = ['signal_replay', '--json']
runpy.run_module('evals.selection.signal_replay', run_name='__main__')
assert not {'photo_score', 'numpy', 'PIL', 'mlx'}.intersection(sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-ESB", "-c", program],
        cwd=tmp_path,
        env={"HOME": str(tmp_path)},
        check=True,
        capture_output=True,
    )
    data = json.loads(result.stdout)
    assert data["top"] == 30
    assert data["sizes"] == {"development": 142, "additional": 288}
    dev, extra = data["scores"].values()
    assert dev["position"] == dict(first=1216, repeat=1194, at_nine=155, both=53)
    assert extra["position"] == dict(first=2449, repeat=2430, at_nine=313, both=107)
    assert dev["rating"] == dict(first=638, repeat=629, at_nine=0, both=0)
    assert dev["coverage"] == dict(first=1193, repeat=1179, at_nine=137, both=46)


def test_no_scoring_fallback_for_missing_or_changed_scores(tmp_path, monkeypatch):
    file = tmp_path / "damaged.gz"
    data = replay.SOURCE.read_bytes()
    monkeypatch.setattr(replay, "SOURCE", file)
    with pytest.raises(FileNotFoundError):
        next(replay.trips())
    file.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    with pytest.raises(ValueError, match="Changed development scores"):
        next(replay.trips())


def test_rank_direction_and_ties():
    equal = tuple([1.0] * 100)
    t = replay.Trip("demo", 0, dict(position=tuple(range(100, 0, -1)), rating=equal))
    assert t.order("position") == list(range(100, 0, -1))
    assert t.order("rating") == list(range(1, 101))
    with pytest.raises(ValueError):
        replay.compare(0)
    with pytest.raises(ValueError):
        replay.compare(101)


def test_reproduction_of_both_groups_and_hindsight_limits():
    results = replay.limits()
    dev, extra = results["development"], results["additional"]
    assert (
        dev["app_15"]
        == dev["app_0"]
        == dict(matches=2410, first=83, repeat=72, both=53, needed=76)
    )
    assert dev["pair_0"]["matches"] == 2527
    assert dev["all_0"] == dict(
        matches=2740, first=139, repeat=137, both=134, needed=45
    )
    assert extra["all_0"] == dict(
        matches=5588, first=282, repeat=277, both=268, needed=42
    )
    assert len(dev) == len(extra) == 16
