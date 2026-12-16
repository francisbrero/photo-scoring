"""Check the frozen inputs and synthetic scoring logic without ranking a photo."""

import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageChops

from evals.frames.measure import measure
from evals.frames.prepare import INDEX, digest, manifest, prepare, strip_metadata

SYNTHETIC = [
    {"scene": "one", "candidates": [{"id": x} for x in "abcd"], "marked": [2]},
    {"scene": "two", "candidates": [{"id": x} for x in "efgh"], "marked": [3]},
    {"scene": "multi", "candidates": [{"id": x} for x in "ijkl"], "marked": [1, 3]},
]


class Pilot(unittest.TestCase):
    def test_windows_checkout_preserves_frozen_manifest(self) -> None:
        expected = manifest()
        with TemporaryDirectory() as work:
            path = Path(work) / "manifest.json"
            path.write_bytes(INDEX.read_text().replace("\n", "\r\n").encode())
            with patch("evals.frames.prepare.INDEX", path):
                self.assertEqual(manifest(), expected)
                path.write_bytes(path.read_bytes() + b" ")
                with self.assertRaises(ValueError):
                    manifest()

    def test_synthetic_order(self) -> None:
        result = measure(SYNTHETIC, list("bikfahecdjl"), ["g"])
        self.assertEqual(result["budget"], 3)
        self.assertEqual(result["hits"], 3)
        self.assertEqual(result["marked"], 4)
        self.assertEqual(result["recall"], 0.75)
        self.assertEqual(result["single_choice_by_scene"], {"one": True, "two": False})

    def test_invalid_order(self) -> None:
        for order, missing in [
            (list("abc"), []),
            (list("abcdefghijkl"), ["a"]),
            (list("abcxefghijkl"), []),
            (list("abcdeefghijkl"), []),
        ]:
            with self.assertRaises(ValueError):
                measure(SYNTHETIC, order, missing)

    def test_obvious_failures(self) -> None:
        with self.assertRaises(ValueError):
            strip_metadata(b"invalid")
        with TemporaryDirectory() as name, self.assertRaises(FileNotFoundError):
            prepare(Path(name), offline=True)

    def test_frozen_sources(self) -> None:
        scenes = manifest()["scenes"]
        self.assertEqual(len(scenes), 9)
        self.assertEqual(sum(len(s["marked"]) == 1 for s in scenes), 8)
        self.assertEqual(sum(len(s["marked"]) for s in scenes), 10)
        frames = [c for s in scenes for c in s["candidates"]]
        for field in ("id", "url", "sha256"):
            self.assertEqual(len({c[field] for c in frames}), 86)
        sheets = {s["evidence"]["sheet"]["sha256"] for s in scenes}
        self.assertFalse(sheets.intersection(c["sha256"] for c in frames))
        for s in scenes:
            self.assertTrue(all(0 < i <= len(s["candidates"]) for i in s["marked"]))

    def test_pixel_equivalence(self) -> None:
        frame = Image.linear_gradient("L").convert("RGB")
        stream = BytesIO()
        metadata = Image.Exif()
        metadata[315] = "test photographer"
        frame.save(stream, format="JPEG", exif=metadata)
        clean = strip_metadata(stream.getvalue())
        with Image.open(stream) as before, Image.open(BytesIO(clean)) as after:
            self.assertTrue(before.getexif())
            self.assertFalse(after.getexif())
            self.assertIsNone(ImageChops.difference(before, after).getbbox())

        if "PHOTO_SCORE_TEST_FRAMES" not in os.environ:
            return
        root = Path(os.environ["PHOTO_SCORE_TEST_FRAMES"])
        prepare(root, offline=True)
        for scene in manifest()["scenes"]:
            for f in scene["candidates"]:
                raw = root / "raw" / (f["sha256"] + ".jpg")
                clean = root / "opaque" / (f["id"] + ".jpg")
                self.assertEqual(digest(clean.read_bytes()), f["id"])
                self.assertEqual(clean.stat().st_nlink, 1)
                with Image.open(raw) as before, Image.open(clean) as after:
                    self.assertEqual(before.getexif().get(274, 1), 1)
                    self.assertEqual(before.size, after.size)
                    self.assertEqual(list(after.size), f["dimensions"])
                    self.assertFalse(after.getexif())
                    self.assertLessEqual(
                        set(after.info), {"progressive", "progression"}
                    )
                    self.assertIsNone(ImageChops.difference(before, after).getbbox())


if __name__ == "__main__":
    unittest.main()
