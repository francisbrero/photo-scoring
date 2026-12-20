"""Audit which stories appeared in the shortlist when the exact frame did not."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from .repeatability import _check, development_edits

ORDERS = Path(__file__).with_name("validation-orders.json")
DECISIONS = Path(__file__).with_name("gap-judgments.json")


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"missed-scene-v1/{text}".encode("ascii")).digest()


def missed(orders: dict, edits: dict) -> dict[str, list[int]]:
    if orders.keys() != edits.keys():
        raise ValueError("Expected one ranking for each development trip.")
    result = {}
    for key, order in orders.items():
        _check(order, 100)
        picked = set().union(*edits[key].values())
        absent = picked.difference(order[:30])
        if absent:
            result[key] = sorted(absent)
    return result


def assignments(orders: dict, absent: dict) -> list[list[tuple]]:
    """One page per trip with a miss. Repeats use a new placement and editor."""
    groups = [[], [], []]
    keys = sorted(absent, key=lambda k: _digest(f"trip/{k}"))
    for i, key in enumerate(keys):
        for repeat in range(2 if i < 18 else 1):
            n = (i + repeat) % 3

            def shuffle(frame, prefix=f"{n}/{key}/"):
                return _digest(f"{prefix}{frame}")

            suggestions = sorted(orders[key][:30], key=shuffle)
            questions = sorted(absent[key], key=shuffle)
            groups[n].append((key, repeat, suggestions, questions))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}"))
    return groups


def validate(data: dict, orders: dict, absent: dict) -> None:
    """A positive judgment must point to a real suggestion on the same trip."""
    if data.keys() != absent.keys():
        raise ValueError("Expected all and only the trips with missed frames.")
    double = set(sorted(absent, key=lambda k: _digest(f"trip/{k}"))[:18])
    for key, frames in absent.items():
        rows = data[key]
        if len(rows) != len(frames):
            raise ValueError(f"Wrong count of missed photos for {key}.")
        for frame, row in zip(frames, rows, strict=True):
            if (
                len(row) != (5 if key in double else 3)
                or any(type(v) is not int for v in row)
                or row[0] != frame
            ):
                raise ValueError(f"Incorrect frame or number of judgments for {key}.")
            for grade, other in zip(row[1::2], row[2::2], strict=True):
                if grade == 0 and other == 0:
                    continue
                if grade not in (1, 2) or other not in orders[key][:30]:
                    raise ValueError(f"Invalid grade or match for {key}.")


def report(data: dict, edits: dict) -> dict:
    """A seen story and a near substitute both remain exact misses."""
    unique = [0] * 3
    table = [[0] * 3 for _ in range(3)]
    refs = {label: [0] * 3 for label in ("primary", "repeat")}
    strongest = [0] * 3
    for key, rows in data.items():
        for frame, grade, _, *extra in rows:
            unique[grade] += 1
            if extra:
                table[grade][extra[0]] += 1
            for label, picks in edits[key].items():
                refs[label][grade] += frame in picks
                strongest[grade] += frame in picks[:5]
    missing = [
        sum(row[1] == 0 and row[0] in picks for row in data.get(key, ()))
        for key, pair in edits.items()
        for picks in pair.values()
    ]
    return {
        "trips_with_misses": len(data),
        "distinct_misses": unique,
        "misses_by_edit": refs,
        "missed_selections": [sum(pair) for pair in zip(*refs.values(), strict=True)],
        "missed_strongest": strongest,
        "repeat_table": table,
        "double_reviewed": sum(map(sum, table)),
        "same_grade": sum(table[i][i] for i in range(3)),
        "agree_on_presence": table[0][0] + sum(sum(row[1:]) for row in table[1:]),
        "edits_missing_multiple_stories": sum(n > 1 for n in missing),
        "needed_beyond_substitutions": sum(max(0, n - 1) for n in missing),
    }


def gallery(destination: Path, data: dict, orders: dict, edits: dict) -> None:
    """Include just the missed frames and the 30 suggestions from each trip."""
    from . import editor, editor_albums, expansion_albums
    from .editor_gallery import _preview

    if destination.suffix.lower() != ".html" or destination.is_symlink():
        raise ValueError("Choose a new HTML file for this local review.")
    if destination.exists():
        raise FileExistsError(destination)
    paths = editor_albums.folders() | expansion_albums.folders(
        expansion_albums.EXPANSION, expansion_albums.manifest()
    )
    albums = {}
    items = []
    for key, images in editor.load_trips(paths).items():
        if key not in data:
            continue
        frames = sorted(images, key=lambda p: p.image_id)
        order = orders[key]
        nearby = {row[2] for row in data[key]}
        albums[key] = [
            _preview(frames[i - 1], 500 if i in nearby else 300) for i in order[:30]
        ]
        for frame, grade, other, *extra in data[key]:
            positions = [
                picks.index(frame) + 1 if frame in picks else 0
                for picks in (edits[key]["primary"], edits[key]["repeat"])
            ]
            items.append(
                dict(
                    trip=key,
                    image=_preview(frames[frame - 1], 560),
                    rank=order.index(frame) + 1,
                    grade=grade,
                    other=order.index(other) + 1 if other else 0,
                    second=extra[0] if extra else None,
                    positions=positions,
                )
            )
    if albums.keys() != data.keys():
        raise ValueError("Missing development albums.")
    template = Path(__file__).with_name("gaps.html").read_text(encoding="utf-8")
    payload = json.dumps({"items": items, "albums": albums}).replace("<", r"\u003c")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(
        destination,
        "x",
        encoding="utf-8",
        opener=lambda p, flags: os.open(p, flags, 0o600),
    ) as f:
        f.write(template.replace("__DATA__", payload))


def run(path: Path = DECISIONS, destination: Path | None = None) -> dict:
    edits = development_edits()
    orders = json.loads(ORDERS.read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8"))
    validate(data, orders, missed(orders, edits))
    if destination:
        gallery(destination, data, orders, edits)
    return report(data, edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gallery", type=Path, help="New HTML file with local previews."
    )
    args = parser.parse_args()
    print(json.dumps(run(destination=args.gallery), indent=2))
