"""
CÁC TEST CASE ĐẦU VÀO MẪU (MODULE 3 & KIỂM THỬ HỆ THỐNG)
Đường dẫn: tests/cases/test_cases.py

Dữ liệu được nạp 100% từ các file JSON tương ứng trong thư mục tests/cases/:
  - test_case_1.json (SV K2025 hoàn thành Năm 1: 10 môn - 39 TC)
  - test_case_2.json (SV K2025 hoàn thành 4 Kỳ: 16 môn - 58 TC)
  - test_case_3.json (SV K2026 mới vào trường: 0 môn)
"""

import json
from pathlib import Path
from typing import Dict, Any, Tuple

CASES_DIR = Path(__file__).resolve().parent

DEFAULT_COHORT = 2025


def load_case_file(filename: str) -> Dict[str, Any]:
    """Nạp file JSON test case từ thư mục tests/cases/."""
    file_path = CASES_DIR / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file test case JSON: {file_path}")
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


# Nạp dữ liệu 100% từ các tệp JSON riêng biệt
_data_case_1 = load_case_file("test_case_1.json")
_data_case_2 = load_case_file("test_case_2.json")
_data_case_3 = load_case_file("test_case_3.json")

# Ánh xạ completed_courses từ file JSON (Dict[str, int])
TEST_CASE_1: Dict[str, int] = _data_case_1.get("completed_courses", {})
TEST_CASE_2: Dict[str, int] = _data_case_2.get("completed_courses", {})
TEST_CASE_3: Dict[str, int] = _data_case_3.get("completed_courses", {})

# Metadata các test case
TEST_CASES: Dict[str, Dict[str, Any]] = {
    "1": {
        "name": _data_case_1.get("name", "Test Case 1"),
        "completed_courses": TEST_CASE_1,
        "default_cohort": _data_case_1.get("cohort", 2025),
        "file": "test_case_1.json",
    },
    "2": {
        "name": _data_case_2.get("name", "Test Case 2"),
        "completed_courses": TEST_CASE_2,
        "default_cohort": _data_case_2.get("cohort", 2025),
        "file": "test_case_2.json",
    },
    "3": {
        "name": _data_case_3.get("name", "Test Case 3"),
        "completed_courses": TEST_CASE_3,
        "default_cohort": _data_case_3.get("cohort", 2026),
        "file": "test_case_3.json",
    },
}


def get_test_case(case_num: str = "2") -> Tuple[Dict[str, int], str, int]:
    """
    Trả về bộ dữ liệu (completed_courses, case_name, default_cohort) đọc trực tiếp từ file JSON.
    """
    case_key = str(case_num)
    meta = TEST_CASES.get(case_key, TEST_CASES["2"])
    filename = meta["file"]
    data = load_case_file(filename)
    completed = data.get("completed_courses", {})
    name = data.get("name", meta["name"])
    cohort = data.get("cohort", meta["default_cohort"])
    return completed, name, cohort
