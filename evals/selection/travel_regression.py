"""Replay the public travel tests. Historical replays are descriptive only."""

import argparse
import json
from collections import Counter
from pathlib import Path

from photo_score.triage.comparison import ranking_name
from photo_score.triage.local import CRITERIA

from . import (
    contender_audit,
    coverage_audit,
    editor,
    editor_albums,
    editor_gallery,
    expansion,
    expansion_albums,
    frozen_inputs,
    opening_audit,
    repeatability,
    visual_audit,
)
from .ranking import rank_060, rank_collections


def summarize(rows: dict[str, dict]) -> dict:
    """Compare the same exact choices at each budget and keep each trip visible."""
    trips = list(rows.values())
    if not trips or any(row["unscored"] or row["reviewed"] != 30 for row in trips):
        raise ValueError("The travel replay needs complete rankings at 30%.")
    ranks = [rank for row in trips for rank in row["ranks"]]
    strongest = sum(rank <= 30 for row in trips for rank in row["ranks"][:5])
    return {
        "trips": len(trips),
        "passed": sum(row["passed"] for row in trips),
        "strongest_in_five": sum(row["five_best_in_five"] for row in trips),
        "hits_in_ten": sum(row["hits_in_ten"] for row in trips),
        "strongest_in_30": strongest,
        "hits_in_30": sum(row["hits"] for row in trips),
        "reviews_for_pooled_90": sorted(ranks)[9 * len(trips) - 1],
        "reviews_for_every_trip": max(row["ninth"] for row in trips),
        "hits_by_trip": {k: row["hits"] for k, row in rows.items()},
    }


def follow_up_edits(*, visual: bool) -> dict:
    """Load both independent lists for every trip in the requested replay."""
    file = Path(__file__).with_name("original-repeats.json")
    earliest = json.loads(file.read_text(encoding="utf-8"))
    if (
        earliest.keys()
        != editor.choices(test=True).keys() | editor.audit_choices().keys()
    ):
        raise ValueError("Incomplete follow-up edits for the first eight trips.")
    edits = (
        earliest
        | repeatability.repeat_edits()
        | repeatability.repeat_edits(second_pass=True)
    )
    if visual:
        edits.update(repeatability.repeat_edits(visual=True))
    return edits


def summarize_repeats(ids: dict, orders: dict, edits: dict, repeats: dict) -> dict:
    """Score one ranking against three edits. Keep the primary denominator fixed."""
    if edits.keys() != repeats.keys():
        raise ValueError("Expected follow-up edits on the same trips.")
    scores = repeatability.app_comparison(ids, orders, edits, repeats)
    stats = {label: summarize(row["trips"]) for label, row in scores.items()}
    shared = {order: Counter() for order in repeatability.ORDERS}
    votes = {n: {"picks": 0, "hits": 0} for n in range(3)}
    for key, row in scores["primary"]["trips"].items():
        primary = edits[key]["primary"]
        comparison = repeatability.compare(primary, repeats[key], row["ranks"])
        for order, summary in shared.items():
            summary.update(comparison[order])
        for pick, rank in zip(primary, row["ranks"], strict=True):
            other_votes = sum(pick in cells[:10] for cells in repeats[key].values())
            votes[other_votes]["picks"] += 1
            votes[other_votes]["hits"] += rank <= 30
    return {
        "app_against_each": stats,
        "passed_all_three": sum(
            all(item["hits_by_trip"][key] >= 9 for item in stats.values())
            for key in ids
        ),
        "primary_by_other_votes": votes,
        "other_editors_against_primary": shared,
    }


def historical_orders(
    early: dict, extra: dict, *, controls: bool, visual: bool, opening: bool
) -> dict:
    """Keep earlier version comparisons independent of the scene models."""
    rankings = {}
    root = expansion_albums.EXPANSION
    for folder, photos in ((editor_albums.ROOT, early), (root, extra)):
        orders = contender_audit.orders(folder, None, photos)
        if opening:
            combined, _ = opening_audit.orders(
                folder, photos, control=orders[contender_audit.CANDIDATE]
            )
            orders[visual_audit.CANDIDATE] = combined[opening_audit.CANDIDATE]
            orders[opening_audit.BASELINE] = combined[opening_audit.BASELINE]
        elif visual:
            orders[visual_audit.CANDIDATE] = visual_audit.visual_order(
                folder, visual_audit.MODEL, photos
            )
        orders["SigLIP · 0.6.0"] = rank_060(
            folder, photos.items(), "apple-siglip", "keepers"
        )
        if controls:
            for mode in (
                "apple-highlights",
                "curator",
                "apple-curator",
                "apple-editor",
            ):
                orders[ranking_name(mode, "keepers")] = rank_collections(
                    folder, photos.items(), mode, "keepers"
                )
            for criterion in CRITERIA:
                orders[ranking_name("quick", criterion)] = rank_collections(
                    folder, photos.items(), "quick", criterion
                )
        for name, rows in orders.items():
            rankings.setdefault(name, {}).update(rows)
    return rankings


