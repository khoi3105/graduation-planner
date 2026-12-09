"""Validation tests for all curriculum JSON files in ``Data/curriculum/cn``."""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CURRICULUM_DATA_DIR = ROOT / "Data" / "curriculum"
CURRICULUM_DIR = ROOT / "Data" / "curriculum" / "cn"
MVP_CURRICULUM = ROOT / "Data" / "curriculum" / "ctdt_test_cn_cntt.json"  # the file the solver loads
CN_FILES = sorted(CURRICULUM_DIR.glob("*.json"))
CURRICULUM_FILES = sorted({*CN_FILES, MVP_CURRICULUM})
MVP_JSON_FILES = sorted(CURRICULUM_DATA_DIR.rglob("*.json"))

ROOT_KEYS = {"nhom_hoc_phan"}
GROUP_KEYS = {
    "ma_nhom",
    "ten_nhom",
    "khoi_kien_thuc",
    "so_tin_chi_yeu_cau",
    "tong_so_hoc_phan",
    "danh_sach_hoc_phan",
}
COURSE_KEYS = {"ma_hoc_phan", "ten_hoc_phan", "so_tin_chi"}
CURRICULUM_COURSE_ID_RE = re.compile(r"^[A-Z]{3}[0-9]{5}$")
COURSE_CODE_RE = re.compile(r"^[A-Z]{3}[0-9]{3,5}(?:\.[0-9]+)?$")
EQUIVALENT_ID_RE = re.compile(r"^EQ_[0-9]{3}$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# UTF-8 text decoded as Latin-1/cp1252: a lead character (Ã Â Ä Å Æ) followed by a
# continuation byte shown as U+0080-00BF or a cp1252 punctuation glyph. Plain
# Vietnamese letters such as Â or Ã followed by a normal letter are not mojibake.
_CP1252_EXTRA = (
    "\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc"
    "\u2013\u2014\u2018\u2019\u201a\u201c\u201d\u201e\u2020\u2021"
    "\u2022\u2026\u2030\u2039\u203a\u20ac\u2122"
)
MOJIBAKE_RE = re.compile(
    rf"[ÃÂÄÅÆ][\u0080-\u00bf{_CP1252_EXTRA}]|áº|á»|â€"
)
JUNK_CHARS = set("\u00a0\u200b\u200c\u200d\u2060\ufeff\ufffd\t\n\r\x0b\x0c")


def _file_id(path: Path) -> str:
    # Relative path keeps ids unique when two files share a name.
    return path.relative_to(ROOT).as_posix()


@pytest.fixture
def json_path(request):
    return request.param


@pytest.fixture
def json_bytes(json_path):
    return json_path.read_bytes()


@pytest.fixture
def json_data(json_bytes):
    return json.loads(json_bytes.decode("utf-8"))


@pytest.fixture(params=CURRICULUM_FILES, ids=_file_id)
def curriculum_path(request):
    return request.param


@pytest.fixture
def raw_bytes(curriculum_path):
    return curriculum_path.read_bytes()


@pytest.fixture
def curriculum(raw_bytes):
    return json.loads(raw_bytes.decode("utf-8"))


def _fail(path: Path, message: str, items):
    pytest.fail(f"{path.name}: {message} ({len(items)}): {items[:10]}")


def _groups(curriculum):
    return curriculum["nhom_hoc_phan"]


def _courses(curriculum):
    return [
        course
        for group in _groups(curriculum)
        for course in group["danh_sach_hoc_phan"]
    ]


def _find_inconsistent_details(rows, id_key, detail_keys):
    seen = {}
    bad = []
    for row in rows:
        item_id = row[id_key]
        details = tuple(row[key] for key in detail_keys)
        if item_id in seen and seen[item_id] != details:
            bad.append((item_id, seen[item_id], details))
        seen[item_id] = details
    return bad


def test_expand_offered_terms_repeats_each_slot_across_years():
    from planner.sources import expand_offered_terms

    assert expand_offered_terms([3], 12) == [3, 6, 9, 12]
    assert expand_offered_terms([1, 3], 12) == [1, 3, 4, 6, 7, 9, 10, 12]
    assert expand_offered_terms([], 12) == []
    assert expand_offered_terms([3], 15) == [3, 6, 9, 12, 15]


def test_academic_horizon_supports_any_number_of_years():
    from planner.request import PlanRequest, resolve_horizon

    assert resolve_horizon(PlanRequest(years=3)).terms == 9
    assert resolve_horizon(PlanRequest(years=5)).terms == 15
    assert resolve_horizon(PlanRequest(program="dai_tra", years=3)).terms == 6


class TestAllMvpFiles:
    @pytest.mark.parametrize("json_path", MVP_JSON_FILES, ids=_file_id)
    def test_valid_utf8_no_bom(self, json_path, json_bytes):
        assert not json_bytes.startswith(b"\xef\xbb\xbf"), f"{json_path.name}: UTF-8 BOM"
        json_bytes.decode("utf-8")

    @pytest.mark.parametrize("json_path", MVP_JSON_FILES, ids=_file_id)
    def test_no_duplicate_keys_or_nonstandard_numbers(
            self, json_path, json_bytes
    ):
        def duplicate_key_hook(pairs):
            keys = [key for key, _ in pairs]
            duplicates = [key for key, count in Counter(keys).items() if count > 1]
            assert not duplicates, f"{json_path.name}: duplicate keys {duplicates}"
            return dict(pairs)

        def reject_constant(value):
            raise AssertionError(f"{json_path.name}: non-standard JSON constant {value}")

        json.loads(
            json_bytes.decode("utf-8"),
            object_pairs_hook=duplicate_key_hook,
            parse_constant=reject_constant,
        )

    def test_mvp_contains_json_files(self):
        assert MVP_JSON_FILES, f"No JSON files found in {CURRICULUM_DATA_DIR}"


class TestFile:
    def test_curriculum_directory_contains_json_files(self):
        assert CN_FILES, f"No curriculum JSON files found in {CURRICULUM_DIR}"

    def test_mvp_curriculum_file_exists(self):
        assert MVP_CURRICULUM.is_file(), f"Missing MVP curriculum: {MVP_CURRICULUM}"

    def test_valid_utf8_no_bom(self, curriculum_path, raw_bytes):
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), f"{curriculum_path.name}: UTF-8 BOM"
        raw_bytes.decode("utf-8")

    def test_no_duplicate_keys_or_nonstandard_numbers(self, curriculum_path, raw_bytes):
        def duplicate_key_hook(pairs):
            keys = [key for key, _ in pairs]
            duplicates = [key for key, count in Counter(keys).items() if count > 1]
            assert not duplicates, f"{curriculum_path.name}: duplicate keys {duplicates}"
            return dict(pairs)

        def reject_constant(value):
            raise AssertionError(f"{curriculum_path.name}: non-standard JSON constant {value}")

        json.loads(
            raw_bytes.decode("utf-8"),
            object_pairs_hook=duplicate_key_hook,
            parse_constant=reject_constant,
        )


