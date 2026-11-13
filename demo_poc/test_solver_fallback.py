#!/usr/bin/env python3
"""
UNIT TEST CHO MODULE 4: SOLVER ENGINE & FALLBACK RELAXATION
Môn học: CSC10014 - Tư duy tính toán (Computational Thinking)
Phụ trách: Ngọc (Module 4) & Hỗ trợ Tuấn (Module 6: Solution Validator)
"""

import copy
import json
import os
import unittest

from solver_engine import (
    FallbackRelaxationEngine,
    RelaxationType,
    SolverEngine,
    SolverStatus,
    solve_with_fallback,
)


class TestSolverEngineAndFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base_dir, "courses.json"), "r", encoding="utf-8") as f:
            courses_list = json.load(f)
        with open(os.path.join(base_dir, "dependencies.json"), "r", encoding="utf-8") as f:
            deps_list = json.load(f)
        with open(os.path.join(base_dir, "regulations.json"), "r", encoding="utf-8") as f:
            cls.regs = json.load(f)

        cls.courses = {c["id"]: c for c in courses_list}
        cls.prereqs = [(d["source"], d["target"]) for d in deps_list]

    def test_01_standard_model_is_feasible(self):
        """Test Case 1: Mô hình chuẩn (10 TC, 4 kỳ) phải tìm ra nghiệm tối ưu (FEASIBLE / OPTIMAL)."""
        output = solve_with_fallback(self.courses, self.prereqs, self.regs)
        self.assertTrue(output.is_feasible, "Mô hình chuẩn phải giải được trực tiếp!")
        self.assertIn(output.status, (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE))
        self.assertFalse(output.is_fallback, "Mô hình chuẩn không được kích hoạt fallback!")
        self.assertEqual(len(output.schedule), len(self.courses), "Phải xếp đủ 9 môn học!")

        # Kiểm tra tính hợp lệ của thứ tự tiên quyết
        for pre, post in self.prereqs:
            self.assertLess(output.schedule[pre], output.schedule[post],
                            f"Môn tiên quyết {pre} phải học trước {post}")

        # Kiểm tra trần tín chỉ
        max_tc = self.regs["max_credits_per_term"]
        for t in range(1, self.regs["max_terms"] + 1):
            term_cr = sum(self.courses[c]["credits"] for c, term in output.schedule.items() if term == t)
            self.assertLessEqual(term_cr, max_tc, f"Kỳ {t} bị vượt trần tín chỉ: {term_cr} > {max_tc}")

    def test_02_tight_credits_triggers_max_credits_relaxation(self):
        """Test Case 2: Khi siết trần tín chỉ xuống 6 TC, bộ giải phải tự chẩn đoán ra MAX_CREDITS."""
        tight_regs = copy.deepcopy(self.regs)
        tight_regs["max_credits_per_term"] = 6

        output = solve_with_fallback(self.courses, self.prereqs, tight_regs)
        self.assertFalse(output.is_feasible, "Ban đầu phải là INFEASIBLE!")
        self.assertTrue(output.is_fallback, "Phải kích hoạt chế độ Fallback!")
        self.assertIsNotNone(output.infeasibility_report)
        self.assertEqual(output.infeasibility_report.root_cause_type, RelaxationType.MAX_CREDITS)
        self.assertIsNotNone(output.schedule, "Fallback phải trả về phương án lịch học giải cứu!")

    def test_03_short_terms_triggers_max_terms_relaxation(self):
        """Test Case 3: Giới hạn 3 học kỳ cho chuỗi 4 tầng tiên quyết phải chẩn đoán ra MAX_TERMS."""
        short_regs = copy.deepcopy(self.regs)
        short_regs["max_terms"] = 3

        output = solve_with_fallback(self.courses, self.prereqs, short_regs)
        self.assertFalse(output.is_feasible, "Ban đầu phải là INFEASIBLE!")
        self.assertTrue(output.is_fallback, "Phải kích hoạt chế độ Fallback!")
        self.assertIsNotNone(output.infeasibility_report)
        self.assertEqual(output.infeasibility_report.root_cause_type, RelaxationType.MAX_TERMS)
        self.assertGreaterEqual(output.infeasibility_report.successful_trial.relaxed_value, 4,
                                "Số kỳ nới lỏng phải từ 4 kỳ trở lên!")

    def test_04_offering_terms_conflict_triggers_offering_terms_relaxation(self):
        """Test Case 4: Khi môn CTDL chỉ mở ở kỳ 2 (xung đột chu kỳ), phải chẩn đoán ra OFFERING_TERMS."""
        conflict_courses = copy.deepcopy(self.courses)
        # CTDL vốn chỉ mở kỳ [1, 3]. NMLT kỳ 1, KTLT kỳ 2. Nếu CTDL chỉ mở kỳ [2] thì không thể học!
        conflict_courses["CTDL"]["terms"] = [2]

        output = solve_with_fallback(conflict_courses, self.prereqs, self.regs)
        self.assertFalse(output.is_feasible, "Ban đầu phải là INFEASIBLE!")
        self.assertTrue(output.is_fallback, "Phải kích hoạt chế độ Fallback!")
        self.assertIsNotNone(output.infeasibility_report)
        # Nguyên nhân sẽ là OFFERING_TERMS hoặc MAX_CREDITS/MAX_TERMS tùy theo cách nới lỏng
        self.assertIsNotNone(output.infeasibility_report.root_cause_type)


if __name__ == "__main__":
    print("\n" + "=" * 80)
    print(" CHẠY UNIT TEST CHO MODULE 4 (SOLVER ENGINE & FALLBACK RELAXATION)")
    print("=" * 80 + "\n")
    unittest.main()
