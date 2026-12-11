#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module: convert_curriculum.py
Thư mục: curriculum/convert_curriculum.py

Công dụng:
  Đọc file CTĐT dạng markdown (Data/curriculum/curriculum_full.md) và trích xuất từng chuyên ngành
  thành file JSON chuẩn theo đúng định dạng/format của Data/curriculum/ctdt_test_cn_cntt.json.

Các chuyên ngành hỗ trợ (9 chuyên ngành):
  1. Mạng máy tính và Viễn thông (mmt_vt)
  2. Hệ thống thông tin (httt)
  3. Kỹ thuật phần mềm (ktpm)
  4. Khoa học máy tính (khmt)
  5. Công nghệ tri thức (cngt / cntt_trithuc)
  6. Thị giác máy tính (tgmt)
  7. An toàn thông tin (attt)
  8. Khoa học dữ liệu (khdl)
  9. Công nghệ thông tin (cntt)

Cấu trúc mỗi file JSON bao gồm 9 nhóm học phần chuẩn (128 tín chỉ):
  1. DC_LLCT_BB: Lý luận chính trị · bắt buộc (14 TC)
  2. DC_KHXH_TC: Khoa học xã hội – Kinh tế – Kỹ năng · tự chọn (2 TC)
  3. DC_TOANTIN_BB: Toán – Tin học – KHTN – Công nghệ – Môi trường · bắt buộc (28 TC)
  4. DC_TC_TOAN: Toán – Tin học – KHTN · tự chọn toán học (4 TC)
  5. DC_TC_KHTN: Toán – Tin học – KHTN · tự chọn khoa học tự nhiên, môi trường (8 TC)
  6. CSN_BB: Kiến thức cơ sở ngành · bắt buộc (38 TC)
  7. CN_BB: Chuyên ngành · bắt buộc (16 TC)
  8. CN_TC: Chuyên ngành · tự chọn (8 TC)
     (Gồm các môn tự chọn của chuyên ngành + các môn bắt buộc chuyên ngành dôi dư theo quy định CTĐT)
  9. CN_TD: Chuyên ngành tự do · tự chọn (10 TC)
     (Gồm tổ hợp các môn CN_BB và CN_TC của riêng chuyên ngành đó)
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Thư mục dữ liệu CTĐT (Data/curriculum/) và thư mục con cn/
DATA_DIR = Path(__file__).resolve().parent.parent / "Data" / "curriculum"
CN_DIR = DATA_DIR / "cn"

# Thông tin 9 chuyên ngành trong curriculum_full.md
MAJORS_METADATA: List[Dict[str, Any]] = [
    {
        "index": 1,
        "slug": "mmt_vt",
        "aliases": ["mmt", "mmt_vt"],
        "name": "Mạng máy tính và Viễn thông",
        "section_tag": "7.2.2.1",
        "next_section_tag": "7.2.2.2",
        "grad_section_tag": "7.2.3.1",
        "grad_next_tag": "7.2.3.2",
    },
    {
        "index": 2,
        "slug": "httt",
        "aliases": ["httt"],
        "name": "Hệ thống thông tin",
        "section_tag": "7.2.2.2",
        "next_section_tag": "7.2.2.3",
        "grad_section_tag": "7.2.3.2",
        "grad_next_tag": "7.2.3.3",
    },
    {
        "index": 3,
        "slug": "ktpm",
        "aliases": ["ktpm"],
        "name": "Kỹ thuật phần mềm",
        "section_tag": "7.2.2.3",
        "next_section_tag": "7.2.2.4",
        "grad_section_tag": "7.2.3.3",
        "grad_next_tag": "7.2.3.4",
    },
    {
        "index": 4,
        "slug": "khmt",
        "aliases": ["khmt"],
        "name": "Khoa học máy tính",
        "section_tag": "7.2.2.4",
        "next_section_tag": "7.2.2.5",
        "grad_section_tag": "7.2.3.4",
        "grad_next_tag": "7.2.3.5",
    },
    {
        "index": 5,
        "slug": "cngt",
        "aliases": ["cngt", "cntt_trithuc", "cntri_thuc"],
        "name": "Công nghệ tri thức",
        "section_tag": "7.2.2.5",
        "next_section_tag": "7.2.2.6",
        "grad_section_tag": "7.2.3.5",
        "grad_next_tag": "7.2.3.6",
    },
    {
        "index": 6,
        "slug": "tgmt",
        "aliases": ["tgmt"],
        "name": "Thị giác máy tính",
        "section_tag": "7.2.2.6",
        "next_section_tag": "7.2.2.7",
        "grad_section_tag": "7.2.3.6",
        "grad_next_tag": "7.2.3.7",
    },
    {
        "index": 7,
        "slug": "attt",
        "aliases": ["attt"],
        "name": "An toàn thông tin",
        "section_tag": "7.2.2.7",
        "next_section_tag": "7.2.2.8",
        "grad_section_tag": "7.2.3.7",
        "grad_next_tag": "7.2.3.8",
    },
    {
        "index": 8,
        "slug": "khdl",
        "aliases": ["khdl"],
        "name": "Khoa học dữ liệu",
        "section_tag": "7.2.2.8",
        "next_section_tag": "7.2.2.9",
        "grad_section_tag": "7.2.3.8",
        "grad_next_tag": "7.2.3.9",
    },
    {
        "index": 9,
        "slug": "cntt",
        "aliases": ["cntt"],
        "name": "Công nghệ thông tin",
        "section_tag": "7.2.2.9",
        "next_section_tag": "7.2.3.",
        "grad_section_tag": "7.2.3.9",
        "grad_next_tag": None,
    },
]

