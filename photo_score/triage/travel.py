"""Open an offline travel test with an independent edit and one budget per trip."""

from pathlib import Path
from typing import Literal

from photo_score.storage.models import ImageRecord
from photo_score.triage.local import folder_sets
from photo_score.triage.reference import check_separate_folders, validate_keepers

Edit = Literal["primary", "same", "shuffled"]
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
    if edit not in EDIT_FOLDERS:
        raise ValueError("Choose a travel edit of primary, same or shuffled.")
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
