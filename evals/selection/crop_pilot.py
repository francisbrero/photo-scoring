"""Replay the comparison of unchanged framing and visual features in CROP.md."""

import json
from pathlib import Path
import numpy as np
from .highlight_model import compare_orders, pilot
from .rival_pilot import qualifies

DIRECT = ("whole", "weakest")
LEARNED = ("tokens", "base", "merged", "picture", "last", "sides")
METHODS = ("app", *DIRECT, *LEARNED, "control")


def direct(logp: np.ndarray) -> dict[str, np.ndarray]:
    """Score only the literal, 20-token full-frame response, including the end token."""
    a = np.asarray(logp, dtype=np.float64)
    if (
        a.ndim != 2
        or a.shape[1] != 20
        or not len(a)
        or not np.isfinite(a).all()
        or np.any(a > 0)
    ):
        raise ValueError(
            "Expected 20 finite nonpositive token log probabilities per frame."
        )
    return {"whole": a.sum(axis=1), "weakest": a[:, [5, 9, 13, 17]].min(axis=1)}


def inputs(name: str, measurements: dict[str, np.ndarray]) -> np.ndarray:
    """Prepare a single album. Ridge scaling is estimated on training trips only."""
    if name not in LEARNED:
        raise ValueError("Expected a prespecified learned input.")
    if name == "tokens":
        lp, gap = measurements["ll"], measurements["gap"]
        direct(lp)
        if gap.shape != lp.shape or not np.isfinite(gap).all():
            raise ValueError("Expected one finite margin per token.")
        x = np.concatenate((lp, gap), axis=1, dtype=np.float64)
    else:
        keys = (
            [name]
            if name in ("base", "merged")
            else [f"{name}{i}" for i in (7, 15, 23)]
        )
        parts = []
        for key in keys:
            v = np.asarray(measurements[key], dtype=np.float64)
            if v.ndim != 2 or not v.size or not np.isfinite(v).all():
                raise ValueError("Expected finite vectors.")
            lengths = np.linalg.norm(v, axis=1, keepdims=True)
            if np.any(lengths == 0):
                raise ValueError("Expected nonzero vectors.")
            parts.append(v / lengths)
        x = np.concatenate(parts, axis=1)
    return x - x.mean(axis=0)


def advance(name: str, hits: int, gain: int, base_hits: int, base_gain: int) -> bool:
    """An adapted input must add evidence to the general visual control."""
    if name not in METHODS:
        raise ValueError("Unknown method.")
    if name in ("app", "base", "control") or not qualifies(hits, gain):
        return False
    return (
        name in DIRECT
        or hits >= base_hits + 15
        or (hits >= base_hits and gain >= base_gain + 10)
    )


def evaluate(orders: dict) -> dict:
    results = compare_orders(orders, pilot(), METHODS)
    at30 = results["30"]
    base = at30["base"]
    for name, row in at30.items():
        if row["denom"] != 640 or row["missed"] != 98:
            raise ValueError("Expected the pilot edits with 98 misses by the app.")
        row["qualifies"] = advance(
            name, row["hits"], row["gain"], base["hits"], base["gain"]
        )
    return results


def replay() -> dict:
    def read(name: str) -> dict:
        return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))

    ranks = read("crop-orders.json")
    control = read("highlight-pilot.json")
    results = evaluate(ranks)
    if control.keys() != ranks.keys() or any(
        v["app"] != control[k]["app"] for k, v in ranks.items()
    ):
        raise ValueError("The two pilots must use the same app rankings.")
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
