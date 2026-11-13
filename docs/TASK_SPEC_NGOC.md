# 🎯 TÀI LIỆU KỸ THUẬT & HƯỚNG DẪN THỰC THI CHO CLAUDE CODE (PHẦN NGỌC)

**Dự án:** Hệ thống quy hoạch lộ trình học tập cá nhân hóa (RCPSP-SMTW)  
**Môn học:** CSC10014 - Tư duy tính toán (FIT - HCMUS)  
**Thành viên đảm nhiệm:** Ngọc (Module 4 & Equivalence & Conflict Analysis Layer)  
**Tệp thực thi kiểm chứng chính:** `run_planner.py`  
**Môi trường Python:** `.venv/bin/python3` (đã cài đầy đủ `ortools`, `numpy`)

---

## 🧭 1. TỔNG QUAN KIẾN TRÚC HIỆN TẠI

Hệ thống hoạt động theo pipeline dữ liệu sau:
1. `mvp/schema.py`: Định nghĩa dataclass: `Course`, `Group`, `SolverConfig`, `SolverOutput`.
2. `mvp/convert_data.py`: Đọc `ctdt_test_cn_cntt.json` và `ke_hoach_mo_hp.json` thành danh sách `List[Group]` và `List[Course]`.
3. `constraints_engine/preprocessor.py`: Đóng gói dữ liệu thành Siêu đồ thị $H = (V, E, W, O, K, P, d)$ dạng `data_bundle` (dictionary chứa ma trận Numpy/list).
4. `constraints_engine/constraints/`: Chứa 8 ràng buộc nguyên tử điều khiển bằng cờ nhị phân 8-bit (`ConstraintBit` trong `flags.py`):
   * Bit 0: `PASS_AND_UNIQUENESS`
   * Bit 1: `OFFERING_SCHEDULE`
   * Bit 2: `CREDIT_LOAD_LIMITS`
   * Bit 3: `PREREQUISITE_DAG`
   * Bit 4: `CURRICULUM_REQUIREMENTS`
   * Bit 5: `MUTUALLY_EXCLUSIVE`
   * Bit 6: `CREDIT_MILESTONES`
   * Bit 7: `CONTIGUOUS_STUDY`
5. `constraints_engine/solver.py`:
   * Chứa `build_cpsat_academic_model`: khởi tạo biến nhị phân $x_{i,t}$, $y_i$, áp dụng ràng buộc và hàm mục tiêu.
   * Chứa `solve_academic_plan`: giải CP-SAT với các trạng thái `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`.
   * Chứa cơ chế **Fallback Relaxation 9 tầng**: Khi `INFEASIBLE`, tự động nới lỏng tuần tự từng điều kiện để chẩn đoán nguyên nhân gốc rễ (`DiagnosticReport`) và tạo phương án cứu nguy.

---

## 📋 2. BA NHIỆM VỤ CỤ THỂ CẦN TRIỂN KHAI

---

### 🔹 NHIỆM VỤ 1: QUY ĐỔI & ÁNH XẠ HỌC PHẦN TƯƠNG ĐƯƠNG (EQUIVALENCE ENGINE)
*Đã chuẩn bị sẵn file dữ liệu:* `mvp/equivalent_courses.json` và đặc tả toán học tại `docs/EQUIVALENT_COURSES_SPEC.md`.

#### Các bước triển khai:
1. **`mvp/schema.py`:**
   * Thêm dataclass `EquivalentGroup`:
     ```python
     @dataclass
     class EquivalentGroup:
         equivalent_id: str
         name: str
         target_group: str
         credits: int
         courses: List[str]
         description: str = ""
     ```
   * Thêm trường `equivalent_groups: List[EquivalentGroup] = field(default_factory=list)` vào `SolverConfig` hoặc nạp trực tiếp từ `mvp/equivalent_courses.json`.

2. **`constraints_engine/preprocessor.py`:**
   * Thêm hàm `load_equivalent_courses(json_path) -> List[EquivalentGroup]`.
   * Trong `prepare_academic_data`:
     * Ánh xạ danh sách nhóm tương đương vào `data_bundle["equivalent_groups"]`.
     * Ánh xạ các chỉ số index môn học tương ứng trong đồ thị.

3. **`constraints_engine/constraints/constraints_mutually_exclusive.py` (Bit 5):**
   * Bổ sung ràng buộc loại trừ cho từng nhóm tương đương: Sinh viên chỉ được học tối đa 1 môn trong nhóm tương đương để tránh tích lũy trùng tín chỉ:
     $$\sum_{c \in E_k} y_c \le 1$$

4. **`constraints_engine/constraints/constraints_curriculum.py` (Bit 4):**
   * Khi tính tổng tín chỉ cho nhóm `target_group` (đặc biệt là `CN_TC`), nếu sinh viên học bất kỳ môn nào trong nhóm tương đương, số tín chỉ của môn đó phải được tính trọn vẹn vào nhóm `target_group`.

---

### 🔹 NHIỆM VỤ 2: TÍNH NĂNG "SINH VIÊN TỰ GHIM / CHỌN THÊM MÔN" (PINNED COURSES)

