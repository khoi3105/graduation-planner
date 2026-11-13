#!/usr/bin/env python3
"""
=============================================================================
MODULE 4: SOLVER ENGINE & FALLBACK RELAXATION
Môn học: CSC10014 - Tư duy tính toán (Computational Thinking)
Đề tài: Hệ thống quy hoạch lộ trình học tập cá nhân hóa (RCPSP-SMTW)
Thành viên phụ trách: Ngọc (Phần 4: Solver Engine & Fallback)

CHỨC NĂNG CỦA MODULE:
1. Solver Engine:
   - Tiếp nhận mô hình CP-SAT, cấu hình tham số (thời gian chạy, số luồng).
   - Thực thi bộ giải `solver.Solve(model)` và bắt các trạng thái:
     OPTIMAL, FEASIBLE, INFEASIBLE, MODEL_INVALID, UNKNOWN.
   - Trích xuất nghiệm nhị phân x[c, t] và kỳ xếp term_vars[c].

2. Fallback & Relaxation Engine (Linh hồn của phần 4):
   - Khi bài toán bị INFEASIBLE (vô nghiệm), hệ thống KHÔNG dừng lại báo lỗi chung chung.
   - Tự động chạy cơ chế Relaxation: "BỎ LẦN LƯỢT TỪNG ĐIỀU KIỆN" theo thứ tự ưu tiên
     để tìm ra NGUYÊN NHÂN GỐC RỄ (Root Cause Analysis):
     + Bước 1: Nới lỏng trần tín chỉ (Max credits per term)
     + Bước 2: Nới lỏng chu kỳ mở môn (Offering terms / Modulo time windows)
     + Bước 3: Nới lỏng giới hạn số học kỳ (Extend max terms / Graduation horizon)
     + Bước 4: Nới lỏng từng cặp môn tiên quyết (Prerequisite relaxation / Co-requisite)
   - Xuất ra Báo cáo chẩn đoán (Infeasibility Report) kèm Phương án Fallback khả thi
     để cứu vãn kế hoạch học tập của sinh viên.
=============================================================================
"""

import copy
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple

try:
    from ortools.sat.python import cp_model
    HAS_ORTOOLS = True
except ImportError:
    HAS_ORTOOLS = False


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    MODEL_INVALID = "MODEL_INVALID"
    UNKNOWN = "UNKNOWN"


class RelaxationType(str, Enum):
    MAX_CREDITS = "MAX_CREDITS"          # Trần tín chỉ mỗi kỳ
    OFFERING_TERMS = "OFFERING_TERMS"    # Chu kỳ mở môn (chỉ mở HK1 / HK2)
    MAX_TERMS = "MAX_TERMS"              # Giới hạn số học kỳ tốt nghiệp
    PREREQUISITE = "PREREQUISITE"        # Môn tiên quyết
    MULTI = "MULTI_COMBINED"             # Kết hợp nhiều điều kiện


@dataclass
class RelaxationTrial:
    """Ghi nhận nhật ký của một lần thử nghiệm nới lỏng điều kiện."""
    relaxation_type: RelaxationType
    condition_name: str
    description: str
    relaxed_value: any
    status: SolverStatus
    is_feasible: bool
    schedule: Optional[Dict[str, int]] = None
    culprits: List[str] = field(default_factory=list)


@dataclass
class InfeasibilityReport:
    """Báo cáo nguyên nhân gốc rễ và giải pháp khi bài toán bị INFEASIBLE."""
    is_infeasible: bool
    root_cause_type: Optional[RelaxationType] = None
    root_cause_title: str = ""
    culprits: List[str] = field(default_factory=list)
    explanation: str = ""
    actionable_suggestions: List[str] = field(default_factory=list)
    relaxation_trials: List[RelaxationTrial] = field(default_factory=list)
    successful_trial: Optional[RelaxationTrial] = None
    fallback_schedule: Optional[Dict[str, int]] = None