class TestSchema:
    def test_root_is_nonempty_object(self, curriculum_path, curriculum):
        assert isinstance(curriculum, dict)
        assert set(curriculum) == ROOT_KEYS, curriculum_path.name
        assert isinstance(curriculum["nhom_hoc_phan"], list)
        assert curriculum["nhom_hoc_phan"], f"{curriculum_path.name}: no groups"

    def test_group_schema_and_counts(self, curriculum_path, curriculum):
        bad: list[tuple[object, ...]] = []
        for group in _groups(curriculum):
            if set(group) != GROUP_KEYS:
                bad.append((group.get("ma_nhom"), sorted(set(group) ^ GROUP_KEYS)))
                continue
            courses = group["danh_sach_hoc_phan"]
            if not isinstance(courses, list):
                bad.append((group["ma_nhom"], "danh_sach_hoc_phan is not a list"))
            elif group["tong_so_hoc_phan"] != len(courses):
                bad.append((group["ma_nhom"], group["tong_so_hoc_phan"], len(courses)))
        if bad:
            _fail(curriculum_path, "invalid group schema/count", bad)

    def test_course_schema(self, curriculum_path, curriculum):
        bad = [
            (course.get("ma_hoc_phan"), sorted(set(course) ^ COURSE_KEYS))
            for course in _courses(curriculum)
            if set(course) != COURSE_KEYS
        ]
        if bad:
            _fail(curriculum_path, "course fields differ from schema", bad)


