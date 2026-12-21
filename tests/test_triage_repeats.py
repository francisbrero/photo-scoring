"""A comparison can only use photos already in this ranked shortlist."""

from base64 import b64encode
from itertools import combinations
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.selection import repeat_calibration
from photo_score.cli import app
from photo_score.inference.errors import ModelNotAvailableError
from photo_score.inference.local import apple
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.storage.models import PhotoChangedError
from photo_score.triage import repeats


def test_parameters_are_the_frozen_fits():
    expected = repeat_calibration.replay()
    # Both scene rankings reuse the very same fitted comparison.
    expected["apple-five"] = expected["apple-scenes"]
    assert repeats.RULES["apple-five"] is repeats.RULES["apple-scenes"]
    assert expected.keys() == repeats.RULES.keys()
    for mode, rule in repeats.RULES.items():
        assert rule.cutoff == expected[mode].cutoff
        assert (rule.intercept, *rule.weights) == pytest.approx(
            expected[mode].weights, rel=0, abs=1e-10
        )


def exhaustive(views, rule):
    candidates = []
    for i, j in combinations(range(len(views[0])), 2):
        score = rule.intercept + sum(
            w * float(np.float16(x[i] @ x[j]))
            for w, x in zip(rule.weights, views, strict=True)
        )
        if score >= rule.cutoff:
            candidates.append((-score, i, j))
    result = []
    for _, i, j in sorted(candidates):
        if not any({i, j}.intersection(pair) for pair in result):
            result.append((i, j))
    return result[:5]


@pytest.mark.parametrize("mode", list(repeats.RULES))
@pytest.mark.parametrize("n", [2, 7, 64, 65, 141])
def test_matches_full_search_even_with_ties_and_block_boundaries(mode, n):
    rng = np.random.default_rng(n)
    rule = repeats.RULES[mode]
    views = []
    # Mostly qualifying pairs with some exact ties.
    for _ in rule.weights:
        x = rng.normal(3.2, 0.6, size=(n, 8))
        x[::5] = x[0]
        views.append(x / np.linalg.norm(x, axis=1, keepdims=True))
    assert repeats._matches(views, rule) == exhaustive(views, rule)


def test_half_precision_and_ties_at_cutoff():
    rule = repeats.Rule(0.75, 0.0, (1.0,))
    x = np.eye(2)
    x[1] = [0.74999, np.sqrt(1 - 0.74999**2)]
    assert repeats._matches([x], rule) == [(0, 1)]
    assert repeats._matches([np.eye(3)], rule) == []
    assert repeats._matches([np.ones((135, 1))], rule) == [
        (0, 1),
        (2, 3),
        (4, 5),
        (6, 7),
        (8, 9),
    ]


def feature(i=0):
    vector = np.zeros(768, "<f4")
    vector[i] = 1
    return apple.Scene(embedding=b64encode(vector), people=0, second=None)


@pytest.fixture
def album(tmp_path, monkeypatch):
    folder = tmp_path / "source"
    for i in range(8):
        group = folder / ("A" if i < 4 else "B")
        group.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (18, 18), (20, 2 * i, 38)).save(group / f"{i}.png")
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(
        apple,
        "assess",
        lambda p: apple.VisionRating(score=int(p.stem) / 8, utility=False),
    )
    return folder


def test_comparison_requires_distinct_unchanged_sources_and_saved_mode(album):
    rows = discover_images(album)
    first, second = rows[:2]
    storage = cache.Cache()

    def compare(picks, **kw):
        return repeats.compare_picks(picks, storage, mode="apple", **kw)

    with patch.object(apple, "scene", side_effect=AssertionError):
        assert compare([], saved_only=False) == compare([first], saved_only=False) == []
        with pytest.raises(ValueError, match="distinct"):
            compare([first, first], saved_only=False)
        with pytest.raises(ModelNotAvailableError, match="scene details"):
            compare(rows, saved_only=True)
        with pytest.raises(ModelNotAvailableError):
            repeats.compare_picks(rows, storage, mode="apple-scenes", saved_only=False)
        with pytest.raises(ValueError, match="Apple Vision"):
            repeats.compare_picks(rows, storage, mode="quick", saved_only=False)

    def replace(p):
        if p == second.file_path:
            first.file_path.write_bytes(b"changed")
        return feature()

    with patch.object(apple, "scene", side_effect=replace):
        with pytest.raises(PhotoChangedError):
            compare([first, second], saved_only=False)
        with pytest.raises(PhotoChangedError):
            compare([first, second], saved_only=True)


def test_cli_checks_only_requested_visible_frames_per_folder(album, tmp_path):
    runner = CliRunner()

    def invoke(dest, *args, backend="apple"):
        return runner.invoke(
            app,
            [
                "triage",
                "-i",
                str(album),
                "-o",
                str(tmp_path / dest),
                "--top",
                "2",
                "--backend",
                backend,
                "--per-folder",
                *args,
            ],
            terminal_width=160,
        )

    wanted = {album / name for name in ("A/3.png", "A/2.png", "B/7.png", "B/6.png")}
    flag = "--compare-similar"
    with patch.object(apple, "scene", return_value=feature()) as scene:
        assert invoke("quick", flag, backend="quick").exit_code == 2
        before = invoke("before")
        assert before.exit_code == 0 and "Possible repeats" not in before.output
        missing = invoke("missing", flag, "--saved-only")
        assert missing.exit_code == 1 and "scene details" in missing.output
        assert not (tmp_path / "missing").exists()
        scene.assert_not_called()
        for folder, args in [("after", [flag]), ("saved", [flag, "--saved-only"])]:
            result = invoke(folder, *args)
            assert result.exit_code == 0, result.output
            assert result.output.count("Possible repeats") == 2
            assert "Rank 1 · A/3.png  ↔  Rank 2 · A/2.png" in result.output
            assert "Rank 1 · B/7.png  ↔  Rank 2 · B/6.png" in result.output
            assert {p.resolve() for p in (tmp_path / folder).iterdir()} == wanted
        assert scene.call_count == len(wanted)
        assert {call.args[0] for call in scene.call_args_list} == wanted
        assert {p.resolve() for p in (tmp_path / "before").iterdir()} == wanted
