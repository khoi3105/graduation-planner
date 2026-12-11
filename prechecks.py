import json
from pathlib import Path
from typing import NotRequired, TypedDict


class ValidationResult(TypedDict):
    valid: bool
    errors: list[str]
    warnings: list[str]
    course_count: NotRequired[int]
    dependency_count: NotRequired[int]
    cycle: NotRequired[list[str] | None]


def validate_input(curriculum_data: object, dependencies_data: object) -> ValidationResult:
    errors = []
    warnings = []
    course_info = {}

    
    if not isinstance(curriculum_data, dict):
        return {
            "valid": False,
            "errors": ["Dữ liệu CTĐT phải là một object JSON."],
            "warnings": [],
        }

    groups = curriculum_data.get("nhom_hoc_phan")
    if not isinstance(groups, list) or not groups:
        return {
            "valid": False,
            "errors": ["nhom_hoc_phan phải là danh sách không rỗng."],
            "warnings": [],
        }

    for group_index, group in enumerate(groups):
        if not isinstance(group, dict):
            errors.append(f"Nhóm tại vị trí {group_index} không phải object.")
            continue

        courses = group.get("danh_sach_hoc_phan")
        if not isinstance(courses, list):
            errors.append(
                f"Nhóm {group_index}: danh_sach_hoc_phan phải là danh sách."
            )
            continue

        for course_index, course in enumerate(courses):
            location = f"Nhóm {group_index}, môn {course_index}"

            if not isinstance(course, dict):
                errors.append(f"{location}: dữ liệu môn phải là object.")
                continue

            course_id = course.get("ma_hoc_phan")
            if not isinstance(course_id, str) or not course_id.strip():
                errors.append(f"{location}: mã môn thiếu hoặc không hợp lệ.")
                continue

            info = (
                course.get("ten_hoc_phan"),
                course.get("so_tin_chi"),
            )

            
            if course_id in course_info and course_info[course_id] != info:
                errors.append(
                    f"{course_id}: thông tin tên hoặc tín chỉ không nhất quán."
                )
            else:
                course_info[course_id] = info

    
    if not isinstance(dependencies_data, list):
        return {
            "valid": False,
            "errors": errors + ["Dữ liệu dependencies phải là danh sách."],
            "warnings": warnings,
        }

    graph = {course_id: [] for course_id in course_info}
    seen_edges = set()

    for index, dependency in enumerate(dependencies_data):
        if not isinstance(dependency, dict):
            errors.append(f"Quan hệ {index}: phải là object.")
            continue

        source = dependency.get("source")
        target = dependency.get("target")

        if (
            not isinstance(source, str)
            or not source.strip()
            or not isinstance(target, str)
            or not target.strip()
        ):
            errors.append(
                f"Quan hệ {index}: source và target phải là chuỗi không rỗng."
            )
            continue
         
        # Target ngoài CTĐT đang chọn: bỏ qua.
        if target not in course_info:
            continue

        # Target thuộc CTĐT: source phải tồn tại.
        if source not in course_info:
            errors.append(
                f"{source} -> {target}: môn tiên quyết "
                f"không có trong danh sách môn: {source}"
            )
            continue

        edge = (source, target)
        if edge in seen_edges:
            warnings.append(f"Quan hệ bị lặp: {source} -> {target}.")
            continue

        seen_edges.add(edge)
        graph[source].append(target)

    # don't run cycle detection if there are errors in the input
    if errors:
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
        }

    # 3 states
    # 0 = not visited, 1 = visiting, 2 = visited
    state = {course_id: 0 for course_id in graph}
    path = []
    position = {}

    def dfs(current_course_id):
        state[current_course_id] = 1
        position[current_course_id] = len(path)
        path.append(current_course_id)

        for next_id in graph[current_course_id]:
            if state[next_id] == 0:
                found_cycle = dfs(next_id)
                if found_cycle is not None:
                    return found_cycle

            elif state[next_id] == 1:
                start = position[next_id]
                return path[start:] + [next_id]

        path.pop()
        del position[current_course_id]
        state[current_course_id] = 2
        return None

    cycle = None

    
    for course_id in graph:
        if state[course_id] == 0:
            cycle = dfs(course_id)
            if cycle is not None:
                errors.append(
                    "Chu trình tiên quyết: " + " -> ".join(cycle)
                )
                break

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "course_count": len(course_info),
        "dependency_count": len(seen_edges),
        "cycle": cycle,
    }


def main():
    base_dir = Path(__file__).resolve().parent

    try:
        with open(
            base_dir / "Data" / "curriculum" / "ctdt_test_cn_cntt.json",
            encoding="utf-8",
        ) as file:
            curriculum = json.load(file)

        with open(
            base_dir / "Data" / "curriculum" / "dependencies.json",
            encoding="utf-8",
        ) as file:
            dependencies = json.load(file)

    except (OSError, ValueError) as error:
        print(f"Không đọc được input: {error}")
        return 1

    report = validate_input(curriculum, dependencies)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())