"""Audit how many independent shortlists contain a reference choice.

Reads fixed position lists only. The extra editors never define a hit.
"""

from collections import Counter
import json

from . import frozen_inputs

Panel = tuple[list[int], list[int], list[int], list[int]]


def _check(row: list[int], length: int) -> None:
    if (
        len(row) != length
        or any(type(i) is not int or not 1 <= i <= 100 for i in row)
        or len(set(row)) != length
    ):
        raise ValueError(f"Expected {length} distinct frame positions from 1 to 100.")


def compare(panels: dict[str, Panel], ranked: dict[str, list[int]]) -> dict:
    """Compare two ten-photo references with three separate thirty-photo lists."""
    if not panels or panels.keys() != ranked.keys():
        raise ValueError("Expected the same trips in all edits.")
    decisions = Counter()
    unique = Counter()
    trips = Counter()
    passes = Counter()
    for key, edits in panels.items():
        first, repeat, same, shuffled = edits
        for row in (first, repeat):
            _check(row, 10)
        for row in (same, shuffled, ranked[key]):
            _check(row, 30)
        app = set(ranked[key])
        extra = (set(same), set(shuffled))
        references = (set(first), set(repeat))
        for photo in references[0] | references[1]:
            n = sum(photo in x for x in extra)
            total = sum(photo in ref for ref in references)
            unique[n, total, photo in app] += 1
        passed = []
        for edit in (first, repeat):
            score = [len(set(edit) & x) for x in (app, *extra)]
            passes[score[0] >= 9, sum(t >= 9 for t in score[1:])] += 1
            passed.append(score[0] >= 9)
            for i, photo in enumerate(edit):
                n = sum(photo in x for x in extra)
                hard = sum(photo in row[:10] for row in (same, shuffled))
                decisions[n, hard, photo in app, i < 5] += 1
        trips[sum(passed)] += 1
    rows = []
    for n in range(3):

        def count(*, found=None, lead=None, top_ten=None):
            return sum(
                c
                for (support, votes, hit, early), c in decisions.items()
                if support == n
                and (found is None or found == hit)
                and (lead is None or lead == early)
                and (top_ten is None or top_ten == votes)
            )

        rows.append(
            dict(
                other_shortlists=n,
                choices=count(),
                found=count(found=True),
                missed=count(found=False),
                strongest_missed=count(found=False, lead=True),
                distinct_missed=unique[n, 1, False] + unique[n, 2, False],
                both_references_missed=unique[n, 2, False],
                missed_by_other_top_ten_votes=[
                    count(found=False, top_ten=m) for m in range(n + 1)
                ],
            )
        )
    return dict(
        trips=len(panels),
        app_trips_by_edits_at_nine=[trips[n] for n in range(3)],
        independent_lists_passing_when_app_passes=[passes[True, n] for n in range(3)],
        independent_lists_passing_when_app_fails=[passes[False, n] for n in range(3)],
        by_number_of_other_shortlists=rows,
    )


def report() -> dict:
    def locked(name: str) -> dict:
        return json.loads(frozen_inputs.read(name + ".json"))

    primary = locked("editor-choices")
    repeat = locked("editor-repeat")
    extra = locked("editor-extra-edits")
    same = locked("editor-wide")
    shuffled = locked("editor-wide-shuffled")
    first = locked("opening-orders")
    last = locked("coverage-development-tail")
    if not (
        primary.keys() == repeat.keys()
        and primary.keys().isdisjoint(extra)
        and primary.keys() | extra.keys() == last.keys() == same.keys() | {"ams"}
        and same.keys() == shuffled.keys()
        and len(same) == 141
        and last.keys() <= first.keys()
    ):
        raise ValueError("Expected all 141 development albums and the pilot.")
    panels = {}
    for k in same:
        refs = (
            (primary[k], repeat[k])
            if k in primary
            else (extra[k]["primary"], extra[k]["repeat"])
        )
        panels[k] = (*refs, same[k], shuffled[k])
    return compare(panels, {k: first[k][1] + last[k] for k in same})


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
