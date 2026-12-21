"""Reproduce the desktop and CLI comparison from locked positions only."""

import json

from . import frozen_inputs, joint_audit, joint_replay
from .snapshot import travel_snapshot


def render() -> str:
    """Return counts only, without ranks, file identifiers or the photo data."""
    frozen_inputs.verify()
    trips = joint_audit.manifest()
    if len(trips) != 12:
        raise ValueError("The fixed comparison requires every trip from 84 to 95.")
    answers = joint_audit.answers(set(trips))
    orders = joint_replay.orders(set(trips))
    inputs = [str(n) for n in range(1, 101)]
    result = {edit: {} for edit in ("primary", "same", "shuffled")}
    methods = [
        "Five together",
        "Scene coverage",
        "SigLIP + Qwen",
        "SigLIP",
        "Apple Vision",
    ]
    if set(methods) != set(orders):
        raise ValueError("The fixed comparison requires five recorded rankings.")
    for trip in trips:
        plain = {m: list(map(str, orders[m][trip])) for m in methods}
        for edit, rows in result.items():
            picks = list(map(str, answers[trip][edit]))
            rows[trip] = travel_snapshot(inputs, picks, {"plain": plain})
    return json.dumps(result, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    print(render())
