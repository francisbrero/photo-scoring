"""Store the joint opening's linear coefficients and 90 extra fits."""

from collections.abc import Iterable

import numpy as np

from photo_score.triage import coverage, opening_ensemble


def compress(image: np.ndarray, baseline: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Quantize differences from the corresponding seed of Scene coverage."""
    delta = image - baseline
    step = np.max(np.abs(delta), axis=0) / np.float32(32767)
    values = np.divide(delta, step, out=np.zeros_like(delta), where=step != 0)
    return np.rint(values).astype(np.int16), step


def pack(
    base_linear: np.ndarray,
    stage_linear: np.ndarray,
    reference: coverage.Weights,
    fits: Iterable[coverage.Weights],
    *,
    compact: bool,
) -> coverage.Weights:
    """Consume fits in family order, variant order, then seed 12, 280, 111."""
    n = opening_ensemble._ADDITIONAL
    arrays = {
        k: np.empty(
            (n, *shape), dtype=np.int16 if k == "image" and compact else np.float32
        )
        for k, shape in coverage._NETWORK.items()
    }
    arrays["base_linear"] = base_linear
    arrays["stage_linear"] = stage_linear
    if compact:
        arrays["steps"] = np.empty((n, 35), np.float32)
    extras: dict[str, list[np.ndarray]] = {k: [] for k in opening_ensemble._EXTRA}
    for i, fit in zip(range(-3, n), fits, strict=True):
        seed = i % 3
        for key, shape in coverage._NETWORK.items():
            value = fit[key]
            if (
                value.shape != shape
                or value.dtype != np.float32
                or not np.isfinite(value).all()
            ):
                raise ValueError(f"Invalid parameter {key} in fit {i + 3}.")
            if i < 0:
                if not np.array_equal(reference[key][seed], value):
                    raise ValueError("The opening and coverage reference fits differ.")
            elif key == "image" and compact:
                arrays["image"][i], arrays["steps"][i] = compress(
                    value, reference["image"][seed]
                )
            else:
                arrays[key][i] = value
        for key, parts in extras.items():
            if key in fit and (key not in {"why", "why_offset"} or "routes" in fit):
                parts.append(fit[key])
    for key, parts in extras.items():
        arrays[key] = np.stack(parts)
    opening_ensemble.check(arrays)
    return arrays
