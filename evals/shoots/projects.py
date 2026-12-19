"""Reconstruct unmarked published projects separately from photographer choices."""

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path

from evals.selection.assets import digest
from evals.selection.ranking import opaque_photos
from photo_score.storage.models import ImageRecord

from .prepare import extract_sheets, verified


@dataclass(frozen=True)
class Study:
    """Keep distinct, pinned candidate sets and answer keys for each trial."""

    prefix: str
    sheets: str
    picks: str | None = None

    def file(self, suffix: str) -> Path:
        return Path(__file__).with_name(f"{self.prefix}-{suffix}")

    def projects(self) -> dict:
        return json.loads(verified(self.file("sheets.json"), self.sheets))

    def prepare(self, root: Path, *, offline: bool) -> dict[str, dict[str, str]]:
        projects = self.projects()
        pages = [page for group in projects.values() for page in group["sources"]]
        groups = {k: (v["collection"], v["count"]) for k, v in projects.items()}
        return extract_sheets(root, pages, groups, offline=offline)

    def inputs(self, root: Path) -> dict[str, list[ImageRecord]]:
        return {
            name: opaque_photos(root / name, group["collection"], group["count"])
            for name, group in self.projects().items()
        }

    def references(self, captions: dict[str, dict[str, str]]) -> dict[str, list[str]]:
        if self.picks is None:
            raise ValueError("This trial has no published answer key yet.")
        data = verified(self.file("picks.tsv"), self.picks).decode().splitlines()
        labels = {name: [] for name in captions}
        for row in csv.DictReader(data, delimiter="\t"):
            name = row["project"]
            labels[name].append(captions[name][row["id"]])
        return labels


FIRST = Study(
    "assignment",
    "97823a7cbb59fa3aaa1f746e0b15d1fbbb44c328cac921288f5cd80d062c41dd",
    "60850c40b27c28025fe200be0f05e8925431613cf1178486491c6589674ac923",
)
CONFIRMATION = Study(
    "confirmation",
    "0fffb8ad5a748e3f8b55fc095a7344e4688df425f24631a30833bf4d2c282a26",
    "6fe6897ba6bfdee57569e43d0475aa965bcb778fe245a57098c8ca154a83f117",
)

NEIGHBORS = Study(
    "neighbors",
    "7d4911d7b01192e5e12df3b16b8c7fca02e246a44b96900f827eb2f908b1e5de",
    "01488908a78668cf1c55f2bbad3e24e5cbc9703adb4c92a92f3d2f70adee595f",
)

LATER = Study(
    "later",
    "3df3b70f54261a56adbde00a8c202003102777607420fb394c390fb50774b568",
    "7066629504f2510a4d91b6a63c957028153f6c9fe86e6ef92e23b8e3e9925abc",
)

PROFILE = Study(
    "profile",
    "784d49f3e600de79f502f1295b80015749b53845c75d107fef6e2c610663c9ce",
)

DENSE = Study(
    "dense",
    "a9fc820eb7d700edf5c2ba4c4082c8950aaea04492b957d2c8e77d84eea23293",
    "b3a7bc6e81d1396b7dd47d34cc0979f0f915a0423e370c6bccf778ceac14c219",
)

SHEET_STUDIES = {
    "assignments": FIRST,
    "confirmation": CONFIRMATION,
    "neighbors": NEIGHBORS,
    "later": LATER,
    "dense": DENSE,
    "profile": PROFILE,
}


def commitment(orders: dict) -> str:
    """Publish one commitment per project without storing individual ranks."""
    return digest(json.dumps(orders, sort_keys=True, separators=(",", ":")).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--study", choices=tuple(SHEET_STUDIES), required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    captions = SHEET_STUDIES[args.study].prepare(args.root, offline=args.offline)
    print({name: len(ids) for name, ids in captions.items()})