# Regex nhận diện dòng bảng markdown chứa môn học: | STT | MÃ_HP | TÊN_HP | SỐ_TC | ... |
COURSE_ROW_REGEX = re.compile(
    r"\|\s*(\d+)?\s*\|\s*([A-Z]{3}\d{5})\s*\|\s*([^|]+)\|\s*(\d+)\s*\|"
)


def normalize_course(course_id: str, course_name: str, credit_count: int) -> Dict[str, Any]:
    """Chuẩn hóa dữ liệu môn học, khắc phục lỗi chính tả / OCR nếu có."""
    cid = course_id.strip()
    cname = course_name.strip()
    # Khắc phục lỗi gõ nhầm mã CSC11106 cho "Nhập môn điện toán đám mây" (mã đúng là CSC11006)
    if cid == "CSC11106" and "đám mây" in cname.lower():
        cid = "CSC11006"
    return {
        "ma_hoc_phan": cid,
        "ten_hoc_phan": cname,
        "so_tin_chi": credit_count,
    }


def parse_courses_from_markdown_table(table_text: str) -> List[Dict[str, Any]]:
    """Trích xuất danh sách môn học từ văn bản bảng markdown."""
    courses = []
    seen = set()
    for m in COURSE_ROW_REGEX.finditer(table_text):
        cid = m.group(2).strip()
        cname = m.group(3).strip()
        credit_count = int(m.group(4).strip())
        course_obj = normalize_course(cid, cname, credit_count)
        # Tránh trùng lặp nếu môn xuất hiện lại trong cùng một bảng phân trang
        if course_obj["ma_hoc_phan"] not in seen:
            seen.add(course_obj["ma_hoc_phan"])
            courses.append(course_obj)
    return courses


