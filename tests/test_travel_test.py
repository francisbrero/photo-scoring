"""A prepared travel test must never mix the answers with the input photographs."""

from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.selection import coverage_audit
from photo_score import cli
from photo_score.inference.local import apple
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage import travel
from photo_score.triage.reference import (
    STRONGEST_FILE,
    collection_id,
    folder_keepers,
    read_strongest,
)


@pytest.fixture
def batch(tmp_path, monkeypatch):
    root = tmp_path / "development"
    data = {}
    choices = {}
    for trip, key in enumerate(("z069", "z070")):
        folder = root / "albums" / key
        folder.mkdir(parents=True)
        for i in range(100):
            Image.new("RGB", (18, 12), (trip * 100, i, 80)).save(folder / f"{i:03}.png")
        # Original photographs are numbered in digest order. Each trip is distinct.
        for j, photo in enumerate(
            sorted(discover_images(folder), key=lambda x: x.image_id), 1
        ):
            photo.file_path.rename(folder / f"{j:03}.jpg")
        data[key] = {
            "collection": collection_id(discover_images(folder)),
            "credit": f"https://www.flickr.com/photos/example{trip}/",
            "license": "CC BY",
        }
        choices[key] = {
            "primary": list(range(1, 11)),
            "same": list(range(11, 21)),
            "shuffled": list(range(91, 101)),
        }
    monkeypatch.setattr(coverage_audit, "manifest", lambda: data)
    monkeypatch.setattr(coverage_audit, "answers", lambda keys: choices)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(apple, "revision", lambda: "offline")
    monkeypatch.setattr(
        apple,
        "assess",
        lambda path: apple.VisionRating(
            score=1 - int(path.stem[-3:]) / 101, utility=False
        ),
    )
    return coverage_audit.install_sample(root)


def test_separate_albums_edits_and_photo_credits(batch):
    assert batch == travel.sample_directory()
    assert "example1/" in (batch / "CREDITS.txt").read_text()
    with pytest.raises(FileExistsError):
        coverage_audit.install_sample()
    for edit, expected in (("primary", 1), ("same", 11), ("shuffled", 91)):
        photos, keepers = travel.directories(batch, edit)
        records = discover_images(photos)
        reference = folder_keepers(records, keepers)
        assert travel.validate_trips(records, reference) == 2
        assert len(records) == 200 and len(reference) == 20
        opening = read_strongest(keepers, records, reference)
        assert opening == {
            r.image_id
            for r in records
            if expected <= int(r.file_path.stem[-3:]) < expected + 5
        }
        assert travel.validate_trips(records, reference, strongest=opening) == 2
        with pytest.raises(ValueError, match="five strongest"):
            travel.validate_trips(records, reference, strongest=set(reference[:10]))
        chosen = next(
            p for p in records if p.file_path.name == f"Trip-69-{expected:03}.jpg"
        )
        assert chosen.image_id in reference
        assert not chosen.file_path.samefile(
            keepers / "Trip-69" / chosen.file_path.name
        )


def test_travel_test_rejects_bad_inputs_and_unbalanced_edits(batch):
    with pytest.raises(ValueError, match="primary, same or shuffled"):
        travel.directories(batch, "../Photos")
    with pytest.raises(ValueError, match="containing Photos and AI picks"):
        travel.directories(batch / "Photos", "primary")
    photos, picks = travel.directories(batch, "primary")
    records = discover_images(photos)
    wrong = folder_keepers(records, picks)
    displace = next(p for p in records if p.file_path.name == "Trip-69-001.jpg")
    replace = next(p for p in records if p.file_path.name == "Trip-70-011.jpg")
    wrong[wrong.index(displace.image_id)] = replace.image_id
    with pytest.raises(ValueError, match="10 matching picks"):
        travel.validate_trips(records, wrong)
    picks.rename(batch / "real")
    picks.symlink_to(batch / "real", target_is_directory=True)
    with pytest.raises(ValueError, match="original travel test"):
        travel.directories(batch, "primary")


