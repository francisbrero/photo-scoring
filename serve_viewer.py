#!/usr/bin/env python3
"""Simple server to view photo scores with images (converts HEIC to JPEG)."""

import http.server
import json
import logging
import math
import re
import webbrowser
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from PIL import Image, ImageOps

from photo_score.ingestion.discover import DEFAULT_EXTENSIONS
from photo_score.storage.models import NormalizedAttributes

logger = logging.getLogger(__name__)

# Register HEIC support
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    logger.warning("pillow-heif not installed, HEIC files won't work")

PHOTOS_DIR = "test_photos"
CSV_FILE = "test_photos_results.csv"

DIST = Path(__file__).parent / "packages" / "webapp" / "dist"
LEGACY = False


LEGACY_TEMPLATE = (
    Path(__file__).parent / "photo_score" / "output" / "legacy_viewer.html"
)


def parse_csv(filepath: str | Path, *, include_invalid: bool = False) -> list[dict]:
    """Parse CSV file into list of dicts.

    Args:
        filepath: Path to the CSV file.

    Returns:
        List of dictionaries with numeric fields converted to floats.
    """
    import csv

    photos: list[dict] = []
    with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Reverse spreadsheet escaping for file lookup.
            if re.match(r"^'\s*[=+@-]", row.get("image_path") or ""):
                row["image_path"] = row["image_path"][1:]
            if row.get("attributes"):
                try:
                    nested = json.loads(row["attributes"])
                    for key in (
                        "composition",
                        "subject_strength",
                        "visual_appeal",
                        "sharpness",
                        "exposure_balance",
                        "noise_level",
                    ):
                        row[key] = nested[key]
                except (KeyError, TypeError, ValueError):
                    logger.warning(
                        "Skipping malformed attributes in CSV row %d", reader.line_num
                    )
                    if include_invalid:
                        photos.append({})
                    continue
            row["exposure_balance"] = row.get("exposure_balance", row.get("exposure"))
            row["exposure"] = row["exposure_balance"]
            # Convert numeric fields
            for key in [
                "final_score",
                "aesthetic_score",
                "technical_score",
                "composition",
                "subject_strength",
                "visual_appeal",
                "sharpness",
                "exposure_balance",
                "exposure",
                "noise_level",
            ]:
                if key in row and row[key]:
                    try:
                        row[key] = float(row[key])
                        if not math.isfinite(row[key]):
                            row[key] = None
                    except (TypeError, ValueError):
                        row[key] = None
            photos.append(row)
    return photos


def _photo_path(name: str) -> Path:
    root = Path(PHOTOS_DIR).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in DEFAULT_EXTENSIONS:
        raise ValueError("Invalid photo path")
    return path


@lru_cache(maxsize=1)
def _listed_names(csv_file: Path, modified: int) -> frozenset[str]:
    """Only serve photos the user included in this CSV."""
    return frozenset(
        row["image_path"] for row in parse_csv(csv_file) if row.get("image_path")
    )


def build_library() -> dict:
    """Read both flattened calibration CSVs and nested CLI attributes."""
    photos = []
    skipped = 0
    for i, row in enumerate(parse_csv(CSV_FILE, include_invalid=True)):
        try:
            name = row["image_path"]
            path = _photo_path(name)
            with Image.open(path) as image:
                width, height = image.size
                if image.getexif().get(274) in (5, 6, 7, 8):
                    width, height = height, width
            attributes = NormalizedAttributes.model_validate(
                {
                    **{
                        k: row[k]
                        for k in (
                            "composition",
                            "subject_strength",
                            "visual_appeal",
                            "sharpness",
                            "exposure_balance",
                            "noise_level",
                        )
                    },
                    "image_id": str(i),
                }
            )
            scores = {
                k: row[k] for k in ("final_score", "aesthetic_score", "technical_score")
            }
            if any(
                not math.isfinite(v) or not 0 <= v <= (100 if k == "final_score" else 1)
                for k, v in scores.items()
            ):
                raise ValueError("Invalid score")
            src = "/photos/" + quote(name, safe="")
            photos.append(
                {
                    "id": str(i),
                    "name": name,
                    "width": width,
                    "height": height,
                    "src": src,
                    "thumb": src + "?thumb",
                    "source": row.get("source") or row.get("model_name") or "CSV",
                    "favorite": row.get("favorite") == "1",
                    "critique": row.get("critique")
                    or row.get("explanation")
                    or row.get("description")
                    or "No critique saved.",
                    "tip": row.get("tip") or row.get("improvements") or "",
                    "attributes": attributes.model_dump(
                        exclude={"image_id", "scored_at", "model_name", "model_version"}
                    ),
                    "csv": scores,
                }
            )
        except (
            OSError,
            KeyError,
            TypeError,
            ValueError,
            RuntimeError,
            Image.DecompressionBombError,
        ) as exc:
            skipped += 1
            logger.warning("Skipped CSV row %d: %s", i + 2, exc)
    return {"photos": photos, "skipped": skipped}


