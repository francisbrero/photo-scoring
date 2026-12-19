"""Offline experiment. Ask for a decision only after spending a review slot."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import TYPE_CHECKING

from evals.shoots.briefs import text_encoder
from evals.triage.metrics import ranks
from photo_score.inference.local import curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import saved_scores
from photo_score.triage.keepers import evaluate_keepers

from .public import answers, inputs
from .ranking import rank_collections

if TYPE_CHECKING:
    from numpy import ndarray


RATINGS = (
    "Apple Vision + Curator",
    "Apple Vision",
    "Curator",
    "Quick · Standout",
    "Technical quality",
    "Quick · Portfolio",
)
PAIRS = {
    "subject": (
        "an interesting subject that draws the eye",
        "an uninteresting subject with no focal point",
    ),
    "clarity": (
        "a clear idea and a well-defined subject",
        "a confusing scene with nothing standing out",
    ),
    "distinctive": (
        "an unusual, distinctive and memorable scene",
        "a commonplace, forgettable and ordinary scene",
    ),
    "moment": (
        "a decisive moment with perfectly timed action",
        "a moment too late or too early, nothing happening",
    ),
    "story": (
        "a compelling story captured in a single frame",
        "a random scene with no story to tell",
    ),
    "emotion": (
        "an emotionally powerful moment full of life",
        "a dull, lifeless scene",
    ),
    "memory": (
        "a personal memory worth keeping forever",
        "a disposable snapshot that should be deleted",
    ),
    "place": (
        "a vivid and specific sense of place",
        "a generic and anonymous location",
    ),
    "depth": (
        "a strong foreground and background giving depth to the scene",
        "an empty flat scene with no depth",
    ),
    "light": (
        "dramatic natural lighting and atmosphere",
        "flat lighting and a dull atmosphere",
    ),
    "framing": (
        "careful framing with every element in its place",
        "careless framing with distracting edges",
    ),
    "geometry": (
        "graphic shapes, clean lines, deliberate composition",
        "visual clutter, messy composition",
    ),
    "technical": (
        "precise focus, rich detail and balanced exposure",
        "poor focus, motion blur and bad exposure",
    ),
    "appeal": (
        "beautiful and visually striking photography",
        "ugly and unattractive photography",
    ),
    "choice": (
        "the photographer's favorite shot from the day",
        "a rejected frame from the same shoot",
    ),
    "publication": (
        "a photograph selected for publication in a magazine",
        "a discarded test shot",
    ),
    "portfolio": (
        "the best photograph in a professional portfolio",
        "a poor amateur photograph",
    ),
}
THEMES = {
    "meaning": "subject clarity distinctive moment story emotion memory place",
    "event": "moment story emotion memory",
    "world": "subject distinctive place depth light",
    "composition": "depth light framing geometry",
    "impact": "subject clarity distinctive story moment depth framing",
    "taste": "choice publication portfolio appeal",
    "editing": "meaning composition taste",
}


def text_axes(weights: Path) -> ndarray:
    """Contrast the same descriptions for every photographer, without labels."""
    import numpy as np

    raw = text_encoder(weights)

    def unit(v):
        return v / np.linalg.norm(v)

    def encode(text):
        return unit(raw(text).astype(float))

    prompts = ("{}", "a photo of {}", "this picture shows {}", "photography: {}.")
    axes = {}
    for key, (a, b) in PAIRS.items():
        axes[key] = unit(
            sum(unit(encode(t.format(a)) - encode(t.format(b))) for t in prompts)
        )
    for key, parts in THEMES.items():
        axes[key] = unit(sum(axes[name] for name in parts.split()))
    return np.stack(list(axes.values()))


def features(db: Cache, photos: list[ImageRecord], axes: ndarray) -> ndarray:
    """Each row ranks the same distinct originals in ascending content order."""
    import numpy as np

    ids = sorted(p.image_id for p in photos)
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Provide a nonempty collection of distinct photographs.")
    for p in photos:
        p.require_current()
    values = dict(saved_scores(photos, db))
    if not all(name in values for name in RATINGS):
        raise ValueError("Run --score with Vision, Quick and Curator available first.")
    vectors = []
    for key in ids:
        record = db.get_inference(key, curator.MODEL, curator.REVISION)
        rating = curator.Assessment.model_validate(record.raw_response)
        vector = np.frombuffer(base64.b64decode(rating.embedding), dtype="<f4")
        vectors.append(vector)
    similarities = np.asarray(vectors, dtype=float) @ axes.T
    # Keep text criteria and library scores separate, even when both
    # describe a "portfolio". Never replace one with a same-named column.
    raw = [[values[name][k] for k in ids] for name in RATINGS]
    raw.extend(similarities.T.tolist())
    mid = np.array([ranks(row) for row in raw])
    return ((mid - 0.5) / len(ids) - 0.5) * sqrt(12)


@dataclass(frozen=True)
class Review:
    probabilities: ndarray
    log_weights: ndarray

    @classmethod
    def from_scores(cls, scores: ndarray) -> Review:
        """Calibrate each criterion under three possible keeper rates."""
        import numpy as np

        if (
            scores.ndim != 2
            or scores.shape[0] < 2
            or not scores.shape[1]
            or not np.isfinite(scores).all()
        ):
            raise ValueError(
                "Expected complete, finite scores for at least two criteria."
            )
        criteria = len(scores)
        strength = 0.8 * scores / np.maximum(scores.std(axis=1, keepdims=True), 0.25)
        rates = np.tile([0.03, 0.10, 0.20], criteria)
        logits = np.repeat(strength, 3, axis=0)
        lower = np.full(len(rates), -20.0)
        upper = -lower
        for _ in range(23):
            mid = (lower + upper) / 2
            probs = 1 / (1 + np.exp(-logits - mid[:, None]))
            low = probs.mean(axis=1) < rates
            lower[low] = mid[low]
            upper[~low] = mid[~low]
        weights = np.full(criteria, 0.75 / (criteria - 1))
        weights[0] = 0.25
        return cls(probs, np.log(np.repeat(weights, 3) / 3))

    def fixed(self) -> list[int]:
        """The identical mixture with no response to the photographer."""
        import numpy as np

        p = np.exp(self.log_weights) @ self.probabilities
        return np.argsort(-p, kind="stable").tolist()

    def select(self, slots: int, reveal: Callable[[int], bool]) -> list[int]:
        """The only information about choices comes from the current frame."""
        import numpy as np

        n = self.probabilities.shape[1]
        if not 0 <= slots <= n:
            raise ValueError("Invalid review budget.")
        weights = self.log_weights.copy()
        seen = np.zeros(n, dtype=bool)
        order = []
        for _ in range(slots):
            estimates = np.exp(weights - weights.max()) @ self.probabilities
            estimates[seen] = -np.inf
            index = int(estimates.argmax())
            seen[index] = True
            order.append(index)
            p = self.probabilities[:, index]
            weights += 0.35 * (np.log(p) if reveal(index) else np.log1p(-p))
        return order


def measure(
    ids: list[str], scores: ndarray, labels: list[str], rng, shuffles: int
) -> dict:
    """The simulated reviewer holds the key. Charge every calibration frame."""
    import numpy as np

    policy = Review.from_scores(scores)
    choices = set(labels)
    y = np.array([key in choices for key in ids])
    slots = 3 * len(ids) // 10
    shown = policy.select(slots, y.__getitem__)
    # A separate, longer replay is diagnostic only. Never credit those extra hits.
    full = policy.select(len(ids), y.__getitem__)
    if shown != full[:slots]:
        raise ValueError("The diagnostic replay changed the initial shortlist.")
    result = {}
    cutoffs = {str(percent): percent * len(ids) // 100 for percent in (5, 10, 20, 30)}
    by_cutoff = {key: {"slots": count} for key, count in cutoffs.items()}
    for name, order in (
        ("blend", np.argsort(-scores[0], kind="stable")),
        ("fixed", policy.fixed()),
        ("feedback", full),
    ):
        report = evaluate_keepers(ids, labels, [ids[i] for i in order])
        result[name] = [report.hits, report.min_review_for_90, report.passed]
        # All shorter shortlists are prefixes of the same review. Never refill
        # the list using outcomes from the longer diagnostic replay.
        for key, count in cutoffs.items():
            by_cutoff[key][name] = int(y[order[:count]].sum())
    trials = []
    for _ in range(shuffles):
        wrong = rng.permutation(y)
        picks = policy.select(slots, wrong.__getitem__)
        trials.append(int(y[picks].sum()))
    return {
        "photos": len(ids),
        "slots": slots,
        "keepers": len(labels),
        "by_cutoff": by_cutoff,
        **result,
        "shuffled": trials,
    }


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
        ):
            rank_collections(root, batch.items(), backend, criterion)
    db = Cache(root / "eval.db")
    values = {}
    for name, photos in sorted(batch.items()):
        ids = sorted(p.image_id for p in photos)
        scores = features(db, photos, axes)
        h = hashlib.sha256("".join(ids).encode("ascii"))
        h.update(scores.astype("<f8").tobytes())
        values[name] = (ids, scores, h.hexdigest())
    if freeze:
        return {key: value[2] for key, value in values.items()}
    keys = answers(root, study)
    rng = np.random.default_rng(int.from_bytes(study.encode("ascii"), "big") + 42)
    return {
        name: {"digest": digest, **measure(ids, scores, keys[name], rng, shuffles)}
        for name, (ids, scores, digest) in values.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument(
        "--study",
        required=True,
        choices=[
            "shoots",
            "landscapes",
            "assignments",
            "confirmation",
            "neighbors",
            "dev",
            "dense",
            "later",
            "profile",
            "holdout",
        ],
    )
    parser.add_argument(
        "--score", action="store_true", help="Fill missing offline rankings."
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Digest the score inputs before revealing any picks.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.root,
                args.study,
                text_axes(args.weights),
                score=args.score,
                freeze=args.freeze,
            )
        )
    )
