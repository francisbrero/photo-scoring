"""Verify offline triage against independent content IDs and real output links."""

import csv
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from PIL import Image, ImageEnhance
from typer.testing import CliRunner

from photo_score import cli
from photo_score.inference.local import apple, curator
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.storage.models import PhotoChangedError
from photo_score.triage import comparison, selection
from photo_score.triage.comparison import comparison_methods, score_comparison
from photo_score.triage.reference import collection_id, reference_for


def test_display_matches_desktop_and_offline_report():
    assert cli._test_percent(9 / 16) == "56.25%"
    assert cli._test_percent(1 / 32) == "3.13%"
    assert cli._test_percent(229 / 800) == "28.63%"
    assert cli._test_percent(359 / 399) == "89.97%"
    assert cli._test_percent(301 / 1003) == "30.01%"
    assert cli._test_percent(9999 / 10000) == "99.99%"


def test_display_does_not_round_a_miss_into_a_passing_percentage():
    assert cli._test_percent(1808 / 2009) == "<90%"
    assert cli._test_percent(601 / 2003) == ">30%"
    assert cli._test_percent(20000 / 20001) == "<100%"
    assert cli._test_percent(1 / 20001) == ">0%"
    assert cli._test_percent(0.9) == "90.0%"
    assert cli._test_percent(0.3) == "30.0%"


def test_folder_counts_renamed_originals_and_does_not_hide_a_missed_keeper(tmp_path):
    from photo_score.triage.keepers import evaluate_keepers

    album = tmp_path / "source"
    keepers = tmp_path / "keepers"
    album.mkdir()
    keepers.mkdir()
    for i in range(30):
        Image.new("RGB", (22, 18), (i * 8, 41, 106)).save(album / f"{i:02}.jpg")
    records = discover_images(album)
    ids = [r.image_id for r in records]
    for record in records[:8]:
        (keepers / record.filename).write_bytes(record.file_path.read_bytes())
    candidate = keepers / "missed.jfif"
    candidate.write_bytes(records[-1].file_path.read_bytes())
    (keepers / "also-a-copy").write_bytes(records[0].file_path.read_bytes())
    (keepers / "notes.xmp").write_text("unrelated metadata")
    db = cache.Cache()
    for name in ("missed.jfif", "no-extension", "new-name.bin"):
        candidate = candidate.rename(keepers / name)
        picks = reference_for(records, db, folder=keepers)
        report = evaluate_keepers(ids, picks, ids)
        assert report.hits == 8 and report.keeper_count == 9
        assert not report.passed and report.missed_ids == [ids[-1]]
    Image.new("RGB", (10, 10), (1, 25, 45)).save(candidate, "JPEG")
    with pytest.raises(ValueError, match="do not match"):
        reference_for(records, db, folder=keepers)


def test_renamed_unscorable_bytes_still_count(album, tmp_path):
    folder = tmp_path / "selected"
    folder.mkdir()
    (folder / "no-suffix").write_bytes((album / "bad.jpg").read_bytes())
    records = discover_images(album)
    ids = reference_for(records, cache.Cache(), folder=folder)
    assert ids == [r.image_id for r in records if r.filename == "bad.jpg"]


def test_appledouble_metadata_cannot_buy_an_extra_review_or_invalidate_picks(tmp_path):
    from photo_score.triage.keepers import evaluate_keepers

    source = tmp_path / "source"
    keepers = tmp_path / "keepers"
    source.mkdir()
    keepers.mkdir()
    for i in range(188):
        Image.new("RGB", (4, 4), (i, 70, 120)).save(source / f"{i}.png")
    Image.new("RGB", (5, 5), (95, 55, 60)).save(source / "._real.png")
    (source / "._broken.jpg").write_bytes(b"damaged")
    (keepers / "._chosen.png").write_bytes((source / "._real.png").read_bytes())
    header = b"\x00\x05\x16\x07\x00\x02\x00\x00" + bytes(18)
    for i in range(10):
        (source / f"._{i}.png").write_bytes(header + bytes([i]))
    (keepers / "._resource.jpg").write_bytes(header)

    photos = discover_images(source, strict=True)
    assert len(photos) == 190
    expected = next(p.image_id for p in photos if p.filename == "._real.png")
    assert reference_for(photos, cache.Cache(), folder=keepers) == [expected]
    assert any(p.filename == "._broken.jpg" for p in photos)
    assert evaluate_keepers([p.image_id for p in photos], [expected], []).budget == 57