@dataclass
class SolverOutput:
    """Kết quả trả về từ Solver Engine cho Module 5 (Output Parser)."""
    status: SolverStatus
    is_feasible: bool
    schedule: Dict[str, int]
    solve_time_seconds: float
    objective_value: Optional[float] = None
    is_fallback: bool = False
    infeasibility_report: Optional[InfeasibilityReport] = None
    raw_status_name: str = ""


# =============================================================================
# HELPER: DỰNG MÔ HÌNH CP-SAT THUẦN (TƯƠNG THÍCH HOẶC GỌI TỪ PHẦN 3 CỦA NHÂN)
# =============================================================================

def build_model_internal(courses: Dict[str, dict],
                         prereqs: List[Tuple[str, str]],
                         regulations: dict,
                         es: Optional[Dict[str, int]] = None,
                         ls: Optional[Dict[str, int]] = None,
                         relax_max_credits: Optional[int] = None,
                         ignore_offering_terms: bool = False,
                         override_max_terms: Optional[int] = None,
                         ignored_prereqs: Optional[Set[Tuple[str, str]]] = None):
    """
    Xây dựng CP-SAT Model có hỗ trợ các cờ nới lỏng (Relaxation Flags).
    Đây là cầu nối chuẩn giữa Module 3 (Solver Modeling) và Module 4 (Engine & Fallback).
    """
    if not HAS_ORTOOLS:
        raise RuntimeError("Google OR-Tools chưa được cài đặt. Chạy lệnh: pip install ortools")

    model = cp_model.CpModel()
    all_cids = list(courses.keys())
    
    # 1. Xác định số học kỳ
    max_terms = override_max_terms if override_max_terms is not None else regulations["max_terms"]
    TERMS = list(range(1, max_terms + 1))
    
    # 2. Xác định trần tín chỉ
    max_credits = relax_max_credits if relax_max_credits is not None else regulations["max_credits_per_term"]
    
    # 3. Khai báo biến quyết định
    x = {}
    term_vars = {}
    for c in all_cids:
        for t in TERMS:
            x[c, t] = model.NewBoolVar(f"x_{c}_{t}")
        term_vars[c] = model.NewIntVar(1, max_terms, f"term_{c}")
        # Ràng buộc số nguyên: kỳ của môn c
        model.Add(term_vars[c] == sum(t * x[c, t] for t in TERMS))
        # Mỗi môn phải học đúng 1 lần
        model.Add(sum(x[c, t] for t in TERMS) == 1)

        # Cắt tỉa theo cửa sổ ES/LS nếu có (và chưa bị nới lỏng kỳ)
        if es and ls and override_max_terms is None:
            for t in TERMS:
                if t < es.get(c, 1) or t > ls.get(c, max_terms):
                    model.Add(x[c, t] == 0)

    # 4. Ràng buộc môn tiên quyết (Prerequisites)
    effective_prereqs = prereqs
    if ignored_prereqs:
        effective_prereqs = [(p, s) for p, s in prereqs if (p, s) not in ignored_prereqs]

    for pre, post in effective_prereqs:
        if pre in term_vars and post in term_vars:
            model.Add(term_vars[post] >= term_vars[pre] + 1)

    # 5. Ràng buộc trần tín chỉ mỗi kỳ (Credit Capacity)
    if max_credits is not None:
        for t in TERMS:
            model.Add(sum(x[c, t] * courses[c]["credits"] for c in all_cids) <= max_credits)

    # 6. Ràng buộc chu kỳ mở môn (Offering Terms)
    if not ignore_offering_terms:
        for c in all_cids:
            allowed = courses[c].get("terms", TERMS)
            for t in TERMS:
                if t not in allowed:
                    model.Add(x[c, t] == 0)

    # 7. Hàm mục tiêu: Tốt nghiệp sớm nhất và dàn đều tải
    model.Minimize(sum(term_vars[c] for c in all_cids))

    return model, term_vars, x, TERMS


# =============================================================================
# GIAI ĐOẠN 1: SOLVER ENGINE (BỘ GIẢI CHÍNH)
# =============================================================================

