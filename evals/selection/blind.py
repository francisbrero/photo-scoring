"""Compatibility entry point for the packaged photo-score blind commands."""

from photo_score.cli import blind_app as main
from photo_score.triage.blind import prepare, seal

__all__ = ["main", "prepare", "seal"]

if __name__ == "__main__":
    main()