def test_output_alias_on_case_insensitive_volumes(tmp_path):
    from photo_score.triage.reference import check_separate_folders

    folder = tmp_path / "Keepers"
    alias = tmp_path / "keepers"
    folder.mkdir()
    if not alias.exists():
        alias.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError):
        check_separate_folders(tmp_path / "album", folder, alias)
    with pytest.raises(ValueError):
        check_separate_folders(alias / "more", folder)


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A keeper test attempted a network request")

    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
    monkeypatch.setenv("OPENROUTER_API_KEY", "never-used")


@pytest.fixture
def album(tmp_path):
    folder = tmp_path / "album"
    folder.mkdir()
    scene = Image.effect_mandelbrot((192, 128), (-2, -1, 1, 1), 100).convert("RGB")
    scene.save(folder / "a.png")
    ImageEnhance.Brightness(scene).enhance(0.85).save(folder / "b.png")
    for i in range(4):
        Image.new("RGB", (24, 24), (25 * i, 60, 130)).save(folder / f"flat-{i}.png")
    (folder / "bad.jpg").write_bytes(b"damaged")
    return folder


def _triage(album, output, *options, top="30%"):
    return CliRunner().invoke(
        cli.app,
        ["triage", "-i", str(album), "-o", str(output), "--top", top, *options],
    )


def test_cli_explains_changes_from_grouping_at_a_fixed_budget(album, tmp_path):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    for path in album.glob("*.png"):
        (keepers / path.name).write_bytes(path.read_bytes())
    run = _triage(
        album, tmp_path / "group", "--keepers", str(keepers), "--group-similar"
    )
    assert run.exit_code == 0, run.output
    assert (
        "Burst grouping replaced 1 of 2 photos. Keepers gained: 1. Lost: 1."
        in run.output
    )
    assert "Lost keeper (rank 2 to 6)" in run.output
    assert "Gained keeper (rank 3 to 2)" in run.output
    plain = _triage(album, tmp_path / "plain", "--keepers", str(keepers))
    assert plain.exit_code == 0, plain.output
    assert "Burst grouping" not in plain.output


@pytest.mark.parametrize(
    ("task", "works", "exposed"),
    [
        ("aesthetic", True, True),
        ("technical", True, True),
        ("technical", False, False),
        ("metadata", True, False),
    ],
)
def test_benchmark_only_marks_the_exported_set_when_ratings_exist(
    album, tmp_path, task, works, exposed
):
    from photo_score.benchmark import runner

    args = [
        "benchmark",
        "-i",
        str(album),
        "-o",
        str(tmp_path / "ratings.csv"),
        "-m",
        next(iter(runner.VISION_MODELS)),
        "-t",
        task,
        "-n",
        "4",
    ]
    with (
        patch.object(runner, "OpenRouterClient") as client,
        patch.object(runner.time, "sleep"),
    ):
        request = client.return_value.call_api
        request.return_value = (
            {"composition": 0.9} if task == "aesthetic" else {"sharpness": 0.9}
        )
        if not works:
            request.side_effect = ValueError("Invalid review")
        result = CliRunner().invoke(cli.app, args)
        assert result.exit_code == 0, result.output
        assert request.call_count == 4
        request.reset_mock()
        invalid = CliRunner().invoke(cli.app, [*args[:-1], "0"])
        assert invalid.exit_code != 0
        request.assert_not_called()
    photos = discover_images(album)
    db = cache.Cache()
    assert db.has_baseline(collection_id(photos[:4])) is exposed
    assert not db.has_baseline(collection_id(photos))
    # A larger album includes these scored files. A disjoint set is clean.
    assert (
        db.has_baseline(collection_id(photos), image_ids=(p.image_id for p in photos))
        is exposed
    )
    assert not db.has_baseline(
        collection_id(photos[4:]), image_ids=(p.image_id for p in photos[4:])
    )