def replay_curves(
    ids: dict, rankings: dict, edits: dict, repeats: dict, photos: dict | None
) -> dict:
    """Make aggregate-only report data for each edit of the same four rankings."""
    from photo_score.storage.cache import Cache
    from photo_score.triage.selection import prioritize_groups, visual_groups

    from .snapshot import travel_snapshot

    groups = coverage_audit._read("groups")
    if groups.keys() != ids.keys() or repeats.keys() != ids.keys():
        raise ValueError("Expected group and editor data on every replay trip.")
    if photos is not None:
        cache = Cache(editor_albums.ROOT / "coverage-history" / "eval.db")
    results = {name: {} for name in ("primary", *repeatability.ORDERS)}
    for key, frames in ids.items():
        ordered = sorted(frames)
        used = [i for row in groups[key] for i in row]
        repeatability._check(used, len(used))
        if any(len(row) < 2 for row in groups[key]):
            raise ValueError("Only groups with multiple frames should be saved.")
        stacks = [[ordered[i - 1] for i in row] for row in groups[key]]
        if photos is not None:
            live = [g for g in visual_groups(photos[key], cache) if len(g) > 1]
            if live != stacks:
                raise ValueError(f"Different visual groups on {key}.")
        plain = {method: rows[key] for method, rows in rankings.items()}
        grouped = {m: prioritize_groups(o, stacks)[0] for m, o in plain.items()}
        orders = {"plain": plain}
        if grouped != plain:
            orders["grouped"] = grouped
        references = {"primary": edits[key]["primary"], **repeats[key]}
        for name, result in results.items():
            cells = references[name]
            repeatability._check(cells, 10 if name == "primary" else 30)
            picks = editor.reference(ordered, cells[:10])
            result[key] = travel_snapshot(ordered, picks, orders)
    return results