class SolverEngine:
    """
    Bộ giải CP-SAT: Thực thi giải bài toán xếp lịch và trích xuất trạng thái.
    """
    def __init__(self, time_limit_seconds: float = 10.0, num_workers: int = 4):
        self.time_limit = time_limit_seconds
        self.num_workers = num_workers

    def solve(self, model: "cp_model.CpModel",
              term_vars: Dict[str, "cp_model.IntVar"],
              all_cids: List[str]) -> Tuple[SolverStatus, Dict[str, int], float, Optional[float], str]:
        """
        Chạy solver và trích xuất nghiệm.
        Trả về: (status, schedule, solve_time, objective_value, raw_status_name)
        """
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.time_limit
        solver.parameters.num_workers = self.num_workers
        
        t_start = time.perf_counter()
        raw_status = solver.Solve(model)
        solve_time = time.perf_counter() - t_start

        raw_status_name = solver.StatusName(raw_status)
        
        if raw_status == cp_model.OPTIMAL:
            status = SolverStatus.OPTIMAL
        elif raw_status == cp_model.FEASIBLE:
            status = SolverStatus.FEASIBLE
        elif raw_status == cp_model.INFEASIBLE:
            status = SolverStatus.INFEASIBLE
        elif raw_status == cp_model.MODEL_INVALID:
            status = SolverStatus.MODEL_INVALID
        else:
            status = SolverStatus.UNKNOWN

        schedule = {}
        obj_val = None
        if status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
            schedule = {c: solver.Value(term_vars[c]) for c in all_cids}
            obj_val = solver.ObjectiveValue()

        return status, schedule, solve_time, obj_val, raw_status_name


# =============================================================================
# GIAI ĐOẠN 2: FALLBACK & RELAXATION ENGINE (BỘ CHẨN ĐOÁN VÀ NỚI LỎNG)
# =============================================================================