class TestDependencies:
    @pytest.fixture
    def dependencies(self):
        return json.loads((CURRICULUM_DATA_DIR / "dependencies.json").read_text(encoding="utf-8"))

    def test_schema_and_unique_edges(self, dependencies):
        expected = {"source", "target", "note"}
        bad = [
            (index, sorted(set(edge) ^ expected))
            for index, edge in enumerate(dependencies)
            if set(edge) != expected
        ]
        edges = [(edge["source"], edge["target"]) for edge in dependencies]
        duplicates = [edge for edge, count in Counter(edges).items() if count > 1]
        assert not bad, f"invalid dependency records: {bad[:10]}"
        assert not duplicates, f"duplicate dependency edges: {duplicates[:10]}"

    def test_references_and_notes_are_valid(self, dependencies):
        bad = []
        for edge in dependencies:
            if (
                    not COURSE_CODE_RE.fullmatch(edge["source"])
                    or not COURSE_CODE_RE.fullmatch(edge["target"])
                    or edge["source"] == edge["target"]
                    or not isinstance(edge["note"], str)
                    or not edge["note"].strip()
            ):
                bad.append(edge)
        if bad:
            _fail(CURRICULUM_DATA_DIR / "dependencies.json", "invalid dependency values", bad)

    def test_prerequisite_graph_is_acyclic(self, dependencies):
        graph = {}
        for edge in dependencies:
            graph.setdefault(edge["source"], set()).add(edge["target"])
            graph.setdefault(edge["target"], set())

        visiting = set()
        visited = set()

        def visit(course_id):
            if course_id in visiting:
                return True
            if course_id in visited:
                return False
            visiting.add(course_id)
            has_cycle = any(visit(target) for target in graph[course_id])
            visiting.remove(course_id)
            visited.add(course_id)
            return has_cycle

        assert not any(visit(course_id) for course_id in graph), (
            "dependency graph contains a cycle"
        )


class TestEquivalentCourses:
    @pytest.fixture
    def equivalent_courses(self):
        return json.loads(
            (CURRICULUM_DATA_DIR / "equivalent_courses.json").read_text(encoding="utf-8")
        )

    def test_schema_and_unique_ids(self, equivalent_courses):
        expected = {
            "equivalent_id",
            "name",
            "target_group",
            "credits",
            "courses",
            "description",
        }
        bad = [
            (index, sorted(set(group) ^ expected))
            for index, group in enumerate(equivalent_courses)
            if set(group) != expected
        ]
        ids = [group["equivalent_id"] for group in equivalent_courses]
        duplicates = [item for item, count in Counter(ids).items() if count > 1]
        assert not bad, f"invalid equivalent-course records: {bad[:10]}"
        assert not duplicates, f"duplicate equivalent IDs: {duplicates[:10]}"

    def test_values_are_valid(self, equivalent_courses):
        bad = []
        for group in equivalent_courses:
            target_group = group["target_group"]
            if (
                    not EQUIVALENT_ID_RE.fullmatch(group["equivalent_id"])
                    or not isinstance(group["name"], str)
                    or not group["name"].strip()
                    or (target_group is not None and not isinstance(target_group, str))
                    or isinstance(group["credits"], bool)
                    or not isinstance(group["credits"], int)
                    or group["credits"] <= 0
                    or not isinstance(group["courses"], list)
                    or not group["courses"]
                    or not all(
                isinstance(course_id, str) and COURSE_CODE_RE.fullmatch(course_id)
                for course_id in group["courses"]
            )
                    or len(set(group["courses"])) != len(group["courses"])
                    or not isinstance(group["description"], str)
                    or not group["description"].strip()
            ):
                bad.append(group)
        if bad:
            _fail(CURRICULUM_DATA_DIR / "equivalent_courses.json", "invalid equivalent-course values", bad)


