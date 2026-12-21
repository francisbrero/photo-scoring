"""Run one preselected offline method with independent budgets per shoot."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import primary_hash
from photo_score.triage.keepers import KeeperReport, evaluate_keepers
from photo_score.triage.local import folder_sets
from photo_score.triage.reference import collection_digest, collection_id
from photo_score.triage.selection import Selection, rank_photos
from photo_score.triage.selector import target_size
from photo_score.triage.travel import OtherEdits


def layout_id(records: list[ImageRecord]) -> str:
    """Bind the split to set membership, independent of paths and folder names."""
    return collection_digest(
        collection_id(rows) for rows in folder_sets(records).values()
    )


@dataclass(frozen=True)
class Collection:
    name: str
    records: list[ImageRecord]
    target: int

    def keepers(self, reference: set[str]) -> list[str]:
        return [r.image_id for r in self.records if r.image_id in reference]


def collections(
    records: list[ImageRecord], target: str, *, per_folder: bool
) -> list[Collection]:
    scopes = folder_sets(records) if per_folder else {".": records}
    return [
        Collection(name, rows, target_size(target, len(rows), allow_zero=per_folder))
        for name, rows in scopes.items()
    ]


@dataclass(frozen=True)
class Shortlist:
    scope: Collection
    ranking: Selection

    @property
    def picks(self) -> list[ImageRecord]:
        return self.ranking.ordered[: self.scope.target]

    def evaluate(
        self,
        reference: set[str],
        *,
        strongest: set[str] | None = None,
        other_edits: OtherEdits | None = None,
    ) -> KeeperReport:
        report = evaluate_keepers(
            [r.image_id for r in self.scope.records],
            self.scope.keepers(reference),
            [r.image_id for r in self.ranking.ordered],
            reviewed=len(self.picks),
            before_grouping=self.ranking.before_grouping,
            strongest_ids=self.scope.keepers(strongest) if strongest else None,
        )
        if other_edits is not None:
            report.other_edits = other_edits.compare(
                set(report.keeper_ranks), {photo.image_id for photo in self.picks}
            )
        return report


def rank_collections(
    scopes: list[Collection],
    ratings: dict[str, float],
    cache: Cache,
    *,
    group_similar: bool,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[Shortlist]:
    """Keep grouping and cutoff local to each collection. Never read labels."""
    result = []
    offset = 0

    def advance(i: int, _n: int) -> None:
        if progress:
            progress(offset + i, len(ratings))

    for scope in scopes:
        if cancelled and cancelled():
            return []
        subset = {
            r.image_id: ratings[r.image_id]
            for r in scope.records
            if r.image_id in ratings
        }
        ranking = rank_photos(
            scope.records,
            subset,
            cache,
            group_similar=group_similar,
            progress=advance,
            cancelled=cancelled,
        )
        offset += len(subset)
        result.append(Shortlist(scope, ranking))
    return result


def trial_hash(
    results: list[Shortlist], mode: str, criteria: str, grouped: bool
) -> bytes:
    """Seal the method, budgets, memberships and orders, including empty lists."""
    commitments = [
        primary_hash(mode, criteria, grouped, row.scope.target, row.ranking.ordered)
        for row in results
    ]
    if len(results) == 1:
        return commitments[0]  # Preserve existing single-collection trials.
    pairs = sorted(
        bytes.fromhex(collection_id(row.scope.records)) + digest
        for row, digest in zip(results, commitments, strict=True)
    )
    return hashlib.sha256(b"folders-v1" + b"".join(pairs)).digest()
