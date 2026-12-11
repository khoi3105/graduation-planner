# 🎓 Hệ Thống Quy Hoạch Lộ Trình Tốt Nghiệp Cá Nhân Hóa (RCPSP-SMTW)
> **Đồ án môn học:** CSC10014 – Tư duy tính toán (Computational Thinking)  
> **Nhóm thực hiện:** Nhóm 3 – Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM  
> **Giảng viên hướng dẫn:** TS. Lê Trung Hoàng  

---

## 📌 Giới Thiệu Đề Tài

Hệ thống giải quyết bài toán quy hoạch lộ trình học tập cá nhân hóa toàn khóa cho sinh viên đại học, được mô hình hóa dưới dạng bài toán tối ưu tổ hợp nâng cao: **RCPSP-SMTW** (*Resource-Constrained Project Scheduling Problem with Selection Modulo Time Windows*).

Hệ thống cho phép:
- Tự động lập kế hoạch đăng ký môn học tối ưu cho từng sinh viên dựa trên lịch sử tích lũy, niên khóa và chuyên ngành.
- Đảm bảo 100% tuân thủ cấu trúc khung Chương trình Đào tạo (CTĐT), ràng buộc tiên quyết phức tạp (DAG), chu kỳ mở môn của nhà trường và trần/sàn tải tín chỉ.
- Tự động phát hiện xung đột, chẩn đoán nguyên nhân vô nghiệm và kích hoạt cơ chế cứu nguy (**Fallback Relaxation**) khi sinh viên rơi vào tình huống bế tắc tiến độ.

---

## 🚀 1. Hướng Dẫn Sử Dụng Hệ Thống

### 1.1. Cài đặt môi trường