@pytest.mark.parametrize("prior", ["triage", "run", "compare"])
def test_adding_a_photo_does_not_make_previous_suggestions_blind(
    album, tmp_path, prior
):
    (album / "bad.jpg").unlink()
    chosen = tmp_path / "chosen"
    chosen.mkdir()
    (chosen / "original.png").write_bytes((album / "a.png").read_bytes())
    first = tmp_path / "first"
    if prior == "triage":
        initial = _triage(album, first)
    elif prior == "run":
        initial = CliRunner().invoke(
            cli.app, ["run", "-i", str(album), "-o", str(first.with_suffix(".csv"))]
        )
    else:
        initial = CliRunner().invoke(
            cli.app,
            [
                "compare",
                "-i",
                str(album),
                "--keepers",
                str(chosen),
                "--include-builtins",
            ],
        )
    assert initial.exit_code == 0, initial.output
    (album / "a.png").rename(album / "renamed.png")
    Image.new("RGB", (37, 21), "yellow").save(album / "extra.png")
    check = _triage(album, tmp_path / "second", "--keepers", str(chosen))
    assert check.exit_code == 0, check.output
    assert "Exploratory comparison" in check.output
    report = CliRunner().invoke(
        cli.app,
        ["compare", "-i", str(album), "--keepers", str(chosen), "--csv"],
    )
    assert report.exit_code == 0, report.output
    assert {r["exploratory"] for r in csv.DictReader(report.stdout.splitlines())} == {
        "1"
    }


@pytest.mark.parametrize("vision", [False, True])
def test_compare_can_fill_builtins_after_validating_picks(
    album, tmp_path, monkeypatch, vision
):
    (album / "bad.jpg").unlink()
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    runner = CliRunner()
    args = ["compare", "-i", str(album), "--keepers", str(keepers), "--csv"]
    fill = [*args, "--include-builtins"]
    monkeypatch.setattr(apple, "available", lambda: vision)
    with patch.object(apple, "assess") as assess:
        assess.return_value = apple.VisionRating(score=0.5, utility=False)
        assert runner.invoke(cli.app, fill).exit_code != 0
        assert cache.Cache().get_stats()["total_entries"] == 0
        (keepers / "copy.png").write_bytes((album / "a.png").read_bytes())
        assert runner.invoke(cli.app, args).exit_code != 0
        first = runner.invoke(cli.app, fill)
        assert first.exit_code == 0, first.output
        assert first.stdout.startswith('"total_input","keeper_count"')
        assert len(first.stdout.splitlines()) == 4 + int(vision)
        assert "Quick · Portfolio" in first.stdout
        assert ("Apple Vision" in first.stdout) is vision
        assert "Qwen" not in first.stdout and "Curator" not in first.stdout
        assert runner.invoke(cli.app, args).stdout == first.stdout
        assert runner.invoke(cli.app, fill).stdout == first.stdout
        assert assess.call_count == (6 if vision else 0)