class FallbackRelaxationEngine:
    """
    Cơ chế Fallback & Relaxation:
    Khi solver trả về INFEASIBLE, chạy thuật toán "BỎ LẦN LƯỢT TỪNG ĐIỀU KIỆN"
    để xác định chính xác nguyên nhân và sinh ra phương án Fallback tối ưu nhất.
    """
    def __init__(self, solver_engine: Optional[SolverEngine] = None):
        self.solver = solver_engine or SolverEngine(time_limit_seconds=5.0)

    def diagnose_and_relax(self,
                           courses: Dict[str, dict],
                           prereqs: List[Tuple[str, str]],
                           regulations: dict,
                           es: Optional[Dict[str, int]] = None,
                           ls: Optional[Dict[str, int]] = None) -> InfeasibilityReport:
        """
        Thực hiện quy trình Relaxation tuần tự để chẩn đoán nguyên nhân vô nghiệm.
        """
        all_cids = list(courses.keys())
        trials: List[RelaxationTrial] = []
        successful_trial: Optional[RelaxationTrial] = None

        print("\n" + "═" * 84)
        print(" [BỘ CHẨN ĐOÁN FALLBACK] KÍCH HOẠT CƠ CHẾ RELAXATION: TÌM NGUYÊN NHÂN INFEASIBLE")
        print("═" * 84)

        # ---------------------------------------------------------------------
        # BƯỚC 1: THỬ NỚI LỎNG TRẦN TÍN CHỈ (MAX CREDITS PER TERM)
        # Ràng buộc trần tín chỉ là nguyên nhân phổ biến nhất khi sinh viên bị dồn môn.
        # ---------------------------------------------------------------------
        curr_max_tc = regulations.get("max_credits_per_term", 10)
        tc_candidates = [curr_max_tc + 2, curr_max_tc + 4, curr_max_tc + 8, None] # None: bỏ hẳn trần

        for test_tc in tc_candidates:
            label = f"{test_tc} TC/kỳ" if test_tc is not None else "Không giới hạn"
            print(f"  [Thử nghiệm 1] Thử nới lỏng trần tín chỉ lên: {label}...")
            
            m, tv, _, _ = build_model_internal(
                courses, prereqs, regulations, es, ls,
                relax_max_credits=test_tc
            )
            st, sch, _, _, _ = self.solver.solve(m, tv, all_cids)
            
            trial = RelaxationTrial(
                relaxation_type=RelaxationType.MAX_CREDITS,
                condition_name="Trần tín chỉ mỗi kỳ (Max credits per term)",
                description=f"Nâng trần từ {curr_max_tc} TC lên {label}",
                relaxed_value=test_tc,
                status=st,
                is_feasible=(st in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)),
                schedule=sch
            )
            trials.append(trial)

            if trial.is_feasible:
                successful_trial = trial
                # Tính kỳ nào bị vượt quá trần cũ
                overloaded_terms = {}
                for t in range(1, regulations["max_terms"] + 1):
                    t_credits = sum(courses[c]["credits"] for c, assigned_t in sch.items() if assigned_t == t)
                    if t_credits > curr_max_tc:
                        overloaded_terms[t] = t_credits

                culprit_desc = [f"Kỳ {t}: cần {cr} TC (vượt trần {curr_max_tc} TC)" for t, cr in overloaded_terms.items()]
                trial.culprits = culprit_desc

                report = InfeasibilityReport(
                    is_infeasible=True,
                    root_cause_type=RelaxationType.MAX_CREDITS,
                    root_cause_title="TRẦN TÍN CHỈ MỖI KỲ QUÁ THẤP (CAPACITY OVERFLOW)",
                    culprits=culprit_desc,
                    explanation=(
                        f"Quy chế hiện tại giới hạn tối đa {curr_max_tc} tín chỉ/kỳ là quá chật. "
                        f"Do các môn tiên quyết dồn toa, sinh viên bắt buộc phải học khối lượng lớn hơn ở một số kỳ. "
                        f"Nếu nâng trần lên {label}, bài toán sẽ có lời giải hoàn hảo."
                    ),
                    actionable_suggestions=[
                        f"Sinh viên nộp đơn xin nâng trần đăng ký tín chỉ lên ít nhất {max(overloaded_terms.values(), default=curr_max_tc+2)} TC ở các kỳ cao điểm.",
                        "Đăng ký bớt 1-2 môn nhẹ sang học kỳ hè để giải phóng tải trọng kỳ chính.",
                        "Xem xét chuyển môn tự chọn sang kỳ khác nếu không phụ thuộc chuỗi tiên quyết."
                    ],
                    relaxation_trials=trials,
                    successful_trial=trial,
                    fallback_schedule=sch
                )
                print(f"    ==> THÀNH CÔNG! Đã tìm ra nguyên nhân: Trần tín chỉ quá thấp!")
                return report

        # ---------------------------------------------------------------------
        # BƯỚC 2: THỬ BỎ RÀNG BUỘC CHU KỲ MỞ MÔN (OFFERING TERMS / SMTW)
        # Rất nhiều môn chỉ mở 1 lần trong năm (HK1 hoặc HK2), gây nghẽn do lỡ chu kỳ.
        # ---------------------------------------------------------------------
        print("  [Thử nghiệm 2] Thử bỏ ràng buộc chu kỳ mở lớp (Cho phép mở tất cả các kỳ)...")
        m, tv, _, _ = build_model_internal(
            courses, prereqs, regulations, es, ls,
            ignore_offering_terms=True
        )
        st, sch, _, _, _ = self.solver.solve(m, tv, all_cids)
        
        trial = RelaxationTrial(
            relaxation_type=RelaxationType.OFFERING_TERMS,
            condition_name="Chu kỳ mở môn của trường (Offering Terms / Modulo Windows)",
            description="Bỏ ràng buộc môn học chỉ được mở vào kỳ chẵn hoặc kỳ lẻ",
            relaxed_value="Mở quanh năm",
            status=st,
            is_feasible=(st in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)),
            schedule=sch
        )
        trials.append(trial)

        if trial.is_feasible:
            successful_trial = trial
            # Tìm chính xác môn nào đã bị xếp vào kỳ trái tuyến
            culprit_courses = []
            for c, assigned_t in sch.items():
                orig_allowed = courses[c].get("terms", [])
                if assigned_t not in orig_allowed:
                    culprit_courses.append(f"Môn [{c}] {courses[c]['name']} (Được xếp Kỳ {assigned_t}, nhưng trường chỉ mở Kỳ {orig_allowed})")
            trial.culprits = culprit_courses

            report = InfeasibilityReport(
                is_infeasible=True,
                root_cause_type=RelaxationType.OFFERING_TERMS,
                root_cause_title="KẸT CHU KỲ MỞ MÔN HỌC (OFFERING WINDOW CONFLICT)",
                culprits=culprit_courses,
                explanation=(
                    "Kế hoạch học tập bị bế tắc do xung đột chu kỳ mở môn 1 lần/năm của nhà trường. "
                    "Các môn tiên quyết hoàn thành xong thì môn sau lại đóng lớp ở kỳ kế tiếp, buộc phải chờ 1 năm "
                    "khiến toàn bộ các kỳ còn lại bị vỡ tiến độ."
                ),
                actionable_suggestions=[
                    "Kiến nghị Khoa/Trường mở thêm lớp học phần ở học kỳ phụ hoặc học kỳ hè.",
                    "Làm đơn xin xét môn học tương đương hoặc chuyển đổi tín chỉ thay thế.",
                    "Đổi thứ tự ưu tiên học môn độc lập trước để chờ kỳ mở lớp thích hợp."
                ],
                relaxation_trials=trials,
                successful_trial=trial,
                fallback_schedule=sch
            )
            print(f"    ==> THÀNH CÔNG! Đã tìm ra nguyên nhân: Kẹt chu kỳ mở môn học!")
            return report

        # ---------------------------------------------------------------------
        # BƯỚC 3: THỬ NỚI LỎNG GIỚI HẠN SỐ HỌC KỲ (TĂNG SỐ KỲ TỐT NGHIỆP)
        # Đường găng tiên quyết dài hơn số học kỳ cho phép (ví dụ chuỗi 5 tầng trong 4 kỳ).
        # ---------------------------------------------------------------------
        curr_max_terms = regulations.get("max_terms", 4)
        for extra in [1, 2, 4]:
            test_terms = curr_max_terms + extra
            print(f"  [Thử nghiệm 3] Thử kéo dài lộ trình thêm {extra} kỳ (Tổng cộng {test_terms} kỳ)...")
            
            m, tv, _, _ = build_model_internal(
                courses, prereqs, regulations, es=None, ls=None,
                override_max_terms=test_terms
            )
            st, sch, _, _, _ = self.solver.solve(m, tv, all_cids)

            trial = RelaxationTrial(
                relaxation_type=RelaxationType.MAX_TERMS,
                condition_name="Giới hạn số học kỳ (Graduation Horizon)",
                description=f"Tăng số kỳ học từ {curr_max_terms} lên {test_terms} kỳ",
                relaxed_value=test_terms,
                status=st,
                is_feasible=(st in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)),
                schedule=sch
            )
            trials.append(trial)

            if trial.is_feasible:
                successful_trial = trial
                culprit_desc = [f"Đường găng tiên quyết đòi hỏi tối thiểu {test_terms} học kỳ tuần tự"]
                trial.culprits = culprit_desc

                report = InfeasibilityReport(
                    is_infeasible=True,
                    root_cause_type=RelaxationType.MAX_TERMS,
                    root_cause_title="ĐỘ DÀI ĐƯỜNG GĂNG VƯỢT QUÁ SỐ KỲ CHO PHÉP (CRITICAL PATH BOTTLENECK)",
                    culprits=culprit_desc,
                    explanation=(
                        f"Số lượng học kỳ quy định ({curr_max_terms} kỳ) không đủ để trải dài chuỗi môn tiên quyết. "
                        f"Do quy luật toán học A -> B -> C -> D, bài toán cần tối thiểu {test_terms} kỳ mới có thể hoàn tất."
                    ),
                    actionable_suggestions=[
                        f"Kéo dài kế hoạch học tập thêm {extra} học kỳ ({test_terms} kỳ thay vì {curr_max_terms} kỳ).",
                        "Xin học vượt một số môn trong kỳ hè nếu điều kiện tiên quyết cho phép."
                    ],
                    relaxation_trials=trials,
                    successful_trial=trial,
                    fallback_schedule=sch
                )
                print(f"    ==> THÀNH CÔNG! Đã tìm ra nguyên nhân: Chuỗi tiên quyết vượt quá số kỳ!")
                return report

        # ---------------------------------------------------------------------
        # BƯỚC 4: THỬ BỎ LẦN LƯỢT TỪNG CẶP MÔN TIÊN QUYẾT (PREREQUISITE RELAXATION)
        # ---------------------------------------------------------------------
        print("  [Thử nghiệm 4] Thử bỏ lần lượt từng cặp môn tiên quyết...")
        for pre, post in prereqs:
            ignored = {(pre, post)}
            m, tv, _, _ = build_model_internal(
                courses, prereqs, regulations, es, ls,
                ignored_prereqs=ignored
            )
            st, sch, _, _, _ = self.solver.solve(m, tv, all_cids)
            
            trial = RelaxationTrial(
                relaxation_type=RelaxationType.PREREQUISITE,
                condition_name="Ràng buộc tiên quyết (Prerequisites)",
                description=f"Bỏ tiên quyết: [{pre}] -> [{post}]",
                relaxed_value=(pre, post),
                status=st,
                is_feasible=(st in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)),
                schedule=sch,
                culprits=[f"Cặp tiên quyết: [{pre}] -> [{post}]"]
            )
            trials.append(trial)

            if trial.is_feasible:
                successful_trial = trial
                report = InfeasibilityReport(
                    is_infeasible=True,
                    root_cause_type=RelaxationType.PREREQUISITE,
                    root_cause_title="XUNG ĐỘT RÀNG BUỘC TIÊN QUYẾT (PREREQUISITE DEADLOCK)",
                    culprits=[f"[{pre}] -> [{post}]"],
                    explanation=(
                        f"Ràng buộc bắt buộc học [{pre}] trước khi học [{post}] làm tắc nghẽn toàn bộ lộ trình. "
                        f"Nếu bỏ hoặc nới lỏng điều kiện tiên quyết này thành học song hành, lộ trình sẽ khả thi."
                    ),
                    actionable_suggestions=[
                        f"Làm đơn xin học song hành (Co-requisite) môn [{post}] cùng kỳ với [{pre}].",
                        f"Xin bảo lưu hoặc xét miễn tiên quyết cho môn [{post}]."
                    ],
                    relaxation_trials=trials,
                    successful_trial=trial,
                    fallback_schedule=sch
                )
                print(f"    ==> THÀNH CÔNG! Đã tìm ra cặp tiên quyết gây nghẽn: [{pre}] -> [{post}]")
                return report

        # ---------------------------------------------------------------------
        # BƯỚC 5: THỬ NỚI LỎNG KẾT HỢP (MULTI-CONSTRAINT COMBINATION)
        # Vừa tăng trần tín chỉ vừa cho phép mở môn linh hoạt
        # ---------------------------------------------------------------------
        print("  [Thử nghiệm 5] Thử nới lỏng kết hợp: Tăng trần tín chỉ + Mở môn linh hoạt...")
        m, tv, _, _ = build_model_internal(
            courses, prereqs, regulations, es=None, ls=None,
            relax_max_credits=curr_max_tc + 4,
            ignore_offering_terms=True
        )
        st, sch, _, _, _ = self.solver.solve(m, tv, all_cids)
        if st in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
            report = InfeasibilityReport(
                is_infeasible=True,
                root_cause_type=RelaxationType.MULTI,
                root_cause_title="XUNG ĐỘT ĐA YẾU TỐ (TRẦN TÍN CHỈ VÀ CHU KỲ MỞ MÔN)",
                culprits=["Kết hợp: Trần tín chỉ thấp + Chu kỳ mở môn khắt khe"],
                explanation="Bài toán bị kẹt bởi đồng thời cả trần tín chỉ và chu kỳ mở lớp của nhà trường.",
                actionable_suggestions=[
                    "Cần kết hợp cả 2 biện pháp: Xin nâng trần tín chỉ VÀ xin mở thêm lớp trái tuyến."
                ],
                relaxation_trials=trials,
                successful_trial=RelaxationTrial(
                    relaxation_type=RelaxationType.MULTI,
                    condition_name="Kết hợp",
                    description="Nâng trần + Bỏ chu kỳ mở",
                    relaxed_value="Multi",
                    status=st,
                    is_feasible=True,
                    schedule=sch
                ),
                fallback_schedule=sch
            )
            return report

        # Nếu thử hết vẫn không khả thi (trường hợp cực hiếm)
        return InfeasibilityReport(
            is_infeasible=True,
            root_cause_type=None,
            root_cause_title="KHÔNG THỂ GIẢI QUYẾT BẰNG NỚI LỎNG ĐƠN LẺ",
            culprits=["Hệ ràng buộc quá mâu thuẫn"],
            explanation="Toàn bộ các phép nới lỏng đơn lẻ không giúp bài toán khả thi. Cần kiểm tra lại cấu trúc dữ liệu đầu vào.",
            relaxation_trials=trials
        )