def invoke(batch, output, *args):
    cmd = [
        "triage",
        "-i",
        str(batch),
        "-o",
        str(output),
        "--top",
        "30%",
        "--travel-edit",
    ]
    return CliRunner().invoke(cli.app, cmd + list(args), terminal_width=180)


def test_cli_budgets_are_local_and_edits_do_not_change_the_ranking(batch, tmp_path):
    selections = []
    for edit, hits in [("primary", 10), ("shuffled", 0)]:
        out = tmp_path / edit
        summary = tmp_path / f"{edit}.txt"
        result = invoke(
            batch, out, edit, "--backend", "apple", "--test-summary", str(summary)
        )
        assert result.exit_code == 0, (result.exception, result.output)
        assert "Separate budgets for 2 folders" in result.output
        assert result.output.count(f"Keeper recall: {hits}/10 ") == 2
        totals = f"Initial matches  {2 * hits}/20 ({hits * 10}.0% overall)."
        assert totals in result.output and totals in summary.read_text()
        for line in [
            f"Top 5 vs strongest 5  {hits}/10.",
            f"Equal-size overlap  {2 * hits}/20 in the top 10.",
            f"Strongest picks in initial shortlist  {hits}/10.",
        ]:
            assert line in result.output and line in summary.read_text()
        if edit == "primary":
            assert "By count  2/2 folders" in summary.read_text()
            assert "Folders meeting both targets: 2/2" in result.output
        else:
            assert "By count  0/2 folders" in summary.read_text()
            assert "Exploratory" in summary.read_text()
            assert "Folders meeting both targets:" not in result.output
            assert result.output.count("90% recall within 30% review: exploratory") == 2
        files = {f.resolve() for f in out.rglob("*") if f.is_symlink()}
        assert len(files) == 60
        assert all(f.is_relative_to(batch / "Photos") for f in files)
        selections.append(files)
    assert selections[0] == selections[1]


def test_compare_edits_reports_ranked_union_only_in_the_terminal(batch, tmp_path):
    summary = tmp_path / "summary.txt"
    result = invoke(
        batch,
        tmp_path / "comparison",
        "shuffled",
        "--backend",
        "apple",
        "--compare-edits",
        "--test-summary",
        str(summary),
    )
    assert result.exit_code == 0, (result.exception, result.output)
    assert result.output.count("Compare edits · Top 5 · 0/5 shared") == 2
    assert result.output.count("Compare edits · Top 10 · 0/10 shared") == 2
    assert result.output.count(" · App only · ") == 30
    assert result.output.count(" · Reference only · ") == 30
    for trip in ("Trip-69", "Trip-70"):
        assert result.output.count(f"Rank 1 · App only · {trip}/{trip}-001.jpg") == 2
        assert (
            result.output.count(f"Rank 91 · Reference only · {trip}/{trip}-091.jpg")
            == 2
        )
        assert (
            result.output.count(f"Rank 100 · Reference only · {trip}/{trip}-100.jpg")
            == 1
        )
    assert ".jpg" not in summary.read_text()
    assert "Trip-" not in summary.read_text()

    match = invoke(
        batch, tmp_path / "match", "primary", "--backend", "apple", "--compare-edits"
    )
    assert match.exit_code == 0
    assert match.output.count(" · Shared · ") == 30
    assert "Reference only" not in match.output
    assert "App only" not in match.output


def test_compare_edits_requires_a_reference(batch, tmp_path):
    destination = tmp_path / "missing"
    result = CliRunner().invoke(
        cli.app,
        [
            "triage",
            "-i",
            str(batch / "Photos"),
            "-o",
            str(destination),
            "--top",
            "30%",
            "--backend",
            "apple",
            "--compare-edits",
        ],
        terminal_width=180,
    )
    assert result.exit_code != 0
    assert "--compare-edits requires" in result.output
    assert not destination.exists()


