"""Compare the five-picture edit to 0.6.4 on the frozen 90-day reserve trips."""

import argparse
import json
from collections import Counter
from pathlib import Path

from photo_score.storage.cache import Cache

from . import (
    contender_audit,
    editor,
    editor_albums,
    expansion,
    expansion_albums,
    repeatability,
    scale,
    supplement,
    visual_audit,
)
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .snapshot import serialize

CANDIDATE = "SigLIP + Qwen · Opening"
BASELINE = "SigLIP + Qwen · 0.6.4"
CONTROL = "SigLIP · 0.6.2"


def _read(name: str) -> dict:
    file = Path(__file__).with_name(f"opening-{name}.json")
    return json.loads(file.read_text(encoding="utf-8"))


def manifest() -> dict:
    rows = _read("trips")
    if not 0 < len(rows) <= 26 or set(rows) != {
        f"z{i:03}" for i in range(46, 46 + len(rows))
    }:
        raise ValueError("Expected the next reserve trips, beginning at z046.")
    reserve = (
        expansion_albums.manifest(reserve=True)
        | contender_audit.manifest()
        | visual_audit.manifest()
    )
    prior = (
        reserve
        | editor_albums.development()
        | editor_albums.audit_trips()
        | expansion_albums.manifest()
        | supplement.manifest()
        | scale.manifest()
    )
    scale.validate_sources(rows, prior)
    eligible = {entry["region"] for entry in reserve.values()}
    counts = Counter(entry["region"] for entry in rows.values())
    if not counts.keys() <= eligible or any(
        n > 2 or int(region[:8], 16) % 5 for region, n in counts.items()
    ):
        raise ValueError("Expected at most two new contributors per reserve region.")
    return dict(sorted(rows.items()))


def references(keys: set[str]) -> tuple[dict, dict]:
    """Validate all three edits before using any part of the follow-up lists."""
    primary = _read("edits")
    others = _read("repeats")
    if primary.keys() != keys or others.keys() != keys:
        raise ValueError("A reference is missing or belongs to a different trip.")
    for key in primary:
        if set(primary[key]) != {"primary"} or set(others[key]) != {"same", "shuffled"}:
            raise ValueError("Expected the frozen primary, same and shuffled edits.")
        repeatability._check(primary[key]["primary"], 10)
        for row in others[key].values():
            repeatability._check(row, 30)
    return primary, others


def answers(keys: set[str]) -> dict:
    primary, others = references(keys)
    return {
        key: edit | {name: row[:10] for name, row in others[key].items()}
        for key, edit in primary.items()
    }


def pairs(views, order: list[int]) -> int:
    """Count each close pair at most once among the first five."""
    vision, pooled = views[:2]
    first = order[:5]
    return sum(
        1
        for k, i in enumerate(first)
        for j in first[:k]
        if vision[i, j] > 0.80 or (vision[i, j] + pooled[i, j]) / 2 > 0.80
    )


def orders(
    root: Path, trips: dict, *, control: dict | None = None
) -> tuple[dict, dict]:
    """The two orders use the same local encoders and no keeper decisions."""
    from . import fit_opening, visual_features as vf
    from .contenders import Album
    from .fit_editor import cached_album
    from .ranking import rank_collections
    from .visual_edit import VisualEdit

    if control is None:
        control = rank_collections(root, trips.items(), "apple-siglip", "keepers")
    vf.prepare(trips)
    cache = Cache(root / "eval.db")
    baseline = VisualEdit.load(visual_audit.MODEL)
    candidate = fit_opening.Opening.load(fit_opening.MODEL)
    ranked = {CANDIDATE: {}, BASELINE: {}, CONTROL: control}
    close = {CANDIDATE: {}, BASELINE: {}}
    for key, images in trips.items():
        ids = sorted(photo.image_id for photo in images)
        data = Album.from_cache(*cached_album(cache, ids, key, use_siglip=True))
        views = vf.read(vf.ROOT / vf.REVISION / "features" / f"{key}.npz", ids)
        before = baseline.order(data, views)
        after = candidate.order(data, views, before)
        for label, sequence in ((CANDIDATE, after), (BASELINE, before)):
            ranked[label][key] = sequence
            close[label][key] = pairs(
                data.similarities, [ids.index(f) for f in sequence[:5]]
            )
    return ranked, close


def compare_short_edits(
    ids: dict,
    ranked: dict,
    edits: dict,
    close: dict,
    *,
    baseline: str,
    candidate: str,
    prefix: int,
) -> dict:
    """Use only the first reference to decide whether to offer the short edit."""
    if baseline == candidate or prefix not in (15, 30):
        raise ValueError("Expected two rankings and a protected boundary of 15 or 30.")
    if not {baseline, candidate} <= ranked.keys() or any(
        rows.keys() != ids.keys() for rows in ranked.values()
    ):
        raise ValueError("Expected complete orders for both models.")
    for key, frames in ids.items():
        before, after = ranked[baseline][key], ranked[candidate][key]
        if (
            any(sorted(rows[key]) != sorted(frames) for rows in ranked.values())
            or before[prefix:] != after[prefix:]
        ):
            raise ValueError(f"Incomplete ranking or changed protected set on {key}.")
    if close.keys() != {candidate, baseline} or any(
        row.keys() != ids.keys()
        or any(type(n) is not int or not 0 <= n <= 10 for n in row.values())
        for row in close.values()
    ):
        raise ValueError("Expected the pair count from both methods on every trip.")
    scores = {
        label: expansion.evaluate(ids, rows, edits) for label, rows in ranked.items()
    }
    a, b = [scores[k]["primary"]["total"] for k in (baseline, candidate)]
    passed = (
        b["five_best_in_five"] > a["five_best_in_five"]
        and b["hits_in_ten"] >= a["hits_in_ten"]
        and sum(close[candidate].values()) <= sum(close[baseline].values())
    )
    return {
        "passed_short_edit_checks": passed,
        "met_recall_goal": b["passed"] == len(ids),
        "pairs": close,
        "scores": scores,
    }