# =============================================================================
# FACADE CHÍNH: HÀM GIẢI TỔNG THỂ DÀNH CHO MAIN VÀ CÁC MODULE KHÁC
# =============================================================================

def solve_with_fallback(courses: Dict[str, dict],
                        prereqs: List[Tuple[str, str]],
                        regulations: dict,
                        es: Optional[Dict[str, int]] = None,
                        ls: Optional[Dict[str, int]] = None,
                        time_limit_seconds: float = 10.0) -> SolverOutput:
    """
    HÀM ĐIỀU PHỐI CHÍNH CỦA MODULE 4:
    1. Gọi Solver Engine giải bài toán ban đầu.
    2. Nếu OPTIMAL / FEASIBLE -> Trả về kết quả ngay lập tức.
    3. Nếu INFEASIBLE -> Tự động kích hoạt Fallback & Relaxation Engine,
       bỏ lần lượt từng điều kiện để tìm nguyên nhân và trả về phương án Fallback.
    """
    all_cids = list(courses.keys())
    engine = SolverEngine(time_limit_seconds=time_limit_seconds)
    
    # 1. Dựng model chuẩn ban đầu
    model, term_vars, x, TERMS = build_model_internal(courses, prereqs, regulations, es, ls)
    
    # 2. Giải
    status, schedule, solve_time, obj_val, raw_name = engine.solve(model, term_vars, all_cids)

    # 3. Phân nhánh xử lý
    if status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
        return SolverOutput(
            status=status,
            is_feasible=True,
            schedule=schedule,
            solve_time_seconds=solve_time,
            objective_value=obj_val,
            is_fallback=False,
            infeasibility_report=None,
            raw_status_name=raw_name
        )

    # 4. Nếu vô nghiệm (INFEASIBLE), chạy cơ chế Fallback Relaxation
    relaxation_engine = FallbackRelaxationEngine(solver_engine=engine)
    report = relaxation_engine.diagnose_and_relax(courses, prereqs, regulations, es, ls)

    return SolverOutput(
        status=status,
        is_feasible=False,
        schedule=report.fallback_schedule or {},
        solve_time_seconds=solve_time,
        objective_value=None,
        is_fallback=True,
        infeasibility_report=report,
        raw_status_name=raw_name
    )