def test_compare_runs_only_requested_models_once_and_preserves_csv(
    album, tmp_path, monkeypatch
):
    (album / "bad.jpg").unlink()
    picked = tmp_path / "picks"
    picked.mkdir()
    args = ["compare", "-i", str(album), "--keepers", str(picked), "--csv"]
    fill = [*args, "--include-builtins", "--include-curator", "--include-qwen"]
    runner = CliRunner()
    monkeypatch.setattr(apple, "available", lambda: True)
    monkeypatch.setattr(
        apple, "assess", lambda _: apple.VisionRating(score=0.4, utility=False)
    )
    with (
        patch.object(
            curator.Curator,
            "assess",
            return_value=curator.Assessment(score=0.5, embedding="A" * 4096),
        ) as assess,
        patch.object(
            comparison,
            "create_inference_client",
            return_value=QwenLocalClient(tmp_path, "cpu"),
        ) as create,
        patch.object(
            QwenLocalClient,
            "_run_inference",
            return_value=(
                '{"composition": 45, "subject_strength": 75, "visual_appeal": 57, '
                '"description":"Test photo", "critique":"Strong shape", "tip":"Reframe"}'
            ),
        ) as infer,
    ):
        assert runner.invoke(cli.app, fill).exit_code != 0
        create.assert_not_called()
        assess.assert_not_called()
        (picked / "saved.png").write_bytes((album / "a.png").read_bytes())
        first = runner.invoke(cli.app, fill)
        assert first.exit_code == 0, first.output
        assert len(first.stdout.splitlines()) == 9
        assert (
            "Qwen · Standout" in first.stdout
            and "Apple Vision + Curator" in first.stdout
        )
        assert runner.invoke(cli.app, args).stdout == first.stdout
        assert runner.invoke(cli.app, fill).stdout == first.stdout
        assert assess.call_count == 6 and infer.call_count == 2
        create.assert_called_once_with(backend="local")


def test_comparisons_skip_the_primary_and_honor_cancellation(album, monkeypatch):
    monkeypatch.setattr(apple, "available", lambda: True)
    assert comparison_methods() == []
    assert comparison_methods("quick", include_builtins=True) == ["Apple Vision"]
    extras = {"include_builtins": True, "include_curator": True, "include_qwen": True}
    assert comparison_methods("apple-curator", **extras) == ["Quick estimates", "Qwen"]
    assert comparison_methods("local", **extras) == [
        "Quick estimates",
        "Apple Vision",
        "Curator",
    ]
    assert comparison_methods("curator", **extras) == [
        "Quick estimates",
        "Apple Vision",
        "Qwen",
    ]
    records = discover_images(album)
    db = cache.Cache()
    for mode in comparison_methods(**extras):
        score_comparison(mode, records, db, cancelled=lambda: True)
    assert db.get_stats()["total_entries"] == 0
    with pytest.raises(ValueError, match="offline"):
        score_comparison("cloud", records, db)


@pytest.mark.parametrize("command", ["run", "rescore"])
def test_score_exports_preserve_the_first_reference(album, tmp_path, command):
    runner = CliRunner()
    scored = tmp_path / "scored.csv"
    records = discover_images(album)
    key = collection_id(records)
    db = cache.Cache()
    if command == "rescore":
        from photo_score.inference.quick import QuickClient

        model = QuickClient()
        for r in records[:2]:
            db.store_attributes(
                model.analyze_image(r.image_id, r.file_path, model.model_version)
            )
    assert not db.has_baseline(key)
    config = Path(__file__).parents[1] / "configs" / "quick.yaml"
    result = runner.invoke(
        cli.app,
        [command, "-i", str(album), "-o", str(scored), "-c", str(config)],
    )
    assert result.exit_code == 0, result.output
    assert scored.is_file() and db.has_baseline(key)
    db.save_keepers(key, [records[0].image_id])
    replay = _triage(album, tmp_path / "out", "--check-blind")
    assert replay.exit_code == 0 and "Exploratory comparison" in replay.output


def test_sealing_before_export_keeps_the_original_test_independent(album, tmp_path):
    records = discover_images(album)
    db = cache.Cache()
    db.save_keepers(collection_id(records), [records[0].image_id])
    result = CliRunner().invoke(
        cli.app, ["run", "-i", str(album), "-o", str(tmp_path / "scores.csv")]
    )
    assert result.exit_code == 0, result.output
    replay = _triage(album, tmp_path / "out", "--check-blind")
    assert replay.exit_code == 0 and "Exploratory comparison" not in replay.output


