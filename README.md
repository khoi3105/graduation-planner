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
├── README.md                   # Giới thiệu & hướng dẫn dự án
├── .gitignore
│
├── constraints_engine/         # 🧠 [CORE ENGINE]
│   ├── constraints/            # Các ràng buộc toán học độc lập (Bitmask)
│   ├── flags.py                # Định nghĩa cờ nhị phân ConstraintBit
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
├── demo_poc/                   # 🔬 [TOY MODEL PoC]
│   ├── main.py                 # Demo thu nhỏ 9 môn: Duyệt Kahn Topo Sort + CP-SAT + Tự sinh giải thích
│   ├── solver_engine.py        # Solver Engine độc lập cho PoC
│   ├── test_solver_fallback.py # Unit test kiểm chứng Solver & Fallback
│   └── README.md               # Thuyết minh phương pháp luận mô hình thu nhỏ
│
├── utils/                      # 🛠️ [TOOLS]
│   └── studied_data.py         # Script trích xuất kết quả học phần tự động từ Portal HCMUS (Playwright)
│
├── docs/                       # 📑 [TÀI LIỆU & BÁO CÁO]
│   ├── TASK_SPEC_NGOC.md       # Đặc tả kỹ thuật các nhiệm vụ của Ngọc
│   ├── EQUIVALENT_COURSES_SPEC.md # Đặc tả toán học học phần tương đương
│   ├── BAO_CAO_TUAN_NGOC.md    # Kịch bản thuyết trình & luận cứ học thuật
│   ├── BAO_CAO_TUAN_NGOC.docx  # Bản tài liệu định dạng Word
│   ├── CT_Motivation.pptx      # Slide thuyết trình đồ án
│   ├── SO_SANH_SOLVERS.docx    # Báo cáo so sánh các Solver quốc tế
│   ├── so_sanh_solvers.html    # Trang web trực quan so sánh solver & chứng cứ MiniZinc
│   ├── CTDT_TCTA_Khoa-2025-1-ocr.pdf
│   ├── TCTA_CSC10014-ComputationalThinking-DC-HK1.2526.docx
│   ├── Bang_Kiem_Tra_Hop_Le.csv
│   └── images/                 # Hình ảnh dẫn chứng bài báo, huy chương MiniZinc
│
├── poc_experiments/            # 🧪 [KHO LƯU TRỮ DEMO & THỬ NGHIỆM CŨ]
│   ├── demo_poc.py             # PoC thử nghiệm ban đầu
│   ├── demo_poc_small.py
│   ├── demo_poc_complete.py
│   ├── demo_cpsat.py
│   ├── simple_poc_cpsat.py
│   ├── demo_recommend_4_of_10.py
│   ├── analyze_curriculum.py
│   ├── convert_tcta_to_dataset.py
│   └── courses_detail.json
│
└── Resource-Constrained-Project-Scheduling-Problem-with-Selection-Modulo-Time-Windows---RCPSP-SMTW/
                                # 🌐 [WEB APP FULLSTACK] Bản mở rộng Web (FastAPI + React)
```

---

## ⚡ HƯỚNG DẪN CHẠY THỬ NHANH

### 1. Kích hoạt môi trường và chạy Pipeline chính (Khuyến nghị)
```bash
# Chạy bộ lập kế hoạch toàn diện (chạy cả Kịch bản tối ưu chuẩn và Kịch bản Fallback):
.venv/bin/python3 run_planner.py
```

### 2. Chạy bản kiểm chứng thu nhỏ (Toy Model PoC 9 môn)
```bash
.venv/bin/python3 demo_poc/main.py
```

### 3. Chạy kiểm thử tự động (Unit Test) cho Solver & Fallback Engine
```bash
cd demo_poc && ../.venv/bin/python3 test_solver_fallback.py
```
