"""Measure exact keeper recovery against a fixed, independent selection."""

from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, computed_field


def keeper_percent(fraction: float | None) -> str:
    """Keep rounding from implying that an exact review threshold was met."""
    if fraction is None:
        return "n/a"
    # Match the desktop's Intl.NumberFormat, including decimal half ties.
    # Keep one trailing digit for whole percentages in the CLI and text export.
    rounded = (Decimal(str(fraction)) * 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if fraction < 0.9 and rounded == 90:
        return "<90%"
    if fraction > 0.3 and rounded == 30:
        return ">30%"
    if fraction < 1 and rounded == 100:
        return "<100%"
    if fraction > 0 and rounded == 0:
        return ">0%"
    return str(rounded).removesuffix("0") + "%"


class GroupingEffect(BaseModel):
    """Keepers crossing the original cutoff, with their ranks before grouping."""

    replaced: int
    gained: dict[str, int]
    lost: dict[str, int]


class StrongestMatches(BaseModel):
    """Compare the editor's opening with two prefixes of the same ranking."""

    count: int
    same_size_hits: int | None
    in_shortlist: int


class EditAgreement(BaseModel):
    """Supplementary counts for the same shortlist against two further edits."""

    second_hits: int
    shuffled_hits: int
    unanimous_ids: list[str]
    unanimous_hits: int


class KeeperReport(BaseModel):
    """Fractions use the 0–1 scale. No positive labels means no verdict."""

    total_input: int
    keeper_count: int
    budget: int
    reviewed: int
    hits: int
    misses: int
    unscored: int
    needed_hits: int
    keeper_ranks: dict[str, int | None]
    missed_ids: list[str]
    unscored_ids: list[str]
    review_fraction: float
    recall: float | None
    precision: float | None
    min_review_for_90: int | None
    feasible: bool | None
    passed: bool | None
    grouping: GroupingEffect | None = None
    strongest: StrongestMatches | None = None
    other_edits: EditAgreement | None = None

    @computed_field
    @property
    def same_size_hits(self) -> int | None:
        """Exact overlap if the app chose as many photos as the editor did."""
        if (
            not self.keeper_count
            or self.total_input - self.unscored < self.keeper_count
        ):
            return None
        return sum(
            rank is not None and rank <= self.keeper_count
            for rank in self.keeper_ranks.values()
        )


def _unique_ids(ids: list[str], name: str) -> set[str]:
    if not isinstance(ids, list) or any(
        not isinstance(item, str) or not item.strip() for item in ids
    ):
        raise ValueError(f"{name} must be a list of non-empty photo IDs.")
    unique = set(ids)
    if len(unique) != len(ids):
        raise ValueError(f"{name} contains duplicate photo IDs.")
    return unique


def evaluate_keepers(
    input_ids: list[str],
    keeper_ids: list[str],
    ranked_ids: list[str],
    *,
    reviewed: int | None = None,
    before_grouping: list[str] | None = None,
    strongest_ids: list[str] | None = None,
) -> KeeperReport:
    """Compare a prefix of a full ranking with a completed keeper selection.

    Count each distinct input once, including photos that failed scoring. Supply
    every scored ID in display order. An explicit reviewed count can exceed the
    30% budget for diagnostics. Feasibility measures whether the budget could
    fit the required hits even with perfect scoring. The minimum prefix is
    unknown when too many keepers went unscored.
    """
    inputs = _unique_ids(input_ids, "input_ids")
    keepers = _unique_ids(keeper_ids, "keeper_ids")
    ranked = _unique_ids(ranked_ids, "ranked_ids")
    if not inputs:
        raise ValueError("Provide at least one distinct input photo.")
    if not keepers <= inputs or not ranked <= inputs:
        raise ValueError("Every keeper and ranked photo must belong to the input.")

    # Use integer arithmetic at both boundaries, even for very small albums.
    budget = len(inputs) * 3 // 10
    needed = (len(keepers) * 9 + 9) // 10
    if reviewed is None:
        reviewed = min(budget, len(ranked))
    if type(reviewed) is not int or not 0 <= reviewed <= len(ranked):
        raise ValueError("Reviewed count must be between zero and the ranked count.")

    grouping = None
    if before_grouping is not None:
        if _unique_ids(before_grouping, "before_grouping") != ranked:
            raise ValueError("Grouping must preserve the set of scored photos.")
        previous = {key: i for i, key in enumerate(before_grouping, 1)}
        initial = set(before_grouping[:reviewed])
        shown = set(ranked_ids[:reviewed])
        grouping = GroupingEffect(
            replaced=len(initial - shown),
            gained={
                key: previous[key]
                for key in ranked_ids[:reviewed]
                if key in keepers and key not in initial
            },
            lost={
                key: previous[key]
                for key in before_grouping[:reviewed]
                if key in keepers and key not in shown
            },
        )

    # Keep one-based positions in the actual display order, including any
    # burst deferrals. List near misses first and unscored originals last.
    ranks = {photo: i for i, photo in enumerate(ranked_ids, 1) if photo in keepers}
    positions = list(ranks.values())
    missed = [photo for photo, rank in ranks.items() if rank > reviewed]
    missed.extend(photo for photo in keeper_ids if photo not in ranked)
    unscored = [photo for photo in input_ids if photo not in ranked]
    hits = len(keepers) - len(missed)
    strongest = None
    if strongest_ids is not None:
        opening = _unique_ids(strongest_ids, "strongest_ids")
        if not opening <= keepers:
            raise ValueError("The strongest choices must be part of the edit.")
        if opening:
            size = len(opening)
            strongest = StrongestMatches(
                count=size,
                same_size_hits=len(opening.intersection(ranked_ids[:size]))
                if size <= len(ranked)
                else None,
                in_shortlist=len(opening.intersection(ranked_ids[:reviewed])),
            )
    return KeeperReport(
        total_input=len(inputs),
        keeper_count=len(keepers),
        budget=budget,
        reviewed=reviewed,
        hits=hits,
        misses=len(missed),
        unscored=len(unscored),
        needed_hits=needed,
        keeper_ranks={photo: ranks.get(photo) for photo in keeper_ids},
        missed_ids=missed,
        unscored_ids=unscored,
        review_fraction=reviewed / len(inputs),
        recall=hits / len(keepers) if keepers else None,
        precision=hits / reviewed if keepers and reviewed else None,
        min_review_for_90=positions[needed - 1]
        if 0 < needed <= len(positions)
        else None,
        feasible=needed <= budget if keepers else None,
        passed=reviewed <= budget and hits >= needed if keepers else None,
        grouping=grouping,
        strongest=strongest,
    )