class TestOfferings:
    @pytest.fixture
    def offerings(self):
        return json.loads(
            (CURRICULUM_DATA_DIR / "ke_hoach_mo_hp.json").read_text(encoding="utf-8")
        )

    def test_schema_and_unique_schedule_rows(self, offerings):
        expected = {
            "course_id",
            "course_name",
            "credits",
            "term",
            "cohort",
            "course_type",
            "course_type_desc",
            "knowledge_block",
        }
        bad = [
            (index, sorted(set(row) ^ expected))
            for index, row in enumerate(offerings)
            if set(row) != expected
        ]
        schedule_rows = [
            (row["course_id"], row["term"], row["cohort"]) for row in offerings
        ]
        duplicates = [
            row for row, count in Counter(schedule_rows).items() if count > 1
        ]
        assert not bad, f"invalid offering records: {bad[:10]}"
        assert not duplicates, f"duplicate offering rows: {duplicates[:10]}"

    def test_values_are_valid(self, offerings):
        bad = []
        for row in offerings:
            if (
                    not COURSE_CODE_RE.fullmatch(row["course_id"])
                    or not isinstance(row["course_name"], str)
                    or not row["course_name"].strip()
                    or isinstance(row["credits"], bool)
                    or not isinstance(row["credits"], int)
                    or row["credits"] <= 0
                    or isinstance(row["term"], bool)
                    or not isinstance(row["term"], int)
                    or row["term"] not in {1, 2, 3}
                    or isinstance(row["cohort"], bool)
                    or not isinstance(row["cohort"], int)
                    or row["cohort"] < 2000
                    or row["course_type"] not in {"BB", "TC"}
                    or row["course_type_desc"] not in {"Bắt buộc", "Tự chọn"}
                    or not isinstance(row["knowledge_block"], str)
                    or not row["knowledge_block"].strip()
            ):
                bad.append(row)
        if bad:
            _fail(CURRICULUM_DATA_DIR / "ke_hoach_mo_hp.json", "invalid offering values", bad)

    def test_course_details_are_consistent(self, offerings):
        bad = _find_inconsistent_details(
            offerings,
            "course_id",
            ("course_name", "credits"),
        )
        if bad:
            _fail(CURRICULUM_DATA_DIR / "ke_hoach_mo_hp.json", "inconsistent offering details", bad)


class TestGroups:
    def test_group_ids_are_unique_and_nonempty(self, curriculum_path, curriculum):
        groups = _groups(curriculum)
        ids = [group["ma_nhom"] for group in groups]
        assert all(isinstance(group_id, str) and group_id.strip() for group_id in ids)
        duplicates = [group_id for group_id, count in Counter(ids).items() if count > 1]
        if duplicates:
            _fail(curriculum_path, "duplicate group IDs", duplicates)

    def test_group_values_are_valid(self, curriculum_path, curriculum):
        bad = []
        for group in _groups(curriculum):
            if not isinstance(group["ma_nhom"], str) or not group["ma_nhom"].strip():
                bad.append((group, "invalid ma_nhom"))
            if not isinstance(group["ten_nhom"], str) or not group["ten_nhom"].strip():
                bad.append((group["ma_nhom"], "invalid ten_nhom"))
            if not isinstance(group["khoi_kien_thuc"], str) or not group["khoi_kien_thuc"].strip():
                bad.append((group["ma_nhom"], "invalid khoi_kien_thuc"))
            if (
                    isinstance(group["so_tin_chi_yeu_cau"], bool)
                    or not isinstance(group["so_tin_chi_yeu_cau"], int)
                    or group["so_tin_chi_yeu_cau"] <= 0
            ):
                bad.append((group["ma_nhom"], "invalid target credits"))
            if (
                    isinstance(group["tong_so_hoc_phan"], bool)
                    or not isinstance(group["tong_so_hoc_phan"], int)
                    or group["tong_so_hoc_phan"] < 0
            ):
                bad.append((group["ma_nhom"], "invalid course count"))
        if bad:
            _fail(curriculum_path, "invalid group values", bad)


