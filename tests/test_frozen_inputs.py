"""Protect the benchmark against asking for or substituting a new answer."""

import json

import pytest

from evals.selection import frozen_inputs, joint_audit, travel_regression


def test_archived_selections_and_rankings_are_intact():
    assert len(frozen_inputs.LOCK) == 154
    frozen_inputs.verify()


@pytest.mark.parametrize("name", ["joint-edits", "joint-repeats", "joint-orders"])
def test_swapping_two_valid_photo_ids_is_not_a_new_reference(
    name, tmp_path, monkeypatch
):
    filename = name + ".json"
    raw = frozen_inputs.read(filename)
    monkeypatch.setattr(frozen_inputs, "ROOT", tmp_path)
    path = tmp_path / filename
    path.write_bytes(raw.replace(b"\n", b"\r\n"))
    row = frozen_inputs.read(filename)
    assert row == raw
    records = json.loads(row)
    items = records["z084"]
    choices = {
        "joint-edits": lambda: items["primary"],
        "joint-repeats": lambda: items["same"],
        "joint-orders": lambda: items["orders"]["Five together"],
    }[name]()
    choices[0], choices[1] = choices[1], choices[0]
    path.write_text(json.dumps(records))
    with pytest.raises(ValueError, match=filename):
        joint_audit._read(name)


def test_missing_records_stop_replay_before_reading_any_photos(tmp_path, monkeypatch):
    monkeypatch.setattr(frozen_inputs, "ROOT", tmp_path)
    with pytest.raises(FileNotFoundError):
        travel_regression.run(frozen=True)
    with pytest.raises(ValueError, match="No frozen"):
        frozen_inputs.read("replacement.json")
    assert not list(tmp_path.iterdir())
