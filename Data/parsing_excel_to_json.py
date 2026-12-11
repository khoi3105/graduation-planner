#!/usr/bin/env python3
"""
MODULE PARSER TỔNG QUÁT: CHUYỂN ĐỔI EXCEL KẾ HOẠCH MỞ HỌC PHẦN SANG JSON
Vị trí: ComputationalThinking_Group3/Data/parsing_excel_to_json.py

Tự động thích ứng với cấu trúc file của nhiều khoa/trường khác nhau:
  1. Tự động tìm kiếm file Excel và tự dò Sheet chứa dữ liệu phù hợp.
  2. Tự động nhận diện dòng tiêu đề (Header row) bằng Heuristic Matching.
  3. Ánh xạ tên cột linh hoạt qua từ điển đồng nghĩa (Column Aliases).
  4. Làm sạch dữ liệu và ép kiểu an toàn (Regex trích xuất số TC, chuẩn hóa chu kỳ mở).
  5. Xuất ra 3 định dạng JSON chuẩn phục vụ thuật toán CP-SAT và tra cứu trong thư mục Data.
"""

import argparse
import io
import json
import os
import re
import sys

import pandas as pd

# Cấu hình UTF-8 an toàn cho console Windows tránh UnicodeEncodeError
if sys.platform == "win32":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
    except (AttributeError, OSError, TypeError, ValueError):
        pass

# =============================================================================
# 1. TỪ ĐIỂN TỪ KHÓA ÁNH XẠ CỘT TỔNG QUÁT (COLUMN ALIASES)
# =============================================================================
COLUMN_ALIASES = {
    "course_id": [
        "mã hp", "mã môn", "mã học phần", "ma hp", "ma mon", "ma hoc phan",
        "course_id", "course code", "course_code", "courseid", "mã lớp học phần",
        "mã mh", "mã môn học"
    ],
    "course_name": [
        "tên hp", "tên môn", "tên học phần", "ten hp", "ten mon", "ten hoc phan",
        "course_name", "coursename", "tên môn học", "ten mon hoc", "tên học phần/môn học"
    ],
    "credits": [
        "số tc", "tín chỉ", "số tín chỉ", "so tc", "tin chi", "so tin chi",
        "credits", "stc", "tc", "sotc", "credit"
    ],
    "term": [
        "học kỳ", "học kì", "hk", "kỳ", "term", "semester", "đợt", "hoc ky", "hoc ki"
    ],
    "course_type": [
        "loại hp", "loại môn", "loại", "loại học phần", "course_type", "coursetype",
        "hình thức", "loai hp", "loai mon", "bắt buộc/tự chọn", "bb/tc"
    ],
    "knowledge_block": [
        "chuyên ngành / khối kiến thức", "khối kiến thức", "chuyên ngành",
        "bộ môn", "nhóm môn", "ngành", "khoi kien thuc", "chuyen nganh", "nhom kien thuc"
    ],
    "cohort": [
        "khóa", "khoá", "cohort", "năm tuyển", "k", "khoa", "năm học", "khoá học"
    ]
}


# =============================================================================
# 2. CÁC HÀM TIỀN XỬ LÝ VÀ CHUẨN HÓA DỮ LIỆU AN TOÀN (DATA SANITIZATION)
# =============================================================================
def clean_str(val):
    if pd.isna(val) or val is None:
        return ""
    return str(val).strip()

def extract_credits(val):
    """
    Trích xuất số nguyên tín chỉ an toàn từ các biến thể:
    '4', 4, '3 (2+1)', '3 TC', '3.0' -> 3
    """
    if pd.isna(val) or val is None:
        return 3  # Giá trị mặc định phổ biến
    s = str(val).strip()
    match = re.search(r"^\s*(\d+)", s)
    if match:
        return int(match.group(1))
    match_any = re.search(r"\d+", s)
    return int(match_any.group(0)) if match_any else 3

def extract_term(val):
    """
    Chuẩn hóa học kỳ thành số nguyên 1, 2, 3 (Hè / Phụ = 3):
    'HK1' -> 1, 'Học kỳ 2' -> 2, 'Hè' -> 3
    """
    if pd.isna(val) or val is None:
        return 1
    s = str(val).lower().strip()
    if any(k in s for k in ["hè", "he", "summer", "phụ", "phu"]):
        return 3
    match = re.search(r"\d+", s)
    return int(match.group(0)) if match else 1

def extract_cohort(val):
    """
    Chuẩn hóa khóa học thành năm nguyên (vd: 2024, 2025):
    'K2025' -> 2025, 'Khóa 2024' -> 2024
    """
    if pd.isna(val) or val is None:
        return 2025
    match = re.search(r"\d{4}", str(val))
    if match:
        return int(match.group(0))
    match_2d = re.search(r"\d{2}", str(val))
    if match_2d:
        return 2000 + int(match_2d.group(0))
    return 2025

