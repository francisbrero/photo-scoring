"""Cross-check every budget of the standalone ratings and triage comparison."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from evals.selection import signal_replay as replay, signal_report as report


def test_every_budget_from_independent_rank_cutoffs():
    # Build full boolean masks, independently of the generator's histograms.
    data = report.series()
    groups = {name: [] for name in replay.GROUPS}
    for trip, edits in replay.pairs():
        groups[trip.group].append((trip, edits))
    for group, rows in groups.items():
        assert data[group]["trips"] == len(rows)
        methods = data[group]["methods"]
        assert tuple(methods) == replay.SIGNALS
        answer = np.array([ref for _, ref in rows]) - 1
        app = np.array([t.values["position"] for t, _ in rows])
        for key, d in methods.items():
            raw = np.array([t.values[key] for t, _ in rows])
            values = raw if key == "position" else -raw
            ranking = np.argsort(np.argsort(values, axis=1, kind="stable"), axis=1) + 1
            for n in range(101):
                chosen = ranking <= n
                both = chosen & (app <= n)
                hits = np.take_along_axis(chosen[:, None], answer, axis=2).sum(axis=2)
                common = np.take_along_axis(both[:, None], answer, axis=2)
                assert d["hits"][n] == hits.sum()
                assert d["edits"][n] == (hits >= 9).sum()
                assert d["both"][n] == np.count_nonzero(hits.min(1) >= 9)
                assert d["shared"][n] == both.sum()
                assert d["common"][n] == common.sum()


def test_standalone_file_contains_only_counts(tmp_path):
    target = tmp_path / "with spaces" / "Saved Scores.html"
    subprocess.run(
        [
            sys.executable,
            "-ESB",
            "-m",
            "evals.selection.signal_report",
            "--out",
            str(target),
        ],
        check=True,
        cwd=Path(__file__).parents[1],
    )
    text = target.read_text(encoding="utf-8")
    assert "__COUNTS__" not in text and "default-src 'none'" in text
    assert all(
        t not in text
        for t in ("<img", "fetch(", ".jsonl", ".db", "://", "dev-01", "x001")
    )
    data = json.loads(text.split("const groups = ")[1].split(";")[0])
    method = data["development"]["methods"]["rating"]
    assert method["shared"][5] == 127
    assert method["shared"][30] == 1841
    assert method["common"][30] == 1138


def test_invalid_scores_cannot_replace_the_report(tmp_path, monkeypatch):
    broken = tmp_path / "broken.gz"
    broken.write_bytes(b"partial scores")
    monkeypatch.setattr(replay, "SOURCE", broken)
    with pytest.raises(ValueError, match="Changed development scores"):
        report.render()
