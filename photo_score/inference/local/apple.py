"""On-device aesthetics and scene features from Vision on macOS 15+."""

import math
import platform
from base64 import b64encode
from calendar import timegm
from functools import cache
from importlib.util import find_spec
from pathlib import Path
from struct import Struct

from PIL import Image
from pydantic import Base64Bytes, BaseModel, Field, field_validator

from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.ingestion.metadata import capture_time

MODEL = "apple/vision-aesthetics"
SCENE_MODEL = "apple/vision-scene-v2"
FEATURE_PRINT = Struct("<768f")  # VNGenerateImageFeaturePrintRequest revision 2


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


class Scene(BaseModel, frozen=True):
    """Cache only the feature print, people confidence and camera clock."""

    embedding: Base64Bytes
    people: float = Field(ge=0, le=1)
    second: int | None

    @field_validator("embedding")
    @classmethod
    def validate_print(cls, value: bytes) -> bytes:
        if len(value) != FEATURE_PRINT.size:
            raise ValueError("Unexpected feature print size.")
        norm = math.hypot(*FEATURE_PRINT.unpack(value))
        if not math.isfinite(norm) or not norm:
            raise ValueError("Invalid feature print.")
        return value

    def vector(self) -> tuple[float, ...]:
        values = FEATURE_PRINT.unpack(self.embedding)
        norm = math.hypot(*values)
        return tuple(v / norm for v in values)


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


def _require_vision() -> None:
    if not available():
        raise ModelNotAvailableError(
            "Apple Vision requires macOS 15 or later and the Vision bindings. "
            "Choose Curator or local estimates on this system."
        )


def assess(path: Path) -> VisionRating:
    _require_vision()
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


def scene(path: Path) -> Scene:
    """Describe a photo without identifying anyone or storing subject labels."""
    _require_vision()
    import objc
    import Vision
    from Foundation import NSURL

    try:
        with objc.autorelease_pool():
            features = Vision.VNGenerateImageFeaturePrintRequest.alloc().init()
            features.setRevision_(2)
            features.setImageCropAndScaleOption_(
                Vision.VNImageCropAndScaleOptionScaleFill
            )
            classes = Vision.VNClassifyImageRequest.alloc().init()
            classes.setRevision_(2)
            humans = Vision.VNDetectHumanRectanglesRequest.alloc().init()
            humans.setRevision_(2)
            humans.setUpperBodyOnly_(False)
            handler = (
                Vision.VNImageRequestHandler.alloc().initWithURL_orientation_options_(
                    NSURL.fileURLWithPath_(str(path)), _orientation(path), {}
                )
            )
            ok, _ = handler.performRequests_error_([features, classes, humans], None)
            if not ok or not features.results():
                raise InvalidReview("Vision could not compare this scene.")
            # Weak background labels are common even in empty scenes. Use
            # only a prominent class or a localized person, then discard boxes.
            prominent = next(
                (
                    float(r.confidence())
                    for r in (classes.results() or [])[:5]
                    if r.identifier() == "people"
                ),
                0.0,
            )
            detected = max(
                (float(r.confidence()) for r in humans.results() or []), default=0.0
            )
            with Image.open(path) as image:
                taken = capture_time(image)
            return Scene(
                embedding=b64encode(bytes(features.results()[0].data())),
                people=max(prominent, detected),
                second=timegm(taken.utctimetuple()) if taken else None,
            )
    except (OSError, ValueError, Image.DecompressionBombError, objc.error) as exc:
        raise InvalidReview("Vision could not read this scene.") from exc
