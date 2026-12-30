"""Exact 1-to-1 course code aliases (renames with identical credits/requirements).

Unlike `equivalent_courses.json` (academic equivalences that may involve SOS1 constraints
or ambiguous legacy codes such as CTT005), `course_aliases.json` holds strictly identical
course codes. Each connected component (merged transitively with Union-Find) may contain
at most one course present in the active curriculum; that curriculum code becomes the
canonical ID everywhere inside the solver, while `display_from_cohort` lets the UI show
the cohort's official code without rewriting every curriculum file.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

ALIASES_FILE = Path(__file__).resolve().parent.parent / "Data" / "curriculum" / "course_aliases.json"


@dataclass(frozen=True)
class AliasGroup:
    courses: tuple[str, ...]
    display_from_cohort: tuple[tuple[int, str], ...] = ()
    note: str = ""


@dataclass(frozen=True)
class AliasMap:
    alias_to_canonical: dict[str, str]
    canonical_to_group: dict[str, AliasGroup]

    @classmethod
    def empty(cls) -> "AliasMap":
        return cls(alias_to_canonical={}, canonical_to_group={})

    def canonicalize_id(self, course_id: str) -> str:
        return self.alias_to_canonical.get(course_id, course_id)

    def canonicalize_term_map(self, mapping: Mapping[str, int]) -> dict[str, int]:
        out: dict[str, int] = {}
        for cid, term in mapping.items():
            canon = self.canonicalize_id(cid)
            prev = out.get(canon)
            if prev is None or term > prev:
                out[canon] = term
        return out

    def canonicalize_ids(self, ids: Iterable[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for cid in ids:
            canon = self.canonicalize_id(cid)
            if canon not in seen:
                seen.add(canon)
                out.append(canon)
        return out

    def canonicalize_term_list_map(self, mapping: Mapping[str, Iterable[int]]) -> dict[str, list[int]]:
        merged: dict[str, set[int]] = {}
        for cid, terms in mapping.items():
            canon = self.canonicalize_id(cid)
            merged.setdefault(canon, set()).update(terms)
        return {cid: sorted(terms) for cid, terms in merged.items()}

    def canonicalize_offering_rows(self, rows: Sequence[dict]) -> tuple[dict, ...]:
        if not self.alias_to_canonical:
            return tuple(rows)
        result: list[dict] = []
        for row in rows:
            cid = row.get("course_id")
            canon = self.alias_to_canonical.get(cid, cid) if isinstance(cid, str) else cid
            if canon != cid:
                updated = dict(row)
                updated["course_id"] = canon
                result.append(updated)
            else:
                result.append(row)
        return tuple(result)

    def display_id(self, course_id: str, cohort: int | None) -> str:
        canon = self.canonicalize_id(course_id)
        group = self.canonical_to_group.get(canon)
        if not group or not group.display_from_cohort or cohort is None:
            return canon
        try:
            year = int(cohort)
        except (TypeError, ValueError):
            return canon
        chosen = canon
        for start_cohort, code in group.display_from_cohort:
            if start_cohort <= year:
                chosen = code
            else:
                break
        return chosen

    def aliases_for(self, course_id: str) -> list[str]:
        canon = self.canonicalize_id(course_id)
        group = self.canonical_to_group.get(canon)
        if not group:
            return []
        return list(group.courses)


def _merge_alias_groups(raw_groups: Sequence[AliasGroup]) -> tuple[AliasGroup, ...]:
    """Merge overlapping alias groups transitively using Union-Find."""
    if not raw_groups:
        return ()

    parent = list(range(len(raw_groups)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    first_owner: dict[str, int] = {}
    for idx, group in enumerate(raw_groups):
        for cid in group.courses:
            owner = first_owner.get(cid)
            if owner is None:
                first_owner[cid] = idx
            else:
                union(owner, idx)

    buckets: dict[int, list[AliasGroup]] = {}
    for idx, group in enumerate(raw_groups):
        buckets.setdefault(find(idx), []).append(group)

    merged: list[AliasGroup] = []
    for root in sorted(buckets):
        members = buckets[root]
        courses: list[str] = []
        seen_courses: set[str] = set()
        display_map: dict[int, str] = {}
        notes: list[str] = []
        for group in members:
            for cid in group.courses:
                if cid not in seen_courses:
                    seen_courses.add(cid)
                    courses.append(cid)
            for year, code in group.display_from_cohort:
                existing = display_map.get(year)
                if existing is not None and existing != code:
                    raise ValueError(
                        f"Xung đột display_from_cohort ở năm {year} cho nhóm {courses}: "
                        f"'{existing}' vs '{code}'."
                    )
                display_map[year] = code
            if group.note and group.note not in notes:
                notes.append(group.note)
        for _, code in display_map.items():
            if code not in seen_courses:
                raise ValueError(
                    f"Mã hiển thị '{code}' không nằm trong danh sách courses {courses}."
                )
        merged.append(AliasGroup(
            courses=tuple(courses),
            display_from_cohort=tuple(sorted(display_map.items())),
            note="; ".join(notes),
        ))
    return tuple(merged)


def parse_alias_groups(raw_items: object) -> tuple[AliasGroup, ...]:
    if not isinstance(raw_items, list):
        raise ValueError("course_aliases.json phải là một mảng JSON.")
    parsed: list[AliasGroup] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"Mục alias thứ {idx} phải là object JSON.")
        raw_courses = item.get("courses")
        if not isinstance(raw_courses, list) or len(raw_courses) < 2:
            raise ValueError(f"Mục alias thứ {idx} cần ít nhất 2 mã môn trong 'courses'.")
        courses: list[str] = []
        for cid in raw_courses:
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError(f"Mục alias thứ {idx} chứa mã môn không hợp lệ: {cid!r}.")
            clean = cid.strip()
            if clean not in courses:
                courses.append(clean)
        if len(courses) < 2:
            raise ValueError(f"Mục alias thứ {idx} cần ít nhất 2 mã môn khác nhau.")

        raw_display = item.get("display_from_cohort") or {}
        if not isinstance(raw_display, dict):
            raise ValueError(f"display_from_cohort ở mục alias thứ {idx} phải là object JSON.")
        display_pairs: list[tuple[int, str]] = []
        for year_key, code in raw_display.items():
            try:
                year = int(year_key)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Khóa năm không hợp lệ trong display_from_cohort: {year_key!r}.") from exc
            if not isinstance(code, str) or not code.strip():
                raise ValueError(f"Mã hiển thị không hợp lệ cho năm {year}: {code!r}.")
            clean_code = code.strip()
            if clean_code not in courses:
                raise ValueError(
                    f"Mã hiển thị '{clean_code}' không thuộc nhóm courses {courses}."
                )
            display_pairs.append((year, clean_code))

        note = item.get("note", "")
        if not isinstance(note, str):
            raise ValueError(f"Trường 'note' ở mục alias thứ {idx} phải là chuỗi.")

        parsed.append(AliasGroup(
            courses=tuple(courses),
            display_from_cohort=tuple(sorted(display_pairs)),
            note=note.strip(),
        ))
    return _merge_alias_groups(parsed)


_lock = threading.Lock()
_groups_cache: dict[tuple[str, int | None], tuple[AliasGroup, ...]] = {}


def clear_alias_cache() -> None:
    with _lock:
        _groups_cache.clear()


def load_alias_groups(path: Path | str | None = None) -> tuple[AliasGroup, ...]:
    target = Path(path) if path is not None else ALIASES_FILE
    mtime = target.stat().st_mtime_ns if target.exists() else None
    key = (str(target), mtime)
    with _lock:
        for stale in tuple(_groups_cache):
            if stale[0] == key[0] and stale[1] != key[1]:
                del _groups_cache[stale]
        cached = _groups_cache.get(key)
        if cached is not None:
            return cached
        if mtime is None:
            _groups_cache[key] = ()
            return ()
        raw_items = json.loads(target.read_text(encoding="utf-8-sig"))
        groups = parse_alias_groups(raw_items)
        _groups_cache[key] = groups
        return groups


def build_alias_map(
    catalogue_ids: Iterable[str] | None = None,
    *,
    path: Path | str | None = None,
    groups: Sequence[AliasGroup] | None = None,
) -> AliasMap:
    resolved_groups = _merge_alias_groups(groups) if groups is not None else load_alias_groups(path)
    if not resolved_groups:
        return AliasMap.empty()

    cat_set = set(catalogue_ids) if catalogue_ids is not None else None
    alias_to_canonical: dict[str, str] = {}
    canonical_to_group: dict[str, AliasGroup] = {}

    for group in resolved_groups:
        if cat_set is not None:
            matches = [cid for cid in group.courses if cid in cat_set]
            if len(matches) > 1:
                raise ValueError(
                    f"Nhóm alias {list(group.courses)} xung đột với CTĐT hiện hành: "
                    f"chứa nhiều hơn 1 mã trong CTĐT ({matches})."
                )
            if not matches:
                continue
            canonical = matches[0]
        else:
            canonical = group.courses[0]

        canonical_to_group[canonical] = group
        for cid in group.courses:
            if cid != canonical:
                alias_to_canonical[cid] = canonical

    return AliasMap(
        alias_to_canonical=alias_to_canonical,
        canonical_to_group=canonical_to_group,
    )