def test_no_opening_guessed_for_older_samples_and_wrong_key_fails_before_scoring(
    batch, tmp_path
):
    note = batch / "AI picks" / STRONGEST_FILE
    note.write_bytes((batch / "Shuffled edit" / STRONGEST_FILE).read_bytes())
    output = tmp_path / "out"
    failed = invoke(batch, output, "primary", "--backend", "apple")
    assert failed.exit_code != 0 and "strongest choices" in failed.output
    assert not output.exists()
    note.unlink()
    old = invoke(batch, output, "primary", "--backend", "apple")
    assert old.exit_code == 0 and "Equal-size overlap" in old.output
    assert "Top 5 vs strongest" not in old.output


def test_cli_rejects_ambiguous_or_unsafe_travel_tests(batch, tmp_path):
    out = tmp_path / "out"
    for extra, message in (
        (["--backend", "cloud"], "offline"),
        (["--check-blind"], "single reference"),
        (["--keepers", str(batch / "AI picks")], "single reference"),
    ):
        result = invoke(batch, out, "primary", *extra)
        assert result.exit_code == 2 and message in result.output
    result = invoke(batch, batch / "Shuffled edit", "primary", "--overwrite")
    assert result.exit_code == 2 and "outside the travel test" in result.output
    assert not out.exists()


def test_cli_checks_all_edits_without_combining_targets_or_exporting_labels(
    batch, tmp_path
):
    primary = tmp_path / "first"
    result = invoke(batch, primary, "primary", "--backend", "apple")
    assert result.exit_code == 0
    assert "AI edits on the initial shortlist" not in result.output
    target = tmp_path / "all"
    summary = tmp_path / "agreement.txt"
    result = invoke(
        batch,
        target,
        "all",
        "--backend",
        "apple",
        "--saved-only",
        "--compare-edits",
        "--test-summary",
        str(summary),
    )
    assert result.exit_code == 0, (result.exception, result.output)
    for output in (result.output, summary.read_text()):
        assert (
            "First (target) 20/20. Second 20/20. Shuffled 0/20. No unanimous picks."
            in output
        )
        assert output.count("First (target) 10/10. Second 10/10. Shuffled 0/10.") == 2
    assert "By count  2/2 folders" in summary.read_text()
    assert ".jpg" not in summary.read_text() and "Trip-" not in summary.read_text()
    assert "All three AI edits" not in result.output
    assert {f.resolve() for f in target.rglob("*") if f.is_symlink()} == {
        f.resolve() for f in primary.rglob("*") if f.is_symlink()
    }


def test_travel_all_validates_each_edit_before_inference(batch, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Started inference on an incomplete travel test.")

    monkeypatch.setattr(apple, "assess", forbidden)
    photos, primary = travel.directories(batch, "all")
    records = discover_images(photos)
    edits = travel.OtherEdits.load(photos, primary, records)
    assert edits.identity != travel.OtherEdits(edits.shuffled, edits.second).identity
    with pytest.raises(ValueError, match="same travel test"):
        travel.OtherEdits.load(photos, batch / "Shuffled edit", records)
    next((batch / "Second edit").rglob("*.jpg")).unlink()
    result = invoke(batch, tmp_path / "out", "all", "--backend", "apple")
    assert result.exit_code and "10 matching picks" in result.output
    assert not (tmp_path / "out").exists()
    assert travel.directories(batch, "primary") == (photos, primary)


def test_same_shortlist_counts_unanimous_picks_per_trip_with_missing_ranks():
    edits = travel.OtherEdits(frozenset("abcdx"), frozenset("abcex"))
    report = edits.compare(set("abcde"), {"b", "c", "d", "g"})
    assert report.unanimous_ids == ["a", "b", "c"]
    assert report.unanimous_hits == 2
    assert report.second_hits == 3 and report.shuffled_hits == 2
    assert edits.compare({"x"}, set()).unanimous_hits == 0
