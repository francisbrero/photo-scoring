"""Build the offline rating and shortlist comparison from frozen numbers."""

import argparse
import json
from itertools import accumulate
from pathlib import Path

from . import signal_replay as replay

TEMPLATE = Path(__file__).with_name("signal_report.template.html")


def series() -> dict:
    """Calculate all 100 budgets in one pass. Ship aggregate counts only."""
    data = {}
    for trip, edits in replay.pairs():
        if trip.group not in data:
            data[trip.group] = {
                "trips": 0,
                "methods": {
                    key: {
                        metric: [0] * 101
                        for metric in ("hits", "edits", "both", "shared", "common")
                    }
                    for key in replay.SIGNALS
                },
            }
        group = data[trip.group]
        group["trips"] += 1
        app = trip.values["position"]
        for key, counts in group["methods"].items():
            ranks = [0] * 100
            for n, photo in enumerate(trip.order(key), 1):
                ranks[photo - 1] = n
            # A frame enters the intersection at the later of its two ranks.
            shared = [max(a, b) for a, b in zip(app, ranks, strict=True)]
            for rank in shared:
                counts["shared"][rank] += 1
            ninths = []
            for edit in edits:
                for photo in edit:
                    counts["hits"][ranks[photo - 1]] += 1
                    counts["common"][shared[photo - 1]] += 1
                ninth = sorted(ranks[i - 1] for i in edit)[8]
                counts["edits"][ninth] += 1
                ninths.append(ninth)
            counts["both"][max(ninths)] += 1
    for group in data.values():
        for counts in group["methods"].values():
            for key, hist in counts.items():
                counts[key] = list(accumulate(hist))
    return data


def render() -> str:
    fields = json.dumps(series(), separators=(",", ":"))
    return TEMPLATE.read_text(encoding="utf-8").replace("__COUNTS__", fields)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    file = cli.parse_args().out
    if (
        file.is_symlink()
        or file.suffix.lower() != ".html"
        or file.resolve() == TEMPLATE.resolve()
    ):
        cli.error("Choose an HTML output file distinct from the template.")
    content = render()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")