def test_export_discovery_hashes_only_exact_scanned_paths(album):
    nested = album / "nested"
    nested.mkdir()
    chosen = nested / "b.png"
    chosen.write_bytes((album / "b.png").read_bytes())
    relative = str(chosen.relative_to(album))
    with patch(
        "photo_score.ingestion.discover.compute_image_id", return_value="a" * 64
    ) as digest:
        records = discover_images(
            album, relative_paths={relative, "../a.png", str(album / "b.png")}
        )
        assert [r.relative_path for r in records] == [relative]
        assert discover_images(album, relative_paths=set()) == []
        digest.assert_called_once_with(chosen.resolve())


def test_incomplete_keeper_scans_fail_before_ranking(album, tmp_path):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    (keepers / "first.png").write_bytes((album / "a.png").read_bytes())
    output = tmp_path / "picks"
    for folder in (keepers, album):
        broken = folder / "second.png"
        broken.symlink_to(tmp_path / "missing.png")
        result = _triage(album, output, "--keepers", str(keepers))
        assert result.exit_code != 0 and "second.png" in result.output
        assert not output.exists()
        broken.unlink()
    with patch(
        "photo_score.ingestion.discover.compute_image_id", side_effect=PermissionError
    ):
        with pytest.raises(ValueError, match="keeper test"):
            discover_images(album, strict=True)
        assert discover_images(album) == []


@pytest.mark.parametrize("nested", [False, True])
def test_keeper_test_cannot_undercount_an_existing_output(album, tmp_path, nested):
    output = tmp_path / "shortlist"
    folder = output / "subfolder" if nested else output
    folder.mkdir(parents=True)
    original = folder / "existing.png"
    original.write_bytes((album / "a.png").read_bytes())
    old_link = output / "pick.png"
    old_link.symlink_to(album / "flat-0.png")
    records = discover_images(album)
    cache.Cache().save_keepers(collection_id(records), [records[0].image_id])
    result = _triage(album, output, "--overwrite", "--check-blind")
    assert result.exit_code != 0 and "other photos" in result.output
    assert original.read_bytes() == (album / "a.png").read_bytes()
    assert old_link.resolve() == (album / "flat-0.png").resolve()
    assert cache.Cache().get_stats()["total_entries"] == 0


def test_recycling_an_app_shortlist_cannot_claim_success(album, tmp_path):
    generated = tmp_path / "suggestions"
    assert _triage(album, generated).exit_code == 0
    result = _triage(album, tmp_path / "rerun", "--keepers", str(generated))
    assert result.exit_code == 0
    assert "2/2 (100.0%)" in result.output
    assert "Exploratory comparison" in result.output
    assert "90% recall within 30% review: met" not in result.output


def test_all_unscored_keeps_reference_and_writes_no_output(tmp_path):
    folder = tmp_path / "broken"
    folder.mkdir()
    for i in range(5):
        (folder / f"{i}.jpg").write_bytes(bytes([i]))
    records = discover_images(folder)
    cache.Cache().save_keepers(collection_id(records), [records[0].image_id])
    result = _triage(folder, tmp_path / "out", "--check-blind")
    assert result.exit_code == 0 and "0/1 (0.0%) in 0/5" in result.output
    assert "Unscored: 5" in result.output and not (tmp_path / "out").exists()


def test_replacing_a_nested_output_ignores_broken_links_in_that_output(album, tmp_path):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    (keepers / "first.png").write_bytes((album / "a.png").read_bytes())
    output = album / "picked"
    output.mkdir()
    (output / "missing.png").symlink_to(tmp_path / "deleted.png")
    result = _triage(album, output, "--keepers", str(keepers), "--overwrite")
    assert result.exit_code == 0, result.output
    assert len(list(output.iterdir())) == 2
    assert all(p.is_file() for p in output.iterdir())


def test_changed_file_does_not_save_a_wrong_fingerprint(album):
    photo = discover_images(album)[0]
    database = cache.Cache()

    def changed(path):
        path.write_bytes(b"other photo")

    with (
        patch.object(selection, "fingerprint", side_effect=changed),
        pytest.raises(PhotoChangedError),
    ):
        selection.rank_photos(
            [photo], {photo.image_id: 70}, database, group_similar=True
        )
    assert (
        database.get_inference(
            photo.image_id, selection.FINGERPRINT_MODEL, selection.FINGERPRINT_VERSION
        )
        is None
    )


