"""EXIF metadata extraction."""

import logging
from datetime import datetime
from pathlib import Path
from struct import error as StructError
from typing import Any

from PIL import Image
from PIL.ExifTags import GPSTAGS, IFD, TAGS, Base

logger = logging.getLogger(__name__)


def capture_time(image: Image.Image) -> datetime | None:
    """Read the camera's local capture clock without using file dates."""
    try:
        tags = image.getexif()
        raw = tags.get(Base.DateTimeOriginal) or tags.get_ifd(IFD.Exif).get(
            Base.DateTimeOriginal
        )
        if isinstance(raw, str):
            return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
    except (OSError, ValueError, TypeError, KeyError, StructError):
        return None
    return None


def _convert_to_degrees(value: tuple) -> float:
    """Convert GPS coordinates from EXIF format to decimal degrees."""
    d, m, s = value
    return float(d) + float(m) / 60.0 + float(s) / 3600.0


def _extract_gps_info(exif: dict[str, Any]) -> dict[str, Any] | None:
    """Extract GPS coordinates from EXIF data.

    Returns:
        Dictionary with 'latitude' and 'longitude' as floats, or None.
    """
    if "GPSInfo" not in exif:
        return None

    gps_info = exif["GPSInfo"]

    # Convert GPS tag IDs to names
    gps_data: dict[str, Any] = {}
    for tag_id, value in gps_info.items():
        tag_name = GPSTAGS.get(tag_id, str(tag_id))
        gps_data[tag_name] = value

    # Check for required fields
    if not all(
        k in gps_data
        for k in ["GPSLatitude", "GPSLongitude", "GPSLatitudeRef", "GPSLongitudeRef"]
    ):
        return None

    try:
        lat = _convert_to_degrees(gps_data["GPSLatitude"])
        lon = _convert_to_degrees(gps_data["GPSLongitude"])

        # Apply hemisphere reference
        if gps_data["GPSLatitudeRef"] == "S":
            lat = -lat
        if gps_data["GPSLongitudeRef"] == "W":
            lon = -lon

        return {"latitude": lat, "longitude": lon}
    except (TypeError, ValueError, ZeroDivisionError) as e:
        logger.debug(f"Failed to parse GPS coordinates: {e}")
        return None


def extract_exif(file_path: Path) -> dict[str, Any] | None:
    """Extract basic EXIF metadata from an image file.

    Args:
        file_path: Path to the image file.

    Returns:
        Dictionary with extracted metadata, or None if extraction fails.
        Keys: timestamp, camera_make, camera_model, lens_model, latitude, longitude
    """
    try:
        with Image.open(file_path) as img:
            exif_data = img.getexif()
            if not exif_data:
                return None

            # Cameras store capture time, lens and GPS in subdirectories.
            # Reading the pointer itself returns an integer offset.
            tags = {**exif_data, **exif_data.get_ifd(IFD.Exif)}
            exif = {TAGS.get(key, str(key)): value for key, value in tags.items()}
            exif["GPSInfo"] = exif_data.get_ifd(IFD.GPSInfo)

            result: dict[str, Any] = {}

            # Timestamp
            if "DateTimeOriginal" in exif:
                try:
                    result["timestamp"] = datetime.strptime(
                        exif["DateTimeOriginal"], "%Y:%m:%d %H:%M:%S"
                    )
                except (TypeError, ValueError):
                    pass

            # Camera info
            if "Make" in exif:
                result["camera_make"] = str(exif["Make"]).strip()
            if "Model" in exif:
                result["camera_model"] = str(exif["Model"]).strip()

            # Lens info
            if "LensModel" in exif:
                result["lens_model"] = str(exif["LensModel"]).strip()

            # GPS coordinates
            gps = _extract_gps_info(exif)
            if gps:
                result["latitude"] = gps["latitude"]
                result["longitude"] = gps["longitude"]

            return result if result else None

    except Exception as e:
        logger.debug(f"Failed to extract EXIF from {file_path}: {e}")
        return None
