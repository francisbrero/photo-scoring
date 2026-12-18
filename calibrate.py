#!/usr/bin/env python3
"""Compatibility entry point. Prefer photo-score calibrate for new workflows."""

import argparse
import os
from pathlib import Path

from photo_score.cli import calibrate


def run_calibration(image_dir: Path, output_path: Path, max_images: int = 10):
    return calibrate(image_dir, output_path, max_images, verbose=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare Gemini and Qwen photo scores")
    parser.add_argument("-i", "--input", required=True, type=Path)
    parser.add_argument("-o", "--output", default="calibration_results.csv", type=Path)
    parser.add_argument("-n", "--max-images", type=int, default=10)
    args = parser.parse_args()
    env_path = Path(__file__).with_name(".env")
    if env_path.is_file():
        for line in env_path.read_text().splitlines():
            if line.startswith("OPENROUTER_API_KEY="):
                os.environ.setdefault(
                    "OPENROUTER_API_KEY", line.split("=", 1)[1].strip().strip("\"'")
                )
    if not os.environ.get("OPENROUTER_API_KEY"):
        parser.error("Set OPENROUTER_API_KEY to run paid calibration")
    run_calibration(args.input, args.output, args.max_images)
