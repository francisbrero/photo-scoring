"""Protect the assignment and scoring of the two independent small-group edits."""

from collections import Counter

import pytest

from evals.selection import small_groups as groups


def test_each_reviewer_sees_every_trip_once_without_seeing_both_partitions():
    parts = groups.partitions()
    assert len(parts) == 141
    assert "ams" not in parts
    seen = set()
    for reviewer in (0, 1):
        tasks = groups.tasks(reviewer)
        assert len(tasks) == len(set(tasks)) == 705
        assert seen.isdisjoint(tasks)
        seen.update(tasks)
        assert Counter(k for k, _, _ in tasks) == dict.fromkeys(parts, 5)
        assert len({(k, m) for k, m, _ in tasks}) == len(parts)
        assert all(tasks[i][0] != tasks[i + 1][0] for i in range(0, 704, 2))
    assert seen == {(k, m, i) for k in parts for m in groups.METHODS for i in range(5)}


def test_group_assignment_is_deterministic_and_recovers_separated_subjects():
    np = pytest.importorskip("numpy")
    labels = np.arange(100) % 5
    same = labels[:, None] == labels
    sims = np.stack([same] * 4)
    partitions = groups.partition("example", sims)
    assert partitions == groups.partition("example", sims)
    assert partitions["similar"] != partitions["shuffle"]
    aligned = np.array(partitions["similar"]).reshape(5, 20)
    assert all(len(set(row % 5)) == 1 for row in aligned)
    sims[0, 0, 1] = True
    with pytest.raises(ValueError, match="symmetric"):
        groups.partition("example", sims)


def test_combine_keeps_the_standouts_then_the_next_two_then_the_alternatives():
    positions = list(range(100, 0, -1))
    votes = [[1, 3, 5, 8, 10, 20] for _ in range(5)]
    order = groups.combine(positions, votes)
    assert order[:5] == [100, 80, 60, 40, 20]
    assert order[5:15] == [98, 96, 78, 76, 58, 56, 38, 36, 18, 16]
    assert order[15:18] == [93, 91, 81]
    assert len(order) == len(set(order)) == 30
    for bad in (0, 1, 21, True, 6.0):
        votes[-1][-1] = bad
        with pytest.raises(ValueError):
            groups.combine(positions, votes)
    with pytest.raises(ValueError):
        groups.combine(positions, votes[:4])


def test_group_replay_matches_both_original_edits_at_each_budget():
    scores = groups.compare()
    assert set(scores) == {"release", "shuffle", "similar"}
    for method, expected in {
        "release": ((652, 1734, 2390), (1206, 1184), 153, 52),
        "shuffle": ((608, 1654, 2377), (1204, 1173), 145, 51),
        "similar": ((609, 1752, 2362), (1177, 1185), 140, 44),
    }.items():
        rows = scores[method]
        hits, editors, passed, both = expected
        assert tuple(rows[n]["hits"] for n in (5, 15, 30)) == hits
        assert rows[30]["by_editor"] == {"primary": editors[0], "repeat": editors[1]}
        assert rows[30]["edits_at_nine"] == passed
        assert rows[30]["trips_both_at_nine"] == both
        for n, result in rows.items():
            assert result["hits"] == (
                scores["release"][n]["hits"] + result["gained"] - result["lost"]
            )
