"""Single CSV format for the CLI and the legacy calibration entry point."""

import csv
import json
from pathlib import Path

from photo_score.output.csv_writer import spreadsheet_safe
from photo_score.scoring.composite import CompositeResult, ModelScore


def _ratings(scores: list[ModelScore], names: tuple[str, ...]) -> dict[str, str]:
    return {
        score.model_id.split("/")[0]: "/".join(
            f"{getattr(score, key):.2f}" for key in names
        )
        for score in scores
        if score.success
    }


def save_calibration_results(results: list[CompositeResult], output_path: Path) -> None:
    metrics = (
        "aesthetic_score",
        "technical_score",
        "composition",
        "subject_strength",
        "visual_appeal",
        "sharpness",
        "exposure",
        "noise_level",
    )
    columns = [
        "image_path",
        "final_score",
        *metrics,
        "scene_type",
        "lighting",
        "subject_position",
        "description",
        "location_name",
        "location_country",
        "explanation",
        "improvements",
        "qwen_aesthetic",
        "gemini_aesthetic",
        "qwen_technical",
        "gemini_technical",
        "features_json",
    ]
    output_path.parent.mkdir(exist_ok=True, parents=True)
    with output_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for result in sorted(results, key=lambda row: row.final_score, reverse=True):
            aesthetics = _ratings(result.aesthetic_scores, metrics[2:5])
            technical = _ratings(result.technical_scores, metrics[5:])
            writer.writerow(
                spreadsheet_safe(
                    {
                        "image_path": result.image_path,
                        "final_score": round(result.final_score, 2),
                        **{name: round(getattr(result, name), 4) for name in metrics},
                        "scene_type": result.features.scene_type,
                        "lighting": result.features.lighting,
                        "subject_position": result.features.subject_position,
                        "description": result.description,
                        "location_name": result.location_name,
                        "location_country": result.location_country,
                        "explanation": result.explanation,
                        "improvements": " | ".join(result.improvements),
                        "qwen_aesthetic": aesthetics.get("qwen", "failed"),
                        "gemini_aesthetic": aesthetics.get("google", "failed"),
                        "qwen_technical": technical.get("qwen", "failed"),
                        "gemini_technical": technical.get("google", "failed"),
                        "features_json": json.dumps(result.features.raw),
                    }
                )
            )
