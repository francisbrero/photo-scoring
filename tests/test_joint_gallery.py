"""The offline review must keep each frozen edit and exact photo ID intact."""

import json
import re
from types import SimpleNamespace

import pytest

from evals.selection import joint_gallery as gallery

A, B = gallery.joint_audit.METHODS


@pytest.fixture
def study(monkeypatch):
    trips = {
        f"z{i:03}": {
            "credit": f"https://www.flickr.com/photos/{i}@N00/",
            "license": "CC BY-SA" if i % 2 else "CC BY",
            "collection": f"collection-{i}",
        }
        for i in range(84, 96)
    }
    cells = list(range(1, 101))
    before = cells.copy()
    before[0], before[10] = before[10], before[0]
    data = {
        "edits": {key: {"primary": cells[:10]} for key in trips},
        "repeats": {
            key: {"same": cells[10:40], "shuffled": cells[90:] + cells[:20]}
            for key in trips
        },
        "orders": {
            key: {"orders": {A: before, B: cells}, "pairs": {A: [], B: []}}
            for key in trips
        },
    }

    def sources(folders):
        assert folders.keys() == trips.keys()
        return {
            key: [
                SimpleNamespace(
                    image_id=f"digest-{key}-{i:03}", token=f"{key}-pic-{i:03}"
                )
                for i in reversed(cells)
            ]
            for key in folders
        }

    def preview(frame, size):
        assert 480 <= size <= 580
        return frame.token

    monkeypatch.setattr(gallery.joint_audit, "manifest", lambda: trips)
    monkeypatch.setattr(gallery.joint_audit, "_read", data.__getitem__)
    monkeypatch.setattr(gallery.editor, "load_trips", sources)
    monkeypatch.setattr(gallery.editor_gallery, "_preview", preview)
    return trips, data


def test_separate_votes_and_only_the_frozen_tens(study):
    trips, data = study
    report = gallery._study(trips)
    for trip in report["trips"]:
        key = trip["id"]
        assert trip["orders"] == data["orders"][key]["orders"]
        assert trip["edits"]["primary"] == data["edits"][key]["primary"]
        for editor in ("same", "shuffled"):
            assert trip["edits"][editor] == data["repeats"][key][editor][:10]
    # The first exchange helps the original, hurts the second and leaves the
    # third unchanged, even though its twenty later alternatives would match.
    totals = report["totals"]
    for method, counts in [(A, (48, 108, 12)), (B, (60, 120, 0))]:
        votes = totals[method]
        assert votes["primary"]["five_best_in_five"] == counts[0]
        assert votes["primary"]["hits_in_ten"] == counts[1]
        assert votes["primary"]["hits"] == 120
        assert votes["primary"]["passed"] == 12
        assert votes["same"]["five_best_in_five"] == counts[2]
        assert votes["same"]["hits_in_ten"] == counts[2]
        assert votes["shuffled"]["hits"] == 0


def test_self_contained_preview_order_and_credits(study, tmp_path):
    trips, _ = study
    dest = tmp_path / "offline" / "audit.html"
    gallery.generate(tmp_path, dest)
    html = dest.read_text(encoding="utf-8")
    assert (
        "__DATA__" not in html and "digest-" not in html and str(tmp_path) not in html
    )
    assert "default-src 'none'" in html and "img-src data:" in html
    blocks = dict(
        re.findall(r'<script type="application/json" id="(.*?)">(.*?)</script>', html)
    )
    report = json.loads(blocks.pop("study"))
    assert len(report["trips"]) == len(blocks) == 12
    assert html.count("-pic-") == 1200
    for i, trip in enumerate(report["trips"]):
        key = trip["id"]
        assert trip["credit"] == trips[key]["credit"]
        assert trip["license"] == trips[key]["license"]
        assert json.loads(blocks[f"previews-{i}"]) == [
            f"{key}-pic-{j:03}" for j in range(1, 101)
        ]
    with pytest.raises(FileExistsError):
        gallery.generate(tmp_path, dest)
    assert dest.read_text(encoding="utf-8") == html


def test_partial_or_unsafe_source_metadata_fails_before_embedding(study):
    trips, _ = study
    with pytest.raises(ValueError, match="complete"):
        gallery._study({"z084": trips["z084"]})
    trips["z084"]["credit"] = "javascript:alert(0)"
    with pytest.raises(ValueError, match="Flickr"):
        gallery._study(trips)


def test_failed_preview_never_publishes_a_partial_file(study, monkeypatch, tmp_path):
    def interrupted(frame, size):
        if frame.token == "z085-pic-002":
            raise OSError("Preview interrupted")
        return frame.token

    monkeypatch.setattr(gallery.editor_gallery, "_preview", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        gallery.generate(tmp_path, tmp_path / "partial.html")
    assert not list(tmp_path.iterdir())


def test_invalid_destination_is_rejected_before_loading_any_photos(tmp_path):
    linked = tmp_path / "link.html"
    linked.symlink_to(tmp_path / "missing.html")
    for dest in (linked, tmp_path / "review.txt"):
        with pytest.raises(ValueError, match="HTML"):
            gallery.generate(tmp_path, dest)
    assert not linked.exists()