def test_failed_export_never_claims_a_pass_or_discards_an_earlier_selection(
    album, tmp_path
):
    output = tmp_path / "picks"
    output.mkdir()
    previous = output / "prior.png"
    previous.symlink_to(album / "flat-0.png")
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    (keepers / "a.png").write_bytes((album / "a.png").read_bytes())
    with patch(
        "photo_score.triage.output.os.symlink", side_effect=PermissionError("denied")
    ):
        result = _triage(album, output, "--keepers", str(keepers), "--overwrite")
        failed = _triage(album, tmp_path / "fresh")
    assert result.exit_code == failed.exit_code == 1
    assert "Could not export" in result.output and "denied" in result.output
    assert (
        "Triage complete" not in result.output and "Keeper recall" not in result.output
    )
    assert list(output.iterdir()) == [previous]
    assert previous.resolve() == album / "flat-0.png"
    assert not (tmp_path / "fresh").exists()


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("fail_at", [1, 2])
def test_interrupted_publication_restores_links_and_remembers_any_exposure(
    album, tmp_path, existing, fail_at, monkeypatch
):
    output = tmp_path / "shortlist"
    keepers = tmp_path / "seen"
    keepers.mkdir()
    if existing:
        output.mkdir()
        (output / "a.png").symlink_to("../album/b.png")
        (output / "stale.png").symlink_to("missing.png")
        (output / "notes.txt").write_text("preserve")
    key = collection_id(discover_images(album))
    replace = Path.replace
    published = []

    def interrupt(link, dest):
        if dest.parent != output:
            return replace(link, dest)
        if len(published) + 1 == fail_at:
            raise OSError("interrupted publication")
        replace(link, dest)
        published.append(dest)
        (keepers / dest.name).write_bytes(dest.read_bytes())

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "replace", interrupt)
        failed = _triage(album, output, "--overwrite")
    assert failed.exit_code == 1 and "interrupted publication" in failed.output
    assert cache.Cache().has_baseline(key) == bool(published)
    if existing:
        assert sorted(p.name for p in output.iterdir()) == [
            "a.png",
            "notes.txt",
            "stale.png",
        ]
        assert (output / "a.png").readlink() == Path("../album/b.png")
        assert (output / "stale.png").readlink() == Path("missing.png")
        assert (output / "notes.txt").read_text() == "preserve"
    else:
        assert not output.exists()
    if published:
        later = _triage(album, tmp_path / "retry", "--keepers", str(keepers))
        assert later.exit_code == 0 and "Keeper recall: 1/1" in later.output
        assert "90% recall within 30% review: exploratory" in later.output


def test_only_the_first_primary_test_can_confirm_a_target(album, tmp_path):
    (album / "bad.jpg").unlink()
    records = discover_images(album)
    cache.Cache().save_keepers(collection_id(records), [records[0].image_id])

    def run(name, *args, top="30%"):
        result = _triage(album, tmp_path / name, "--check-blind", *args, top=top)
        assert result.exit_code == 0, result.output
        assert "Keeper recall" in result.output
        return result.output

    assert "Exploratory comparison" not in run("first")
    for changed in (
        run("criterion", "--criteria", "portfolio"),
        run("grouping", "--group-similar"),
        run("budget", top="2"),
    ):
        assert "90% recall within 30% review: exploratory" in changed
        assert "first test" in changed
    (album / "a.png").rename(album / "renamed.png")
    # 30% of six rounds down to one. Changing notation is harmless.
    assert "Exploratory comparison" not in run("replay", top="1")