def run(
    *,
    controls: bool = False,
    visual: bool = False,
    opening: bool = False,
    coverage: bool = False,
    frozen: bool = False,
    curves: bool = False,
    gallery: Path | None = None,
    repeats: bool = False,
    replay_folders: Path | None = None,
) -> dict:
    if frozen and (gallery or replay_folders):
        raise ValueError("Gallery and replay folders require the real photographs.")
    if curves and (gallery or replay_folders):
        raise ValueError("Export the report curves separately from private files.")
    if frozen or curves:
        coverage = True
    if frozen:
        frozen_inputs.verify()
    if coverage:
        if controls:
            raise ValueError("Scene coverage compares four fixed travel methods.")
        opening = True
    if opening or replay_folders is not None:
        visual = repeats = True
    if replay_folders is not None and (
        replay_folders.exists() or replay_folders.is_symlink()
    ):
        raise FileExistsError("Choose a new folder for the private replay.")

    first = editor.choices(test=True) | editor.audit_choices()
    reserve = expansion_albums.manifest(reserve=True)
    second = contender_audit.manifest()
    newest = visual_audit.manifest() if visual else {}
    recent = opening_audit.manifest() if opening else {}
    scenes = coverage_audit.manifest() if coverage else {}
    other = reserve | second | newest | recent | scenes
    if frozen:
        prior = coverage_audit._read("history")
        if prior.keys() != (first | other).keys() - scenes.keys():
            raise ValueError(
                "Expected the preceding 76 trips in the historical replay."
            )
        ids, rankings = coverage_audit.decode(
            prior | coverage_audit._read("orders"), first.keys() | other.keys()
        )
    else:
        early = editor.inputs(test=True) | editor.load_trips(
            editor_albums.folders(audit=True)
        )
        extra = editor.load_trips(
            expansion_albums.folders(expansion_albums.EXPANSION, other)
        )
        photos = early | extra
        ids = {k: [r.image_id for r in group] for k, group in photos.items()}
    count = 40 + len(newest) + len(recent) + len(scenes)
    if (
        len(ids) != count
        or ids.keys() != first.keys() | other.keys()
        or any(len(group) != 100 for group in ids.values())
        or len({i for group in ids.values() for i in group}) != count * 100
    ):
        raise ValueError(
            f"Expected {count} disjoint trips of 100 distinct photos each."
        )
    if not frozen:
        rankings = (
            coverage_audit.orders(editor_albums.ROOT / "coverage-history", photos)
            if coverage
            else historical_orders(
                early, extra, controls=controls, visual=visual, opening=opening
            )
        )
    if coverage and (
        rankings.keys() != coverage_audit.METHODS.keys()
        or any(
            rankings[coverage_audit.CANDIDATE].get(k, [])[:15]
            != rankings[coverage_audit.BASELINE].get(k, [])[:15]
            for k in ids
        )
    ):
        raise ValueError(
            "Expected all four rankings and the original first 15 choices."
        )
    edits = {k: {"primary": v} for k, v in first.items()}
    edits.update(expansion.choices(reserve=True))
    edits.update(contender_audit.answers())
    if visual:
        edits.update(visual_audit.answers())
    follow_ups = follow_up_edits(visual=visual) if repeats else None
    groups = {
        "all": ids,
        "first_eight": first,
        "trips_1_to_16": reserve,
        "trips_17_to_32": second,
    }
    if visual:
        groups["trips_33_to_45"] = newest
    if opening:
        groups.update(opening_audit.batches(recent))
        primary, others = opening_audit.references(set(recent))
        edits.update(primary)
        follow_ups.update(others)
    if coverage:
        groups["trips_69_to_83"] = scenes
        primary, others = coverage_audit.references(set(scenes))
        edits.update(primary)
        follow_ups.update(others)
    if curves:
        return replay_curves(
            ids, rankings, edits, follow_ups, None if frozen else photos
        )
    results = {}
    for name, rows in rankings.items():
        scores = expansion.evaluate(ids, rows, edits)["primary"]["trips"]
        results[name] = {
            label: summarize({k: scores[k] for k in group})
            for label, group in groups.items()
        }
        if follow_ups is not None:
            results[name]["repeats"] = summarize_repeats(ids, rows, edits, follow_ups)
    if replay_folders is not None and follow_ups is not None:
        from .replay_folders import write

        write(
            replay_folders,
            groups,
            photos,
            edits,
            follow_ups,
            rankings,
            methods=coverage_audit.METHODS if coverage else None,
        )
    if gallery:
        # The newest trial opens first. Keep each label consistent with its
        # individual report, and number the original eight separately.
        labels = {k: f"Original {i}" for i, k in enumerate(early, 1)}
        labels.update({k: f"Trip {int(k[1:])}" for k in extra})
        names = sorted(rankings, key=lambda name: -results[name]["all"]["hits_in_30"])
        albums = [
            editor_gallery.album(
                labels[k],
                photos[k],
                editor.reference(ids[k], edits[k]["primary"]),
                {name: rankings[name][k] for name in names},
                repeats=(
                    {
                        order: editor.reference(ids[k], cells[:10])
                        for order, cells in follow_ups[k].items()
                    }
                    if follow_ups is not None
                    else None
                ),
                preview_size=320,
            )
            for k in [*scenes, *recent, *newest, *second, *reserve, *early]
        ]
        latest = (
            "Only trips 33–45 were a fresh comparison for SigLIP + Qwen in 0.6.3. "
            if visual
            else ""
        )
        if opening:
            latest = (
                "Trips 33–45 tested 0.6.3. SigLIP + Qwen uses 0.6.5 here. "
                "Only trips 46–68 were new for that version. "
            )
        if coverage:
            latest = (
                "Only trips 69–83 were new for Scene coverage in 0.6.7. "
                "All 91 trips use the current rankings here. "
            )
        note = (
            " Switch AI edit to compare two more independent edits of the same photos. "
            "The shared picks are a diagnostic. Every test uses all ten choices."
            if follow_ups is not None
            else ""
        )
        editor_gallery.write_gallery(
            gallery,
            albums,
            "The original eight trips came first. Trips 1–16 tested version 0.6.1. "
            "Trips 17–32 tested version 0.6.2. "
            f"{latest}Each trip has 100 "
            f"distinct photographs and ten AI selections, strongest five first.{note}",
            replay=True,
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--visual",
        action="store_true",
        help="Add trips 33–45 and replay SigLIP + Qwen on all 53 trips. Requires the visual features or a local checkpoint.",
    )
    parser.add_argument(
        "--opening",
        action="store_true",
        help="Replay 0.6.5 and 0.6.4 on all 76 trips with all three edits. Includes --visual and --repeats.",
    )
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Replay Scene coverage, SigLIP + Qwen, SigLIP and Apple Vision on 91 trips with three independent edits.",
    )
    parser.add_argument(
        "--frozen",
        action="store_true",
        help="Recompute the 91-trip Scene coverage comparison without photos or models.",
    )
    parser.add_argument(
        "--curves",
        action="store_true",
        help="Emit the offline report counts at all budgets for all 91 trips. "
        "Use --frozen to reproduce them without images or models.",
    )
    parser.add_argument(
        "--controls",
        action="store_true",
        help="Also rank with heuristics, Travel highlights and Curator. Requires Curator.",
    )
    parser.add_argument(
        "--repeats",
        action="store_true",
        help="Also compare the same orders against two independent follow-up edits.",
    )
    parser.add_argument(
        "--gallery",
        type=Path,
        help="Write a private offline comparison to a new HTML file.",
    )
    parser.add_argument(
        "--replay-folders",
        type=Path,
        metavar="NEW_DIRECTORY",
        help="Create separate input and keeper folders for the desktop app and CLI. "
        "Includes all three edits of 53 trips, 76 with --opening or 91 with --coverage.",
    )
    args = parser.parse_args()
    result = run(**vars(args))
    if args.curves:
        from .snapshot import serialize

        print(serialize(result))
    else:
        print(json.dumps(result, indent=2))