def normalize_course_type(val):
    """
    Chuẩn hóa loại học phần về dạng chuẩn: 'Bắt buộc' hoặc 'Tự chọn'
    """
    if pd.isna(val) or val is None:
        return "Bắt buộc", "BB"
    s = str(val).strip().upper()
    
    if any(k in s for k in ["BB", "BẮT BUỘC", "BAT BUOC", "MANDATORY", "COMPULSORY", "CỐ ĐỊNH"]):
        return "Bắt buộc", "BB"
    if any(k in s for k in ["TC", "TỰ CHỌN", "TU CHON", "ELECTIVE", "OPTIONAL"]):
        return "Tự chọn", "TC"
    if "ĐẠI CƯƠNG" in s or "DAI CUONG" in s:
        return "Đại cương", "DC"
        
    return clean_str(val), "KHAC"


# =============================================================================
# 3. TỰ ĐỘNG DÒ TÌM FILE, SHEET VÀ HEADER BẢNG
# =============================================================================
def resolve_excel_path(candidate_path: str) -> str:
    """
    Tìm đường dẫn file Excel linh hoạt nếu người dùng truyền đường dẫn tương đối
    hoặc file nằm cùng thư mục Data, thư mục cha, hoặc thư mục hiện tại.
    """
    if os.path.exists(candidate_path):
        return os.path.abspath(candidate_path)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base_dir, candidate_path),
        os.path.join(base_dir, "..", candidate_path),
        os.path.join(base_dir, "..", "..", candidate_path),
        os.path.join(os.getcwd(), candidate_path),
    ]
    for path in candidates:
        if os.path.exists(path):
            return os.path.abspath(path)

    # Thử quét tìm file .xlsx bất kỳ trong thư mục chứa script
    for root, _, files in os.walk(base_dir):
        for filename in files:
            if filename.endswith(".xlsx") and not filename.startswith("~$"):
                return os.path.join(root, filename)

    return candidate_path

def auto_detect_sheet(xl: pd.ExcelFile, requested_sheet: str | None = None) -> str:
    """
    Tự động chọn sheet có khả năng chứa danh mục mở môn học cao nhất
    """
    if requested_sheet and requested_sheet in xl.sheet_names:
        return requested_sheet

    preferred_keywords = ["kế hoạch", "ke hoach", "mở hp", "mo hp", "môn", "mon", "course", "schedule"]
    for sheet in xl.sheet_names:
        sheet_name = str(sheet)
        sheet_lower = sheet_name.lower()
        if any(kw in sheet_lower for kw in preferred_keywords):
            return sheet_name

    return str(xl.sheet_names[0])

def auto_detect_header_and_load(
    excel_path: str,
    sheet_name: str | None = None,
) -> tuple[pd.DataFrame, str, int, dict[str, str]]:
    """
    Dò quét 25 dòng đầu của sheet để tìm dòng chứa tiêu đề cột,
    sau đó đổi tên cột theo chuẩn nội bộ.
    """
    xl = pd.ExcelFile(excel_path)
    target_sheet = auto_detect_sheet(xl, sheet_name)

    preview_df = xl.parse(target_sheet, nrows=25, header=None)
    best_row_idx = -1
    best_match_count = -1

    for row_idx, row in enumerate(preview_df.itertuples(index=False, name=None)):
        cells = [str(c).lower().strip() for c in row if pd.notna(c) and str(c).strip()]
        match_count = 0
        for std_col, keywords in COLUMN_ALIASES.items():
            if any(any(kw in cell for kw in keywords) for cell in cells):
                match_count += 1

        if match_count > best_match_count:
            best_match_count = match_count
            best_row_idx = row_idx

    skiprows = best_row_idx if best_match_count >= 2 else 0

    df = xl.parse(target_sheet, skiprows=skiprows)
    df.columns = [c.strip() if isinstance(c, str) else str(c).strip() for c in df.columns]

    col_mapping: dict[str, str] = {}
    used_std_cols: set[str] = set()

    for col in df.columns:
        col_name = col if isinstance(col, str) else str(col)
        col_clean = col_name.lower().strip()
        for std_col, keywords in COLUMN_ALIASES.items():
            if std_col not in used_std_cols:
                if any(kw == col_clean or kw in col_clean for kw in keywords):
                    col_mapping[col_name] = std_col
                    used_std_cols.add(std_col)
                    break

    df = df.rename(columns=col_mapping)
    return df, target_sheet, skiprows, col_mapping


