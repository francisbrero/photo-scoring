"""Replay decisions on visually related photos under a fixed review budget."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import TYPE_CHECKING

from photo_score.storage.cache import Cache
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import saved_scene

from . import feedback
from .public import answers, inputs
from .ranking import rank_collections

if TYPE_CHECKING:
    from numpy import ndarray


@dataclass(frozen=True)
class RelatedReview:
    base: feedback.Review
    proximity: ndarray

    @classmethod
    def from_features(cls, scores: ndarray, scenes: ndarray) -> RelatedReview:
        """Both matrices use ascending content order along the photo dimension."""
        import numpy as np

        base = feedback.Review.from_scores(scores)
        if (
            scenes.ndim != 2
            or scenes.shape[0] != scores.shape[1]
            or not np.allclose(np.linalg.norm(scenes, axis=1), 1)
        ):
            raise ValueError("Expected one normalized scene vector per photograph.")
        proximity = np.clip((scenes @ scenes.T - 0.70) / (1 - 0.70), 0, 1)
        return cls(base, proximity)

    def select(self, slots: int, reveal: Callable[[int], bool]) -> list[int]:
        """Adjust for the closest earlier keep and pass, never for a future frame."""
        import numpy as np

        prior = self.base.probabilities
        n = prior.shape[1]
        if not 0 <= slots <= n:
            raise ValueError("Invalid review budget.")
        weights = self.base.log_weights.copy()
        # Row zero tracks passes and row one tracks keeps. The nine hypotheses
        # can favor or avoid related photos, or ignore either type of decision.
        near = np.zeros((2, n))
        effects = np.array(list(product((-1, 0, 1), (-2, 0, 2))), dtype=float)
        likelihoods = np.full(9, 1 / 12)
        likelihoods[4] = 1 / 3
        seen = np.zeros(n, dtype=bool)
        order = []
        for _ in range(slots):
            w = np.exp(weights - weights.max())
            base = (w @ prior) / w.sum()
            predictions = 1 / (1 + ((1 - base) / base) * np.exp(-(effects @ near)))
            estimates = likelihoods @ predictions
            estimates[seen] = -np.inf
            index = int(estimates.argmax())
            seen[index] = True
            order.append(index)
            keep = int(bool(reveal(index)))
            p = prior[:, index]
            weights += 0.35 * (np.log(p) if keep else np.log1p(-p))
            observed = predictions[:, index]
            likelihoods *= observed if keep else 1 - observed
            likelihoods /= likelihoods.sum()
            np.maximum(near[keep], self.proximity[index], out=near[keep])
        return order


def measure(
    ids: list[str],
    scores: ndarray,
    scenes: ndarray,
    labels: list[str],
    rng,
    shuffles: int,
) -> dict:
    """Compare four policies. Shuffle only the decisions driving the fourth."""
    import numpy as np

    policy = RelatedReview.from_features(scores, scenes)
    controls = feedback.measure(ids, scores, labels, rng, shuffles=0)
    choices = set(labels)
    y = np.array([key in choices for key in ids])
    slots = controls["slots"]
    shown = policy.select(slots, y.__getitem__)
    full = policy.select(len(ids), y.__getitem__)
    if shown != full[:slots]:
        raise ValueError("The diagnostic replay changed the initial shortlist.")
    report = evaluate_keepers(ids, labels, [ids[i] for i in full])
    controls["related"] = [report.hits, report.min_review_for_90, report.passed]
    for row in controls["by_cutoff"].values():
        row["related"] = int(y[shown[: row["slots"]]].sum())
    for _ in range(shuffles):
        wrong = rng.permutation(y)
        picks = policy.select(slots, wrong.__getitem__)
        controls["shuffled"].append(int(y[picks].sum()))
    return controls


def run(
    root: Path,
    study: str,
    axes: ndarray,
    *,
    score: bool,
    freeze: bool,
    shuffles: int = 999,
) -> dict:
    import numpy as np

    batch = inputs(root, study)
    if score:
        for backend, criterion in (
            ("quick", "portfolio"),
            ("apple-curator", "keepers"),
            ("apple-highlights", "keepers"),
        ):
            rank_collections(root, batch.items(), backend, criterion)
    db = Cache(root / "eval.db")
    values = {}
    digests = {}
    for name, photos in sorted(batch.items()):
        ids = sorted(p.image_id for p in photos)
        scores = feedback.features(db, photos, axes)
        vectors = []
        for key in ids:
            scene = saved_scene(key, db)
            if scene is None:
                raise ValueError("Missing scene data. Use --score to fill the cache.")
            vectors.append(scene.vector())
        scenes = np.array(vectors)
        h = hashlib.sha256("".join(ids).encode("ascii"))
        h.update(scores.astype("<f8").tobytes())
        h.update(scenes.astype("<f8").tobytes())
        digests[name] = h.hexdigest()
        values[name] = (ids, scores, scenes)
    if freeze:
        return digests
    expected = json.loads(Path(__file__).with_name("related-inputs.json").read_text())
    if study in expected and digests != expected[study]:
        raise ValueError("Inputs differ from the frozen study. Check --freeze first.")
    keys = answers(root, study)
    rng = np.random.default_rng(int.from_bytes(study.encode("ascii"), "big") + 42)
    return {
        name: {
            "digest": digests[name],
            **measure(*value, keys[name], rng, shuffles),
        }
        for name, value in values.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument(
        "--study", required=True, choices=["dense", "later", "profile", "holdout"]
    )
    parser.add_argument(
        "--score", action="store_true", help="Fill missing offline rankings."
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Digest inputs without opening answer keys.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.root,
                args.study,
                feedback.text_axes(args.weights),
                score=args.score,
                freeze=args.freeze,
            )
        )
    )
