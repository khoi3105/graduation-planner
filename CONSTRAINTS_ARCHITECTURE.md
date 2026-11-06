# KIẾN TRÚC MÔ-ĐUN RÀNG BUỘC & HỆ THỐNG ĐIỀU KHIỂN BẰNG MÃ NHỊ PHÂN
## (CONSTRAINTS ARCHITECTURE & BITMASK CONTROLLER)

> **Dự án:** Trợ lý ảo Quy hoạch Lộ trình Tốt nghiệp Cá nhân hóa  
> **Môn học:** Tư duy tính toán (CSC10014) - Nhóm 3  
> **Thư mục làm việc:** `ComputationalThinking_Group3/`  
> **Tài liệu toán học tham chiếu:** `MATHEMATICAL_FORMULATION.md`  

---

## MỤC LỤC
1. [Sơ đồ cấu trúc thư mục & tệp chi tiết](#1-sơ-đồ-cấu-trúc-thư-mục--tệp-chi-tiết)
2. [Ràng buộc - Constraints](#2-ràng-buộc---constraints)
   - [2.1. Bảng chỉ số nhị phân điều khiển 9-Bit Mask](#21-bảng-chỉ-số-nhị-phân-điều-khiển-9-bit-mask)
   - [2.2. Chi tiết 9 ràng buộc toán học trong hệ thống](#22-chi-tiết-9-ràng-buộc-toán-học-trong-hệ-thống)
3. [Hướng dẫn sử dụng - Usage Tutorial](#3-hướng-dẫn-sử-dụng---usage-tutorial)
   - [3.1. Các bộ cấu hình nhị phân dựng sẵn (Bitmask Presets)](#31-các-bộ-cấu-hình-nhị-phân-dựng-sẵn-bitmask-presets)
   - [3.2. Quy tắc điều khiển ràng buộc bằng mã nhị phân](#32-quy-tắc-điều-khiển-ràng-buộc-bằng-mã-nhị-phân)
   - [3.3. Hướng dẫn mở rộng ràng buộc theo mô hình Plugin (`.append()`)](#33-hướng-dẫn-mở-rộng-ràng-buộc-theo-mô-hình-plugin-append)
   - [3.4. Cơ chế truyền dữ liệu động (`**options` & Data Context)](#34-cơ-chế-truyền-dữ-liệu-động-options--data-context)
   - [3.5. Quy trình tự động chẩn đoán nguyên nhân vô nghiệm](#35-quy-trình-tự-động-chẩn-đoán-nguyên-nhân-vô-nghiệm)
   - [3.6. Các quy tắc & luật lệ vận hành hệ thống bắt buộc](#36-các-quy-tắc--luật-lệ-vận-hành-hệ-thống-bắt-buộc)

---

## 1. SƠ ĐỒ CẤU TRÚC THƯ MỤC & TỆP CHI TIẾT

```text
ComputationalThinking_Group3/
│
├── mvp/                                        # [DỮ LIỆU NGUỒN & SCHEMA CHUẨN] (Chỉ đọc - Bất biến)
│   ├── schema.py                               # Định nghĩa dataclass: Course, Group, SolverConfig, SolverOutput
│   ├── convert_data.py                         # Trích xuất dữ liệu JSON thô chuyển thành danh sách List đối tượng
│   ├── ctdt_test_cn_cntt.json                  # Khung chương trình đào tạo 8 nhóm CNTT (chuẩn 118 tín chỉ)
│   ├── ke_hoach_mo_hp.json                     # Lịch mở môn theo kỳ (1, 2, 3) và khóa đào tạo (2023, 2024, 2025, 2026)
│   └── dependencies.json                       # Tập hợp các cạnh quan hệ tiên quyết
│
├── constraints_engine/                         # [GÓI MÔ-ĐUN LÕI: TIỀN XỬ LÝ & BỘ RÀNG BUỘC TOÁN HỌC]
│   ├── __init__.py                             # Giao diện lập trình công khai (Public API Facade)
│   ├── flags.py                                # Định nghĩa cờ ConstraintBit và hàm phân tích cú pháp mã nhị phân
│   ├── preprocessor.py                         # Tiền xử lý: Chuyển đổi dữ liệu sang Siêu đồ thị H = (V, E, W, O, K, P, d)
│   ├── wrapper.py                              # Wrapper trung tâm & Quản lý đăng ký Plugin ConstraintRegistry
│   ├── objective.py                            # Hàm mục tiêu phân tầng 3 lớp (Tiến độ -> Cân bằng -> Phá vỡ đối xứng)
│   ├── solver.py                               # Bộ giải CP-SAT và thuật toán chẩn đoán điểm nghẽn
│   │
│   └── constraints/                            # Thư mục chứa 9 ràng buộc nguyên tử (Atomic Constraints)
│       ├── __init__.py                         # Khởi tạo gói constraints, export toàn bộ các hàm add_*_constraints
│       ├── constraints_uniqueness.py           # Bit 0 (2^0 = 1)   : Môn đã đỗ và xếp duy nhất 1 lần học
│       ├── constraints_offering.py             # Bit 1 (2^1 = 2)   : Khử miền biến theo lịch mở môn (Domain Pruning)
│       ├── constraints_credit_load.py          # Bit 2 (2^2 = 4)   : Giới hạn sàn và trần tín chỉ học kỳ
│       ├── constraints_prerequisites.py        # Bit 3 (2^3 = 8)   : Tiên quyết thời gian trên đồ thị DAG
│       ├── constraints_curriculum.py           # Bit 4 (2^4 = 16)  : Hoàn thành chuẩn đầu ra 8 nhóm CTĐT
│       ├── constraints_mutually_exclusive.py   # Bit 5 (2^5 = 32)  : Nhóm môn thay thế / loại trừ lẫn nhau (SOS1)
│       ├── constraints_milestones.py           # Bit 6 (2^6 = 64)  : Mốc tín chỉ tích lũy tối thiểu (Đồ án / Thực tập)
│       └── constraints_continuity.py           # Bit 7 (2^7 = 128) : Tính liên tục, tránh ngắt quãng học kỳ
│       └── constraints_cohort_schedule.py      # Bit 8 (2^8 = 256) : Lộ trình khóa sinh viên & ghim môn quá khứ
│
├── run_planner.py                              # Tệp kịch bản thực thi mẫu hoàn chỉnh (12 học kỳ toàn khóa)
├── .gitignore                                  # Cấu hình bỏ qua tệp tạm Python (__pycache__, venv, IDE)
└── CONSTRAINTS_ARCHITECTURE.md                 # Tài liệu kiến trúc và hướng dẫn sử dụng này
```

---

## 2. RÀNG BUỘC - CONSTRAINTS

Mục này trình bày toàn bộ các ràng buộc toán học được ánh xạ vào biến quyết định $x_{it} \in \{0, 1\}$ (xếp môn $i$ vào kỳ $t$) và $y_i \in \{0, 1\}$ (môn $i$ được công nhận hoàn thành).

### 2.1. Bảng chỉ số nhị phân điều khiển 9-Bit Mask

$$\text{Bitmask} = \mathbf{b}_8 \, \mathbf{b}_7 \, \mathbf{b}_6 \, \mathbf{b}_5 \, \mathbf{b}_4 \, \mathbf{b}_3 \, \mathbf{b}_2 \, \mathbf{b}_1 \, \mathbf{b}_0$$

| Vị trí Bit | Giá trị Thập phân ($2^k$) | Mã Nhị phân tương ứng | Tên Cờ Định Danh (`ConstraintBit`) | Tên Tệp Hiện Thực (`constraints/`) | Tác động khi BẬT (`1`) | Tác động khi TẮT (`0`) |
| :---: | :---: | :---: | :--- | :--- | :--- | :--- |
| **Bit 0** | $2^0 = 1$ | `000000001` | `PASS_AND_UNIQUENESS` | `constraints_uniqueness.py` | Môn đã đỗ ($P_i=1$) ghim đúng kỳ; môn chưa đỗ xếp tối đa 1 lần | Cho phép xếp lặp lại môn nhiều lần |
| **Bit 1** | $2^1 = 2$ | `000000010` | `OFFERING_SCHEDULE` | `constraints_offering.py` | Chỉ xếp môn vào các kỳ trường có mở lớp theo ma trận $O$ | Xếp tự do ở mọi kỳ (mô phỏng lộ trình lý tưởng) |
| **Bit 2** | $2^2 = 4$ | `000000100` | `CREDIT_LOAD_LIMITS` | `constraints_credit_load.py` | Giới hạn số tín chỉ mỗi kỳ tương lai trong khoảng $[C_{\min}, C_{\max}]$ | Không khống chế số tín chỉ tối thiểu/tối đa mỗi kỳ |
| **Bit 3** | $2^3 = 8$ | `000001000` | `PREREQUISITE_DAG` | `constraints_prerequisites.py` | Phải hoàn thành môn trước $u$ ở kỳ trước kỳ học môn sau $v$ | Bỏ qua thứ tự tiên quyết DAG |
| **Bit 4** | $2^4 = 16$ | `000010000` | `CURRICULUM_REQUIREMENTS` | `constraints_curriculum.py` | Đạt toàn bộ môn bắt buộc và đủ số tín chỉ tự chọn 8 nhóm CTĐT | Bỏ qua yêu cầu chuẩn đầu ra CTĐT |
| **Bit 5** | $2^5 = 32$ | `000100000` | `MUTUALLY_EXCLUSIVE` | `constraints_mutually_exclusive.py` | Nhóm môn thay thế chỉ được chọn tối đa 1 môn (Bộ 3 KHXH) | Được phép học đồng thời các môn trong nhóm thay thế |
| **Bit 6** | $2^6 = 64$ | `001000000` | `CREDIT_MILESTONES` | `constraints_milestones.py` | Khóa luận/Thực tập yêu cầu tích lũy trước $\ge \text{Milestone}$ TC | Cho phép làm khóa luận/thực tập từ đầu khóa |
| **Bit 7** | $2^7 = 128$ | `010000000` | `CONTIGUOUS_STUDY` | `constraints_continuity.py` | Lộ trình diễn ra liên tục, sau kỳ tốt nghiệp không xếp môn | Cho phép học ngắt quãng (nghỉ học giữa chừng) |
| **Bit 8** | $2^8 = 256$ | `100000000` | `COHORT_SCHEDULE` | `constraints_cohort_schedule.py` | Phân định ranh giới quá khứ/tương lai, không xếp môn chưa học vào quá khứ | Cho phép xếp môn tùy tiện giữa các kỳ quá khứ và tương lai |

---

### 2.2. Chi tiết 9 ràng buộc toán học trong hệ thống

#### Ràng buộc 1: Trạng thái môn học & Tính duy nhất (`constraints_uniqueness.py`)
- **Bản chất:** Tuyến tính hóa trạng thái môn học và ghim môn đã học vào kỳ quá khứ:
  - Nếu sinh viên đã đỗ môn học trong quá khứ ($P_i = 1$) ở học kỳ $t_{\text{past}}$: $y_i = 1$, $x_{i, t_{\text{past}}} = 1$, và $x_{it} = 0 \quad \forall t \neq t_{\text{past}}$.
  - Nếu môn chưa hoàn thành ($P_i = 0$): $y_i = \sum_{t=0}^{N_s - 1} x_{it}$ và $\sum_{t=0}^{N_s - 1} x_{it} \le 1$.
- **Ý nghĩa:** Bảo lưu kết quả quá khứ trên bảng lộ trình 12 học kỳ, đồng thời đảm bảo mỗi môn mới chỉ xuất hiện tối đa một lần trong tương lai.

#### Ràng buộc 2: Lịch mở môn khả dụng (`constraints_offering.py`)
- **Bản chất:** Khử miền giá trị (Domain Pruning) trên các biến tương lai ($P_i = 0$):
  $$x_{it} \le O_{it} \quad \forall i \in \mathcal{V} \text{ (chưa học)}, \forall t \in \{0, \dots, N_s - 1\}$$
- **Ý nghĩa:** Loại trừ hàng ngàn nhánh tìm kiếm không khả thi theo lịch mở của nhà trường.

#### Ràng buộc 3: Giới hạn tải lượng tín chỉ học kỳ (`constraints_credit_load.py`)
- **Bản chất:** Giới hạn tải lượng tín chỉ cho các học kỳ tương lai ($t \ge t_{\text{current}}$):
  $$C_{\min} \cdot \text{is\_active}_t \le \sum_{i=0}^{N_c - 1} W_i \cdot x_{it} \le C_{\max} \cdot \text{is\_active}_t$$
- **Ý nghĩa:** Kỳ quá khứ ghi nhận chính xác tải thực tế của sinh viên, kỳ tương lai tuân thủ nghiêm ngặt khung tín chỉ nhà trường quy định.

#### Ràng buộc 4: Quan hệ tiên quyết theo thời gian DAG (`constraints_prerequisites.py`)
- **Bản chất:** Ràng buộc nhân quả theo thứ tự thời gian tuyến tính:
  - Điều kiện công nhận hoàn thành: $y_u \ge y_v$.
  - Điều kiện xếp lịch học kỳ: $x_{vt} \le \sum_{k=0}^{t-1} x_{uk} \quad \forall t$.
- **Ý nghĩa:** Môn tiên quyết $u$ bắt buộc phải được học và hoàn thành ở các kỳ trước đó thì mới đủ điều kiện đăng ký môn học sau $v$.

#### Ràng buộc 5: Chuẩn đầu ra và Khung 8 nhóm CTĐT (`constraints_curriculum.py`)
- **Bản chất:** Ràng buộc bao phủ toàn diện chương trình đào tạo:
  - Môn bắt buộc: $y_i \ge M_{gi}^{\text{must}} \quad \forall i \in \mathcal{V}$.
  - Tín chỉ tự chọn theo từng nhóm: $\sum_{i=0}^{N_c - 1} W_i \cdot E_{gi}^{\text{opt}} \cdot y_i \ge REQ_g \quad \forall g \in \{0, \dots, N_g - 1\}$.
- **Ý nghĩa:** Đảm bảo toàn khóa tích lũy đủ 118 tín chỉ phân bổ chuẩn xác qua 8 nhóm học phần.

#### Ràng buộc 6: Cụm môn thay thế loại trừ lẫn nhau (`constraints_mutually_exclusive.py`)
- **Bản chất:** Ràng buộc tập hợp có thứ tự đặc biệt loại 1 (SOS1):
  $$\sum_{i \in \mathcal{S}_{\text{alt}}} y_i \le 1$$
- **Ý nghĩa:** Áp dụng cho các cụm môn tương đương hoặc nhóm môn đại cương xã hội (Bộ ba KHXH chỉ chọn duy nhất 1 môn).

#### Ràng buộc 7: Mốc tín chỉ tích lũy tối thiểu (`constraints_milestones.py`)
- **Bản chất:** Kích hoạt có điều kiện:
  $$\left( \sum_{i=0}^{N_c - 1} \sum_{k=0}^{t-1} W_i \cdot x_{ik} \ge \text{Milestone} \right) \quad \text{chỉ khi } x_{vt} = 1$$
- **Ý nghĩa:** Khóa luận tốt nghiệp hoặc Thực tập doanh nghiệp chỉ được phép đăng ký khi sinh viên đã tích lũy đủ số tín chỉ quy định trước kỳ đăng ký đó.

#### Ràng buộc 8: Tính liên tục của lộ trình học tập (`constraints_continuity.py`)
- **Bản chất:** Bất đẳng thức đơn điệu trên biến trạng thái học kỳ:
  $$\text{is\_active}_t \le \text{is\_active}_{t-1} \quad \forall t \in \{1, \dots, N_s - 1\}$$
- **Ý nghĩa:** Tránh học ngắt quãng, cho phép sau kỳ tốt nghiệp thì các kỳ còn lại có tải trọng bằng 0 tín chỉ.

#### Ràng buộc 9: Lộ trình khóa đào tạo & Ghim môn quá khứ (`constraints_cohort_schedule.py`)
- **Bản chất:** Phân định ranh giới quá khứ ($t < t_{\text{current}}$) và tương lai ($t \ge t_{\text{current}}$):
  $$x_{j, t} = 0 \quad \forall j \text{ chưa học } (P_j = 0), \forall t < t_{\text{current}}$$
- **Ý nghĩa:** Sinh viên khóa nào (K2023, K2024, K2025, K2026) sẽ có mốc thời gian xuất phát tương ứng, không bị tình trạng xếp môn chưa học lùi về quá khứ, xuất bản toàn cảnh lộ trình 12 học kỳ.

---

## 3. HƯỚNG DẪN SỬ DỤNG - USAGE TUTORIAL

### 3.1. Các bộ cấu hình nhị phân dựng sẵn (Bitmask Presets)

| Tên Bộ Preset | Mã Nhị Phân | Giá trị Số | Mục đích sử dụng |
| :--- | :---: | :---: | :--- |
| **ALL_STRICT_WITH_COHORT** | `111111111` | `511` | **Chế độ sản xuất toàn diện (Khuyến nghị):** Kích hoạt trọn vẹn cả 9 ràng buộc bao gồm khóa đào tạo và ghim môn quá khứ. |
| **ALL_STRICT** | `011111111` | `255` | **Chế độ 8 luật cơ bản:** Kích hoạt 8 luật chuẩn không có ràng buộc mốc khóa đào tạo. |
| **WITHOUT_OFFERING** | `111111101` | `509` | **Chẩn đoán Lịch mở:** Tắt Bit 1 để kiểm tra nếu trường mở đủ môn thì bài toán có giải được hay không. |
| **WITHOUT_CREDIT_LOAD** | `111111011` | `507` | **Chẩn đoán Trần/Sàn tín chỉ:** Tắt Bit 2 để phân tích nghẽn tải tín chỉ. |
| **WITHOUT_PREREQUISITES**| `111110111` | `503` | **Chẩn đoán Nút thắt DAG:** Tắt Bit 3 để kiểm tra chuỗi găng tiên quyết. |
| **WITHOUT_CURRICULUM**   | `111101111` | `495` | **Chẩn đoán Chỉ tiêu CTĐT:** Tắt Bit 4 để kiểm tra nhóm tự chọn có bị thiếu môn mở hay không. |

---

### 3.2. Quy tắc điều khiển ràng buộc bằng mã nhị phân

Bộ giải chấp nhận 3 định dạng truyền mặt nạ ràng buộc hoàn toàn tương đương:
1. **Dạng chuỗi nhị phân (String):** Chuỗi ký tự `'0'` và `'1'` (ví dụ `'111111111'`, `'11111111'`).
2. **Dạng số nguyên (Integer):** Giá trị thập phân của byte điều khiển (ví dụ `511`, `255`).
3. **Dạng Enum `ConstraintBit`:** Cờ định danh chuẩn (ví dụ `ConstraintBit.ALL_STRICT_WITH_COHORT`).

---

### 3.3. Hướng dẫn mở rộng ràng buộc theo mô hình Plugin (`.append()`)

Hệ thống được thiết kế theo kiến trúc cắm/rút hoàn toàn độc lập thông qua đối tượng `REGISTRY`:
1. Mọi ràng buộc tuân thủ đúng chữ ký 4 tham số: `func(model, x, y, data: Dict[str, Any])`.
2. Để thêm một ràng buộc mới, chỉ cần gọi: `REGISTRY.append(func, name="TÊN_RÀNG_BUỘC")`. Hệ thống tự động cấp phát bit nhị phân tiếp theo ($2^9 = 512, 2^{10} = 1024, ...$).
3. Nếu không bật bit của luật mới trong mask, luật mới mặc định TẮT 100%.

---

### 3.4. Cơ chế truyền dữ liệu động (`**options` & Data Context)

- Mọi tham số mở rộng như `cohort=2025`, `completed_courses={...}` đều được truyền tự do qua `solve_academic_plan(**options)`.
- Dữ liệu tự động gom vào từ điển `data: Dict[str, Any]`.
- Mọi ràng buộc truy xuất an toàn qua `data.get("key", default)`.

---

### 3.5. Quy trình tự động chẩn đoán nguyên nhân vô nghiệm

Khi hệ thống trả về `INFEASIBLE`:
1. Gọi hàm `diagnose_infeasibility()` từ gói `constraints_engine`.
2. Hệ thống lần lượt quét các mặt nạ suy biến để xác định chính xác luật nào gây nghẽn bài toán.

---

### 3.6. Các quy tắc & luật lệ vận hành hệ thống bắt buộc

1. **Bất biến dữ liệu gốc (`mvp/`):** Tuyệt đối không chỉnh sửa các tệp dữ liệu thô và schema trong `mvp/`.
2. **Quy ước chu kỳ 3 học kỳ/năm:** Ánh xạ thời gian: $\text{term\_type} = (t \pmod 3) + 1$.
3. **Quy tắc khử trùng lặp CTĐT (De-duplication Contract):** Ưu tiên gán cố định môn `CN_BB` theo `group.id`, đảm bảo chuẩn xác tổng chỉ tiêu 118 tín chỉ tốt nghiệp.
4. **Trục đường ống thực thi chuẩn 6 bước:**
   $$\text{Dữ liệu thô } (mvp) \to \text{Tiền xử lý Siêu đồ thị } (\mathcal{H}) \to \text{Khởi tạo biến } (x, y) \to \text{Wrapper Bitmask} \to \text{Hàm mục tiêu 3 tầng} \to \text{CP-SAT Solver}$$

---
*Tài liệu kiến trúc nội bộ phục vụ đồ án Tư duy tính toán (CSC10014) - Nhóm 3.*