# =============================================================================
# 4. CHỨC NĂNG CHÍNH: CHUYỂN ĐỔI EXCEL -> 3 FILE JSON
# =============================================================================
def convert_excel_to_json(
    excel_path: str = "Ke_hoach_mo_hoc_phan_CLC_TCTA.xlsx",
    output_dir: str | None = None,
    sheet_name: str | None = None,
) -> bool:
    actual_path = resolve_excel_path(excel_path)
    if not os.path.exists(actual_path):
        print(f"\n[LỖI] Không tìm thấy file Excel tại: '{excel_path}' (hoặc các thư mục liên quan)")
        return False

    # Nếu không chỉ định thư mục xuất, mặc định xuất ngay tại thư mục chứa file script (Data)
    if output_dir is None or output_dir == ".":
        output_dir = os.path.dirname(os.path.abspath(__file__))

    print("\n" + "=" * 76)
    print(" BỘ PHÂN TÍCH DỮ LIỆU EXCEL TỰ ĐỘNG (GENERALIZED EXCEL-TO-JSON PARSER)")
    print("=" * 76)
    print(f"[*] Đường dẫn file: '{actual_path}'")
    print(f"[*] Thư mục lưu JSON: '{os.path.abspath(output_dir)}'")

    # 1. Tự dò tìm cấu trúc
    df, target_sheet, header_row, mapping = auto_detect_header_and_load(actual_path, sheet_name)
    print(f"[*] Đã chọn sheet: '{target_sheet}' (Tiêu đề tại dòng: {header_row + 1})")
    print(f"[*] Các cột nhận diện thành công: {list(mapping.values())}")

    # 2. Đảm bảo các cột tối thiểu
    if "course_id" not in df.columns or "course_name" not in df.columns:
        print("[LỖI] Không thể tự động nhận diện cột 'Mã học phần' hoặc 'Tên học phần'.")
        print("      Vui lòng kiểm tra lại file Excel hoặc bổ sung từ khóa vào COLUMN_ALIASES.")
        return False

    # Điền giá trị mặc định an toàn cho các cột không có trong file của khoa khác
    if "credits" not in df.columns:
        print("    [!] File không có cột Số tín chỉ -> Mặc định gán 3 TC")
        df["credits"] = 3
    if "term" not in df.columns:
        print("    [!] File không có cột Học kỳ -> Mặc định gán Kỳ 1")
        df["term"] = 1
    if "course_type" not in df.columns:
        df["course_type"] = "Bắt buộc"
    if "knowledge_block" not in df.columns:
        df["knowledge_block"] = "Khối kiến thức chung"
    if "cohort" not in df.columns:
        df["cohort"] = 2025

    # 3. Làm sạch và chuẩn hóa dữ liệu
    df = df.dropna(subset=["course_id"]).copy()
    df = df[df["course_id"].astype(str).str.strip() != ""].copy()

    df["course_id"] = df["course_id"].astype(str).str.strip().str.upper()
    df["course_name"] = df["course_name"].astype(str).str.strip()
    df["credits"] = df["credits"].apply(extract_credits)
    df["term"] = df["term"].apply(extract_term)
    df["cohort"] = df["cohort"].apply(extract_cohort)
    df["knowledge_block"] = df["knowledge_block"].apply(clean_str)

    type_info = df["course_type"].apply(normalize_course_type)
    df["course_type_full"] = [t[0] for t in type_info]
    df["course_type_code"] = [t[1] for t in type_info]

    total_records = len(df)
    unique_courses_count = df["course_id"].nunique()
    print(f"[*] Đã trích xuất {total_records} bản ghi mở lớp ({unique_courses_count} môn học duy nhất).")

    os.makedirs(output_dir, exist_ok=True)

    # =========================================================================
    # ĐỊNH DẠNG 1: ke_hoach_mo_hp.json (Bản ghi chi tiết từng lần mở lớp)
    # =========================================================================
    print(f"\n[1/3] Xuất File 1: Danh sách chi tiết từng lần mở lớp...")
    raw_records = []
    for row in df.to_dict(orient="records"):
        raw_records.append({
            "cohort": int(row["cohort"]),
            "term": int(row["term"]),
            "knowledge_block": row["knowledge_block"],
            "course_id": row["course_id"],
            "course_name": row["course_name"],
            "credits": int(row["credits"]),
            "course_type": row["course_type_code"],
            "course_type_desc": row["course_type_full"]
        })

    file_raw = os.path.join(output_dir, "ke_hoach_mo_hp.json")
    with open(file_raw, "w", encoding="utf-8") as f:
        json.dump(raw_records, f, ensure_ascii=False, indent=2)
    print(f"      -> Đã lưu {len(raw_records)} bản ghi vào: '{file_raw}'")

    # =========================================================================
    # ĐỊNH DẠNG 2: courses_from_kehoach.json (Gom nhóm phục vụ bộ giải CP-SAT)
    # =========================================================================
    print(f"\n[2/3] Xuất File 2: Gom nhóm theo môn học phục vụ lập lịch CP-SAT...")
    grouped = df.groupby("course_id").agg({
        "course_name": "first",
        "credits": "first",
        "course_type_code": "first",
        "course_type_full": "first",
        "knowledge_block": lambda x: list(dict.fromkeys(filter(None, x))),
        "term": lambda x: sorted(list(set(x))),
        "cohort": lambda x: sorted(list(set(x)))
    }).reset_index()

    courses_list = []
    for row in grouped.to_dict(orient="records"):
        k_blocks = row["knowledge_block"]
        primary_block = k_blocks[0] if k_blocks else "Khối kiến thức chung"

        courses_list.append({
            "id": row["course_id"],
            "name": row["course_name"],
            "credits": int(row["credits"]),
            "type": row["course_type_full"],
            "type_code": row["course_type_code"],
            "knowledge_block": primary_block,
            "all_knowledge_blocks": k_blocks,
            "terms": row["term"],       # Chu kỳ học kỳ trường mở lớp: [1, 2] hoặc [1, 3]...
            "cohorts": row["cohort"]    # Các khóa áp dụng
        })

    courses_list.sort(key=lambda c: c["id"])

    file_courses = os.path.join(output_dir, "courses_from_kehoach.json")
    with open(file_courses, "w", encoding="utf-8") as f:
        json.dump(courses_list, f, ensure_ascii=False, indent=2)
    print(f"      -> Đã lưu {len(courses_list)} môn học duy nhất vào: '{file_courses}'")

    # Đồng thời xuất bản sao 'courses.json' để đồng bộ với solver
    file_standard_courses = os.path.join(output_dir, "courses.json")
    with open(file_standard_courses, "w", encoding="utf-8") as f:
        json.dump(courses_list, f, ensure_ascii=False, indent=2)
    print(f"      -> Đã đồng bộ schema vào: '{file_standard_courses}'")

    # =========================================================================
    # ĐỊNH DẠNG 3: ke_hoach_theo_khoa_hk.json (Cấu trúc phân cấp Khóa -> Học kỳ)
    # =========================================================================
    print(f"\n[3/3] Xuất File 3: Cấu trúc phân cấp Khóa -> Học kỳ để tra cứu nhanh...")
    hierarchy = {}
    for cohort_val in sorted(df["cohort"].unique()):
        cohort_str = f"Khóa_{cohort_val}"
        hierarchy[cohort_str] = {}
        df_cohort = df[df["cohort"] == cohort_val]

        for term_val in sorted(df_cohort["term"].unique()):
            term_str = f"Học_kỳ_{term_val}"
            df_term = df_cohort[df_cohort["term"] == term_val]

            courses_in_term = []
            for r in df_term.to_dict(orient="records"):
                courses_in_term.append({
                    "course_id": r["course_id"],
                    "course_name": r["course_name"],
                    "credits": int(r["credits"]),
                    "course_type": r["course_type_code"],
                    "knowledge_block": r["knowledge_block"]
                })

            total_tc = sum(c["credits"] for c in courses_in_term)
            hierarchy[cohort_str][term_str] = {
                "total_courses": len(courses_in_term),
                "total_credits": total_tc,
                "courses": courses_in_term
            }

    file_hierarchy = os.path.join(output_dir, "ke_hoach_theo_khoa_hk.json")
    with open(file_hierarchy, "w", encoding="utf-8") as f:
        json.dump(hierarchy, f, ensure_ascii=False, indent=2)
    print(f"      -> Đã lưu cấu trúc phân cấp vào: '{file_hierarchy}'")

    print("\n" + "=" * 76)
    print(" [THÀNH CÔNG] ĐÃ XUẤT TOÀN BỘ DỮ LIỆU SANG JSON TRONG THƯ MỤC DATA!")
    print("=" * 76 + "\n")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Bộ phân tích Excel Kế hoạch mở học phần sang JSON (Tổng quát cho mọi khoa)"
    )
    parser.add_argument(
        "--file", "-f",
        default="Ke_hoach_mo_hoc_phan_CLC_TCTA.xlsx",
        help="Tên file hoặc đường dẫn file Excel kế hoạch mở môn (mặc định: Ke_hoach_mo_hoc_phan_CLC_TCTA.xlsx)"
    )
    parser.add_argument(
        "--sheet", "-s",
        default=None,
        help="Tên sheet cần đọc (mặc định: tự động phát hiện)"
    )
    parser.add_argument(
        "--out", "-o",
        default=None,
        help="Thư mục xuất file JSON kết quả (mặc định: cùng thư mục với script trong Data)"
    )

    args = parser.parse_args()
    convert_excel_to_json(args.file, args.out, args.sheet)
