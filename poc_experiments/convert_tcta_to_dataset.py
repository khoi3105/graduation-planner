#!/usr/bin/env python3
"""
Convert courses_detail.json into hcmus_tcta_k2025 dataset for curriculum planner.
"""

import json
import os

def convert():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    source_file = os.path.join(base_dir, "courses_detail.json")
    target_dir = os.path.join(base_dir, "Resource-Constrained-Project-Scheduling-Problem-with-Selection-Modulo-Time-Windows---RCPSP-SMTW", "data", "hcmus_tcta_k2025")
    os.makedirs(target_dir, exist_ok=True)
    os.makedirs(os.path.join(target_dir, "regulations"), exist_ok=True)
    os.makedirs(os.path.join(target_dir, "students"), exist_ok=True)

    with open(source_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. courses.json
    courses = []
    name_to_id = {}
    for c in data:
        cid = c["course_id"]
        name_vi = c["name_vi"]
        name_en = c["name_en"]
        name_to_id[name_en] = cid
        name_to_id[name_vi] = cid
        rel = c.get("relation_to_curriculum", "")
        tags = []
        if "General" in rel:
            tags.append("general")
        if "Foundation" in rel:
            tags.append("foundation")
        if "Specializations" in rel:
            tags.append("specialization")
        if "Graduating" in rel:
            tags.append("graduation")

        courses.append({
            "id": cid,
            "name": name_vi,
            "credits": c["credits"]["total"],
            "workload": 2,
            "tags": tags,
            "source": "official_tcta_2025"
        })

    with open(os.path.join(target_dir, "courses.json"), "w", encoding="utf-8") as f:
        json.dump(courses, f, ensure_ascii=False, indent=2)

    # 2. dependencies.json
    deps = []
    for c in data:
        target = c["course_id"]
        for p in c.get("prior_courses", []):
            source = name_to_id.get(p)
            if source:
                deps.append({
                    "source": source,
                    "target": target,
                    "type": "PREREQUISITE",
                    "note": f"Yêu cầu hoàn thành {p}"
                })

    with open(os.path.join(target_dir, "dependencies.json"), "w", encoding="utf-8") as f:
        json.dump(deps, f, ensure_ascii=False, indent=2)

    # 3. offerings.json
    # Đại cương & Cơ sở: mở HK1, HK2 (và Hè cho đại cương)
    # Chuyên ngành & Tốt nghiệp: phân bổ theo kỳ
    offerings = []
    for c in data:
        cid = c["course_id"]
        rel = c.get("relation_to_curriculum", "")
        if "General Education (compulsory)" in rel:
            terms = ["HK1", "HK2", "HE"]
        elif "Foundation in concentrations" in rel:
            terms = ["HK1", "HK2"]
        elif "Graduating" in rel:
            terms = ["HK1", "HK2"]
        else: # Electives
            # Mã số chẵn mở HK2, mã số lẻ mở HK1
            last_digits = "".join(filter(str.isdigit, cid))
            if last_digits and int(last_digits[-1]) % 2 == 0:
                terms = ["HK2"]
            else:
                terms = ["HK1"]
        offerings.append({
            "course": cid,
            "terms": terms
        })

    with open(os.path.join(target_dir, "offerings.json"), "w", encoding="utf-8") as f:
        json.dump(offerings, f, ensure_ascii=False, indent=2)

    # 4. curriculum.json
    # Khối đại cương (DC), Cơ sở ngành (CSN), Chuyên ngành (CN), Tốt nghiệp (TN)
    dc_comp = [c["course_id"] for c in data if c.get("relation_to_curriculum") == "General Education (compulsory)"]
    dc_elec = [c["course_id"] for c in data if c.get("relation_to_curriculum") == "General Education (elective)"]
    csn_comp = [c["course_id"] for c in data if c.get("relation_to_curriculum") == "Foundation in concentrations (compulsory)"]
    cn_elec = [c["course_id"] for c in data if c.get("relation_to_curriculum") == "Specializations (elective)"]
    tn_elec = [c["course_id"] for c in data if c.get("relation_to_curriculum") == "Graduating works (elective)"]

    curriculum = {
        "id": "TCTA_K2025",
        "name": "Chương trình Đào tạo Đề án / Tiên tiến Khóa 2025 (Khoa CNTT - HCMUS)",
        "total_credits_required": 138,
        "credit_rule": "at_least",
        "standard_main_terms": 8,
        "blocks": [
            {
                "id": "DC",
                "name": "Giáo dục đại cương",
                "rule": "MIN_CREDITS",
                "required_credits": 50,
                "kind": "general",
                "children": [
                    {
                        "id": "DC_COMP",
                        "name": "Đại cương bắt buộc",
                        "rule": "ALL_MANDATORY",
                        "required_credits": sum(c["credits"]["total"] for c in data if c["course_id"] in dc_comp),
                        "courses": [{"id": cid, "mandatory": True} for cid in dc_comp]
                    },
                    {
                        "id": "DC_ELEC",
                        "name": "Đại cương tự chọn",
                        "rule": "MIN_CREDITS",
                        "required_credits": 6,
                        "courses": [{"id": cid, "mandatory": False} for cid in dc_elec]
                    }
                ]
            },
            {
                "id": "CSN",
                "name": "Cơ sở ngành bắt buộc",
                "rule": "ALL_MANDATORY",
                "required_credits": sum(c["credits"]["total"] for c in data if c["course_id"] in csn_comp),
                "kind": "foundation",
                "courses": [{"id": cid, "mandatory": True} for cid in csn_comp]
            },
            {
                "id": "CN",
                "name": "Chuyên ngành tự chọn",
                "rule": "MIN_CREDITS",
                "required_credits": 30,
                "kind": "specialization",
                "courses": [{"id": cid, "mandatory": False} for cid in cn_elec]
            },
            {
                "id": "TN",
                "name": "Khối tốt nghiệp",
                "rule": "MIN_CREDITS",
                "required_credits": 10,
                "kind": "graduation",
                "courses": [{"id": cid, "mandatory": False} for cid in tn_elec]
            }
        ],
        "specializations": [
            {"id": "KHMT", "name": "Khoa học máy tính", "block_id": "CN"},
            {"id": "CNPM", "name": "Công nghệ phần mềm", "block_id": "CN"},
            {"id": "HTTT", "name": "Hệ thống thông tin", "block_id": "CN"},
            {"id": "MMT", "name": "Mạng máy tính & Viễn thông", "block_id": "CN"}
        ],
        "graduation_conditions": {
            "min_total_credits": 138,
            "required_blocks": ["DC", "CSN", "CN", "TN"]
        }
    }

    with open(os.path.join(target_dir, "curriculum.json"), "w", encoding="utf-8") as f:
        json.dump(curriculum, f, ensure_ascii=False, indent=2)

    # 5. equivalences.json & regulations/default.json & advisor.json
    with open(os.path.join(target_dir, "equivalences.json"), "w", encoding="utf-8") as f:
        json.dump([], f, ensure_ascii=False, indent=2)

    regulation = {
        "id": "default",
        "min_credits_main": 14,
        "max_credits_main": 24,
        "max_credits_summer": 8,
        "final_term_min_exempt": True,
        "max_main_terms": 12,
        "allow_empty_main_terms": False,
        "allow_double_count_across_blocks": False,
        "load_rules": [
            {"when": "academic_warning", "min_credits_main": 10, "max_credits_main": 14}
        ]
    }
    with open(os.path.join(target_dir, "regulations", "default.json"), "w", encoding="utf-8") as f:
        json.dump(regulation, f, ensure_ascii=False, indent=2)

    advisor = {
        "topics": {},
        "careers": {},
        "indicators": {}
    }
    with open(os.path.join(target_dir, "advisor.json"), "w", encoding="utf-8") as f:
        json.dump(advisor, f, ensure_ascii=False, indent=2)

    # 6. Sample student
    student_sv01 = {
        "id": "sv01",
        "name": "Nguyễn Minh An (Tân sinh viên TCTA K2025)",
        "cohort_year": 2025,
        "curriculum_id": "TCTA_K2025",
        "next_term": {
            "year": 2025,
            "kind": "HK1"
        },
        "records": [],
        "declared_specialization": "KHMT",
        "interests": {
            "ai_ml": 5,
            "data": 4
        },
        "career_goals": [
            "ai_engineer"
        ],
        "note": "Tân sinh viên Chương trình Tiên Tiến Khóa 2025"
    }
    with open(os.path.join(target_dir, "students", "sv01_tcta.json"), "w", encoding="utf-8") as f:
        json.dump(student_sv01, f, ensure_ascii=False, indent=2)

    print("Da chuyen doi thanh cong du lieu TCTA K2025 sang:")
    print(f" -> {target_dir}")

if __name__ == "__main__":
    convert()
