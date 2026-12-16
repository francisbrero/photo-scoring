"""Reconstruct pinned public inputs independently of the answer keys."""

import json
from pathlib import Path

from evals.bursts.prepare import COLLECTION_IDS, REFERENCE_SHA256
from evals.frames.prepare import COLLECTION, manifest
from evals.shoots import landscapes
from evals.shoots.prepare import SELECTION, SHOOTS, verified
from evals.shoots.projects import SHEET_STUDIES
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers

from .dataset import albums, records, references
from .ranking import opaque_photos

BURST_STUDIES = {"bursts": ("test", 494), "burst-dev": ("dev", 195)}


def inputs(root: Path, study: str) -> dict[str, list[ImageRecord]]:
    if study in ("dev", "holdout"):
        return {name: records(root, name) for name in albums(study)}
    if study in BURST_STUDIES:
        split, size = BURST_STUDIES[study]
        return {"series": opaque_photos(root, COLLECTION_IDS[split], size)}

    if study == "frames":
        return {"pilot": opaque_photos(root, COLLECTION, 86)}
    if study in SHEET_STUDIES:
        return SHEET_STUDIES[study].inputs(root)
    projects = {"landscapes": landscapes.PROJECTS, "shoots": SHOOTS}[study]
    return {
        name: opaque_photos(root / name, collection, n)
        for name, (collection, n) in projects.items()
    }


def _series(root: Path, study: str) -> list[dict]:
    split, _ = BURST_STUDIES[study]
    data = verified(root / "private" / "reference.json", REFERENCE_SHA256[split])
    return json.loads(data)["scenes"]


def counts(
    root: Path,
    study: str,
    records: list[ImageRecord],
    labels: list[str],
    order: list[str],
) -> dict:
    """Keep global review budgets separate from first place within a burst."""
    report = evaluate_keepers([r.image_id for r in records], labels, order)
    if report.unscored:
        raise ValueError("This comparison needs one rating per photo.")
    result = report.model_dump(
        include={"budget", "keeper_count", "hits", "min_review_for_90", "passed"}
    )
    if study in BURST_STUDIES:
        position = {key: i for i, key in enumerate(order)}
        result["first_in_burst"] = sum(
            min(scene["candidates"], key=lambda p: position[p["id"]])["rank"] == 1
            for scene in _series(root, study)
        )
    return result


def answers(root: Path, study: str) -> dict[str, list[str]]:
    if study in ("dev", "holdout"):
        return {
            name: [k for k, v in references(root, name).items() if v == 5]
            for name in albums(study)
        }
    if study in BURST_STUDIES:
        return {
            "series": [
                p["id"]
                for s in _series(root, study)
                for p in s["candidates"]
                if p["rank"] == 1
            ]
        }

    if study == "frames":
        return {
            "pilot": [
                scene["candidates"][n - 1]["id"]
                for scene in manifest()["scenes"]
                for n in scene["marked"]
            ]
        }
    if study in SHEET_STUDIES:
        trial = SHEET_STUDIES[study]
        sheets = trial.prepare(root, offline=True)
        return trial.references(sheets)
    key = {"landscapes": landscapes.SELECTION, "shoots": SELECTION}[study]
    return json.loads(verified(root / "selection.json", key))
