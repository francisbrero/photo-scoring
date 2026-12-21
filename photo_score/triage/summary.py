"""Aggregate evidence for the actual test, separate from hypothetical rankings."""

from pydantic import BaseModel

from photo_score.storage.cache import TestIssue
from photo_score.triage.comparison import ranking_name
from photo_score.triage.keepers import KeeperReport, keeper_percent


class SummaryGroup(BaseModel):
    """Only photo IDs outside the initial selection can incur extra review cost."""

    target: int
    eligible: list[str]
    report: KeeperReport


def opening_matches(reports: list[KeeperReport]) -> str | None:
    """Keep the editor's opening separate from recall of the complete edit."""
    groups = [r.strongest for r in reports if r.strongest]
    if len(groups) != len(reports) or len({g.count for g in groups}) != 1:
        return None
    size = groups[0].count
    count = size * len(groups)
    hits = sum(g.in_shortlist for g in groups)
    rows = []
    if all(g.same_size_hits is not None for g in groups):
        overlap = sum(g.same_size_hits or 0 for g in groups)
        rows.append(f"Top {size} vs strongest {size}  {overlap}/{count}.")
    if len(reports) > 1 and all(r.same_size_hits is not None for r in reports):
        picks = sum(r.keeper_count for r in reports)
        shared = sum(r.same_size_hits or 0 for r in reports)
        rows.append(
            f"Equal-size overlap  {shared}/{picks} in the top {reports[0].keeper_count}."
        )
    rows.append(f"Strongest picks in initial shortlist  {hits}/{count}.")
    return " ".join(rows)


def edit_matches(reports: list[KeeperReport]) -> str | None:
    """Keep the original denominator and the much smaller shared set distinct."""
    edits = [r.other_edits for r in reports if r.other_edits is not None]
    if not edits or len(edits) != len(reports):
        return None
    size = sum(r.keeper_count for r in reports)
    shared = sum(len(e.unanimous_ids) for e in edits)
    found = sum(e.unanimous_hits for e in edits)
    common = (
        f"Unanimous picks found {found}/{shared}." if shared else "No unanimous picks."
    )
    return (
        f"AI edits on the initial shortlist  First (target) {sum(r.hits for r in reports)}/{size}. "
        f"Second {sum(e.second_hits for e in edits)}/{size}. "
        f"Shuffled {sum(e.shuffled_hits for e in edits)}/{size}. {common}"
    )


def folder_matches(reports: list[KeeperReport]) -> str | None:
    """Compare like-sized tests without pooling away an unmeasured folder."""
    sizes = {(r.total_input, r.keeper_count) for r in reports}
    if len(reports) < 2 or len(sizes) != 1 or not reports[0].keeper_count:
        return None
    hits = sum(r.hits for r in reports)
    picks = sum(r.keeper_count for r in reports)
    text = f"Initial matches  {hits}/{picks} ({keeper_percent(hits / picks)} overall)."
    return "\n".join(
        filter(None, (text, opening_matches(reports), edit_matches(reports)))
    )


def _verdict(
    report: KeeperReport, spent: int, previews: str, issue: TestIssue | None
) -> str:
    if not report.keeper_count:
        return "Unmeasured (no keepers)"
    if issue:
        return "Exploratory comparison"
    if previews == "failed":
        return "Previews unavailable"
    if not report.feasible:
        return "Too many keepers for this budget"
    if spent > report.budget:
        return "Over 30% budget"
    if not report.passed:
        return "Below 90% recall"
    if previews == "unchecked":
        return "Numeric thresholds met at export (CLI)"
    if previews != "loaded":
        return "Check all previews to confirm"
    return "Target met"


def keeper_summary(
    reports: list[SummaryGroup],
    *,
    mode: str,
    criteria: str,
    grouped: bool,
    per_folder: bool,
    blind: bool,
    issue: TestIssue | None,
    extras: set[str] | None = None,
    loaded: set[int] | None = None,
    failed: set[int] | None = None,
) -> str:
    """Never include paths, file IDs, individual decisions or alternative rankings."""
    method = ranking_name(mode, criteria)
    if criteria == "quality":
        method += " (Qwen)" if mode == "local" else " (Quick)"
    lines = [
        "Photo Scorer keeper test",
        f"Method  {method}",
        f"Burst grouping  {'on' if grouped else 'off'}",
        f"Keeper source  {'Sealed blind review' if blind else 'Original copies'}",
        "Goal  Find at least 90% of keepers within 30% of each collection.",
        "Extra photos count toward review cost. Only initial matches count as hits.",
    ]
    if issue == "ranking":
        lines.append(
            "Exploratory. An earlier setup, split, budget or order differed, or comparisons came first."
        )
    elif issue:
        lines.append(
            "Exploratory. Choices changed or some photos were already scored or ranked."
        )
    else:
        lines.append(
            "Only independent choices on held-out photos can confirm this test."
        )
    if loaded is None:
        lines.append(
            "CLI snapshot at export. Includes extra frames already opened in the same "
            "desktop test. Viewing outside the app and preview loading are untracked."
        )
    if per_folder:
        lines.append(
            "Folder numbers follow the order shown. Each limit applies separately."
        )
    met = 0
    header = len(lines)
    for index, scope in enumerate(reports):
        report = scope.report
        extra = sum(key in extras for key in scope.eligible) if extras else 0
        spent = report.reviewed + extra
        if report.passed and spent <= report.budget:
            met += 1
        if loaded is None:
            previews = "unchecked"
        elif not report.reviewed:
            previews = "empty shortlist"
        elif failed and index in failed:
            previews = "failed"
        else:
            previews = "loaded" if index in loaded else "pending"
        title = f"Folder {index + 1}" if per_folder else "Collection"
        lines.extend(
            [
                "",
                f"{title}  {_verdict(report, spent, previews, issue)}",
                f"Review  {spent}/{report.total_input} photos ({keeper_percent(spent / report.total_input)}). Limit {report.budget}.",
                f"Initial shortlist  {report.reviewed}. Requested slots {scope.target}. Extra photos {extra}.",
                f"Initial previews  {previews}. Unscored originals {report.unscored}.",
            ]
        )
        if report.keeper_count:
            missing = sum(rank is None for rank in report.keeper_ranks.values())
            needed = report.min_review_for_90
            lines.extend(
                [
                    f"Exact keeper recall  {report.hits}/{report.keeper_count} ({keeper_percent(report.recall)}). Required hits {report.needed_hits}.",
                    f"Missed keepers  {report.misses}, including {missing} unscored.",
                    f"Photos needed for 90% recall  {needed if needed is not None else 'unreachable in the scored list'}.",
                ]
            )
            if report.same_size_hits is not None:
                lines.append(
                    f"Equal-size overlap  {report.same_size_hits}/{report.keeper_count} "
                    f"in the top {report.keeper_count}."
                )
            if opening := opening_matches([report]):
                lines.append(opening)
            if edits := edit_matches([report]):
                lines.append(edits)
    if per_folder:
        totals = folder_matches([scope.report for scope in reports])
        if totals:
            lines.insert(
                header,
                f"By count  {met}/{len(reports)} folders at 90% recall or above within budget. {totals}",
            )
    return "\n".join(lines) + "\n"
