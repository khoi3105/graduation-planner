#!/usr/bin/env python3
"""
MODULE XUẤT LỘ TRÌNH HỌC TẬP SANG ĐỊNH DẠNG JSON (SCHEDULE EXPORTER)
File: ComputationalThinking_Group3/constraints_engine/exporter.py
Đồ án Tư duy tính toán (CSC10014) - Nhóm 3

Chức năng:
  - Chuyển đổi SolverOutput từ CP-SAT Solver thành cấu trúc Dictionary / JSON.
  - Phân cụm chi tiết theo từng học kỳ: mã môn, tên môn, số tín chỉ, nhóm học phần.
  - Hỗ trợ lưu trực tiếp ra file .json hoặc trả về chuỗi JSON string / dict Python.
"""

import json
from pathlib import Path
from typing import Any, Dict, Union

# Thư mục gốc chứa run_planner.py (ComputationalThinking_Group3)
_PROJECT_DIR = Path(__file__).resolve().parent.parent


def schedule_to_dict(
    output: Any,
    include_status: bool = False,
    as_list: bool = False
) -> Union[Dict[str, Any], list]:
    """
    Chuyển đổi đối tượng SolverOutput thành Dictionary / List gom nhóm theo từng học kỳ.
    
    Args:
        output: Đối tượng SolverOutput trả về từ solve_academic_plan()
        include_status: Có kèm dòng status (OPTIMAL/FEASIBLE) hay không (mặc định False)
        as_list: Nếu True, trả về trực tiếp danh sách các học kỳ [ { "hoc_ky": 1, ... }, ... ]
        
    Returns:
        Dict hoặc List chứa thông tin lộ trình đầy đủ theo từng học kỳ (không chứa status)
    """
    if not hasattr(output, "schedule") or not output.schedule:
        if as_list:
            return []
        res: Dict[str, Any] = {
            "so_hoc_ky": 0,
            "tong_tin_chi": 0,
            "lo_trinh_theo_hoc_ky": []
        }
        if include_status:
            res["status"] = getattr(output, "status", "UNKNOWN")
        return res

    total_credits = sum(term.total_credits for term in output.schedule)

    terms_list = []
    for term in output.schedule:
        courses_list = []
        for c in term.courses:
            courses_list.append({
                "ma_mon": c.course_id,
                "ten_mon": c.name,
                "tin_chi": c.credits,
                "nhom": c.group_id
            })

        terms_list.append({
            "hoc_ky": term.term,
            "tong_tin_chi": term.total_credits,
            "so_luong_mon": len(term.courses),
            "danh_sach_mon": courses_list
        })

    if as_list:
        return terms_list

    result: Dict[str, Any] = {}
    if include_status:
        result["status"] = output.status

    result.update({
        "so_hoc_ky": len(output.schedule),
        "tong_tin_chi": total_credits,
        "lo_trinh_theo_hoc_ky": terms_list
    })

    return result


def schedule_to_json_str(
    output: Any,
    indent: int = 2,
    include_status: bool = False,
    as_list: bool = False
) -> str:
    """
    Chuyển đổi SolverOutput thành chuỗi JSON định dạng đẹp (pretty-printed).
    
    Args:
        output: Đối tượng SolverOutput
        indent: Số khoảng trắng thụt lề (mặc định 2)
        include_status: Có kèm dòng status (OPTIMAL) hay không (mặc định False)
        as_list: Có xuất dạng mảng danh sách học kỳ hay không
        
    Returns:
        Chuỗi JSON (string) với hỗ trợ tiếng Việt UTF-8 đầy đủ
    """
    data_dict = schedule_to_dict(output, include_status=include_status, as_list=as_list)
    return json.dumps(data_dict, ensure_ascii=False, indent=indent)


def export_schedule_to_json(
    output: Any,
    file_path: Union[str, Path] = "lo_trinh_tot_nghiep.json",
    indent: int = 2,
    include_status: bool = False,
    as_list: bool = False
) -> str:
    """
    Xuất đối tượng SolverOutput ra file JSON trên đĩa (mặc định không lấy dòng status/OPTIMAL).
    Mặc định lưu vào cùng thư mục với run_planner.py (ComputationalThinking_Group3).
    
    Args:
        output: Đối tượng SolverOutput trả về từ solve_academic_plan()
        file_path: Tên hoặc đường dẫn file JSON cần lưu (mặc định 'lo_trinh_tot_nghiep.json')
        indent: Độ thụt lề format JSON
        include_status: Có lấy dòng 'status': 'OPTIMAL' không (mặc định False)
        as_list: Nếu True, xuất file dạng danh sách [ {...}, {...} ] trực tiếp
        
    Returns:
        Đường dẫn tuyệt đối của file JSON vừa được tạo
    """
    path = Path(file_path)
    # Nếu là đường dẫn tương đối, luôn ưu tiên lưu vào cùng thư mục với run_planner.py
    if not path.is_absolute():
        path = _PROJECT_DIR / path

    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)

    json_str = schedule_to_json_str(
        output,
        indent=indent,
        include_status=include_status,
        as_list=as_list
    )

    with open(path, "w", encoding="utf-8") as f:
        f.write(json_str)

    return str(path)


if __name__ == "__main__":
    # Test độc lập
    print("Module exporter.py sẵn sàng hoạt động!")