def test_the_full_order_matters_even_if_the_first_hits_are_unchanged(album):
    photos = discover_images(album)
    first = comparison.primary_hash("quick", "standout", False, 2, photos)
    unchanged = comparison.primary_hash("quick", "standout", False, 2, photos)
    changed = comparison.primary_hash(
        "quick", "standout", False, 2, photos[:2] + photos[2:][::-1]
    )
    assert len(first) == 32 and first == unchanged and first != changed
    # Both technical modes reuse the same order and criterion.
    assert comparison.primary_hash("quick", "quality", True, 2, photos) == (
        comparison.primary_hash("local", "quality", True, 2, photos)
    )


def test_comparing_before_choosing_a_primary_is_exploratory(album, tmp_path):
    (album / "bad.jpg").unlink()
    records = discover_images(album)
    cache.Cache().save_keepers(collection_id(records), [records[0].image_id])
    output = CliRunner().invoke(
        cli.app,
        ["compare", "-i", str(album), "--check-blind", "--include-builtins", "--csv"],
    )
    assert output.exit_code == 0, output.output
    assert len(list(csv.DictReader(output.stdout.splitlines()))) >= 3
    later = _triage(album, tmp_path / "later", "--check-blind")
    assert "90% recall within 30% review: exploratory" in later.output


def test_cli_sealed_and_folder_references_change_metrics_only(album, tmp_path):
    records = discover_images(album)
    ids = {r.filename: r.image_id for r in records}
    cache.Cache().save_keepers(collection_id(records), [ids["flat-3.png"]])
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    for name in ("renamed.png", "copy.png"):
        (keepers / name).write_bytes((album / "flat-0.png").read_bytes())
    (keepers / "broken.jpg").write_bytes((album / "bad.jpg").read_bytes())

    def check(name, *options):
        output = tmp_path / name
        result = _triage(album, output, "--group-similar", *options)
        assert result.exit_code == 0, result.output
        picks = {p.resolve().name for p in output.iterdir() if p.is_symlink()}
        assert len(picks) == 2 and "flat-0.png" in picks
        return picks, result.output

    # Even an existing blind reference must stay out of an ordinary run.
    with patch.object(cache.Cache, "get_keepers", side_effect=AssertionError):
        baseline, plain = check("baseline")
        from_folder, imported = check("imported", "--keepers", str(keepers))
    from_blind, sealed = check("sealed", "--check-blind")
    assert baseline == from_folder == from_blind
    for output in (plain, imported, sealed):
        assert "Could not score: bad.jpg" in output
    assert "Keeper recall" not in plain
    assert "1/2 (50.0%) in 2/7" in imported and "Unscored: 1" in imported
    assert "at least 2 keepers in at most 2 photos" in imported
    assert "at least 1 keeper in at most 2 photos" in sealed
    assert "Missed keeper: bad.jpg (unscored)" in imported and "unreachable" in imported
    assert (
        "0/1 (0.0%) in 2/7" in sealed and "Missed keeper: flat-3.png (rank " in sealed
    )


def test_seal_survives_rename_and_duplicate_but_rejects_replacement(album):
    records = discover_images(album)
    key = collection_id(records)
    keepers = [r.image_id for r in records[:2]]
    cache.Cache().save_keepers(key, keepers)
    cache.Cache().save_keepers(key, keepers[::-1])
    with pytest.raises(ValueError):
        cache.Cache().save_keepers(key, keepers[:1])

    moved = (album / "a.png").rename(album / "z.png")
    (album / "copy.png").write_bytes(moved.read_bytes())
    renamed = discover_images(album)
    assert collection_id(renamed) == key
    assert set(reference_for(renamed, cache.Cache(), sealed=True)) == set(keepers)
    (album / "b.png").write_bytes(b"replaced")
    with pytest.raises(ValueError):
        reference_for(discover_images(album), cache.Cache(), sealed=True)