def compare(ids: dict, ranked: dict, edits: dict, close: dict) -> dict:
    return compare_short_edits(
        ids, ranked, edits, close, baseline=BASELINE, candidate=CANDIDATE, prefix=15
    )


def changes(
    scores: dict,
    *,
    baseline: str = BASELINE,
    candidate: str = CANDIDATE,
    seed: int = 20261220,
) -> dict:
    """Bootstrap whole trips, pairing the two methods at every budget."""
    import numpy as np

    before = scores[baseline]["primary"]["trips"]
    after = scores[candidate]["primary"]["trips"]
    rng = np.random.default_rng(seed)
    sample = rng.integers(len(before), size=(20_000, len(before)))
    result = {}
    for metric, size in (("five_best_in_five", 5), ("hits_in_ten", 10)):
        delta = np.array([after[k][metric] - before[k][metric] for k in sorted(before)])
        points = delta * (100 / size)
        means = points[sample].mean(axis=1)
        result[metric] = {
            "percentage_points": round(float(points.mean()), 2),
            "interval_95": np.percentile(means, [2.5, 97.5]).round(2).tolist(),
            "better": int((delta > 0).sum()),
            "same": int((delta == 0).sum()),
            "worse": int((delta < 0).sum()),
        }
    return result


def agreement(trips: dict, edits: dict) -> dict:
    """Keep the original denominator even when the editors disagree."""
    repeats = _read("repeats")
    rows = [
        repeatability.compare(edits[k]["primary"], repeats[k], row["ranks"])
        for k, row in trips.items()
    ]
    return {
        label: {
            metric: sum(row[label][metric] for row in rows) for metric in rows[0][label]
        }
        for label in rows[0]
    }


def batches(trips: dict) -> dict[str, list[str]]:
    """Keep the CLI and desktop batch boundaries stable across replays."""
    from .replay_folders import OPENING

    keys = sorted(trips)
    return dict(zip(OPENING, (keys[:12], keys[12:]), strict=True))


def export_replay(root: Path, dest: Path, trips: dict, ranked: dict) -> None:
    """Make a Check my picks batch at 30%, where both combined models agree."""
    from . import replay_folders
    from .ranking import rank_collections

    orders = {
        visual_audit.CANDIDATE: ranked[CANDIDATE],
        contender_audit.CANDIDATE: ranked[CONTROL],
        visual_audit.CONTROL: rank_collections(root, trips.items(), "apple", "keepers"),
    }
    replay_folders.write(
        dest,
        batches(trips),
        trips,
        *references(set(trips)),
        orders,
    )


def run(
    root: Path = EXPANSION,
    gallery: Path | None = None,
    *,
    curves: bool = False,
    replay: Path | None = None,
) -> dict:
    trips = editor.load_trips(expansion_albums.folders(root, manifest()))
    ranked, close = orders(root, trips)
    edits = answers(set(trips))
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    result = compare(ids, ranked, edits, close)
    if curves:
        return contender_audit.curves(root, trips, ranked, edits)
    if replay:
        export_replay(root, replay, trips, ranked)
    result["changes"] = changes(result["scores"])
    result["agreement"] = agreement(
        result["scores"][CANDIDATE]["primary"]["trips"], edits
    )
    if gallery:
        previews = [
            album(
                f"Trip {int(key[1:])}",
                photos,
                editor.reference(ids[key], edits[key]["primary"]),
                {label: rows[key] for label, rows in ranked.items()},
                repeats={
                    name: editor.reference(ids[key], edits[key][name])
                    for name in ("same", "shuffled")
                },
                preview_size=460,
            )
            for key, photos in trips.items()
        ]
        write_gallery(
            gallery,
            previews,
            "Compare the new opening five with 0.6.4. The two rankings contain "
            "exactly the same photographs at 15 slots and beyond. The goal is "
            "nine exact matches in 30 slots on each trip.",
            replay=True,
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--curves", action="store_true")
    mode.add_argument("--export-picks", action="store_true")
    mode.add_argument("--download-from", type=Path)
    mode.add_argument("--gallery", type=Path)
    mode.add_argument("--replay-folders", type=Path)
    args = parser.parse_args()
    if args.export_picks:
        expansion_albums.copy_picks(
            EXPANSION, manifest(), _read("edits"), EXPANSION / "opening-keepers"
        )
    elif args.verify or args.download_from:
        expansion_albums.prepare_albums(EXPANSION, manifest(), args.download_from)
    elif args.curves:
        print(serialize(run(curves=True)))
    else:
        print(
            json.dumps(run(gallery=args.gallery, replay=args.replay_folders), indent=2)
        )