Dự án yêu cầu **Python 3.10+**. Khuyến nghị sử dụng công cụ quản lý gói hiện đại [`uv`](https://docs.astral.sh/uv/) hoặc `pip` truyền thống:

```bash
# Clone dự án
git clone https://github.com/khoi3105/ComputationalThinking_Group3.git
cd ComputationalThinking_Group3

# Cài đặt thư viện với uv (Khuyến nghị)
uv sync

# Hoặc cài đặt qua pip
pip install -r requirements.txt   # hoặc pip install ortools networkx numpy pytest
```

---

### 1.2. Chạy quy hoạch chính (`run_planner.py`)

Hệ thống cung cấp tệp thực thi dòng lệnh duy nhất `run_planner.py` với 2 chế độ chính: **Show MVP** (chạy nhanh 1 kết quả) và **Showcase** (trình diễn toàn diện các kịch bản).

#### A. Chế độ MVP (`--showmvp` hoặc mặc định)
Chỉ giải và hiển thị **duy nhất 1 kết quả** quy hoạch tối ưu và bảng tổng hợp tín chỉ cho sinh viên theo Test Case chỉ định (tốc độ giải cực nhanh: ~0.05s - 0.15s, không chạy kịch bản phụ):

```bash
# 1. Chạy mặc định (Case 2: SV K2025 đã học 4 kỳ)
python run_planner.py

# 2. Chạy cho Sinh viên mới nhập học K2026 (0 môn đã học)
python run_planner.py --case 3

# 3. Chạy cho Sinh viên K2025 đã hoàn thành Năm 1 (10 môn - 39 TC)
python run_planner.py --case 1

# 4. Chỉ định rõ cờ --showmvp
python run_planner.py --showmvp --case 2
```

#### B. Chế độ Showcase (`--showcase`)
Chạy tuần tự toàn bộ **6 kịch bản kiểm thử** của đồ án để trình diễn trọn vẹn các tính năng chuyên sâu:

```bash
python run_planner.py --showcase
```

*6 Kịch bản được thực thi bao gồm:*
1. **Kịch bản 1:** Quy hoạch toàn khóa với 100% ràng buộc nghiêm ngặt (Optimal).
2. **Kịch bản 2:** Demo Module 4 - Chẩn đoán & Fallback Relaxation khi sinh viên siết trần quá thấp (8 TC/kỳ).
3. **Kịch bản 3:** Học phần tương đương - Ràng buộc SOS1 & tự động quy đổi điểm/tín chỉ vào nhóm CTĐT đích.
4. **Kịch bản 4:** Sinh viên chủ động ghim môn mong muốn vào học kỳ xác định.
5. **Kịch bản 5:** Xử lý xung đột tiên quyết khi ghim môn sai thời điểm -> Tự động Fallback gỡ ghim gây nghẽn.
6. **Kịch bản 6:** Fast Pre-Check (Giai đoạn 1) - Chặn lỗi nghiệp vụ tức thì mà không cần gọi bộ giải CP-SAT.

#### C. Các tùy chọn tham số nâng cao

| Tham số | Giá trị mặc định | Giải thích |
|---|---|---|
| `--case {1, 2, 3}` | `2` | Chọn hồ sơ sinh viên mẫu (1: Năm 1, 2: 4 kỳ, 3: Tân sinh viên). |
| `--cohort {NĂM}` | Tự động theo Case | Khóa đào tạo của sinh viên (ví dụ: `2024`, `2025`, `2026`). |
| `--program {clc, dai_tra, tieng_anh}` | `clc` | Khung CTĐT: `clc` (12 kỳ, 3 kỳ/năm, 10-20 TC) hoặc `dai_tra` (8 kỳ, 2 kỳ/năm, 14-25 TC). |
| `--cohort-strict` | `True` | **Mặc định bật**: Siết chặt niên chế mở môn chuẩn theo từng khóa đào tạo. |
| `--fast-track` | `False` | Cho phép học vượt các môn của năm sau nếu đã thỏa tiên quyết. |
| `--min-credits {TC}` | `10` (CLC) / `14` (Đại trà) | Tùy biến sàn tín chỉ tối thiểu mỗi kỳ. |
| `--max-credits {TC}` | `20` (CLC) / `25` (Đại trà) | Tùy biến trần tín chỉ tối đa mỗi kỳ. |
| `--ctdt {ĐƯỜNG_DẪN}` | `Data/curriculum/ctdt_test_cn_cntt.json` | Đường dẫn đến file CTĐT JSON của chuyên ngành cần quy hoạch. |
| `--demo` | `False` | Chỉ chạy riêng Kịch bản Fallback Relaxation khi bị Infeasible. |

*Ví dụ nâng cao:*
```bash
# Quy hoạch cho sinh viên mới khóa 2024 hệ Đại trà (8 kỳ, tối đa 25 TC/kỳ):
python run_planner.py --case 3 --cohort 2024 --program dai_tra

# Cho phép sinh viên học vượt môn của năm trên (Fast-track):
python run_planner.py --case 2 --fast-track
```

---

### 1.3. Chạy kiểm thử tự động (Unit Test / CI)

```bash
# Chạy toàn bộ test suites kiểm chứng toán học & bộ giải
pytest tests/test_prechecks.py tests/constraint_engine/test_conflict_pins_equivalence.py

# Chạy kiểm thử tự động trên toàn bộ các chuyên ngành (folder Data/curriculum/cn/)
python test_all_cn.py
```

---

## 🧠 2. Thông Tin Chi Tiết Về Hệ Thống

### 2.1. Bộ Giải Sử Dụng: Google OR-Tools CP-SAT

Hệ thống sử dụng bộ giải **Google OR-Tools CP-SAT** (*Constraint Programming - Satisfiability*).

#### Vì sao chọn CP-SAT?
1. **Bản chất bài toán rời rạc & phi tuyến:** Lập lịch học tập có các ràng buộc thời gian dạng tuần hoàn theo modulo kỳ mở môn ($t \pmod 3$ hoặc $t \pmod 2$), các quan hệ logic Boolean (kéo theo, loại trừ lẫn nhau SOS1, kích hoạt biến phụ), rất phù hợp với công nghệ SAT/CP hiện đại.
2. **Bảo đảm tính tối ưu toán học (Proof of Optimality):** CP-SAT sử dụng kỹ thuật tìm kiếm xung đột (*Conflict-Driven Clause Learning - CDCL*) kết hợp lập trình nguyên mảng (*Integer Programming*), chứng minh được lộ trình tìm được là tối ưu toàn diện hoặc chứng minh không thể tồn tại nghiệm (*Provably Infeasible*).
3. **Tốc độ giải siêu nhanh:** Thời gian giải trung bình chỉ từ **0.05 giây đến 0.15 giây** cho toàn bộ 12 học kỳ của một sinh viên (nhanh hơn từ 20 đến 50 lần so với duyệt nhánh cận thông thường).

#### Hàm mục tiêu phân tầng 3 lớp (Lexicographic Hierarchical Objective):
Bộ giải tối ưu hóa lộ trình thông qua tổ hợp tuyến tính các trọng số phân tầng:
$$\max \quad \underbrace{1000 \cdot \text{Tiến độ tích lũy}}_{\text{Tầng 1: Đủ điều kiện tốt nghiệp sớm}} \quad - \quad \underbrace{10 \cdot \text{Phương sai tải tín chỉ}}_{\text{Tầng 2: Cân bằng tải giữa các kỳ}} \quad - \quad \underbrace{\sum (t \cdot x_{i,t})}_{\text{Tầng 3: Phá vỡ đối xứng (Học sớm nhất có thể)}}$$

---

### 2.2. Hệ Thống Ràng Buộc (9-Bitmask Constraints Architecture)

Mọi quy định học vụ được số hóa thành các module ràng buộc toán học độc lập, quản lý và bật/tắt linh hoạt thông qua mặt nạ nhị phân **9-Bitmask**:

```text
Bitmask:  [Bit 8] [Bit 7] [Bit 6] [Bit 5] [Bit 4] [Bit 3] [Bit 2] [Bit 1] [Bit 0]
Giá trị:   256     128     64      32      16      8       4       2       1
```

| Bit | Giá trị | Tên Ràng Buộc | Ý Nghĩa Nghiệp Vụ & Toán Học |
|:---:|:---:|---|---|
| **Bit 0** | $2^0 = 1$ | `PASS_AND_UNIQUENESS` | **Đậu môn & Tính duy nhất:** Mỗi môn học tối đa 1 lần trong toàn khóa ($\sum_t x_{i,t} \le 1$). Các môn đã đỗ trong quá khứ ($P_i = 1$) không được xếp học lại. |
| **Bit 1** | $2^1 = 2$ | `OFFERING_SCHEDULE` | **Lịch mở môn của trường:** Môn $i$ chỉ được học ở kỳ $t$ nếu nhà trường có mở lớp ($x_{i,t} \le O_{i,t}$). |
| **Bit 2** | $2^2 = 4$ | `CREDIT_LOAD_LIMITS` | **Tải tín chỉ sàn & trần:** Tổng tín chỉ mỗi kỳ phải nằm trong khoảng cho phép: $C_{\min} \le \sum_{i} W_i x_{i,t} \le C_{\max}$. |
| **Bit 3** | $2^3 = 8$ | `PREREQUISITE_DAG` | **Đồ thị tiên quyết (DAG):** Môn tiên quyết $u$ phải được hoàn thành ở kỳ trước kỳ học môn $v$: $x_{v,t} \le \sum_{\tau < t} x_{u,\tau}$. |
| **Bit 4** | $2^4 = 16$ | `CURRICULUM_REQUIREMENTS` | **Chỉ tiêu nhóm học phần CTĐT:** Đạt đủ chỉ tiêu tín chỉ bắt buộc và tự chọn của từng nhóm CTĐT; đồng thời áp dụng ràng buộc SOS1 cho các nhóm học phần tương đương. |
| **Bit 5** | $2^5 = 32$ | `MUTUALLY_EXCLUSIVE` | **Môn học bài xích:** Trong nhóm môn tự chọn thay thế loại trừ lẫn nhau, chỉ được phép tích lũy tối đa 1 môn ($\sum_{i \in G_{\text{ex}}} y_i \le 1$). |
| **Bit 6** | $2^6 = 64$ | `CREDIT_MILESTONES` | **Mốc tín chỉ & Miễn giảm năm cuối:** Khi sinh viên đã tích lũy $\ge 100$ TC, cho phép linh hoạt đăng ký $< 6$ TC/kỳ để hoàn tất đồ án tốt nghiệp. |
| **Bit 7** | $2^7 = 128$ | `CONTIGUOUS_STUDY` | **Tính liên tục học kỳ:** Không được xuất hiện học kỳ trống ($0$ TC) xen giữa hai học kỳ có học (trừ giai đoạn đã hoàn tất CTĐT). |
| **Bit 8** | $2^8 = 256$ | `COHORT_SCHEDULE` | **Niên chế mở môn theo khóa:** Cấm xếp môn chưa học vào các kỳ quá khứ; tự động ép buộc các môn nợ từ các kỳ trước phải học lại vào đúng kỳ khóa đàn em mở môn. |

---

### 2.3. Pipeline Tổng Thể Của Hệ Thống

Quy trình xử lý dữ liệu và điều phối giải bài toán tuân thủ kiến trúc phân lớp 5 giai đoạn:

```text
[Dữ liệu CTĐT & Lịch mở môn] + [Hồ sơ sinh viên (JSON)]
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. DATA PREPROCESSING (Tiền xử lý siêu đồ thị)              │
│    - Chuẩn hóa CTĐT, ánh xạ học phần tương đương (SOS1)     │
│    - Xây dựng ma trận khả dụng O, đồ thị DAG tiên quyết E   │
│    - Định vị chính xác lịch sử học tập & phát hiện môn nợ   │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. FAST PRE-CHECK (Giai đoạn 1 - Conflict Analysis Layer)   │
│    - Kiểm tra điều kiện cần số học: Ns * Cmax >= Tổng TC    │
│    - Kiểm tra quá tải các môn chỉ mở duy nhất ở kỳ t        │
│    - Kiểm tra đường găng tiên quyết dài hơn số kỳ học Ns    │
│    - Kiểm tra tính hợp lệ của các môn sinh viên ghim        │
└───────────────────────┬─────────────────────────────────────┘
                        │ (Vượt qua Pre-check)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. CP-SAT MODELING & SOLVING                                │
│    - Tạo biến quyết định nhị phân x[i, t], y[i]             │
│    - Áp dụng các ràng buộc qua 9-bitmask controller         │
│    - Tối ưu hóa hàm mục tiêu phân tầng Lexicographic        │
└───────────────────────┬─────────────────────────────────────┘
                        │
          ┌─────────────┴─────────────┐
          ▼                           ▼
    [OPTIMAL / FEASIBLE]         [INFEASIBLE]
          │                           │
          │                           ▼
          │             ┌─────────────────────────────────────┐
          │             │ 4. FALLBACK RELAXATION (Giai đoạn 2)│
          │             │    - Tự động nới lỏng tuần tự 9 tầng│
          │             │    - Bỏ ghim -> Bỏ liên tục (Bit 7) │
          │             │      -> Nâng trần TC -> Kéo dài kỳ  │
          │             │    - Sinh lộ trình giải cứu khả thi │
          │             └─────────────┬───────────────────────┘
          │                           │
          ▼                           ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. POST-PROCESSING & RENDERING                              │
│    - Trình bày chi tiết môn học từng học kỳ (kèm phân tích) │
│    - Bảng tổng hợp tiến độ tích lũy 100% tên nhóm CTĐT      │
│    - Xuất file kết quả JSON: lo_trinh_tot_nghiep.json       │
└─────────────────────────────────────────────────────────────┘
```

---

### 2.4. Cấu Trúc Test Cases (`tests/cases/`)

Các hồ sơ sinh viên mẫu được tổ chức độc lập dưới dạng tệp JSON chuẩn trong thư mục `tests/cases/`:

```text
tests/cases/
├── test_case_1.json     # Hồ sơ SV K2025 hoàn thành Năm 1 (10 môn - 39 TC)
├── test_case_2.json     # Hồ sơ SV K2025 hoàn thành 4 Kỳ (16 môn - 58 TC)
├── test_case_3.json     # Hồ sơ SV K2026 mới vào trường (0 môn đã học)
├── test_cases.py        # Module nạp động dữ liệu từ các file JSON
└── display.py           # Tiện ích căn chỉnh bảng và hiển thị lộ trình
```

#### Định dạng chuẩn của mỗi Test Case JSON:
```json
{
  "case_id": "2",
  "name": "Test Case 2 (Hoàn thành 4 Kỳ: 16 môn - 58 TC)",
  "cohort": 2025,
  "completed_courses": {
    "CSC00004": 1,
    "CSC10012": 1,
    "MTH00009": 1,
    "CSC10121": 1,
    "BAA00004": 2,
    "MTH00058": 2,
    "CSC10004": 2,
    "PHY00005": 2,
    "CSC10003": 3,
    "MTH00005": 3,
    "MTH00008": 3,
    "CSC10009": 3,
    "CSC10014": 4,
    "MTH00006": 4,
    "CSC10008": 4,
    "BAA00005": 4
  }
}
```
*Ghi chú:* Bạn có thể tự do mở các file `.json` này để bổ sung môn đã học hoặc thay đổi niên khóa `cohort` theo ý muốn; hệ thống sẽ tự động cập nhật ngay trong lần chạy tiếp theo mà không cần biên dịch lại code.

---

## 📊 3. Minh Họa Kết Quả Đầu Ra

Khi thực thi `python run_planner.py --case 2`, hệ thống xuất ra lộ trình chi tiết từng kỳ và bảng tổng kết tín chỉ đạt chuẩn tốt nghiệp:

```text
=================================================================================================================================================================
  BẢNG TỔNG HỢP TIẾN ĐỘ TÍCH LŨY TÍN CHỈ THEO TỪNG NHÓM HỌC PHẦN (CTĐT)
=================================================================================================================================================================
STT  Mã nhóm          Tên nhóm học phần                                                         Chỉ tiêu   Đã học  Kế hoạch  Tổng tích lũy  Đánh giá
-----------------------------------------------------------------------------------------------------------------------------------------------------------------
01   DC_LLCT_BB       Lý luận chính trị · bắt buộc                                                 14 TC     3 TC     11 TC          14 TC  ✓ Đạt chuẩn (100%)
02   DC_KHXH_TC       Khoa học xã hội – Kinh tế – Kỹ năng · tự chọn                                 2 TC     2 TC      0 TC           2 TC  ✓ Đạt chuẩn (100%)
03   DC_TOANTIN_BB    Toán – Tin học – Khoa học tự nhiên – Công nghệ – Môi trường · bắt buộc       28 TC    24 TC      4 TC          28 TC  ✓ Đạt chuẩn (100%)
04   DC_TC_TOAN       Toán – Tin học – KHTN · tự chọn toán học                                      4 TC     0 TC      4 TC           4 TC  ✓ Đạt chuẩn (100%)
05   DC_TC_KHTN       Toán – Tin học – KHTN · tự chọn khoa học tự nhiên, môi trường                 8 TC     4 TC      4 TC           8 TC  ✓ Đạt chuẩn (100%)
06   CSN_BB           Kiến thức cơ sở ngành · bắt buộc                                             38 TC    22 TC     16 TC          38 TC  ✓ Đạt chuẩn (100%)
07   CN_BB            Chuyên ngành · bắt buộc                                                      16 TC     0 TC     16 TC          16 TC  ✓ Đạt chuẩn (100%)
08   CN_TC            Chuyên ngành · tự chọn                                                        8 TC     3 TC      8 TC          11 TC  ✓ Đạt chuẩn (+3 TC)
-----------------------------------------------------------------------------------------------------------------------------------------------------------------
     TỔNG CỘNG TOÀN KHÓA                                                                         118 TC    58 TC     63 TC         121 TC  ✓ ĐỦ ĐIỀU KIỆN TỐT NGHIỆP
=================================================================================================================================================================
```

---

## 4. Giấy Phép Và Lưu Ý Dữ Liệu

### 4.1. Giấy phép mã nguồn

Mã nguồn của dự án được phát hành theo giấy phép **GNU General Public License v3.0**. Xem toàn văn điều khoản trong tệp [LICENSE](LICENSE).

Dự án có sử dụng và kế thừa các thành phần mã nguồn mở sau:
- [dtrung98/GPABookmarklet](https://github.com/dtrung98/GPABookmarklet) (GPL-3.0): tham khảo nguyên lý ASP.NET PostBack để trích xuất kết quả học tập từ portal trong [frontend/js/importer.js](frontend/js/importer.js).
- [Three.js](https://threejs.org/) (MIT License): thư viện dựng đồ thị 2D/3D lưu tại [frontend/vendor/three/](frontend/vendor/three/LICENSE).
- [Google OR-Tools](https://developers.google.com/optimization) (Apache-2.0), [NetworkX](https://networkx.org/) và [NumPy](https://numpy.org/) (BSD-3-Clause).

### 4.2. Phạm vi dữ liệu và miễn trừ trách nhiệm

- Giấy phép GPL-3.0 áp dụng cho mã nguồn phần mềm, không áp dụng làm phát sinh bản quyền của nhóm đối với dữ liệu đào tạo gốc của nhà trường.
- Các tệp chương trình đào tạo, danh sách môn học, học phần tương đương và kế hoạch mở lớp trong thư mục [Data/](Data/) được tổng hợp phục vụ mục đích học tập và tham khảo theo tài liệu của Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM.
- Kế hoạch mở môn và quy chế học vụ có thể thay đổi theo từng khóa và từng học kỳ thực tế; người dùng cần kiểm tra lại thông tin chính thức từ nhà trường trước khi đăng ký học phần.

---
*© 2026 Nhóm 3 - Môn Tư duy tính toán (CSC10014) - FIT, HCMUS.*
