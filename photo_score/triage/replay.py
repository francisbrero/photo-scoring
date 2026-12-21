"""An offline comparison of five rankings against three saved travel edits."""

import json
from hashlib import sha256
from pathlib import Path

DATA = Path(__file__).with_name("_twelve.json")
EDITS = {"primary": "Original picks", "same": "Same order", "shuffled": "Shuffled"}


def read() -> str:
    """Fail closed. This replay never falls back to a model or the user's cache."""
    try:
        data = DATA.read_bytes().replace(b"\r\n", b"\n")
        digest = DATA.with_suffix(".sha256").read_text(encoding="ascii").strip()
    except OSError as exc:
        raise ValueError(
            "The fixed travel comparison is missing. Reinstall Photo Scorer."
        ) from exc
    if sha256(data).hexdigest() != digest:
        raise ValueError("The fixed travel comparison changed. Reinstall Photo Scorer.")
    return data.decode("utf-8").strip()


def compare(top: str = "30%", edit: str = "primary", trip: int | None = None) -> dict:
    """Count exact matches. The top-five and top-ten columns stay fixed."""
    value = top.strip().removesuffix("%")
    if value not in {str(n) for n in range(5, 101, 5)}:
        raise ValueError("Choose a review budget from 5% to 100% in steps of 5%.")
    if edit not in (*EDITS, "all"):
        raise ValueError("Choose primary, same, shuffled or all.")
    if trip is not None and trip not in range(84, 96):
        raise ValueError("Choose a trip number from 84 to 95.")
    records = json.loads(read())
    slots = int(value)
    keys = [f"z{trip:03}"] if trip is not None else list(records["primary"])
    results = {}
    for name in EDITS if edit == "all" else (edit,):
        trips = [records[name][key]["plain"] for key in keys]
        rankings = {}
        for method in trips[0]:
            rows = [t[method] for t in trips]
            found = [r["hits"][slots // 5 - 1] for r in rows]
            rankings[method] = {
                "five_in_five": sum(r["five_best_in_five"] for r in rows),
                "ten_in_ten": sum(r["hits"][1] for r in rows),
                "found": sum(found),
                "trips_at_nine": sum(n >= 9 for n in found),
                "reviews_for_nine_on_every_trip": max(r["needed"] for r in rows),
            }
        results[name] = rankings
    return {
        "trips": [int(key[1:]) for key in keys],
        "budget_percent": slots,
        "within_budget": slots <= 30,
        "reviewed": slots * len(keys),
        "picks_per_edit": 10 * len(keys),
        "edits": results,
    }


def table(result: dict) -> str:
    n = len(result["trips"])
    scope = f"Trip {result['trips'][0]}" if n == 1 else "12 trips"
    slots = result["budget_percent"]
    picks = result["picks_per_edit"]
    lines = [
        f"{scope} · {slots} of 100 per trip · {result['reviewed']} photos reviewed",
        "Fixed AI edits and rankings. No photos, models or cache needed.",
        "Top 5 and Top 10 count matches at equal sizes. Found counts exact picks in the review budget.",
    ]
    if not result["within_budget"]:
        lines.append("Over the 30% review limit.")
    for name, rankings in result["edits"].items():
        lines.append(
            f"\n{EDITS[name]} · {'Target' if name == 'primary' else 'Comparison'}"
        )
        lines.append(
            f"{'Ranking':<19}{'Top 5':>9}{'Top 10':>9}{'Found':>10}{'Recall':>9}{'Trips ≥9':>11}"
        )
        for method, row in rankings.items():
            found = row["found"]
            five = f"{row['five_in_five']}/{n * 5}"
            ten = f"{row['ten_in_ten']}/{picks}"
            nine = f"{row['trips_at_nine']}/{n}"
            lines.append(
                f"{method:<19}{five:>9}{ten:>9}{f'{found}/{picks}':>10}{found / picks:>9.1%}{nine:>11}"
            )
    return "\n".join(lines)