class TestCourses:
    def test_course_values_are_valid(self, curriculum_path, curriculum):
        bad = []
        for course in _courses(curriculum):
            if (
                    not isinstance(course["ma_hoc_phan"], str)
                    or not CURRICULUM_COURSE_ID_RE.fullmatch(course["ma_hoc_phan"])
            ):
                bad.append((course["ma_hoc_phan"], "invalid course ID"))
            if not isinstance(course["ten_hoc_phan"], str) or not course["ten_hoc_phan"].strip():
                bad.append((course["ma_hoc_phan"], "invalid course name"))
            if (
                    isinstance(course["so_tin_chi"], bool)
                    or not isinstance(course["so_tin_chi"], int)
                    or course["so_tin_chi"] <= 0
            ):
                bad.append((course["ma_hoc_phan"], "invalid credits"))
        if bad:
            _fail(curriculum_path, "invalid course values", bad)

    def test_course_ids_are_unique_inside_each_group(self, curriculum_path, curriculum):
        bad = []
        for group in _groups(curriculum):
            ids = [course["ma_hoc_phan"] for course in group["danh_sach_hoc_phan"]]
            duplicates = [course_id for course_id, count in Counter(ids).items() if count > 1]
            if duplicates:
                bad.append((group["ma_nhom"], duplicates))
        if bad:
            _fail(curriculum_path, "duplicate course IDs within group", bad)

    def test_repeated_courses_have_consistent_details(self, curriculum_path, curriculum):
        bad = _find_inconsistent_details(
            _courses(curriculum),
            "ma_hoc_phan",
            ("ten_hoc_phan", "so_tin_chi"),
        )
        if bad:
            _fail(curriculum_path, "inconsistent repeated course details", bad)

    def test_group_targets_fit_available_credits(self, curriculum_path, curriculum):
        bad = []
        for group in _groups(curriculum):
            available = sum(
                course["so_tin_chi"] for course in group["danh_sach_hoc_phan"]
            )
            if group["so_tin_chi_yeu_cau"] > available:
                bad.append((group["ma_nhom"], group["so_tin_chi_yeu_cau"], available))
        if bad:
            _fail(curriculum_path, "group target exceeds available credits", bad)


class TestText:
    def test_text_is_clean_and_nfc(self, curriculum_path, curriculum):
        values = []
        for group in _groups(curriculum):
            values.extend(
                [
                    (group["ma_nhom"], "ma_nhom", group["ma_nhom"]),
                    (group["ma_nhom"], "ten_nhom", group["ten_nhom"]),
                    (group["ma_nhom"], "khoi_kien_thuc", group["khoi_kien_thuc"]),
                ]
            )
            values.extend(
                (course["ma_hoc_phan"], "ten_hoc_phan", course["ten_hoc_phan"])
                for course in group["danh_sach_hoc_phan"]
            )

        bad = [
            (course_id, field, value)
            for course_id, field, value in values
            if (
                    value != value.strip()
                    or "  " in value
                    or any(char in JUNK_CHARS for char in value)
                    or CONTROL_RE.search(value)
                    or MOJIBAKE_RE.search(value)
                    or unicodedata.normalize("NFC", value) != value
            )
        ]
        if bad:
            _fail(curriculum_path, "unclean or non-NFC text", bad)
