# KIẾN TRÚC MÔ-ĐUN RÀNG BUỘC & HỆ THỐNG ĐIỀU KHIỂN BẰNG MÃ NHỊ PHÂN 10-BIT
## (CONSTRAINTS ARCHITECTURE & 10-BITMASK CONTROLLER)

> **Dự án:** Trợ lý ảo Quy hoạch Lộ trình Tốt nghiệp Cá nhân hóa  
> **Môn học:** Tư duy tính toán (CSC10014) -- Nhóm 3  
> **Thư mục làm việc:** `ComputationalThinking_Group3/constraints_engine/`  

---

## MỤC LỤC
1. [Sơ đồ cấu trúc thư mục \& tệp chi tiết](#1-sơ-đồ-cấu-trúc-thư-mục--tệp-chi-tiết)
2. [Hệ thống Ràng buộc 10-Bitmask (Constraints Architecture)](#2-hệ-thống-ràng-buộc-10-bitmask-constraints-architecture)
   - [2.1. Bảng chỉ số nhị phân điều khiển 10-Bit Mask](#21-bảng-chỉ-số-nhị-phân-điều-khiển-10-bit-mask)
   - [2.2. Chi tiết 10 ràng buộc toán học & Mô-đun phụ trợ](#22-chi-tiết-10-ràng-buộc-toán-học--mô-đun-phụ-trợ)
3. [Hàm Mục Tiêu Phân Tầng Tuyến Tính (Hierarchical Objective) & Cơ Sở Định Lượng Trọng Số](#3-hàm-mục-tiêu-phân-tầng-tuyến-tính-hierarchical-objective--cơ-sở-định-lượng-trọng-số)
   - [3.1. Cấu trúc mục tiêu tích hợp hàm phạt mềm (Unified Soft Penalties)](#31-cấu-trúc-mục-tiêu-tích-hợp-hàm-phạt-mềm-unified-soft-penalties)
   - [3.2. Cơ sở Định lượng Trọng số & Định lý Chặn (Bounding Theorem)](#32-cơ-sở-định-lượng-trọng-số--định-lý-chặn-bounding-theorem)
   - [3.3. Tiêu chí phân định $w_1 = 10$ (Độ sâu DAG) vs $w_2 = 5$ (Độ hiếm mở môn)](#33-tiêu-chí-phân-định-w_1--10-độ-sâu-dag-vs-w_2--5-độ-hiếm-mở-môn)
   - [3.4. Xử lý Tín chỉ Tốt nghiệp (Graduation Credits Handling Architecture)](#34-xử-lý-tín-chỉ-tốt-nghiệp-graduation-credits-handling-architecture)
   - [3.5. Cơ chế Xóa bỏ Hardcode & Cấu hình Động theo Profile Sinh viên](#35-cơ-chế-xóa-bỏ-hardcode--cấu-hình-động-theo-profile-sinh-viên)
   - [3.6. Cơ chế Gom môn Tối đa (Maximal Course Packing)](#36-cơ-chế-gom-môn-tối-đa-maximal-course-packing)
4. [Động cơ Giải toán CP-SAT \& Cơ chế Fallback Relaxation (Module 4)](#4-động-cơ-giải-toán-cp-sat--cơ-chế-fallback-relaxation-module-4)
   - [4.1. Nguyên lý Bộ giải Google OR-Tools CP-SAT](#41-nguyên-lý-bộ-giải-google-or-tools-cp-sat)
   - [4.2. Quy trình Quét Nới lỏng Đa Tầng (Multi-Level Relaxation Trials)](#42-quy-trình-quét-nới-lỏng-đa-tầng-multi-level-relaxation-trials)
   - [4.3. Báo cáo chẩn đoán `DiagnosticReport` \& Phương án giải cứu](#43-báo-cáo-chẩn-đoán-diagnosticreport--phương-án-giải-cứu)
5. [Hướng dẫn sử dụng \& Vận hành (Usage Tutorial)](#5-hướng-dẫn-sử-dụng--vận-hành-usage-tutorial)
   - [5.1. Các bộ cấu hình nhị phân dựng sẵn (Bitmask Presets)](#51-các-bộ-cấu-hình-nhị-phân-dựng-sẵn-bitmask-presets)
   - [5.2. Hướng dẫn mở rộng ràng buộc theo mô hình Plugin (`.append()`)](#52-hướng-dẫn-mở-rộng-ràng-buộc-theo-mô-hình-plugin-append)
   - [5.3. Cấu hình tham số tập trung (`config.yaml`) \& Truyền tham số động (`**options`)](#53-cấu-hình-tham-số-tập-trung-configyaml--truyền-tham-số-động-options)
6. [Nhận xét Kiến trúc \& Đánh giá Cải tiến Kỹ thuật](#6-nhận-xét-kiến-trúc--đánh-giá-cải-tiến-kỹ-thuật)

---

## 1. SƠ ĐỒ CẤU TRÚC THƯ MỤC & TỆP CHI TIẾT

```text
ComputationalThinking_Group3/
│
├── mvp/                                        # [DỮ LIỆU NGUỒN & SCHEMA CHUẨN] (Chỉ đọc - Bất biến)
│   ├── schema.py                               # Định nghĩa dataclass: Course, Group, SolverConfig, SolverOutput
│   ├── convert_data.py                         # Trích xuất dữ liệu JSON thô chuyển thành danh sách List đối tượng
│   ├── ctdt_test_cn_cntt.json                  # Khung chương trình đào tạo 8 nhóm CNTT (chuẩn 118 - 128 tín chỉ)
│   ├── ke_hoach_mo_hp.json                     # Lịch mở môn theo kỳ (1, 2, 3) và khóa đào tạo (2023, 2024, 2025, 2026)
│   └── dependencies.json                       # Mạng lưới quan hệ tiên quyết có hướng (DAG)
│
├── constraints_engine/                         # [GÓI MÔ-ĐUN LÕI: TIỀN XỬ LÝ & BỘ RÀNG BUỘC TOÁN HỌC]
│   ├── __init__.py                             # Giao diện lập trình công khai (Public API Facade)
│   ├── flags.py                                # Định nghĩa cờ ConstraintBit (10 bits) và hàm phân tích cú pháp mã nhị phân
│   ├── config.yaml                             # Cấu hình tham số toàn cục (Ngưỡng tín chỉ, chu kỳ mở, trọng số phạt)
│   ├── preprocessor.py                         # Tiền xử lý: Chuyển đổi dữ liệu sang Siêu đồ thị H = (V, E, W, O, K, P, d)
│   ├── wrapper.py                              # Wrapper trung tâm & Quản lý đăng ký Plugin ConstraintRegistry
│   ├── objective.py                            # Hàm mục tiêu phân tầng tích hợp phạt mềm (Z_main, Z_balance, Z_tie, Z_soft)
│   ├── solver.py                               # Bộ giải CP-SAT và động cơ Fallback Relaxation tự động khi Infeasible
│   ├── exporter.py                             # Xuất bản lộ trình học tập ra định dạng JSON chuẩn hóa
│   │
│   └── constraints/                            # Thư mục chứa 10 ràng buộc nguyên tử & Helper
│       ├── __init__.py                         # Khởi tạo gói constraints, export toàn bộ các hàm add_*_constraints
│       ├── constraints_uniqueness.py           # Bit 0 (2^0 = 1)   : Môn đã đỗ và xếp duy nhất 1 lần học toàn khóa
│       ├── constraints_offering.py             # Bit 1 (2^1 = 2)   : Khử miền theo lịch mở môn, O_must & nới lỏng phạt mềm
│       ├── constraints_credit_load.py          # Bit 2 (2^2 = 4)   : Giới hạn sàn/trần tín chỉ, sàn mềm (soft underload)
│       ├── constraints_senior_exemption.py     # Helper độc lập   : Cấp phát biến lười is_senior (Lazy Variable Creation)
│       ├── constraints_prerequisites.py        # Bit 3 (2^3 = 8)   : Tiên quyết thời gian DAG, allow_retake & nới lỏng tự chọn
│       ├── constraints_curriculum.py           # Bit 4 (2^4 = 16)  : Hoàn thành môn BB, tách bộ đếm Core vs Elective, phạt mềm
│       ├── constraints_mutually_exclusive.py   # Bit 5 (2^5 = 32)  : Nhóm môn thay thế / loại trừ lẫn nhau (SOS1)
│       ├── constraints_continuity.py           # Bit 6 (2^6 = 64)  : Tính liên tục của lộ trình, allow_summer_gap & min_consecutive
│       ├── constraints_milestones.py           # Bit 7 (2^7 = 128) : Mốc tín chỉ tích lũy tối thiểu (Khóa luận / Thực tập)
│       ├── constraints_cohort_schedule.py      # Bit 8 (2^8 = 256) : Niên chế khóa đào tạo, ghim nợ môn & auto-enforce cohort
│       └── constraints_time_conflicts.py       # Bit 9 (2^9 = 512) : Ràng buộc chống trùng lịch & nới lỏng phạt mềm xung đột
│
├── tests/                                      # [BỘ KIỂM THỬ TOÀN DIỆN - PYTEST TEST SUITE]
│   └── constraint_engine/
│       ├── test_constraints.py                 # Kiểm thử từng ràng buộc cơ sở
│       ├── test_improved_constraints.py        # Kiểm thử 8 tính năng cải tiến mới (O_must, soft load, summer gap...)
│       ├── test_mvp_solution.py                # Kiểm tra hợp chuẩn nghiệp vụ MVP CTĐT CNTT
│       ├── test_pipeline.py                    # Kiểm thử tính toàn vẹn của đường ống dữ liệu (Pipeline Integrity)
│       └── test_properties.py                  # Kiểm thử đặc tính toán học bằng Hypothesis
│
├── run_planner.py                              # Kịch bản thực thi CLI hoàn chỉnh (Hỗ trợ Case 1, 2, 3 và phân tích lộ trình)
├── lo_trinh_tot_nghiep.json                    # Tệp kết quả xuất bản lộ trình 12 học kỳ tối ưu (JSON serialization)
└── pyproject.toml                              # Cấu hình dự án và môi trường thực thi
```

---

## 2. HỆ THỐNG RÀNG BUỘC 10-BITMASK (CONSTRAINTS ARCHITECTURE)

Toàn bộ các quy chế đào tạo, điều kiện học thuật và lịch sử sinh viên được ánh xạ vào hai tập biến quyết định cốt lõi:
- $x_{i, t} \in \{0, 1\}$: Môn học $i$ được đăng ký vào học kỳ $t$.
- $y_i \in \{0, 1\}$: Môn học $i$ được công nhận hoàn thành trong toàn bộ lộ trình đào tạo.

Hệ thống điều khiển độc lập từng ràng buộc thông qua một từ mã nhị phân 10-bit:
$$\text{Bitmask} = \mathbf{b}_9 \, \mathbf{b}_8 \, \mathbf{b}_7 \, \mathbf{b}_6 \, \mathbf{b}_5 \, \mathbf{b}_4 \, \mathbf{b}_3 \, \mathbf{b}_2 \, \mathbf{b}_1 \, \mathbf{b}_0 \in \{0, 1\}^{10}$$

```mermaid
flowchart LR
    subgraph CONTROLLER["BỘ ĐIỀU PHỐI 10-BITMASK (1023 = 1111111111)"]
        direction TB
        B9["Bit 9 (512): TIME_CONFLICTS"] --> C9["constraints_time_conflicts.py"]
        B8["Bit 8 (256): COHORT_SCHEDULE"] --> C8["constraints_cohort_schedule.py"]
        B7["Bit 7 (128): CREDIT_MILESTONES"] --> C7["constraints_milestones.py"]
        B6["Bit 6 (64): CONTIGUOUS_STUDY"] --> C6["constraints_continuity.py"]
        B5["Bit 5 (32): MUTUALLY_EXCLUSIVE"] --> C5["constraints_mutually_exclusive.py"]
        B4["Bit 4 (16): CURRICULUM_REQUIREMENTS"] --> C4["constraints_curriculum.py"]
        B3["Bit 3 (8): PREREQUISITE_DAG"] --> C3["constraints_prerequisites.py"]
        B2["Bit 2 (4): CREDIT_LOAD_LIMITS"] --> C2["constraints_credit_load.py"]
        B1["Bit 1 (2): OFFERING_SCHEDULE"] --> C1["constraints_offering.py"]
        B0["Bit 0 (1): PASS_AND_UNIQUENESS"] --> C0["constraints_uniqueness.py"]
    end
```

### 2.1. Bảng chỉ số nhị phân điều khiển 10-Bit Mask

| Vị trí Bit | Giá trị ($2^k$) | Mã Nhị Phân | Tên Cờ Định Danh (`ConstraintBit`) | Tên Tệp Hiện Thực | Tác động khi BẬT (`1`) | Tác động khi TẮT (`0`) |
| :---: | :---: | :---: | :--- | :--- | :--- | :--- |
| **Bit 0** | $2^0 = 1$ | `0000000001` | `PASS_AND_UNIQUENESS` | [`constraints_uniqueness.py`] | Ghim môn đã đỗ ($P_i=1$) đúng kỳ quá khứ; môn mới chỉ học tối đa 1 lần | Cho phép xếp lặp lại môn nhiều lần |
| **Bit 1** | $2^1 = 2$ | `0000000010` | `OFFERING_SCHEDULE` | [`constraints_offering.py`] | Khử biến theo lịch mở môn ($x \le O$), cưỡng bức môn bắt buộc ($x \ge O_{\text{must}}$), hỗ trợ phạt mềm | Cho phép xếp tự do ở mọi kỳ (mô phỏng lộ trình lý tưởng) |
| **Bit 2** | $2^2 = 4$ | `0000000100` | `CREDIT_LOAD_LIMITS` | [`constraints_credit_load.py`] | Khống chế trần cứng $C_{\max}$; hỗ trợ sàn mềm (soft underload); miễn giảm năm cuối $\ge 100$ TC | Không khống chế sàn/trần tín chỉ mỗi kỳ |
| **Bit 3** | $2^3 = 8$ | `0000001000` | `PREREQUISITE_DAG` | [`constraints_prerequisites.py`] | Tiên quyết chặt trên DAG; hỗ trợ học lại song hành (`allow_prereq_retake`) & nới lỏng tự chọn | Bỏ qua thứ tự tiên quyết trên đồ thị DAG |
| **Bit 4** | $2^4 = 16$ | `0000010000` | `CURRICULUM_REQUIREMENTS` | [`constraints_curriculum.py`] | Đạt 100% môn BB; tách bộ đếm Core vs Elective; hỗ trợ phạt mềm nhóm tự chọn | Bỏ qua chuẩn đầu ra tốt nghiệp của CTĐT |
| **Bit 5** | $2^5 = 32$ | `0000100000` | `MUTUALLY_EXCLUSIVE` | [`constraints_mutually_exclusive.py`] | Nhóm môn thay thế SOS1 chỉ được chọn tối đa 1 môn (Bộ 3 môn KHXH) | Cho phép học đồng thời các môn trong nhóm thay thế |
| **Bit 6** | $2^6 = 64$ | `0001000000` | `CONTIGUOUS_STUDY` | [`constraints_continuity.py`] | Lộ trình liên tục; hỗ trợ nghỉ hè (`allow_summer_gap`) & số kỳ tối thiểu liên tục | Cho phép học ngắt quãng (nghỉ học giữa chừng) |
| **Bit 7** | $2^7 = 128$ | `0010000000` | `CREDIT_MILESTONES` | [`constraints_milestones.py`] | Chỉ được làm Khóa luận/Thực tập khi tích lũy trước $\ge \text{Milestone}$ TC | Cho phép làm khóa luận từ đầu khóa |
| **Bit 8** | $2^8 = 256$ | `0100000000` | `COHORT_SCHEDULE` | [`constraints_cohort_schedule.py`] | Cấm xếp lùi quá khứ; ép nợ học lại cùng đàn em; auto-enforce môn khóa & toggle linh hoạt | Xếp môn tùy tiện giữa các kỳ quá khứ và tương lai |
| **Bit 9** | $2^9 = 512$ | `1000000000` | `TIME_CONFLICTS` | [`constraints_time_conflicts.py`] | Ngăn ngừa trùng lịch giữa các cặp môn; hỗ trợ phạt mềm giải phóng xung đột | Bỏ qua kiểm tra trùng lịch học giữa các môn |

---

### 2.2. Chi tiết 10 ràng buộc toán học & Mô-đun phụ trợ

#### Ràng buộc 1: Trạng thái môn học \& Tính duy nhất (`constraints_uniqueness.py`)
- **Bản chất toán học:** Tuyến tính hóa trạng thái môn học và bảo toàn lịch sử học tập:
  - Nếu sinh viên đã đỗ môn học trong quá khứ ($P_i = 1$) tại học kỳ $t_{\text{past}}$:
    $$y_i = 1, \quad x_{i, t_{\text{past}}} = 1, \quad x_{i, t} = 0 \quad (\forall t \neq t_{\text{past}})$$
  - Nếu môn chưa hoàn thành ($P_i = 0$):
    $$y_i = \sum_{t=0}^{N_s - 1} x_{i, t}, \quad \sum_{t=0}^{N_s - 1} x_{i, t} \le 1$$
- **Ý nghĩa nghiệp vụ:** Giữ cố định 100% môn học đã hoàn thành của sinh viên trên bảng lộ trình 12 học kỳ, đồng thời đảm bảo mỗi môn mới chỉ xuất hiện tối đa một lần trong toàn bộ lộ trình tương lai.

#### Ràng buộc 2: Lịch mở môn khả dụng & Cưỡng bức môn bắt buộc (`constraints_offering.py`)
- **Bản chất toán học:**
  - Khử miền giá trị (Domain Pruning) trên các biến chưa học:
    $$x_{i, t} \le O_{i, t} + \text{slack}_{i, t}^{\text{offering}} \quad \forall i \in \mathcal{V}, \forall t \in \{0, \dots, N_s - 1\}$$
    *(Nếu không bật nới lỏng mềm: $\text{slack}_{i, t}^{\text{offering}} = 0$, ép $x_{i, t} = 0$ khi $O_{i, t} = 0$).*
  - **Cưỡng bức môn bắt buộc ($O_{\text{must}}$):**
    $$x_{i, t} \ge 1 \quad \forall (i, t) \text{ có } O_{\text{must}}[i, t] = 1 \text{ và } P_i = 0$$
- **Ý nghĩa nghiệp vụ:** Loại bỏ ngay lập tức hàng chục nghìn nhánh tìm kiếm vi phạm lịch giảng dạy thực tế của trường, đồng thời bảo đảm các môn bắt buộc theo tiến độ chuẩn được xếp chính xác vào kỳ thiết kế.

#### Ràng buộc 3: Giới hạn tải lượng tín chỉ & Sàn mềm (`constraints_credit_load.py`)
- **Bản chất toán học:** Kiểm soát tải trọng tín chỉ học kỳ:
  $$\text{sem\_load}_t = \sum_{i=0}^{N_c - 1} W_i \cdot x_{i, t}$$
  - **Khống chế trần cứng (Hard Maximum):** $\text{sem\_load}_t \le C_{\max} \cdot is\_active_t$ (mặc định $C_{\max} = 20$ TC/kỳ cho hệ CLC).
  - **Sàn mềm (Soft Minimum Load):** Khi kích hoạt `soft_min_load`, hệ thống cho phép học kỳ có tải thấp hơn $C_{\min}$ thông qua biến bù thiếu tải $\text{underload}_t \ge 0$:
    $$\text{sem\_load}_t + \text{underload}_t \ge C_{\min} \cdot is\_active_t$$
    với $\text{underload}_t \cdot \text{weight}$ được đưa vào hàm mục tiêu phạt, tránh trường hợp bài toán bị `INFEASIBLE` oan uổng.

#### Mô-đun phụ trợ: Cấp phát biến lười Miễn trừ Senior (`constraints_senior_exemption.py`)
- **Bản chất kỹ thuật:** Áp dụng mẫu thiết kế **Lazy Variable Creation**. Chỉ cấp phát biến Boolean $is\_senior_t$ khi cờ `enable_senior_exemption` thực sự được bật và $C_{\min} > \text{senior\_min\_credits}$:
  $$\text{earned\_before}_t = \sum_{i=0}^{N_c - 1} W_i \cdot \left( P_i + \sum_{k=0}^{t-1} x_{i, k} \right)$$
  $$is\_senior_t \iff \text{earned\_before}_t \ge 100\text{ TC}$$
- **Ý nghĩa:** Tránh cấp phát hàng chục biến và mệnh đề reification dư thừa khi giải các bài toán thử nghiệm hoặc bài toán không có miễn trừ năm cuối, tiết kiệm bộ nhớ và rút ngắn thời gian giải toán.

#### Ràng buộc 4: Tiên quyết DAG & Cơ chế Nới lỏng (`constraints_prerequisites.py`)
- **Bản chất toán học:**
  - Thứ tự thời gian chuẩn:
    $$x_{v, t} \le \sum_{k=0}^{t-1} x_{u, k} + \text{slack}_{u, v, t}^{\text{prereq}} \quad \forall (u, v) \in \mathcal{E}_{\text{prereq}}$$
  - **Học lại môn tiên quyết (`allow_prereq_retake`):** Cho phép sinh viên nợ môn tiên quyết được xếp học song hành hoặc xếp bù với hàm phạt mềm $\text{slack}$.
  - **Nới lỏng môn tự chọn (`relax_elective_prereqs`):** Tự động bỏ qua ràng buộc tiên quyết khắt khe đối với các môn thuộc khối chuyên ngành tự chọn để tăng độ khả thi lộ trình.

#### Ràng buộc 5: Chuẩn đầu ra và Phân tách bộ đếm CTĐT (`constraints_curriculum.py`)
- **Bản chất toán học:**
  - Tách biệt độc lập bộ đếm tín chỉ môn cốt lõi ($\text{core\_credits}_g$) và tự chọn ($\text{elective\_credits}_g$):
    $$\text{core\_credits}_g = \sum_{i \in \mathcal{M}_g^{\text{must}}} W_i \cdot y_i, \quad \text{elective\_credits}_g = \sum_{i \in \mathcal{E}_g^{\text{opt}}} W_i \cdot y_i$$
  - Môn bắt buộc luôn là ràng buộc cứng: $y_i \ge 1 \quad \forall i \in \mathcal{M}_g^{\text{must}}$.
  - Môn tự chọn hỗ trợ mục tiêu mềm có phạt khi kích hoạt `soft_curriculum_requirements`:
    $$\text{core\_credits}_g + \text{elective\_credits}_g + \text{slack}_g^{\text{req}} \ge REQ_g$$
  - **Phân bổ độc quyền (Disjoint Allocation) chống đếm trùng môn giao thoa ($CN\_BB, CN\_TC, CN\_TD$):**
    Với môn $i$ có mặt trong nhiều nhóm tự chọn/tự do $\mathcal{G}_i$, cấp phát biến nhị phân $alloc_{i, g} \in \{0, 1\}$ thỏa mãn:
    $$\sum_{g \in \mathcal{G}_i} alloc_{i, g} \le y_i$$
    và đưa $alloc_{i, g}$ vào tổng tín chỉ của nhóm $g$:
    $$\text{Credits}_g = \sum_{i \in \mathcal{M}_g^{\text{core}}} W_i \cdot y_i + \sum_{i \in \mathcal{E}_g^{\text{alloc}}} W_i \cdot alloc_{i, g} \ge REQ_g$$
  - **Thác nước ưu tiên tích lũy tín chỉ ($CN\_BB \to CN\_TC \to CN\_TD$):**
    Thêm hàm phạt mềm vào hàm mục tiêu với trọng số phạt phân tầng:
    $$\min \sum_i \sum_{g} \text{penalty}_g \cdot alloc_{i, g} \quad \text{với } \text{penalty}_{CN\_BB} = 0 < \text{penalty}_{CN\_TC} = 10 < \text{penalty}_{CN\_TD} = 100$$
    Solver luôn tự động lấp đầy nhóm bắt buộc chuyên ngành trước, kế tiếp là tự chọn chuyên ngành, và cuối cùng mới tới tự do.

#### Ràng buộc 6: Nhóm môn thay thế loại trừ lẫn nhau SOS1 (`constraints_mutually_exclusive.py`)
- **Bản chất toán học:** $\sum_{i \in \mathcal{S}_{\text{alt}}} y_i \le 1$.
- **Ý nghĩa nghiệp vụ:** Áp dụng cho Bộ 3 môn KHXH đại cương (Kinh tế đại cương, Pháp luật đại cương, Tâm lý học đại cương) chỉ được chọn tối đa 1 môn.

#### Ràng buộc 7: Tính liên tục của lộ trình & Nghỉ hè (`constraints_continuity.py`)
- **Bản chất toán học:**
  - Mặc định: $is\_active_t \le is\_active_{t - 1} \quad \forall t \ge t_{\text{current}} + 1$.
  - **Hỗ trợ cờ nghỉ hè (`allow_summer_gap`):** Với chu kỳ 3 kỳ/năm, nếu kỳ $t-1$ là Kỳ Hè (Kỳ 3), sinh viên được phép nghỉ hè ($is\_active_{t-1} = 0$) mà không làm triệt tiêu Kỳ 1 năm sau:
    $$is\_active_t \le is\_active_{t - 2} \quad (\text{với } t \text{ là Kỳ Thu của năm tiếp theo})$$
  - Hỗ trợ ràng buộc số học kỳ liên tục tối thiểu `min_consecutive_semesters`.

#### Ràng buộc 8: Mốc tín chỉ tích lũy tối thiểu (`constraints_milestones.py`)
- **Bản chất toán học:** $\sum_{i=0}^{N_c - 1} \sum_{k=0}^{t-1} W_i \cdot x_{i, k} \ge \text{Milestone}_v \cdot x_{v, t}$.
- **Ý nghĩa nghiệp vụ:** Sinh viên chỉ được làm Khóa luận/Thực tập khi đã tích lũy trước đó đủ mốc quy định (ví dụ: $\ge 100$ TC).

#### Ràng buộc 9: Khóa đào tạo, Ghim nợ môn & Auto-Enforce (`constraints_cohort_schedule.py`)
- **Bản chất toán học:**
  - Cấm môn chưa học lùi về quá khứ: $x_{i, t} = 0 \quad \forall P_i = 0, \forall t < t_{\text{current}}$.
  - Ép nợ học lại cùng đàn em: $\sum_{k=0}^{\text{target\_t}} x_{i, k} = 1$.
  - **Auto-enforce môn bắt buộc của khóa:** Ép $x_{c, \text{des\_t}} \ge 1$ theo đúng tiến độ thiết kế.
  - **Cờ linh hoạt (`cohort_flexibility`):** Cho phép sinh viên liên thông/chuyển ngành giãn tiến độ sang các kỳ khác kèm phạt mềm.

#### Ràng buộc 10: Xung đột thời khóa biểu & Phạt mềm (`constraints_time_conflicts.py`)
- **Bản chất toán học:**
  - Ngăn ngừa trùng thời khóa biểu giữa hai môn $(i, j)$ trong cùng học kỳ $t$:
    $$x_{i, t} + x_{j, t} \le 1 + \text{slack}_{i, j, t}^{\text{conflict}}$$
  - Khi bật `soft_time_conflicts` (mặc định True), solver được phép phá vỡ xung đột ít nghiêm trọng bằng cách chịu một chi phí phạt trong hàm mục tiêu.

---

## 3. HÀM MỤC TIÊU PHÂN TẦNG TUYẾN TÍNH (HIERARCHICAL OBJECTIVE) & CƠ SỞ ĐỊNH LƯỢNG TRỌNG SỐ

### 3.1. Cấu trúc mục tiêu tích hợp hàm phạt mềm (Unified Soft Penalties)

Hàm mục tiêu tổng quát kết hợp 4 thành phần tuyến tính hóa có trọng số phân tầng ($M_1 \gg M_2 \gg M_3$):
$$\min Z = M_1 \cdot Z_{\text{chính}} + M_2 \cdot Z_{\text{balance}} + Z_{\text{tie-breaker}} + Z_{\text{soft\_penalties}}$$
*(với $M_1 = 10000, M_2 = 100, M_3 = 1$ theo cấu hình chuẩn trong `config.yaml`)*

```mermaid
flowchart TD
    Z1["TẦNG 1 (M1 = 10,000): Z_chính\n- Phạt dời môn chuỗi găng dài d_i (w1 = 10)\n- Phạt dời môn hiếm mở rarity_i (w2 = 5)\n-> Ép học sớm nhất các môn nút thắt topo"]
    Z2["TẦNG 2 (M2 = 100): Z_balance\n- Phạt độ lệch so với trần lý tưởng C_ideal = 20 TC\n- Gom môn sát trần 15-18 TC trong giai đoạn đầu\n- Miễn trừ phạt (dev_t = 0) khi sinh viên đã đạt >= 100 TC"]
    Z3["TẦNG 3 (M3 = 1): Z_tie-breaker\n- Phá vỡ tính đối xứng hoán vị giữa các môn tự chọn\n- Đảm bảo kết quả ổn định và tất định 100%"]
    ZS["THÀNH PHẦN PHẠT MỀM: Z_soft_penalties\n- Phạt thiếu tải học kỳ (underload_penalty = 500)\n- Phạt dời mở môn trái lịch (offering_slack = 1000)\n- Phạt trễ tiên quyết (prereq_slack = 1500)\n- Phạt xung đột TKB (conflict_slack = 2000)"]
    Z1 --> Z2 --> Z3 --> ZS
```

1. **$Z_{\text{chính}}$ -- Tối ưu tiến độ chuỗi găng và cơ hội mở môn:**
   $$Z_{\text{chính}} = \sum_{i=0}^{N_c - 1} \sum_{t=0}^{N_s - 1} (t + 1) \cdot \alpha_i \cdot x_{i, t}$$
   với hệ số ưu tiên học sớm $\alpha_i$ được lượng hóa bởi:
   $$\alpha_i = \left[ w_1 \cdot d_i + w_2 \cdot \left(N_s - \sum_{k=0}^{N_s - 1} O_{i, k} + 1\right) \right] \cdot W_i$$
2. **$Z_{\text{balance}}$ -- Cân bằng tải lượng & Gom môn tối đa (Maximal Course Packing):**
   Phạt độ lệch tuyệt đối so với mức trần $C_{\text{ideal}} = C_{\max}$ qua biến phụ $dev_t \ge 0$:
   $$dev_t \ge \sum_{i=0}^{N_c - 1} W_i x_{i, t} - C_{\text{ideal}}, \quad dev_t \ge C_{\text{ideal}} - \sum_{i=0}^{N_c - 1} W_i x_{i, t}$$
   Khi sinh viên đạt mốc tích lũy $\ge 100$ TC (giai đoạn Senior), biến $dev_t = 0$ thông qua mệnh đề reification, giải phóng sinh viên khỏi áp lực gom môn đầy tải.
3. **$Z_{\text{tie-breaker}}$ -- Triệt tiêu đối xứng hoán vị (Symmetry Breaking):**
   $$Z_{\text{tie-breaker}} = \sum_{i=0}^{N_c - 1} i \cdot y_i$$
   Đảm bảo khi hai môn tự chọn có tín chỉ, chuỗi găng và độ hiếm hoàn toàn như nhau, bộ giải vẫn cho ra nghiệm duy nhất tất định.
4. **$Z_{\text{soft\_penalties}}$ -- Tích hợp toàn diện các hàm phạt mềm:**
   Tự động gom toàn bộ các biến bù $\text{slack} \times \text{weight}$ được đăng ký từ các mô-đun vào hàm mục tiêu chung.

---

### 3.2. Cơ sở Định lượng Trọng số & Định lý Chặn (Bounding Theorem)

#### Câu hỏi cốt lõi (Huân):
> *"Tại sao hàm mục tiêu lại có các trọng số đó ($M_1=10000, M_2=100, M_3=1, w_1=10, w_2=5$)? Tại sao chỉ số này lại nhiều hơn/ít hơn chỉ số kia dựa trên tiêu chí nào?"*

#### 1. Định lý Chặn phân tầng ($M_1 \gg M_2 \gg M_3$):
Để hàm mục tiêu đa tầng đạt được bản chất **Ưu tiên từ điển (Lexicographical Optimization)** mà không bị hiện tượng đánh đổi nghịch đảo (Trade-off Distortion), trọng số tầng trên phải lớn hơn độ biến thiên tối đa khả dĩ của toàn bộ tầng dưới.

* **Độ biến thiên tối đa của Tầng 2 ($Z_{\text{balance}}$):**
  Trong trường hợp xấu nhất, sinh viên học 0 tín chỉ trong suốt $N_s$ học kỳ:
  $$\max \Delta Z_{\text{balance}} \le N_s \times C_{\text{ideal}} = 12 \times 20 = 240$$
  Khi nhân với trọng số tầng $M_2 = 100$, tổng phạt tải lệch tối đa là:
  $$\text{Penalty}_{\text{balance}}^{\max} = 100 \times 240 = 24,000$$

* **Chi phí tối thiểu khi dời 1 môn chuỗi găng ở Tầng 1 ($Z_{\text{chính}}$):**
  Xét một môn cơ sở ngành cốt lõi (ví dụ CSLT hoặc CTDL&GT có $W_i = 4, d_i \ge 2$):
  $$\alpha_i \ge (10 \times 2 + 5 \times 1) \times 4 = 100$$
  Nếu môn này bị dời trễ chỉ đúng **1 học kỳ** ($\Delta t = 1$):
  $$\Delta Z_{\text{chính}} \ge 1 \times 100 = 100$$
  Khi nhân với trọng số tầng $M_1 = 10000$:
  $$\Delta (\text{M}_1 \cdot Z_{\text{chính}}) \ge 10000 \times 100 = 1,000,000$$

* **Kết luận toán học:**
  $$1,000,000 \gg 24,000 \quad \left(\Delta Z_{\text{tầng 1}} > 40 \times \max \Delta Z_{\text{tầng 2}}\right)$$
  Điều này chứng minh bằng toán học rằng: **Bộ giải CP-SAT tuyệt đối không bao giờ hy sinh việc đẩy sớm môn chuỗi găng chỉ để làm đẹp tải học kỳ.** Tầng 1 luôn chi phối 100%, tầng 2 chỉ có tác dụng sắp xếp tải giữa các phương án có cùng chất lượng chuỗi găng.

---

### 3.3. Tiêu chí phân định $w_1 = 10$ (Độ sâu DAG) vs $w_2 = 5$ (Độ hiếm mở môn)

| Đại lượng | Trọng số | Bản chất nút thắt | Mức độ nguy cơ đối với tốt nghiệp |
| :--- | :---: | :--- | :--- |
| **Độ sâu chuỗi găng DAG ($d_i$)** | **$w_1 = 10$** | **Nút thắt cấu trúc hình học (Topological Bottleneck)** | **CỰC KỲ CAO.** Nếu trễ môn gốc (CSLT, NMCNTT, TRR), toàn bộ cây con phía sau gồm hàng chục môn chuyên ngành bị phong tỏa theo hiệu ứng domino, chắc chắn kéo dài thời gian tốt nghiệp từ 1 đến 2 năm. |
| **Độ hiếm chu kỳ mở môn ($\text{rarity}_i$)** | **$w_2 = 5$** | **Nút thắt chu kỳ thời gian (Temporal Periodicity Bottleneck)** | **TRUNG BÌNH.** Nếu lỡ kỳ mở môn, sinh viên phải đợi đến chu kỳ năm sau. Tuy nhiên đây chỉ là hạn chế về lịch xếp lớp, nhà trường có thể mở lớp hè/học kỳ phụ hoặc cho học ghép với khóa sau. |

$\implies$ **Tiêu chí:** Nút thắt cấu trúc đồ thị phụ thuộc (DAG dependency) có tính bất biến toán học và không thể nới lỏng, do đó được gán trọng số ưu tiên **gấp đôi ($w_1 = 2 \times w_2$)** so với nút thắt chu kỳ mở lớp thời vụ.

---

### 3.4. Xử lý Tín chỉ Tốt nghiệp (Graduation Credits Handling Architecture)

Hệ thống bảo đảm chuẩn đầu ra tốt nghiệp thông qua cơ chế đa tầng liên hoàn:

1. **Ràng buộc sàn tín chỉ tích lũy toàn khóa:**
   $$\sum_{i=0}^{N_c - 1} W_i \cdot y_i \ge \text{min\_graduation\_credits}$$
   Giá trị $\text{min\_graduation\_credits}$ được tính động bằng tổng chỉ tiêu của các khối học phần trong CTĐT ($\sum_g \text{credits\_target}_g$), tự động tương thích từ 118 đến 128+ tín chỉ.
2. **Ràng buộc chỉ tiêu từng khối/nhóm kiến thức độc lập ($\forall g \in \mathcal{G}$):**
   $$\text{core\_credits}_g + \text{elective\_credits}_g \ge \text{credits\_target}_g$$
   - Môn bắt buộc: Cưỡng bức $y_i = 1 \quad \forall i \in \mathcal{M}_g^{\text{must}}$.
   - Môn tự chọn: Tự do chọn tổ hợp tối ưu sao cho tổng tín chỉ nhóm đạt chỉ tiêu yêu cầu.
3. **Quy đổi học phần tương đương (`apply_equivalent_credit_transfer`):**
   Khi sinh viên đã hoàn thành môn tương đương (ví dụ môn mã cũ, môn liên thông):
   - Tín chỉ được chuyển thẳng vào nhóm đích tương ứng.
   - Kích hoạt nhóm loại trừ SOS1 ($\sum_{j \in S_{eq}} y_j \le 1$) để khóa không cho đăng ký lại môn mới cùng nội dung, tránh dư thừa tín chỉ tốt nghiệp.
4. **Miễn trừ Tải Senior ($\ge 100$ TC):**
   Áp dụng biến Boolean $is\_senior_t \iff \sum_{k=0}^{t-1} \text{credits}_k \ge 100\text{ TC}$.
   Khi $is\_senior_t = 1$, sàn tín chỉ tối thiểu được hạ từ 14 TC xuống 1-4 TC, cho phép sinh viên năm cuối chỉ đăng ký Đồ án/Khóa luận tốt nghiệp (hoặc môn còn thiếu) mà không bị hệ thống báo lỗi thiếu tải.

---

### 3.5. Cơ chế Xóa bỏ Hardcode & Cấu hình Động theo Profile Sinh viên

Hệ thống đã **loại bỏ 100% hardcode** trong toàn bộ động cơ ràng buộc:
- **Ngưỡng số học & Trọng số:** Quản lý tập trung trong file [config.yaml](file:///e:/TDTT/ComputationalThinking_Group3/constraints_engine/config.yaml).
- **Hồ sơ sinh viên (Objective Profiles):** Hỗ trợ điều chỉnh linh hoạt mục tiêu tối ưu qua tham số `objective_profile`:
  - **`BALANCED` (Mặc định):** $M_1=10000, M_2=100, w_1=10, w_2=5$ (Cân đối hoàn hảo giữa học đúng tiến độ và phân bố tải đều 15-18 TC/kỳ).
  - **`FAST_TRACK`:** $M_1=25000, M_2=20, w_1=15, w_2=5$ (Đẩy tải tối đa lên các kỳ đầu sát trần 20 TC, hoàn thành toàn bộ CTĐT trong 3 - 3.5 năm).
  - **`LIGHT_LOAD`:** $M_1=5000, M_2=500, w_1=5, w_2=5$ (Giảm tải học kỳ xuống 12-15 TC/kỳ, giảm áp lực học tập cho sinh viên vừa học vừa làm).
- **Dữ liệu CTĐT động:** Nhóm môn loại trừ SOS1 tự động nhận diện từ cờ `"loai_tru": true` trong CTĐT; tên môn và tín chỉ ngoài danh mục được nạp tự động từ file kế hoạch mở môn thay vì gán tĩnh.

---

### 3.6. Cơ chế Gom môn Tối đa (Maximal Course Packing)
- Trước mốc 100 TC: Ưu tiên gom tối đa số môn mở phù hợp trong phạm vi trần 20 TC.
- Nếu tổng tải môn mở vượt quá 20 TC, hệ thống xem xét **bỏ hoặc dời ít môn nhất (1--2 môn)** và giữ lại 4--5 môn đạt tổng tải từ **15--18 TC**.
- Đảm bảo đúng tiến độ phân luồng mở môn của nhà trường: Chỉ những môn được mở cho cohort sinh viên tại đúng học kỳ mới được phép xếp vào lộ trình.

---

## 4. ĐỘNG CƠ GIẢI TOÁN CP-SAT & CƠ CHẾ FALLBACK RELAXATION (MODULE 4)

### 4.1. Nguyên lý Bộ giải Google OR-Tools CP-SAT
1. **Domain Propagation:** Thu hẹp miền giá trị của biến quyết định trước khi tìm kiếm.
2. **Conflict-Driven Clause Learning (CDCL SAT):** Trích xuất mệnh đề học được khi gặp mâu thuẫn, ghi nhớ và quay lui phi thời gian (Non-chronological Backtracking) nhảy vọt qua hàng triệu trạng thái mâu thuẫn.

### 4.2. Quy trình Quét Nới lỏng Đa Tầng (Multi-Level Relaxation Trials)

```mermaid
flowchart TD
    INF["Solver trả về INFEASIBLE"] --> L0["Tầng 0: Sức chứa số học (N * C_max >= 118 TC?)"]
    L0 -->|"Thiếu tải"| FIX0["Kết luận: NGHẼN SỨC CHỨA SỐ HỌC\n-> Đề xuất: Nâng trần tín chỉ hoặc Tăng số kỳ"]
    L0 -->|"Đủ tải"| L1["Tầng 1: Tắt CONTIGUOUS_STUDY (Bit 6 - Cho phép ngắt quãng / Nghỉ hè)"]
    L1 --> L2["Tầng 2: Nâng trần tín chỉ (+4 TC/kỳ)"]
    L2 --> L3["Tầng 3: Tắt CREDIT_LOAD_LIMITS (Bit 2 - Bỏ trần/sàn)"]
    L3 --> L4["Tầng 4: Tắt OFFERING_SCHEDULE (Bit 1 - Mở môn tự do)"]
    L4 --> L5["Tầng 5: Tắt CREDIT_MILESTONES (Bit 7 - Bỏ mốc tín chỉ)"]
    L5 --> L6["Tầng 6: Tắt MUTUALLY_EXCLUSIVE (Bit 5 - Bỏ loại trừ SOS1)"]
    L6 --> L7["Tầng 7: Tắt PREREQUISITE_DAG (Bit 3 - Bỏ chuỗi tiên quyết)"]
    L7 --> L8["Tầng 8: Tắt CURRICULUM_REQUIREMENTS (Bit 4 - Bỏ chuẩn đầu ra)"]
    L8 --> L9["Tầng 9: Tắt TIME_CONFLICTS (Bit 9 - Bỏ kiểm tra trùng lịch)"]
    
    L4 -->|"Khả thi khi mở tự do"| R_OFF["Kết luận: NGHẼN DO CHU KỲ MỞ LỚP\n-> Đề xuất: Mở thêm lớp học kỳ phụ"]
    L2 -->|"Khả thi khi nâng trần"| R_CAP["Kết luận: NGHẼN DO TRẦN TẢI THẤP\n-> Đề xuất: Nộp đơn xin nâng trần tín chỉ"]
```

### 4.3. Báo cáo chẩn đoán `DiagnosticReport` & Phương án giải cứu
- **Root Cause Type:** Phân loại nguyên nhân gốc rễ (sức chứa, lịch mở, tiên quyết, chỉ tiêu nhóm, trùng lịch...).
- **Danh sách yếu tố gây nghẽn (`culprits`):** Chỉ đích danh các nhóm học phần hoặc môn học gây kẹt.
- **Điều kiện đã nới lỏng (`relaxed_condition`):** Minh bạch quy tắc đã được giải phóng để tìm ra nghiệm.
- **Lộ trình giải cứu (`fallback_output`):** Tự động sinh ra một phương án học tập khả thi ngay lập tức.

---

## 5. HƯỚNG DẪN SỬ DỤNG & VẬN HÀNH (USAGE TUTORIAL)

### 5.1. Các bộ cấu hình nhị phân dựng sẵn (Bitmask Presets)

| Tên Bộ Preset | Mã Nhị Phân | Giá trị Số | Mục đích sử dụng |
| :--- | :---: | :---: | :--- |
| **ALL_WITH_TIME_CONFLICTS** | `1111111111` | `1023` | **Chế độ kiểm tra toàn diện cao nhất:** Kích hoạt trọn vẹn cả 10 ràng buộc (kèm kiểm tra trùng lịch). |
| **ALL_STRICT_WITH_COHORT** | `0111111111` | `511` | **Chế độ sản xuất tiêu chuẩn (Khuyến nghị):** Kích hoạt 9 ràng buộc cốt lõi (khóa đào tạo, nợ môn, ghim quá khứ). |
| **ALL_STRICT** | `0011111111` | `255` | **Chế độ 8 luật cơ sở:** Không khống chế mốc khóa sinh viên. |
| **WITHOUT_OFFERING** | `0111111101` | `509` | **Chẩn đoán Lịch mở:** Tắt Bit 1 để kiểm tra nếu trường mở đủ môn thì bài toán có giải được hay không. |
| **WITHOUT_CREDIT_LOAD** | `0111111011` | `507` | **Chẩn đoán Trần/Sàn tín chỉ:** Tắt Bit 2 để phân tích nghẽn tải tín chỉ. |
| **WITHOUT_PREREQUISITES**| `0111110111` | `503` | **Chẩn đoán Nút thắt DAG:** Tắt Bit 3 để kiểm tra chuỗi găng tiên quyết. |
| **WITHOUT_CURRICULUM**   | `0111101111` | `495` | **Chẩn đoán Chỉ tiêu CTĐT:** Tắt Bit 4 để kiểm tra nhóm tự chọn có bị thiếu môn mở hay không. |

### 5.2. Hướng dẫn mở rộng ràng buộc theo mô hình Plugin (`.append()`)
```python
from constraints_engine.wrapper import REGISTRY

def add_custom_rule(model, x, y, data):
    # Logic ràng buộc mới của bạn
    pass

REGISTRY.append(add_custom_rule, name="CUSTOM_RULE", description="Mô tả luật mới")
```

### 5.3. Cấu hình tham số tập trung (`config.yaml`) & Truyền tham số động (`**options`)
Hệ thống hỗ trợ cấu hình tách biệt qua tệp [`constraints_engine/config.yaml`]- Điều chỉnh ngưỡng tín chỉ (`min_credits_per_term`, `max_credits_per_term`, `senior_credit_threshold`).
- Điều chỉnh trọng số phạt mềm (`underload_penalty`, `offering_slack_penalty`, `conflict_slack_penalty`...).
- Mọi tham số động (`allow_summer_gap=True`, `soft_min_load=True`, `O_must={...}`) đều được truyền trực tiếp qua hàm facade:
  ```python
  output = solve_academic_plan(groups, courses, config, constraint_mask=1023, allow_summer_gap=True)
  ```

---

## 6. NHẬN XÉT KIẾN TRÚC & ĐÁNH GIÁ CẢI TIẾN KỸ THUẬT

### 6.1. Đánh giá ưu điểm kiến trúc hiện tại
1. **Tính mô-đun hóa cao:** Kiến trúc Bitmask kết hợp Plugin Registry cho phép bật/tắt độc lập từng ràng buộc phục vụ chẩn đoán lỗi mà không phải sửa đổi mã nguồn.
2. **Hiệu năng giải toán vượt bậc:** Giải bài toán toàn khóa 12 học kỳ với 129 tín chỉ đạt trạng thái `OPTIMAL` chỉ trong **0.09s -- 0.14s**.
3. **Cơ chế phục hồi tự động:** Chuyển đổi trạng thái `INFEASIBLE` thành báo cáo chẩn đoán nguyên nhân gốc rễ và đề xuất giải pháp cứu nguy trực quan cho sinh viên.

### 6.2. Các cải tiến kỹ thuật đã hoàn thiện (Implemented Improvements)
1. **Ma trận Mở môn Bắt buộc ($O_{\text{must}}$) & Nới lỏng mềm có phạt:** Hỗ trợ cờ $O_{\text{must}}$ cưỡng bức học môn bắt buộc tại đúng kỳ thiết kế, cùng hàm phạt mềm `soft_offering_penalty`.
2. **Sàn tín chỉ mềm (Soft Credit Load Objective) & Khởi tạo biến lười (Lazy Senior Exemption):** Sàn tín chỉ mềm phạt thiếu tải thay vì vô nghiệm; tách riêng helper `constraints_senior_exemption.py` chỉ tạo biến khi cần thiết.
3. **Nới lỏng trật tự tiên quyết DAG (`allow_prereq_retake` & `relax_elective_prereqs`):** Hỗ trợ học lại môn tiên quyết và nới lỏng thứ tự tiên quyết cho nhóm tự chọn.
4. **Hỗ trợ Kỳ nghỉ Hè (`allow_summer_gap`) & Số kỳ liên tục tối thiểu (`min_consecutive_semesters`):** Cho phép sinh viên chủ động nghỉ kỳ hè mà không bị vi phạm tính liên tục.
5. **Tự động ép buộc tiến độ khóa đào tạo (`mandatory_cohort_schedule`) & Cờ linh hoạt (`cohort_flexibility`):** Tự động ghim môn theo tiến độ chuẩn của khóa và hỗ trợ nới lỏng cho sinh viên chuyển tiếp.
6. **Ràng buộc Xung đột Thời khóa biểu & Phạt mềm (`constraints_time_conflicts.py`):** Bổ sung Bit 9 (`TIME_CONFLICTS`) với cơ chế phạt mềm.
7. **Tích hợp Hàm phạt mềm đồng nhất trong Hàm mục tiêu (Unified Soft Penalties):** Tự động tích lũy toàn bộ danh sách `soft_penalties` vào hàm mục tiêu tổng thể.
8. **Tham số hóa tập trung (`config.yaml`):** Quản lý tập trung mọi ngưỡng số học và trọng số phạt mà không cần hard-code vào từnán Tư duy tính toán (CSC10014) -- Nhóm 3.*
