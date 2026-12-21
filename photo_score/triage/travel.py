"""Open an offline travel test with an independent edit and one budget per trip."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import EditAgreement
from photo_score.triage.local import folder_sets
from photo_score.triage.reference import (
    check_separate_folders,
    collection_digest,
    folder_keepers,
    validate_keepers,
)

Edit = Literal["primary", "same", "shuffled", "all"]
EDIT_FOLDERS = {
    "primary": "AI picks",
    "same": "Second edit",
    "shuffled": "Shuffled edit",
}


def sample_directory() -> Path:
    """The example is optional and installed independently of the application."""
    return Path.home() / ".photo_score" / "examples" / "travel-15"


def directories(root: Path, edit: str) -> tuple[Path, Path]:
    """Resolve only the two named children. Never scan all edits as input photos."""
    if edit == "all":
        edit = "primary"
    if edit not in EDIT_FOLDERS:
        raise ValueError(
            "Choose primary, same or shuffled for one travel edit, or all to compare the three."
        )
    photos = root / "Photos"
    picks = root / EDIT_FOLDERS[edit]
    if not photos.is_dir() or not picks.is_dir():
        raise ValueError(
            f"Choose a travel test folder containing Photos and {picks.name}."
        )
    if photos.is_symlink() or picks.is_symlink():
        raise ValueError("Use original travel test folders instead of links.")
    check_separate_folders(photos, picks)
    return photos, picks


def validate_trips(
    records: list[ImageRecord], keepers: list[str], *, strongest: set[str] | None = None
) -> int:
    """Verify every trip separately, including the distribution of the ten picks."""
    selected = set(validate_keepers(records, keepers))
    trips = folder_sets(records)
    if not 1 <= len(trips) <= 20:
        raise ValueError("Choose one batch of up to 20 travel tests.")
    for name, photos in trips.items():
        ids = {photo.image_id for photo in photos}
        if len(ids) != 100 or len(ids & selected) != 10:
            raise ValueError(
                f"Expected 100 distinct photos and 10 matching picks in {name}. "
                "For a different collection size use a regular keeper folder."
            )
        if strongest is not None and len(ids & selected & strongest) != 5:
            raise ValueError(f"Expected five strongest picks in {name}.")
    return len(trips)


@dataclass(frozen=True)
class OtherEdits:
    """Two independent comparisons. The first edit still determines the verdict."""

    second: frozenset[str]
    shuffled: frozenset[str]

    @classmethod
    def load(
        cls, photos: Path, primary: Path, records: list[ImageRecord]
    ) -> "OtherEdits":
        root = photos.parent
        if (photos, primary) != directories(root, "primary"):
            raise ValueError("Use Photos and AI picks from the same travel test.")

        def choices(edit: str) -> frozenset[str]:
            _, folder = directories(root, edit)
            picks = folder_keepers(records, folder)
            validate_trips(records, picks)
            return frozenset(picks)

        return cls(choices("same"), choices("shuffled"))

    @property
    def identity(self) -> str:
        """Bind both sets and their roles between preview and ranking."""
        return f"{collection_digest(self.second)}:{collection_digest(self.shuffled)}"

    def compare(self, first: set[str], shown: set[str]) -> EditAgreement:
        """Intersect with the primary edit of this trip before reporting shared IDs."""
        unanimous = first & self.second & self.shuffled
        return EditAgreement(
            second_hits=len(shown & self.second),
            shuffled_hits=len(shown & self.shuffled),
            unanimous_ids=sorted(unanimous),
            unanimous_hits=len(shown & unanimous),
        )