def test_visual_groups_rerank_from_cache_without_dropping_alternates(album):
    records = discover_images(album)
    a, b, bad, c, d, e, f = [r.image_id for r in records]
    ratings = {a: 85, b: 90, c: 75, d: 75, e: 60, f: 80}

    def rank(grouped):
        ranking = selection.rank_photos(
            records, ratings, cache.Cache(), group_similar=grouped
        )
        assert ranking.ratings == ratings
        assert bad not in ranking.ratings
        return [r.image_id for r in ranking.ordered], ranking.groups

    ties = sorted((c, d))
    with patch.object(selection, "fingerprint", wraps=selection.fingerprint) as extract:
        assert rank(False) == ([b, a, f, *ties, e], [])
        extract.assert_not_called()
        assert rank(True) == ([b, f, *ties, e, a], [[b, a]])
        assert extract.call_count == len(ratings)
        ratings[a] = 92
        assert rank(True) == ([a, f, *ties, e, b], [[a, b]])
        assert extract.call_count == len(ratings)

        cache.Cache().store_inference(
            b,
            selection.FINGERPRINT_MODEL,
            selection.FINGERPRINT_VERSION,
            {"fingerprint": {"aspect": 5}},
        )
        assert rank(True) == ([a, f, *ties, e, b], [[a, b]])
        assert extract.call_count == len(ratings) + 1


@pytest.mark.parametrize("grouped", [False, True])
def test_tied_shortlist_survives_earlier_duplicate_and_rename(album, grouped):
    from photo_score.triage.local import unique_photos

    def rank():
        photos = unique_photos(discover_images(album))
        scores = {r.image_id: 50 for r in photos}
        result = selection.rank_photos(
            photos, scores, cache.Cache(), group_similar=grouped
        )
        return [r.image_id for r in result.ordered], result.groups

    expected = rank()
    (album / "a.png").rename(album / "z.png")
    (album / "0.png").write_bytes((album / "flat-1.png").read_bytes())
    assert rank() == expected


def test_cli_minimum_one_never_claims_the_goal_on_a_tiny_folder(tmp_path):
    album = tmp_path / "one"
    album.mkdir()
    Image.new("RGB", (30, 30)).save(album / "one.png")
    records = discover_images(album)
    cache.Cache().save_keepers(collection_id(records), [records[0].image_id])
    result = _triage(album, tmp_path / "pick", "--check-blind")
    assert result.exit_code == 0, result.output
    assert "1/1 (100.0%)" in result.output and "infeasible" in result.output


def test_cli_invalid_references_and_paid_modes_fail_before_inference(album, tmp_path):
    output = tmp_path / "output"
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    (wrong / "a.png").write_bytes(b"different bytes with the same name")
    for options in (
        ["--check-blind"],
        ["--keepers", str(wrong)],
        ["--keepers", str(wrong), "--check-blind"],
        ["--backend", "cloud", "--check-blind"],
        ["--backend", "cloud", "--group-similar"],
        ["--backend", "cloud", "--keepers", str(wrong)],
    ):
        result = _triage(album, output, *options)
        assert result.exit_code != 0 and not output.exists()
    for top in ("0", "0%", "nan%", "101%"):
        assert _triage(album, output, top=top).exit_code != 0
    assert cache.Cache().get_stats()["total_entries"] == 0


def test_reference_cannot_enter_discovery_or_be_replaced_by_output(album, tmp_path):
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    link = keepers / "original.png"
    link.symlink_to(album / "flat-3.png")
    conflict = _triage(album, keepers, "--keepers", str(keepers), "--overwrite")
    assert conflict.exit_code != 0
    assert link.is_symlink() and link.resolve() == (album / "flat-3.png").resolve()

    nested = keepers.rename(album / "answers")
    output = tmp_path / "out"
    result = _triage(album, output, "--keepers", str(nested))
    assert result.exit_code != 0 and not output.exists()


def test_refresh_nested_output_cannot_select_its_own_links(album):
    output = album / "00-picked"  # Discovered before the originals on the next run.
    for _ in range(2):
        result = _triage(album, output, "--overwrite")
        assert result.exit_code == 0, result.output
        links = list(output.iterdir())
        assert len(links) == 2
        for link in links:
            assert (
                link.is_symlink()
                and link.resolve(strict=True).parent == album.resolve()
            )
    assert _triage(album, album, "--overwrite").exit_code != 0