@lru_cache(maxsize=48)
def convert_image_to_jpeg(
    filepath: Path, limit: int = 2000, modified: int = 0
) -> bytes:
    """Bound memory and invalidate previews if the file changes."""
    with Image.open(filepath) as source:
        img = ImageOps.exif_transpose(source)
        img.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        img.convert("RGB").save(buffer, format="JPEG", quality=85)
        return buffer.getvalue()


class PhotoHandler(http.server.BaseHTTPRequestHandler):
    """Serve only viewer resources on the local interface."""

    def _send(self, data: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            index = DIST / "index.html"
            if index.exists() and not LEGACY:
                html = index.read_text().replace(
                    "<head>", '<head><meta name="photo-library" content="csv">'
                )
            else:
                data = json.dumps(parse_csv(CSV_FILE)).replace("<", "\\u003c")
                html = LEGACY_TEMPLATE.read_text(encoding="utf-8").replace(
                    "PHOTOS_DATA", data
                )
            self._send(html.encode(), "text/html; charset=utf-8")
        elif parsed.path == "/aperture.svg" and (DIST / "aperture.svg").is_file():
            self._send((DIST / "aperture.svg").read_bytes(), "image/svg+xml")
        elif parsed.path == "/api/library":
            self._send(json.dumps(build_library()).encode(), "application/json")
        elif parsed.path == "/api/photos":
            self._send(json.dumps(parse_csv(CSV_FILE)).encode(), "application/json")
        elif parsed.path.startswith("/assets/"):
            folder = (DIST / "assets").resolve()
            asset = (DIST / parsed.path.lstrip("/")).resolve()
            types = {
                ".js": "application/javascript",
                ".css": "text/css",
                ".woff2": "font/woff2",
            }
            if asset.parent == folder and asset.suffix in types and asset.is_file():
                self._send(asset.read_bytes(), types[asset.suffix])
            else:
                self.send_error(404)
        elif parsed.path.startswith("/photos/"):
            try:
                name = unquote(parsed.path[8:])
                csv_file = Path(CSV_FILE)
                if name not in _listed_names(csv_file, csv_file.stat().st_mtime_ns):
                    raise ValueError("Photo missing from CSV")
                path = _photo_path(name)
                limit = 320 if parsed.query == "thumb" else 2000
                data = convert_image_to_jpeg(path, limit, path.stat().st_mtime_ns)
                self._send(data, "image/jpeg")
            except (OSError, ValueError, RuntimeError, Image.DecompressionBombError):
                self.send_error(404)
        else:
            self.send_error(404)

    def log_message(self, format: str, *args) -> None:
        """Log HTTP messages, filtering to only log errors."""
        if "404" in str(args) or "500" in str(args):
            logger.warning(f"{args[0]}")


def main() -> None:
    """Start the photo score viewer server."""
    global PHOTOS_DIR, CSV_FILE, LEGACY

    import argparse

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Photo Score Viewer Server")
    parser.add_argument(
        "-p", "--photos", default="test_photos", help="Photos directory"
    )
    parser.add_argument(
        "-c", "--csv", default="test_photos_results.csv", help="CSV results file"
    )
    parser.add_argument("--port", type=int, default=8080, help="Server port")
    parser.add_argument(
        "--legacy", action="store_true", help="Use the original correction editor"
    )
    parser.add_argument(
        "--no-open", action="store_true", help="Do not launch a browser"
    )
    args = parser.parse_args()
    LEGACY = args.legacy

    PHOTOS_DIR = args.photos
    CSV_FILE = args.csv

    if not Path(CSV_FILE).is_file() or not Path(PHOTOS_DIR).is_dir():
        parser.error("Provide a valid --csv file and --photos directory")
    if not LEGACY and not (DIST / "index.html").exists():
        logger.warning(
            "Using legacy viewer. Build packages/webapp for the new workspace."
        )

    with http.server.ThreadingHTTPServer(
        ("127.0.0.1", args.port), PhotoHandler
    ) as httpd:
        url = f"http://127.0.0.1:{httpd.server_port}"
        logger.info("=" * 50)
        logger.info("Photo Score Viewer")
        logger.info("=" * 50)
        logger.info(f"URL:     {url}")
        logger.info(f"Photos:  {PHOTOS_DIR}")
        logger.info(f"CSV:     {CSV_FILE}")
        logger.info("=" * 50)
        logger.info("Press Ctrl+C to stop")

        if not args.no_open:
            webbrowser.open(url)

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            logger.info("Shutting down...")


if __name__ == "__main__":
    main()
