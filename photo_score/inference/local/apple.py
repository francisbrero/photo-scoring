"""On-device aesthetic ratings from the system Vision framework on macOS 15+."""

import platform
from functools import cache
from importlib.util import find_spec
from pathlib import Path

from PIL import Image
from pydantic import BaseModel, Field

from photo_score.inference.errors import InvalidReview, ModelNotAvailableError

MODEL = "apple/vision-aesthetics"


@cache
def available() -> bool:
    version = platform.mac_ver()[0]
    return bool(version and int(version.split(".")[0]) >= 15 and find_spec("Vision"))


@cache
def revision() -> str:
    # Apple's model is supplied by the OS. Different runtimes, including
    # translated Intel processes, can return different scores for the same file.
    return f"vision-v1b-{platform.mac_ver()[0]}-{platform.machine()}"


class VisionRating(BaseModel):
    score: float = Field(ge=0, le=1)
    utility: bool


def _orientation(path: Path) -> int:
    with Image.open(path) as image:
        orientation = image.getexif().get(274, 1)
        if image.format == "HEIF":
            # pillow-heif normalizes EXIF after transforming its own pixels.
            # Vision decodes the original URL, including HEIF container rotation.
            import Quartz
            from Foundation import NSURL

            source = Quartz.CGImageSourceCreateWithURL(
                NSURL.fileURLWithPath_(str(path)), None
            )
            properties = (
                Quartz.CGImageSourceCopyPropertiesAtIndex(source, 0, None)
                if source
                else None
            )
            fallback = image.info.get("original_orientation") or orientation
            orientation = (properties or {}).get(
                Quartz.kCGImagePropertyOrientation, fallback
            )
    return int(orientation) if orientation in range(1, 9) else 1


def assess(path: Path) -> VisionRating:
    if not available():
        raise ModelNotAvailableError(
            "Apple Vision requires macOS 15 or later and the Vision bindings. "
            "Choose Curator or local estimates on this system."
        )

    import objc
    import Vision
    from Foundation import NSURL

    try:
        with objc.autorelease_pool():
            orientation = _orientation(path)
            request = Vision.VNCalculateImageAestheticsScoresRequest.alloc().init()
            request.setRevision_(1)
            handler = (
                Vision.VNImageRequestHandler.alloc().initWithURL_orientation_options_(
                    NSURL.fileURLWithPath_(str(path)), orientation, {}
                )
            )
            ok, _ = handler.performRequests_error_([request], None)
            if not ok or not request.results():
                raise InvalidReview("Vision could not evaluate this photo.")
            result = request.results()[0]
            return VisionRating(
                score=(float(result.overallScore()) + 1) / 2,
                utility=bool(result.isUtility()),
            )
    except (OSError, ValueError, Image.DecompressionBombError, objc.error) as exc:
        raise InvalidReview("Vision could not read this photo.") from exc
