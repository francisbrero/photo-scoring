"""Build a local, offline comparison of the twelve frozen travel edits."""

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import editor, editor_gallery, expansion_albums, joint_audit


def _study(trips: dict) -> dict:
    """Keep the original one-based photo numbers and each independent edit."""
    if len(trips) != 12:
        raise ValueError("Expected the complete twelve-trip test.")
    edits = joint_audit.answers(set(trips))
    records = joint_audit._read("orders")
    scores = joint_audit.compare(records, edits)["scores"]
    albums = []
    for key, trip in trips.items():
        if not re.fullmatch(
            r"https://www\.flickr\.com/photos/[0-9]+@N[0-9]+/", trip["credit"]
        ):
            raise ValueError("Expected a Flickr contributor link.")
        albums.append(
            {
                "id": key,
                "credit": trip["credit"],
                "license": trip["license"],
                "edits": edits[key],
                "orders": records[key]["orders"],
            }
        )
    return {
        "methods": joint_audit.METHODS,
        "totals": {
            method: {key: row["total"] for key, row in results.items()}
            for method, results in scores.items()
        },
        "trips": albums,
    }


def generate(root: Path, dest: Path) -> None:
    """Verify local sources and publish only after every preview succeeds."""
    if dest.suffix.lower() != ".html" or dest.is_symlink():
        raise ValueError("Choose a new HTML file for the local photo review.")
    if dest.exists():
        raise FileExistsError(dest)
    trips = joint_audit.manifest()
    study = _study(trips)
    photos = editor.load_trips(expansion_albums.folders(root, trips))
    template = (
        Path(__file__).with_name("joint-gallery.html").read_text(encoding="utf-8")
    )
    before, after = template.split("__DATA__")
    dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with NamedTemporaryFile("w", dir=dest.parent, encoding="utf-8") as file:
        file.write(before)
        file.write('<script type="application/json" id="study">')
        file.write(json.dumps(study, separators=(",", ":")).replace("<", r"\u003c"))
        file.write("</script>\n")
        # Stream one image at a time. The browser only parses the active trip.
        for i, trip in enumerate(study["trips"]):
            frames = sorted(photos[trip["id"]], key=lambda p: p.image_id)
            file.write(f'<script type="application/json" id="previews-{i}">[')
            for j, frame in enumerate(frames):
                if j:
                    file.write(",")
                file.write(json.dumps(editor_gallery._preview(frame, 580)))
            file.write("]</script>\n")
        file.write(after)
        file.flush()
        dest.hardlink_to(file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=expansion_albums.EXPANSION)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    generate(args.root, args.out)
