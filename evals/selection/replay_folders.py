"""Make private test folders that the desktop app and CLI can open directly."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.storage.models import ImageRecord
from photo_score.triage.reference import write_strongest
from photo_score.triage.travel import EDIT_FOLDERS

from . import contender_audit, editor, repeatability, visual_audit

# Each group fits one desktop run. The two early city names are reserved for the
# original test, and the six audit trips follow in their original display order.
GROUPS = {
    "trips_33_to_45": "Trips 33-45",
    "trips_17_to_32": "Trips 17-32",
    "trips_1_to_16": "Trips 01-16",
    "first_eight": "Original eight",
}
OPENING = {"trips_46_to_57": "Trips 46-57", "trips_58_to_68": "Trips 58-68"}
COVERAGE = {"trips_69_to_83": "Trips 69-83"}
JOINT = {"trips_84_to_95": "Trips 84-95"}
ANSWERS = EDIT_FOLDERS
METHODS = {
    visual_audit.CANDIDATE: "apple-siglip-qwen",
    contender_audit.CANDIDATE: "apple-siglip",
    visual_audit.CONTROL: "apple",
}


def copy_album(
    folder: Path,
    label: str,
    photos: list[ImageRecord],
    picks: dict[str, list[int]],
) -> dict[str, list[str]]:
    """Never use symlinks or hard links between the input, answers and sources."""
    images = sorted(photos, key=lambda p: p.image_id)
    ids = [p.image_id for p in images]
    if picks.keys() != ANSWERS.keys():
        raise ValueError("Each replay needs three independent edits.")
    chosen = {
        ANSWERS[name]: editor.reference(ids, cells) for name, cells in picks.items()
    }
    for name in ("Photos", *chosen):
        (folder / name / label).mkdir(mode=0o700, parents=True)
    for i, photo in enumerate(images, 1):
        content = photo.file_path.read_bytes()
        if hashlib.sha256(content).hexdigest() != photo.image_id:
            raise ValueError("A source photo changed before copying.")
        filename = f"{label}-{i:03}.jpg"
        for name in ("Photos", *chosen):
            if name == "Photos" or photo.image_id in chosen[name]:
                with (folder / name / label / filename).open("xb") as file:
                    file.write(content)
    return chosen


def save_openings(
    folder: Path,
    photos: list[ImageRecord],
    edits: list[dict[str, list[str]]],
) -> None:
    """Keep the original first five per trip even when copies sort differently."""
    for name in ANSWERS.values():
        keepers = [key for row in edits for key in row[name]]
        opening = [key for row in edits for key in row[name][:5]]
        write_strongest(folder / name, photos, keepers, opening)


def write(
    output: Path,
    groups: dict,
    photos: dict[str, list[ImageRecord]],
    edits: dict,
    repeats: dict,
    rankings: dict,
    *,
    methods: dict[str, str] | None = None,
) -> None:
    """Publish a complete replay only after validating every input and reference."""
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a new folder for the private replay.")
    # The first option should reproduce the newest study, as in the gallery.
    labels = JOINT | COVERAGE | OPENING | GROUPS
    modes = METHODS if methods is None else methods
    if set(modes.values()) not in (
        set(METHODS.values()),
        set(METHODS.values()) | {"apple-scenes"},
        set(METHODS.values()) | {"apple-scenes", "apple-five"},
    ) or len(modes) != len(set(modes.values())):
        raise ValueError(
            "Expected the three original methods and optional scene rankings."
        )
    if not groups or not groups.keys() <= labels.keys() | {"all"}:
        raise ValueError("Expected known travel tests.")
    folders = {k: v for k, v in labels.items() if groups.get(k)}
    if any(len(groups[k]) > 20 for k in folders):
        raise ValueError("Each desktop batch must fit the 2,000-photo limit.")
    keys = [key for group in folders for key in groups[group]]
    if (
        not keys
        or len(keys) != len(photos)
        or set(keys) != photos.keys()
        or set(keys) != edits.keys()
        or set(keys) != repeats.keys()
    ):
        raise ValueError("Each trip needs one group and all its edits.")
    ids = {key: [p.image_id for p in photos[key]] for key in keys}
    if len({ident for row in ids.values() for ident in row}) != 100 * len(keys):
        raise ValueError("Every trip must contain 100 distinct, unused photos.")
    target = output.resolve()
    if any(
        target.is_relative_to(row[0].file_path.parent.resolve())
        for row in photos.values()
        if row
    ):
        raise ValueError("Choose a replay folder outside the source albums.")
    scores = {
        mode: repeatability.app_comparison(ids, rankings[method], edits, repeats)
        for method, mode in modes.items()
    }
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        root = Path(stage) / "replay"
        root.mkdir(mode=0o700)
        index = {}
        for group, folder in folders.items():
            albums = {}
            answers = []
            for i, key in enumerate(groups[group], 1):
                label = (
                    f"Original-{i:02}"
                    if group == "first_eight"
                    else f"Trip-{int(key[1:]):02}"
                )
                picks = edits[key] | {
                    name: cells[:10] for name, cells in repeats[key].items()
                }
                answers.append(copy_album(root / folder, label, photos[key], picks))
                albums[label] = {
                    mode: {
                        name: results[edit]["trips"][key]["hits"]
                        for edit, name in ANSWERS.items()
                    }
                    for mode, results in scores.items()
                }
            batch = [photo for key in groups[group] for photo in photos[key]]
            save_openings(root / folder, batch, answers)
            index[folder] = albums
        page = Path(__file__).with_name("replay_folders.html").read_text("utf-8")
        data = json.dumps(index, ensure_ascii=True).replace("<", "\\u003c")
        (root / "START.html").write_text(page.replace("__RESULTS__", data), "utf-8")
        root.rename(output)
