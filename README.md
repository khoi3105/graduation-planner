# 🎓 Computational Thinking - Group 3 (FIT - HCMUS)

## Đề tài: Hệ thống quy hoạch lộ trình học tập cá nhân hóa (RCPSP-SMTW)
* **Môn học:** CSC10014 – Tư duy tính toán (Computational Thinking)
* **Giảng viên hướng dẫn:** TS. Lê Trung Hoàng
* **Khoa:** Công nghệ Thông tin – Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM

---

## 🗂️ CẤU TRÚC THƯ MỤC DỰ ÁN

```text
ComputationalThinking_Group3/
│
├── run_planner.py              # 🚀 Điểm chạy chính (Module 3: 8-Bitmask + Module 4: Solver & Fallback)
├── prechecks.py                # Kiểm tra hợp lệ dữ liệu đầu vào (CTĐT, quan hệ tiên quyết)
├── test_all_cn.py              # Chạy kiểm thử toàn bộ CTĐT các chuyên ngành trong mvp/cn/
├── pyproject.toml              # Khai báo thư viện (quản lý bằng uv)
├── README.md                   # Giới thiệu & hướng dẫn dự án
│
├── constraints_engine/         # 🧠 [CORE ENGINE]
│   ├── constraints/            # Các ràng buộc toán học độc lập (Bitmask)
│   ├── flags.py                # Định nghĩa cờ nhị phân ConstraintBit
│   ├── wrapper.py              # Bộ đăng ký ràng buộc theo mô hình plugin
│   ├── config.yaml             # Cấu hình ràng buộc
│   ├── preprocessor.py         # Tiền xử lý dữ liệu sang Siêu đồ thị H = (V, E, W, O, K, P, d)
│   ├── objective.py            # Hàm mục tiêu phân tầng 3 lớp (Tiến độ -> Cân bằng -> Phá vỡ đối xứng)
│   ├── solver.py               # Solver CP-SAT & Cơ chế Fallback Relaxation 9 tầng (Module 4)
│   ├── conflict_analyzer.py    # Tầng phân tích xung đột (Fast Pre-Check & Ghim môn)
│   ├── exporter.py             # Xuất lộ trình ra JSON
│   └── CONSTRAINTS_ARCHITECTURE.md # Thuyết minh kiến trúc toán học chi tiết
│
├── mvp/                        # 📦 [DATA PIPELINE]
│   ├── schema.py               # Định nghĩa dataclass: Course, Group, SolverConfig, SolverOutput, EquivalentGroup
│   ├── convert_data.py         # Trích xuất và chuẩn hóa CTĐT & Kế hoạch mở môn
│   ├── convert_curriculum.py   # Tách CTĐT từng chuyên ngành từ curriculum_full.md
│   ├── curriculum_full.md      # CTĐT đầy đủ dạng markdown
│   ├── cn/                     # CTĐT JSON của từng chuyên ngành
│   ├── ctdt_test_cn_cntt.json  # Khung chương trình đào tạo 8 nhóm CNTT (118 tín chỉ)
│   ├── ke_hoach_mo_hp.json     # Lịch mở học phần theo kỳ và khóa
│   ├── dependencies.json       # Tập hợp các cạnh quan hệ tiên quyết
│   └── equivalent_courses.json # Danh mục quy chuẩn học phần tương đương
│
├── Data/                       # 📊 [RAW DATA & PARSER]
│   ├── Ke_hoach_mo_hoc_phan_CLC_TCTA.xlsx # File Excel gốc từ nhà trường
│   ├── parsing_excel_to_json.py           # Module parser tự động chuyển Excel sang JSON
│   └── courses.json                       # Danh mục toàn bộ môn học trích xuất
│
├── tests/                      # ✅ [KIỂM THỬ TỰ ĐỘNG - CI chạy tests/constraint_engine]
│   ├── constraint_engine/      # Test ràng buộc, pipeline, Conflict Analysis, ghim môn, học phần tương đương
│   └── test_prechecks.py       # Test kiểm tra dữ liệu đầu vào
│
├── demo_poc/                   # 🔬 [TOY MODEL PoC]
│   ├── main.py                 # Demo thu nhỏ 9 môn: Duyệt Kahn Topo Sort + CP-SAT + Tự sinh giải thích
│   ├── solver_engine.py        # Solver Engine độc lập cho PoC (bản cũ, đã thay bằng constraints_engine/)
│   ├── test_solver_fallback.py # Kiểm chứng Solver & Fallback của bản PoC
│   ├── README.md               # Thuyết minh phương pháp luận mô hình thu nhỏ
│   └── archive/                # 🧪 Các bản demo thử nghiệm theo tuần (chỉ lưu trữ)
│       ├── simple_poc_cpsat.py         # PoC tối giản: 6 môn, 4 kỳ
│       ├── demo_poc.py                 # PoC tuần 5: duyệt đồ thị tiên quyết
│       ├── demo_cpsat.py               # PoC CP-SAT trên dữ liệu thật
│       ├── demo_poc_small.py           # Macro (4 kỳ) + Micro (đăng ký kỳ 3), dữ liệu nhỏ
│       ├── demo_poc_complete.py        # Macro + Micro trên toàn khóa
│       ├── demo_recommend_4_of_10.py   # Topo ngược + CP-SAT chọn 4/10 môn
│       ├── analyze_curriculum.py       # Phân tích đồ thị CTĐT
│       ├── convert_tcta_to_dataset.py
│       └── courses_detail.json
│
├── utils/                      # 🛠️ [TOOLS]
│   └── studied_data.py         # Script trích xuất kết quả học phần tự động từ Portal HCMUS (Playwright)
│
└── docs/                       # 📑 [TÀI LIỆU & BÁO CÁO]
    ├── TASK_SPEC_NGOC.md       # Đặc tả kỹ thuật các nhiệm vụ của Ngọc
    ├── EQUIVALENT_COURSES_SPEC.md # Đặc tả toán học học phần tương đương
    ├── BAO_CAO_TUAN_NGOC.md    # Kịch bản thuyết trình & luận cứ học thuật
    └── Bang_Kiem_Tra_Hop_Le.csv
```

---

## ⚡ HƯỚNG DẪN CHẠY THỬ NHANH

Dự án quản lý thư viện bằng [uv](https://docs.astral.sh/uv/) (xem `pyproject.toml`). Nếu không dùng uv,
thay `uv run` bằng trình thông dịch Python của môi trường ảo đã cài đủ thư viện.

### 1. Chạy Pipeline chính (Khuyến nghị)
```bash
# Chạy bộ lập kế hoạch toàn diện (Kịch bản tối ưu chuẩn, Fallback, học phần tương đương, ghim môn):
uv run python run_planner.py
```

### 2. Chạy kiểm thử tự động (giống CI)
```bash
uv run pytest tests/constraint_engine
```

### 3. Chạy bản kiểm chứng thu nhỏ (Toy Model PoC 9 môn)
```bash
uv run python demo_poc/main.py
```
