"""Replay public development scores, without loading the app or any photograph."""

import argparse
import gzip
import io
import json
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from . import frozen_inputs

SOURCE = Path(__file__).with_name("signal-scores.jsonl.gz")
DIGEST = "b29f99c87f313396b26f9597f065b18cb956fe24c3ee278aabb5bd236ed89f75"
SIGNALS = (
    "position",
    "coverage",
    "linear",
    "network",
    "rating",
    "siglip",
    "qwen",
    "pe",
    "fgaesq",
    "five",
    "ten",
    "thirty",
)
VISUAL = ("siglip", "qwen", "pe", "fgaesq")
COMPONENTS = ("linear", "network")
# Each comparison includes app position. See DOMINANCE.md.
EXTRA = {
    "app": (),
    "quality": ("coverage",),
    "rating": ("rating",),
    "pair": COMPONENTS,
    "pair_rating": (*COMPONENTS, "rating"),
    "visual": VISUAL,
    "together": (*COMPONENTS, "rating", *VISUAL),
    "all": (*COMPONENTS, "rating", *VISUAL, "five", "ten", "thirty"),
}
GROUPS = ("development", "additional")


class Trip(NamedTuple):
    key: str
    fold: int
    values: dict[str, tuple[float, ...]]

    @property
    def group(self) -> str:
        return "additional" if self.key.startswith(("u", "v")) else "development"

    def order(self, signal: str) -> list[int]:
        """One-based digest positions. The app position is already a rank."""
        values = self.values[signal]
        return sorted(
            range(1, 101), key=lambda i: values[i - 1], reverse=signal != "position"
        )


def trips() -> Iterator[Trip]:
    """Use only the pinned file, with neither a network nor a scoring fallback."""
    data = SOURCE.read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError(
            f"Changed development scores in {SOURCE.name}. Restore the saved file."
        )
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as records:
        for line in records:
            row = json.loads(line)
            yield Trip(
                row["trip"],
                row["fold"],
                {k: tuple(v) for k, v in row["values"].items()},
            )


def edits() -> dict[str, tuple[list[int], list[int]]]:
    """Load both original tens separately. No reserved test edits are needed."""

    def read(name: str) -> dict:
        return json.loads(frozen_inputs.read(name + ".json"))

    primary, repeat = read("editor-choices"), read("editor-repeat")
    result = {key: (row, repeat[key]) for key, row in primary.items()}
    for name in ("editor-extra-edits", "training-edits", "scale-edits"):
        for key, pair in read(name).items():
            result[key] = (pair["primary"][:10], pair["repeat"][:10])
    return result


def _pairs() -> Iterator[tuple[Trip, tuple[list[int], list[int]]]]:
    remaining = edits()
    for trip in trips():
        yield trip, remaining.pop(trip.key)
    if remaining:
        raise ValueError("Missing development scores.")


def compare(top: int = 30) -> dict:
    """Count exact choices against both fixed edits, for every saved signal."""
    if not 1 <= top <= 100:
        raise ValueError("Review between one and 100 photos per trip.")
    results = {
        group: {name: dict(first=0, repeat=0, at_nine=0, both=0) for name in SIGNALS}
        for group in GROUPS
    }
    sizes = dict.fromkeys(GROUPS, 0)
    for trip, (first, repeat) in _pairs():
        sizes[trip.group] += 1
        for signal, count in results[trip.group].items():
            chosen = set(trip.order(signal)[:top])
            a, b = len(chosen.intersection(first)), len(chosen.intersection(repeat))
            count["first"] += a
            count["repeat"] += b
            count["at_nine"] += (a >= 9) + (b >= 9)
            count["both"] += min(a, b) >= 9
    return {"top": top, "sizes": sizes, "scores": results}


def limits() -> dict:
    """Hindsight limits only. This function never returns proposed rankings."""
    import numpy as np

    from .dominance import limit

    results = {
        group: {
            f"{name}_{n}": dict(matches=0, first=0, repeat=0, both=0, needed=0)
            for name in EXTRA
            for n in (15, 0)
        }
        for group in GROUPS
    }
    for trip, answers in _pairs():
        ref = np.asarray(answers) - 1
        position = -np.asarray(trip.values["position"], dtype=float)
        head = tuple(np.argsort(-position)[:15])
        for name, more in EXTRA.items():
            columns = np.column_stack([position, *(trip.values[key] for key in more)])
            for prefix in (head, ()):
                row = results[trip.group][f"{name}_{len(prefix)}"]
                output = limit(columns, ref, 30, 9, prefix)
                row["matches"] += output.matches
                row["first"] += int(output.first_slots <= 30)
                row["repeat"] += int(output.second_slots <= 30)
                row["both"] += int(output.both_slots <= 30)
                row["needed"] = max(row["needed"], output.both_slots)
    return results


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--top", type=int, default=30, metavar="N", help="Review N of 100 per trip."
    )
    mode.add_argument(
        "--limits",
        action="store_true",
        help="Calculate the hindsight limits in DOMINANCE.md (requires NumPy).",
    )
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    try:
        result = limits() if args.limits else compare(args.top)
    except (OSError, ValueError, ImportError) as exc:
        cli.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    elif args.limits:
        print(
            "Hindsight only. Totals use the answers and do not measure app performance."
        )
        for group, rows in result.items():
            print(
                f"\n{group.capitalize()}    Hits    First 9+  Repeat 9+  Both 9+  Slots for all"
            )
            for name, row in rows.items():
                print(
                    f"{name:<15} {row['matches']:>5} {row['first']:>10} {row['repeat']:>10} {row['both']:>8} {row['needed']:>10}"
                )
    else:
        print(f"Saved development data only. Reviewing {args.top} of 100 per trip.")
        print("Position is the app order. Each other row uses one signal alone.")
        for group, rows in result["scores"].items():
            size = result["sizes"][group]
            print(f"\n{group.capitalize()} · {size} trips · two edits of ten each")
            print(
                "Signal       First  Repeat      Hits    Recall    Edits 9+   Both 9+"
            )
            for name, row in rows.items():
                hits = row["first"] + row["repeat"]
                print(
                    f"{name:<11} {row['first']:>6} {row['repeat']:>7} {hits:>9} {hits / (20 * size):>9.2%} {row['at_nine']:>10} {row['both']:>9}"
                )


if __name__ == "__main__":
    main()