# =============================================================================
# CHƯƠNG TRÌNH DEMO TỰ KIỂM THỬ (SELF-TEST & DEMONSTRATION)
# =============================================================================

def _print_report(title: str, output: SolverOutput, courses: Dict[str, dict]):
    print("\n" + "=" * 84)
    print(f" KẾT QUẢ KIỂM THỬ: {title.upper()}")
    print("=" * 84)
    print(f"  * Trạng thái Solver : {output.status.value} (Thời gian giải: {output.solve_time_seconds:.4f}s)")
    print(f"  * Khả thi trực tiếp : {'CÓ (Tìm thấy nghiệm tối ưu)' if output.is_feasible else 'KHÔNG (INFEASIBLE - Đã chạy Fallback)'}")
    
    if output.is_fallback and output.infeasibility_report:
        rep = output.infeasibility_report
        print("\n  " + "!" * 80)
        print(f"  [BÁO CÁO GIẢI TRÌNH INFEASIBLE - ROOT CAUSE ANALYSIS]")
        print(f"  * Nguyên nhân gốc rễ : {rep.root_cause_title}")
        print(f"  * Giải thích chi tiết : {rep.explanation}")
        if rep.culprits:
            print(f"  * Yếu tố gây nghẽn   :")
            for culp in rep.culprits:
                print(f"      - {culp}")
        if rep.actionable_suggestions:
            print(f"  * Đề xuất hành động  :")
            for sug in rep.actionable_suggestions:
                print(f"      + {sug}")
        print("  " + "!" * 80)

    if output.schedule:
        mode_label = "PHƯƠNG ÁN FALLBACK ĐÃ NỚI LỎNG" if output.is_fallback else "LỘ TRÌNH TỐI ƯU"
        print(f"\n  [BẢNG LỊCH HỌC XUẤT RA: {mode_label}]")
        print("-" * 84)
        terms = sorted(list(set(output.schedule.values())))
        for t in terms:
            assigned = [c for c, term in output.schedule.items() if term == t]
            tc = sum(courses[c]["credits"] for c in assigned)
            names = ", ".join(f"{c}({courses[c]['credits']}TC)" for c in assigned)
            print(f"  Học kỳ {t:<2} | {len(assigned):<2} môn | Tổng: {tc:<2} TC | {names}")
        print("-" * 84)


