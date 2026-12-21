"""Make a separate offline travel test with all twelve new contributors."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import (
    coverage_audit,
    editor,
    expansion_albums,
    joint_audit,
    replay_folders,
    repeatability,
)


def orders(keys: set[str]) -> dict[str, dict[str, list[int]]]:
    both = joint_audit._read("orders")
    controls = joint_audit._read("controls")
    other = coverage_audit.METHODS.keys() - {joint_audit.BASELINE}
    if (
        controls.keys() != keys
        or both.keys() != keys
        or any(row.keys() != other for row in controls.values())
    ):
        raise ValueError("Expected the same trips and three additional rankings.")
    joint_audit.compare(both, joint_audit.answers(keys))
    result = {}
    for k in sorted(keys):
        for method, row in (both[k]["orders"] | controls[k]).items():
            repeatability._check(row, 100)
            result.setdefault(method, {})[k] = row
    return result


def write(root: Path, dest: Path) -> None:
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    trips = joint_audit.manifest()
    photos = editor.load_trips(expansion_albums.folders(root, trips))
    if any(
        dest.resolve().is_relative_to(row[0].file_path.parent.resolve())
        for row in photos.values()
    ):
        raise ValueError("Keep the test outside the input albums.")
    references = joint_audit.references(set(trips))
    ids = {k: sorted(p.image_id for p in group) for k, group in photos.items()}
    ranked = {
        m: {k: [ids[k][i - 1] for i in order] for k, order in rows.items()}
        for m, rows in orders(set(trips)).items()
    }
    methods = coverage_audit.METHODS | {joint_audit.CANDIDATE: "apple-five"}
    credits = [
        "Photo Scorer travel test · Trips 84–95",
        "Unaltered photo files with new filenames. Each edit holds copies of its ten picks.",
        "The credits cover all four folders. License names follow YFCC14M metadata.",
        "https://huggingface.co/datasets/ARKseal/YFCC14M_subset_webdataset",
        "",
    ]
    for key, row in trips.items():
        credits.append(f"Trip-{int(key[1:])}  {row['credit']}  {row['license']}")
    dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as stage:
        batch = Path(stage) / "batch"
        replay_folders.write(
            batch,
            {"trips_84_to_95": list(trips)},
            photos,
            *references,
            ranked,
            methods=methods,
        )
        (batch / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
        batch.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=expansion_albums.EXPANSION)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--download-from",
        type=Path,
        help="Pinned YFCC14M Parquet metadata for missing photos.",
    )
    args = parser.parse_args()
    if args.download_from:
        expansion_albums.prepare_albums(
            args.root, joint_audit.manifest(), args.download_from
        )
    write(args.root, args.out)
