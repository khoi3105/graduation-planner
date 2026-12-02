"""Prerequisite graph and critical-path metrics.

Pure Python (no solver, no I/O) so it can be unit-tested in isolation.
"""
from __future__ import annotations

from typing import Iterable


class CourseGraph:
    """Prerequisite DAG over the known courses.

    `earliest(c)`  - first term the prerequisite chain allows (completed courses count as 0).
    `tail(c)`      - length of the longest chain of not-yet-completed courses starting at `c`.
    A chain through `c` is therefore `earliest(c) + tail(c) - 1` terms long, and the longest
    such chain in the plan is the critical path.

    Cycles are not an error here: back edges are ignored and reported in `cycle_edges`.
    """

    def __init__(self, courses: Iterable, completed: Iterable[str], failed: Iterable[str] = ()):
        self.completed = frozenset(completed)
        self.failed = frozenset(failed) - self.completed
        unique = {course.id: course for course in courses}
        self.prerequisites: dict[str, tuple[str, ...]] = {
            cid: tuple(dict.fromkeys(p for p in course.prerequisites if p in unique))
            for cid, course in unique.items()
        }
        self.dependents: dict[str, list[str]] = {cid: [] for cid in unique}
        for cid, prereqs in self.prerequisites.items():
            for prereq in prereqs:
                self.dependents[prereq].append(cid)

        self.cycle_edges: set[tuple[str, str]] = set()  # (prerequisite, course)
        self._earliest: dict[str, int] = {}
        self._tail: dict[str, int] = {}
        for cid in unique:  # eager, so cycle_edges is complete once built
            self.earliest(cid)
            self.tail(cid)

    def earliest(self, cid: str) -> int:
        return self._earliest_of(cid, set())

    def tail(self, cid: str) -> int:
        return self._tail_of(cid, set())

    def unlock_count(self, cid: str) -> int:
        return len(self.dependents.get(cid, ()))

    def longest_chain(self) -> int:
        """Length in terms of the critical path (0 when everything is completed)."""
        return max(
            (self.earliest(cid) + self.tail(cid) - 1 for cid in self.prerequisites if cid not in self.completed),
            default=0,
        )

    def _earliest_of(self, cid: str, visiting: set[str]) -> int:
        if cid in self.completed or cid not in self.prerequisites:
            return 0
        if cid in self._earliest:
            return self._earliest[cid]
        visiting.add(cid)
        deepest = 0
        for prereq in self.prerequisites[cid]:
            if prereq in self.completed or prereq in self.failed:
                continue
            if prereq in visiting:
                self.cycle_edges.add((prereq, cid))
                continue
            deepest = max(deepest, self._earliest_of(prereq, visiting))
        visiting.discard(cid)
        self._earliest[cid] = deepest + 1
        return deepest + 1

    def _tail_of(self, cid: str, visiting: set[str]) -> int:
        if cid in self.failed:
            self._tail[cid] = 1
            return 1
        if cid in self._tail:
            return self._tail[cid]
        visiting.add(cid)
        longest = 0
        for dependent in self.dependents.get(cid, ()):
            if dependent in self.completed:
                continue
            if dependent in visiting:
                self.cycle_edges.add((cid, dependent))
                continue
            longest = max(longest, self._tail_of(dependent, visiting))
        visiting.discard(cid)
        self._tail[cid] = longest + 1
        return longest + 1