if __name__ == "__main__":
    import os
    import json

    base_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base_dir, "courses.json"), "r", encoding="utf-8") as f:
        courses_list = json.load(f)
    with open(os.path.join(base_dir, "dependencies.json"), "r", encoding="utf-8") as f:
        deps_list = json.load(f)
    with open(os.path.join(base_dir, "regulations.json"), "r", encoding="utf-8") as f:
        regs = json.load(f)

    courses = {c["id"]: c for c in courses_list}
    prereqs = [(d["source"], d["target"]) for d in deps_list]

    print("\n" + "#" * 84)
    print(" CHƯƠNG TRÌNH KIỂM THỬ MODULE 4: SOLVER ENGINE & FALLBACK RELAXATION")
    print(" Phụ trách: Ngọc (Nhóm 3 - CSC10014 Tư duy tính toán)")
    print("#" * 84)

    # -------------------------------------------------------------------------
    # TEST CASE 1: LỘ TRÌNH CHUẨN (FEASIBLE)
    # -------------------------------------------------------------------------
    res1 = solve_with_fallback(courses, prereqs, regs)
    _print_report("Test Case 1: Lộ trình bình thường với trần 10 TC", res1, courses)

    # -------------------------------------------------------------------------
    # TEST CASE 2: INFEASIBLE DO SIẾT TRẦN TÍN CHỈ QUÁ THẤP (MAX_TC = 6)
    # -------------------------------------------------------------------------
    regs_tight = copy.deepcopy(regs)
    regs_tight["max_credits_per_term"] = 6
    res2 = solve_with_fallback(courses, prereqs, regs_tight)
    _print_report("Test Case 2: Siết trần tín chỉ xuống 6 TC (Bắt buộc INFEASIBLE)", res2, courses)

    # -------------------------------------------------------------------------
    # TEST CASE 3: INFEASIBLE DO THỜI GIAN QUÁ NGẮN (MAX_TERMS = 3 KỲ CHO CHUỖI 4 MÔN)
    # -------------------------------------------------------------------------
    regs_short = copy.deepcopy(regs)
    regs_short["max_terms"] = 3
    res3 = solve_with_fallback(courses, prereqs, regs_short)
    _print_report("Test Case 3: Giới hạn 3 học kỳ cho chuỗi 4 tầng tiên quyết", res3, courses)