#### Bối cảnh:
Sinh viên muốn chỉ định: *"Tôi muốn học môn X ở Kỳ 3"*. Tuy nhiên nếu thả nổi hoàn toàn, sinh viên có thể chọn bậy (chưa học tiên quyết, kỳ đó trường đóng lớp, hoặc làm quá tải tín chỉ).

#### Các bước triển khai:
1. **`mvp/schema.py`:**
   * Thêm trường vào `SolverConfig`:
     ```python
     pinned_courses: Dict[str, int] = field(default_factory=dict)
     # Ví dụ: {"CSC14003": 3} -> Ghim môn Cơ sở AI vào Kỳ 3
     ```

2. **Tiền kiểm tra tính hợp lệ trước khi giải (Pre-validation):**
   * Viết hàm `validate_pinned_courses(pinned_courses, courses, completed_courses) -> Tuple[bool, List[str]]`:
     * Kiểm tra môn ghim có tồn tại trong danh mục không.
     * Kiểm tra kỳ ghim có nằm trong khoảng $[1, N_s]$ không.
     * Kiểm tra môn đó trường có mở lớp ở kỳ ghim hay không ($O_{i, t} == 1$). Nếu trường đóng lớp $\rightarrow$ Báo cảnh báo rõ ràng.

3. **Áp đặt ràng buộc trong CP-SAT (`constraints_engine/solver.py`):**
   * Trong hàm `build_cpsat_academic_model`:
     ```python
     # Nếu có pinned_courses hợp lệ:
     for course_id, term_num in pinned_courses.items():
         i = course_to_id.get(course_id)
         t = term_num - 1  # 0-indexed
         if i is not None and 0 <= t < Ns:
             model.Add(x[i, t] == 1)
             model.Add(y[i] == 1)
     ```
   * *Ưu điểm:* Nếu sinh viên ghim môn vi phạm tiên quyết (ví dụ chưa học môn trước), CP-SAT sẽ tự động phát hiện `INFEASIBLE` và kích hoạt Fallback để giải thích vì sao không thể xếp môn đó vào kỳ mong muốn!

---

### 🔹 NHIỆM VỤ 3: TẦNG PHÂN TÍCH XUNG ĐỘT (CONFLICT ANALYSIS LAYER)

#### Bối cảnh:
Theo đề xuất từ tài liệu nhóm, cần thống nhất quy trình chẩn đoán thành 2 giai đoạn:
1. **Giai đoạn 1 (Pre-solve Fast Checks):** Kiểm tra nhanh các lỗi nghiệp vụ hiển nhiên **trước khi gọi CP-SAT** (giúp phản hồi tức thì, không tốn thời gian giải).
2. **Giai đoạn 2 (Post-solve Fallback Relaxation):** Chẩn đoán 9 tầng của Module 4 khi bài toán rơi vào `INFEASIBLE`.

#### Các bước triển khai:
1. **Tạo lớp hoặc module `ConflictAnalysisLayer`** (tại `constraints_engine/solver.py` hoặc tạo file riêng `constraints_engine/conflict_analyzer.py`):
   * **Hàm `fast_pre_check(data_bundle, config) -> Optional[DiagnosticReport]`:**
     * *Check 1 (Dung lượng số học):* Tổng tín chỉ cần học $>$ $N_s \times C_{\max}$ $\rightarrow$ Báo lỗi thiếu sức chứa.
     * *Check 2 (Quá tải môn bắt buộc kỳ t):* Nếu tổng tín chỉ các môn **bắt buộc duy nhất chỉ mở ở kỳ $t$** vượt quá $C_{\max}$ $\rightarrow$ Báo lỗi bế tắc lịch trường.
     * *Check 3 (Độ dài đường găng DAG):* Chiều dài chuỗi tiên quyết dài nhất $>$ $N_s$ $\rightarrow$ Báo lỗi số kỳ không đủ.
   * **Nếu `fast_pre_check` phát hiện lỗi:** Trả về báo cáo ngay và không cần gọi bộ giải CP-SAT.
   * **Nếu `fast_pre_check` hợp lệ:** Tiến hành gọi CP-SAT. Nếu solver trả về `INFEASIBLE`, kích hoạt hàm `diagnose_infeasibility()` 9 tầng hiện có của Ngọc.

---

## 🧪 3. KIỂM THỬ VÀ ĐÁNH GIÁ (VERIFICATION)

Sau khi triển khai, chạy tệp kiểm tra trung tâm:
```bash
.venv/bin/python3 run_planner.py
```
* **Kịch bản 1 (Mô hình chuẩn):** Trạng thái phải đạt `OPTIMAL`, số kỳ $\le 12$, hoàn thành đủ 118 tín chỉ.
* **Kịch bản 2 (Thử thách Fallback):** Khi ép trần 8 TC/kỳ hoặc ghim môn xung đột, `ConflictAnalysisLayer` phải chẩn đoán chính xác và xuất lộ trình cứu nguy.

---

## 💡 TIÊU CHUẨN MÃ NGUỒN
* Không xóa hoặc làm ảnh hưởng đến các hàm cũ của Nhân và Khôi.
* Mã nguồn có chú thích docstring rõ ràng bằng tiếng Việt.
* Sử dụng `.venv/bin/python3` cho mọi lệnh thực thi.
