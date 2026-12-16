"""Reconstruct pinned public inputs independently of the answer keys."""

import json
from pathlib import Path

from evals.bursts.prepare import COLLECTION_IDS, REFERENCE_SHA256
from evals.frames.prepare import COLLECTION, manifest
from evals.shoots import assignments, landscapes
from evals.shoots.prepare import SELECTION, SHOOTS, verified
from photo_score.storage.models import ImageRecord

from .dataset import albums, records, references
from .ranking import opaque_photos

BRIEF_STUDIES = {
    "assignments": assignments.FIRST,
    "confirmation": assignments.CONFIRMATION,
}


def inputs(root: Path, study: str) -> dict[str, list[ImageRecord]]:
    if study in ("dev", "holdout"):
        return {name: records(root, name) for name in albums(study)}
    if study == "bursts":
        return {"series": opaque_photos(root, COLLECTION_IDS["test"], 494)}

    if study == "frames":
        return {"pilot": opaque_photos(root, COLLECTION, 86)}
    if study in BRIEF_STUDIES:
        return assignments.inputs(root, BRIEF_STUDIES[study])
    projects = {"landscapes": landscapes.PROJECTS, "shoots": SHOOTS}[study]
    return {
        name: opaque_photos(root / name, collection, n)
        for name, (collection, n) in projects.items()
    }


def answers(root: Path, study: str) -> dict[str, list[str]]:
    if study in ("dev", "holdout"):
        return {
            name: [k for k, v in references(root, name).items() if v == 5]
            for name in albums(study)
        }
    if study == "bursts":
        data = verified(root / "private" / "reference.json", REFERENCE_SHA256["test"])
        return {
            "series": [
                p["id"]
                for s in json.loads(data)["scenes"]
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
    if study in BRIEF_STUDIES:
        trial = BRIEF_STUDIES[study]
        sheets = assignments.prepare(root, offline=True, study=trial)
        return assignments.references(sheets, trial)
    key = {"landscapes": landscapes.SELECTION, "shoots": SELECTION}[study]
    return json.loads(verified(root / "selection.json", key))