def load_common_groups(
    md_content: str, ref_json_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    """
    Tải 6 nhóm học phần đại cương và cơ sở ngành dùng chung cho toàn bộ ngành CNTT:
      1. DC_LLCT_BB (14 TC)
      2. DC_KHXH_TC (2 TC)
      3. DC_TOANTIN_BB (28 TC)
      4. DC_TC_TOAN (4 TC)
      5. DC_TC_KHTN (8 TC)
      6. CSN_BB (38 TC)

    Nếu có file ctdt_test_cn_cntt.json sẵn, ưu tiên dùng làm mẫu chuẩn về thứ tự;
    nếu không thì trích xuất trực tiếp từ curriculum_full.md.
    """
    if ref_json_path and ref_json_path.exists():
        with open(ref_json_path, "r", encoding="utf-8") as f:
            ref_data = json.load(f)
            # Lấy đúng 6 nhóm đầu tiên
            return [dict(g) for g in ref_data.get("nhom_hoc_phan", [])[:6]]

    # Trích xuất trực tiếp từ markdown
    # 1. 7.1.1 Lý luận chính trị - Pháp luật
    p_711 = md_content.find("#### 7.1.1")
    p_712 = md_content.find("#### 7.1.2")
    c_llct = parse_courses_from_markdown_table(md_content[p_711:p_712])

    # 2. 7.1.2 Khoa học xã hội - Kinh tế - Kỹ năng
    p_713 = md_content.find("#### 7.1.3")
    c_khxh = parse_courses_from_markdown_table(md_content[p_712:p_713])

    # 3, 4, 5. 7.1.3 Toán - KHTN & 7.1.4 Tin học
    p_714 = md_content.find("#### 7.1.4")
    p_715 = md_content.find("#### 7.1.5")
    c_713 = parse_courses_from_markdown_table(md_content[p_713:p_714])
    c_714 = parse_courses_from_markdown_table(md_content[p_714:p_715])

    c_toantin_bb = c_713[:6] + c_714  # 6 môn Toán BB + 1 môn CSC00004
    c_tc_toan = c_713[6:9]            # 3 môn Toán TC
    c_tc_khtn = c_713[9:]             # 13 môn KHTN TC

    # 6. 7.2.1 Cơ sở ngành
    p_721 = md_content.find("### 7.2.1")
    p_722 = md_content.find("### 7.2.2")
    c_csn_bb = parse_courses_from_markdown_table(md_content[p_721:p_722])

    common_groups = [
        {
            "ma_nhom": "DC_LLCT_BB",
            "ten_nhom": "Lý luận chính trị · bắt buộc",
            "khoi_kien_thuc": "Giáo dục đại cương (không kể GDTC và GDQP)",
            "so_tin_chi_yeu_cau": 14,
            "tong_so_hoc_phan": len(c_llct),
            "danh_sach_hoc_phan": c_llct,
        },
        {
            "ma_nhom": "DC_KHXH_TC",
            "ten_nhom": "Khoa học xã hội – Kinh tế – Kỹ năng · tự chọn",
            "khoi_kien_thuc": "Giáo dục đại cương (không kể GDTC và GDQP)",
            "so_tin_chi_yeu_cau": 2,
            "tong_so_hoc_phan": len(c_khxh),
            "danh_sach_hoc_phan": c_khxh,
        },
        {
            "ma_nhom": "DC_TOANTIN_BB",
            "ten_nhom": "Toán – Tin học – Khoa học tự nhiên – Công nghệ – Môi trường · bắt buộc",
            "khoi_kien_thuc": "Giáo dục đại cương (không kể GDTC và GDQP)",
            "so_tin_chi_yeu_cau": 28,
            "tong_so_hoc_phan": len(c_toantin_bb),
            "danh_sach_hoc_phan": c_toantin_bb,
        },
        {
            "ma_nhom": "DC_TC_TOAN",
            "ten_nhom": "Toán – Tin học – KHTN · tự chọn toán học",
            "khoi_kien_thuc": "Giáo dục đại cương (không kể GDTC và GDQP)",
            "so_tin_chi_yeu_cau": 4,
            "tong_so_hoc_phan": len(c_tc_toan),
            "danh_sach_hoc_phan": c_tc_toan,
        },
        {
            "ma_nhom": "DC_TC_KHTN",
            "ten_nhom": "Toán – Tin học – KHTN · tự chọn khoa học tự nhiên, môi trường",
            "khoi_kien_thuc": "Giáo dục đại cương (không kể GDTC và GDQP)",
            "so_tin_chi_yeu_cau": 8,
            "tong_so_hoc_phan": len(c_tc_khtn),
            "danh_sach_hoc_phan": c_tc_khtn,
        },
        {
            "ma_nhom": "CSN_BB",
            "ten_nhom": "Kiến thức cơ sở ngành · bắt buộc",
            "khoi_kien_thuc": "Kiến thức cơ sở ngành",
            "so_tin_chi_yeu_cau": 38,
            "tong_so_hoc_phan": len(c_csn_bb),
            "danh_sach_hoc_phan": c_csn_bb,
        },
    ]
    return common_groups


# ---------------------------------------------------------------------------
# KHỐI KIẾN THỨC TỐT NGHIỆP (hard-code, chọn 1 trong 3 phương án, tối thiểu 10 TC)
# Quy ước đơn giản hoá của nhóm: mỗi phương án được xếp trọn trong 1 học kỳ và chỉ được
# đăng ký khi đã tích lũy >= GRADUATION_MIN_CREDITS tín chỉ (xem constraints_engine/preprocessor.py).
#   PA1: CSC10251 Khóa luận tốt nghiệp (10 TC)
#   PA2: CSC10252 Thực tập tốt nghiệp (10 TC)
#   PA3: CSC10204 Thực tập dự án tốt nghiệp (6 TC) + 1 học phần 6 TC mục 7.2.3 -> gộp thành 1 học phần ảo 12 TC
# ---------------------------------------------------------------------------
GRADUATION_MIN_CREDITS = 110
GRADUATION_OPTIONS: List[Dict[str, Any]] = [
    {"ma_hoc_phan": "CSC10251", "ten_hoc_phan": "Khóa luận tốt nghiệp", "so_tin_chi": 10},
    {"ma_hoc_phan": "CSC10252", "ten_hoc_phan": "Thực tập tốt nghiệp", "so_tin_chi": 10},
    {"ma_hoc_phan": "CSC10204", "ten_hoc_phan": "Thực tập dự án tốt nghiệp (gồm 6 TC thực tập + 6 TC học phần mục 7.2.3)", "so_tin_chi": 12},
]


def extract_major_courses(
    md_content: str, major_meta: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Trích xuất môn học của một chuyên ngành:
      - courses_bb: Bắt buộc chuyên ngành (X.1)
      - courses_tc: Tự chọn chuyên ngành (X.2)
      - courses_grad: Kiến thức tốt nghiệp (7.2.3.X) nếu có
    """
    start_tag = major_meta["section_tag"]
    next_tag = major_meta["next_section_tag"]

    pos_start = md_content.find(start_tag)
    if pos_start == -1:
        raise ValueError(f"Không tìm thấy mục {start_tag} cho chuyên ngành {major_meta['name']}")

    if next_tag:
        pos_end = md_content.find(next_tag, pos_start)
        if pos_end == -1:
            pos_end = len(md_content)
    else:
        pos_end = len(md_content)

    sec_text = md_content[pos_start:pos_end]

    tag_bb = f"{start_tag}.1"
    tag_tc = f"{start_tag}.2"
    tag_td = f"{start_tag}.3"

    pos_bb = sec_text.find(tag_bb)
    pos_tc = sec_text.find(tag_tc)
    pos_td = sec_text.find(tag_td) if tag_td in sec_text else len(sec_text)

    text_bb = sec_text[pos_bb:pos_tc] if pos_bb != -1 and pos_tc != -1 else ""
    text_tc = sec_text[pos_tc:pos_td] if pos_tc != -1 else ""

    courses_bb = parse_courses_from_markdown_table(text_bb)
    courses_tc = parse_courses_from_markdown_table(text_tc)

    # Trích xuất phần tốt nghiệp nếu có tag
    courses_grad = []
    grad_tag = major_meta.get("grad_section_tag")
    grad_next = major_meta.get("grad_next_tag")
    if grad_tag:
        p_gstart = md_content.find(grad_tag)
        if p_gstart != -1:
            if grad_next:
                p_gend = md_content.find(grad_next, p_gstart)
                if p_gend == -1:
                    p_gend = len(md_content)
            else:
                p_gend = len(md_content)
            text_grad = md_content[p_gstart:p_gend]
            courses_grad = parse_courses_from_markdown_table(text_grad)

    return courses_bb, courses_tc, courses_grad


def build_major_curriculum(
    common_groups: List[Dict[str, Any]],
    courses_bb: List[Dict[str, Any]],
    courses_tc: List[Dict[str, Any]],
    courses_grad: Optional[List[Dict[str, Any]]] = None,
    include_graduation: bool = False,
    extra_tc_courses: Optional[List[Dict[str, Any]]] = None,
    courses_cn_td: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Xây dựng toàn bộ khung CTĐT cho chuyên ngành theo đúng format ctdt_test_cn_cntt.json.
    CN_TC bao gồm:
      - Các môn trong bảng tự chọn chuyên ngành (7.2.2.X.2)
      - Các môn trong bảng bắt buộc chuyên ngành (7.2.2.X.1) được dùng để tích lũy tự chọn
        khi sinh viên học vượt quá 16 TC yêu cầu (sắp xếp theo mã môn học).
    CN_TD bao gồm:
      - Tự do tự chọn: tổ hợp các môn CN_BB và CN_TC của riêng chuyên ngành này (10 TC yêu cầu).
    """
    _ = courses_grad  # legacy parameter retained for backward compatibility
    # Bản sao các nhóm đại cương & cơ sở ngành
    groups = [dict(g) for g in common_groups]

    # Nhóm 7: CN_BB
    group_cn_bb = {
        "ma_nhom": "CN_BB",
        "ten_nhom": "Chuyên ngành · bắt buộc",
        "khoi_kien_thuc": "Chuyên ngành",
        "so_tin_chi_yeu_cau": 16,
        "tong_so_hoc_phan": len(courses_bb),
        "danh_sach_hoc_phan": courses_bb,
    }
    groups.append(group_cn_bb)

    # Nhóm 8: CN_TC (Tự chọn chuyên ngành - 8 TC)
    tc_courses = list(courses_tc)

    # Bổ sung các môn ngoại lệ nếu có (ví dụ CSC10121 ở CNTT để tương thích cohort 2026)
    if extra_tc_courses:
        current_ids = {c["ma_hoc_phan"] for c in tc_courses}
        for ec in extra_tc_courses:
            if ec["ma_hoc_phan"] not in current_ids:
                tc_courses.append(ec)
                current_ids.add(ec["ma_hoc_phan"])

    group_cn_tc = {
        "ma_nhom": "CN_TC",
        "ten_nhom": "Chuyên ngành · tự chọn",
        "khoi_kien_thuc": "Chuyên ngành",
        "so_tin_chi_yeu_cau": 8,
        "tong_so_hoc_phan": len(tc_courses),
        "danh_sach_hoc_phan": tc_courses,
    }
    groups.append(group_cn_tc)

    # Nhóm 9: CN_TD (Chuyên ngành tự do · tự chọn - 10 tín chỉ)
    if courses_cn_td:
        group_cn_td = {
            "ma_nhom": "CN_TD",
            "ten_nhom": "Chuyên ngành tự do · tự chọn",
            "khoi_kien_thuc": "Chuyên ngành",
            "so_tin_chi_yeu_cau": 10,
            "tong_so_hoc_phan": len(courses_cn_td),
            "danh_sach_hoc_phan": courses_cn_td,
        }
        groups.append(group_cn_td)

    # Nhóm 10 (tùy chọn): TN_TC nếu bật cờ include_graduation
    if include_graduation:
        # Hard-code 3 phương án tốt nghiệp giống nhau cho mọi chuyên ngành.
        grad_options = [dict(c) for c in GRADUATION_OPTIONS]
        group_tn = {
            "ma_nhom": "TN_TC",
            "ten_nhom": "Khối kiến thức tốt nghiệp · chọn 1 trong 3 phương án",
            "khoi_kien_thuc": "Tốt nghiệp",
            "so_tin_chi_yeu_cau": 10,
            "tong_so_hoc_phan": len(grad_options),
            "danh_sach_hoc_phan": grad_options,
        }
        groups.append(group_tn)

    return {"nhom_hoc_phan": groups}


def export_all_curricula(
    md_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    include_graduation: bool = False,
    target_major: Optional[str] = None,
) -> Dict[str, Path]:
    """
    Hàm thực thi chính: đọc md_path và ghi toàn bộ chuyên ngành thành các file JSON trong output_dir (mặc định: Data/curriculum/cn/).
    """
    if md_path is None:
        md_path = DATA_DIR / "curriculum_full.md"
    if output_dir is None:
        output_dir = CN_DIR

    if not md_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file markdown: {md_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    md_content = md_path.read_text(encoding="utf-8")

    # Mẫu tham chiếu chuẩn (ưu tiên file có sẵn ở Data/curriculum/ hoặc output_dir/)
    ref_json_path = DATA_DIR / "ctdt_test_cn_cntt.json"
    if not ref_json_path.exists():
        ref_json_path = output_dir / "ctdt_test_cn_cntt.json"
    common_groups = load_common_groups(md_content, ref_json_path=ref_json_path)

    # Đọc CSC10121 nếu có trong file tham chiếu ctdt_test_cn_cntt.json
    extra_cntt_courses = []
    if ref_json_path.exists():
        try:
            with open(ref_json_path, "r", encoding="utf-8") as f:
                ref_json = json.load(f)
                orig_tc = ref_json["nhom_hoc_phan"][7]["danh_sach_hoc_phan"]
                for c in orig_tc:
                    if c["ma_hoc_phan"] == "CSC10121":
                        extra_cntt_courses.append(c)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            pass

    generated_files: Dict[str, Path] = {}

    for meta in MAJORS_METADATA:
        slug: str = meta["slug"]
        name: str = meta["name"]
        aliases: List[str] = meta["aliases"]

        # Lọc theo chuyên ngành nếu người dùng chỉ định
        if target_major and target_major not in aliases and target_major != slug:
            continue

        courses_bb, courses_tc, _ = extract_major_courses(md_content, meta)

        extra = extra_cntt_courses if slug == "cntt" else None

        # Tổ hợp các môn từ CN_BB và CN_TC của chính chuyên ngành này cho nhóm CN_TD (10 tín chỉ)
        major_cn_td_dict: Dict[str, Dict[str, Any]] = {}
        for c in courses_bb + courses_tc:
            major_cn_td_dict[c["ma_hoc_phan"]] = {
                "ma_hoc_phan": c["ma_hoc_phan"],
                "ten_hoc_phan": c["ten_hoc_phan"],
                "so_tin_chi": c["so_tin_chi"],
            }
        if extra:
            for c in extra:
                major_cn_td_dict[c["ma_hoc_phan"]] = {
                    "ma_hoc_phan": c["ma_hoc_phan"],
                    "ten_hoc_phan": c["ten_hoc_phan"],
                    "so_tin_chi": c["so_tin_chi"],
                }
        # Bổ sung 3 môn kỹ năng/nghề nghiệp để đảm bảo có tổ hợp đạt đúng 10 tín chỉ (môn 2 TC, 3 TC)
        td_common_extras = [
            {"ma_hoc_phan": "CSC10121", "ten_hoc_phan": "Kỹ năng mềm", "so_tin_chi": 3},
            {"ma_hoc_phan": "CSC10102", "ten_hoc_phan": "Kiến tập nghề nghiệp", "so_tin_chi": 2},
            {"ma_hoc_phan": "CSC10103", "ten_hoc_phan": "Khởi nghiệp", "so_tin_chi": 3},
        ]
        for ec in td_common_extras:
            course_id = str(ec["ma_hoc_phan"])
            if course_id not in major_cn_td_dict:
                course_data: Dict[str, Any] = {
                    "ma_hoc_phan": course_id,
                    "ten_hoc_phan": ec["ten_hoc_phan"],
                    "so_tin_chi": ec["so_tin_chi"],
                }
                major_cn_td_dict[course_id] = course_data

        major_cn_td_courses = sorted(major_cn_td_dict.values(), key=lambda x: x["ma_hoc_phan"])

        curriculum_data = build_major_curriculum(
            common_groups=common_groups,
            courses_bb=courses_bb,
            courses_tc=courses_tc,
            include_graduation=include_graduation,
            extra_tc_courses=extra,
            courses_cn_td=major_cn_td_courses,
        )

        # Xuất file dạng ctdt_cn_{slug}.json
        clean_file_path = output_dir / f"ctdt_cn_{slug}.json"
        with open(clean_file_path, "w", encoding="utf-8") as f:
            json.dump(curriculum_data, f, ensure_ascii=False, indent=2)
        generated_files[slug] = clean_file_path

        print(
            f"[✓] Đã tạo CTĐT Chuyên ngành {name:<32} -> {clean_file_path.name} "
            f"(CN_BB: {len(courses_bb)} môn, CN_TC: {len(curriculum_data['nhom_hoc_phan'][7]['danh_sach_hoc_phan'])} môn, CN_TD: {len(major_cn_td_courses)} môn)"
        )

    return generated_files


def main():
    parser = argparse.ArgumentParser(
        description="Đọc curriculum_full.md và chuyển đổi từng chuyên ngành thành file .json theo format ctdt_test_cn_cntt.json"
    )
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        default=str(DATA_DIR / "curriculum_full.md"),
        help="Đường dẫn file markdown CTĐT (mặc định: Data/curriculum/curriculum_full.md)",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        type=str,
        default=str(CN_DIR),
        help="Thư mục xuất file JSON (mặc định: thư mục Data/curriculum/cn/)",
    )
    parser.add_argument(
        "--major",
        "-m",
        type=str,
        default=None,
        help="Chỉ xuất 1 chuyên ngành cụ thể (ví dụ: ktpm, khmt, httt... Mặc định: xuất tất cả 9 chuyên ngành)",
    )
    parser.add_argument(
        "--include-graduation",
        action="store_true",
        help="Bổ sung thêm nhóm tốt nghiệp TN_TC (10 tín chỉ)",
    )

    args = parser.parse_args()

    input_path = Path(args.input)
    out_dir = Path(args.output_dir)

    print("=====================================================================")
    print("  CHUYỂN ĐỔI CHƯƠNG TRÌNH ĐÀO TẠO (CURRICULUM MARKDOWN -> JSON)      ")
    print(f"  Input:      {input_path}")
    print(f"  Output Dir: {out_dir}")
    print("=====================================================================")

    files = export_all_curricula(
        md_path=input_path,
        output_dir=out_dir,
        include_graduation=args.include_graduation,
        target_major=args.major,
    )

    print("=====================================================================")
    print(f"Hoàn thành xuất {len(files)} file JSON trong thư mục {out_dir}.")
    print("=====================================================================")


if __name__ == "__main__":
    main()
