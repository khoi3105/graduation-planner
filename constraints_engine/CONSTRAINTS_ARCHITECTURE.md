<div align="center" style="margin-bottom: 25px;">
  <h1 style="border-bottom: none; color: #00aaff; font-size: 1.8rem; font-weight: 800; margin-bottom: 8px;">
    CONSTRAINTS ARCHITECTURE & BITMASK CONTROLLER
  </h1>
  <p style="margin: 4px 0 12px 0;">
    <img src="https://img.shields.io/badge/Engine-CP--SAT%20Solver-0052CC?style=flat-square" alt="Solver">
    <img src="https://img.shields.io/badge/Architecture-8--Bitmask-008080?style=flat-square" alt="Bitmask">
    <img src="https://img.shields.io/badge/Project-FIT%20HCMUS-orange?style=flat-square" alt="HCMUS">
  </p>
  <hr style="height: 2px; background-color: #e2e8f0; border: none; margin-top: 15px;">
</div>

<h2 style="color: #00aaff; border-left: 4px solid #3b82f6; padding-left: 10px; margin-top: 30px; border-bottom: none;">
  1. SƠ ĐỒ CẤU TRÚC THƯ MỤC & TỆP CHI TIẾT
</h2>

```text
ComputationalThinking_Group3/
│
├── mvp/                                        # [DỮ LIỆU NGUỒN & SCHEMA CHUẨN] (Chỉ đọc - Bất biến)
│   ├── schema.py                               # Định nghĩa dataclass: Course, Group, SolverConfig, SolverOutput
│   ├── convert_data.py                         # Trích xuất dữ liệu JSON thô chuyển thành danh sách List đối tượng
│   ├── ctdt_test_cn_cntt.json                  # Khung chương trình đào tạo 8 nhóm CNTT (chuẩn 118 tín chỉ)
│   ├── ke_hoach_mo_hp.json                     # Lịch mở môn theo kỳ (1, 2, 3) và khóa đào tạo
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
│   └── constraints/                            # Thư mục chứa 8 ràng buộc nguyên tử (Atomic Constraints)
│       ├── __init__.py                         # Khởi tạo gói constraints, export toàn bộ các hàm add_*_constraints
│       ├── constraints_uniqueness.py           # Bit 0 (2^0 = 1)   : Môn đã đỗ và xếp duy nhất 1 lần học
│       ├── constraints_offering.py             # Bit 1 (2^1 = 2)   : Khử miền biến theo lịch mở môn (Domain Pruning)
│       ├── constraints_credit_load.py          # Bit 2 (2^2 = 4)   : Giới hạn sàn và trần tín chỉ học kỳ
│       ├── constraints_prerequisites.py        # Bit 3 (2^3 = 8)   : Tiên quyết thời gian trên đồ thị DAG
│       ├── constraints_curriculum.py           # Bit 4 (2^4 = 16)  : Hoàn thành chuẩn đầu ra 8 nhóm CTĐT
│       ├── constraints_mutually_exclusive.py   # Bit 5 (2^5 = 32)  : Nhóm môn thay thế / loại trừ lẫn nhau (SOS1)
│       ├── constraints_milestones.py           # Bit 6 (2^6 = 64)  : Mốc tín chỉ tích lũy tối thiểu (Đồ án / Thực tập)
│       └── constraints_continuity.py           # Bit 7 (2^7 = 128) : Tính liên tục, tránh ngắt quãng học kỳ
│
├── run_planner.py                              # Tệp kịch bản thực thi mẫu hoàn chỉnh
├── .gitignore                                  # Cấu hình bỏ qua tệp tạm Python (__pycache__, venv, IDE)
└── CONSTRAINTS_ARCHITECTURE.md                 # Tài liệu kiến trúc và hướng dẫn sử dụng này
```

---
<h2 style="color: #00aaff; border-left: 4px solid #3b82f6; padding-left: 10px; margin-top: 30px; border-bottom: none;">
  2. RÀNG BUỘC - CONSTRAINTS
</h2>

Mục này trình bày toàn bộ các ràng buộc toán học được ánh xạ vào biến quyết định $x_{it} \in \{0, 1\}$ (xếp môn $i$ vào kỳ $t$) và $y_i \in \{0, 1\}$ (môn $i$ được công nhận hoàn thành).

### 2.1. Bảng chỉ số nhị phân điều khiển 8-Bit Mask

$$\text{Bitmask} = \mathbf{b}_7 \, \mathbf{b}_6 \, \mathbf{b}_5 \, \mathbf{b}_4 \, \mathbf{b}_3 \, \mathbf{b}_2 \, \mathbf{b}_1 \, \mathbf{b}_0$$

| Vị trí Bit | Giá trị Thập phân ($2^k$) | Mã Nhị phân tương ứng | Tên Cờ Định Danh (`ConstraintBit`) | Tên Tệp Hiện Thực (`constraints/`) | Tác động khi BẬT (`1`) | Tác động khi TẮT (`0`) |
| :---: | :---: | :---: | :--- | :--- | :--- | :--- |
| **Bit 0** | $2^0 = 1$ | `00000001` | `PASS_AND_UNIQUENESS` | `constraints_uniqueness.py` | Môn đã đỗ ($P_i=1$) không xếp lại; môn chưa đỗ xếp tối đa 1 lần | Cho phép xếp lặp lại môn nhiều lần |
| **Bit 1** | $2^1 = 2$ | `00000010` | `OFFERING_SCHEDULE` | `constraints_offering.py` | Chỉ xếp môn vào các kỳ trường có mở lớp theo ma trận $O$ | Xếp tự do ở mọi kỳ (mô phỏng lộ trình lý tưởng) |
| **Bit 2** | $2^2 = 4$ | `00000100` | `CREDIT_LOAD_LIMITS` | `constraints_credit_load.py` | Giới hạn số tín chỉ mỗi kỳ trong khoảng $[C_{\min}, C_{\max}]$ | Không khống chế số tín chỉ tối thiểu/tối đa mỗi kỳ |
| **Bit 3** | $2^3 = 8$ | `00001000` | `PREREQUISITE_DAG` | `constraints_prerequisites.py` | Phải hoàn thành môn trước $u$ ở kỳ trước kỳ học môn sau $v$ | Bỏ qua thứ tự tiên quyết DAG |
| **Bit 4** | $2^4 = 16$ | `00010000` | `CURRICULUM_REQUIREMENTS` | `constraints_curriculum.py` | Đạt toàn bộ môn bắt buộc và đủ số tín chỉ tự chọn 8 nhóm CTĐT | Bỏ qua yêu cầu chuẩn đầu ra CTĐT |
| **Bit 5** | $2^5 = 32$ | `00100000` | `MUTUALLY_EXCLUSIVE` | `constraints_mutually_exclusive.py` | Nhóm môn thay thế chỉ được chọn tối đa 1 môn (Bộ 3 KHXH) | Được phép học đồng thời các môn trong nhóm thay thế |
| **Bit 6** | $2^6 = 64$ | `01000000` | `CREDIT_MILESTONES` | `constraints_milestones.py` | Khóa luận/Thực tập yêu cầu tích lũy trước $\ge \text{Milestone}$ TC | Cho phép làm khóa luận/thực tập từ đầu khóa |
| **Bit 7** | $2^7 = 128$ | `10000000` | `CONTIGUOUS_STUDY` | `constraints_continuity.py` | Lộ trình diễn ra liên tục, sau kỳ tốt nghiệp không xếp môn | Cho phép học ngắt quãng (nghỉ học giữa chừng) |

---

### 2.2. Chi tiết 8 ràng buộc toán học trong hệ thống

#### Ràng buộc 1: Trạng thái môn học & Tính duy nhất (`constraints_uniqueness.py`)
- **Bản chất:** Tuyến tính hóa trạng thái môn học thành hai tập hợp rời nhau:
  - Nếu sinh viên đã đỗ môn học trong quá khứ ($P_i = 1$): $y_i = 1$ và $x_{it} = 0 \quad \forall t \in \{0, \dots, N_s - 1\}$.
  - Nếu môn chưa hoàn thành ($P_i = 0$): $y_i = \sum_{t=0}^{N_s - 1} x_{it}$ và $\sum_{t=0}^{N_s - 1} x_{it} \le 1$.
- **Ý nghĩa:** Tránh lãng phí tài nguyên bằng cách không xếp lại môn đã có điểm đỗ, đồng thời đảm bảo mỗi môn mới chỉ xuất hiện tối đa một lần trong toàn bộ lộ trình tương lai.

#### Ràng buộc 2: Lịch mở môn khả dụng (`constraints_offering.py`)
- **Bản chất:** Khử miền giá trị (Domain Pruning) trực tiếp trên biến nhị phân:
  $$x_{it} \le O_{it} \quad \forall i \in \mathcal{V}, \forall t \in \{0, \dots, N_s - 1\}$$
- **Ý nghĩa:** Nếu ở học kỳ $t$ nhà trường không mở học phần $i$ ($O_{it} = 0$), solver lập tức ép $x_{it} = 0$, giúp loại bỏ hàng ngàn nhánh tìm kiếm không khả thi.

#### Ràng buộc 3: Giới hạn tải lượng tín chỉ học kỳ (`constraints_credit_load.py`)
- **Bản chất:** Tích vô hướng có chặn kết hợp biến trạng thái học kỳ hoạt động ($\text{is\_active}_t \in \{0, 1\}$):
  $$C_{\min} \cdot \text{is\_active}_t \le \sum_{i=0}^{N_c - 1} W_i \cdot x_{it} \le C_{\max} \cdot \text{is\_active}_t$$
- **Ý nghĩa:** Đảm bảo tải lượng mỗi kỳ không được vượt quá sức chứa tối đa ($C_{\max}$) và không được dưới sàn tối thiểu ($C_{\min}$) theo quy chế tín chỉ của nhà trường.

#### Ràng buộc 4: Quan hệ tiên quyết theo thời gian DAG (`constraints_prerequisites.py`)
- **Bản chất:** Ràng buộc nhân quả theo thứ tự thời gian tuyến tính:
  - Điều kiện công nhận hoàn thành: $y_u \ge y_v$.
  - Điều kiện xếp lịch học kỳ: $x_{vt} \le \sum_{k=0}^{t-1} x_{uk} \quad \forall t$ (với kỳ đầu tiên $t=0$: $x_{v0} = 0$).
- **Ý nghĩa:** Môn tiên quyết $u$ bắt buộc phải được học và hoàn thành ở các kỳ trước đó thì mới đủ điều kiện đăng ký môn học sau $v$.

#### Ràng buộc 5: Chuẩn đầu ra và Khung 8 nhóm CTĐT (`constraints_curriculum.py`)
- **Bản chất:** Ràng buộc bao phủ toàn diện chương trình đào tạo:
  - Môn bắt buộc: $y_i \ge M_{gi}^{\text{must}} \quad \forall i \in \mathcal{V}$.
  - Tín chỉ tự chọn theo từng nhóm: $\sum_{i=0}^{N_c - 1} W_i \cdot E_{gi}^{\text{opt}} \cdot y_i \ge REQ_g \quad \forall g \in \{0, \dots, N_g - 1\}$.
- **Ý nghĩa:** Đảm bảo lộ trình tốt nghiệp tích lũy đầy đủ 118 tín chỉ phân bổ chuẩn xác qua 8 nhóm học phần.

#### Ràng buộc 6: Cụm môn thay thế loại trừ lẫn nhau (`constraints_mutually_exclusive.py`)
- **Bản chất:** Ràng buộc tập hợp có thứ tự đặc biệt loại 1 (SOS1):
  $$\sum_{i \in \mathcal{S}_{\text{alt}}} y_i \le 1$$
- **Ý nghĩa:** Áp dụng cho các cụm môn tương đương hoặc nhóm môn đại cương xã hội (ví dụ: Bộ ba Tâm lý học đại cương, Xã hội học đại cương, Kinh tế học đại cương chỉ chọn duy nhất 1 môn).

#### Ràng buộc 7: Mốc tín chỉ tích lũy tối thiểu (`constraints_milestones.py`)
- **Bản chất:** Kích hoạt có điều kiện bằng kỹ thuật Big-M / `OnlyEnforceIf`:
  $$\left( \text{passed\_credits} + \sum_{i=0}^{N_c - 1} \sum_{k=0}^{t-1} W_i \cdot x_{ik} \ge \text{Milestone} \right) \quad \text{chỉ khi } x_{vt} = 1$$
- **Ý nghĩa:** Khóa luận tốt nghiệp hoặc Thực tập doanh nghiệp chỉ được phép đăng ký khi sinh viên đã tích lũy đủ số tín chỉ quy định trước kỳ đăng ký đó.

#### Ràng buộc 8: Tính liên tục của lộ trình học tập (`constraints_continuity.py`)
- **Bản chất:** Bất đẳng thức đơn điệu trên biến trạng thái học kỳ:
  $$\text{is\_active}_t \le \text{is\_active}_{t-1} \quad \forall t \in \{1, \dots, N_s - 1\}$$
- **Ý nghĩa:** Loại trừ hiện tượng ngắt quãng lộ trình (học một kỳ rồi bỏ trống một kỳ), đồng thời cho phép sau kỳ tốt nghiệp thì các kỳ còn lại có tải trọng bằng 0 tín chỉ.

---

<h2 style="color: #00aaff; border-left: 4px solid #3b82f6; padding-left: 10px; margin-top: 30px; border-bottom: none;">
  3. HƯỚNG DẪN SỬ DỤNG - USAGE TUTORIAL
</h2>

Mục này hướng dẫn chi tiết cách tương tác, cấu hình, mở rộng và vận hành gói `constraints_engine`.

### 3.1. Các bộ cấu hình nhị phân dựng sẵn (Bitmask Presets)

Hệ thống cung cấp sẵn các bộ mặt nạ nhị phân phục vụ chạy sản xuất và chẩn đoán:

| Tên Bộ Preset | Mã Nhị Phân | Giá trị Số | Mục đích sử dụng |
| :--- | :---: | :---: | :--- |
| **ALL_STRICT** | `11111111` | `255` | **Chế độ sản xuất (Production):** Bật toàn bộ 8 ràng buộc nghiêm ngặt, tạo ra lộ trình chuẩn chỉnh để sinh viên tốt nghiệp. |
| **WITHOUT_OFFERING** | `11111101` | `253` | **Chẩn đoán Lịch mở:** Tắt Bit 1 để kiểm tra nếu trường mở đủ môn thì bài toán có giải được hay không. |
| **WITHOUT_CREDIT_LOAD** | `11111011` | `251` | **Chẩn đoán Trần/Sàn tín chỉ:** Tắt Bit 2 để xác định xem có phải trần tín chỉ $C_{\max}$ quá chật gây kẹt lịch hay không. |
| **WITHOUT_PREREQUISITES**| `11110111` | `247` | **Chẩn đoán Nút thắt DAG:** Tắt Bit 3 để kiểm tra chuỗi găng tiên quyết có làm vượt quá số kỳ tối đa hay không. |
| **WITHOUT_CURRICULUM**   | `11101111` | `239` | **Chẩn đoán Chỉ tiêu CTĐT:** Tắt Bit 4 để kiểm tra nhóm tự chọn có bị thiếu môn mở hay không. |
| **RELAXED_ACADEMIC**     | `00111111` | `63`  | **Chế độ nới lỏng:** Bỏ qua điều kiện mốc khóa luận và tính liên tục kỳ học. |
| **SANDBOX_IDEAL**        | `00111101` | `61`  | **Mô phỏng lộ trình lý tưởng:** Tìm cận dưới số kỳ tốt nghiệp tối thiểu về mặt lý thuyết. |

---

### 3.2. Quy tắc điều khiển ràng buộc bằng mã nhị phân

Bộ giải chấp nhận 3 định dạng truyền mặt nạ ràng buộc hoàn toàn tương đương:
1. **Dạng chuỗi nhị phân (String):** Chuỗi ký tự `'0'` và `'1'` (ví dụ `'11111111'`, `'11111101'`).
2. **Dạng số nguyên (Integer):** Giá trị thập phân của byte điều khiển (ví dụ `255`, `253`).
3. **Dạng Enum `ConstraintBit`:** Cờ định danh chuẩn (ví dụ `ConstraintBit.ALL_STRICT`).

**Quy tắc kích hoạt:**
- Mỗi vị trí bit mang giá trị `1`: Ràng buộc tương ứng được khởi tạo và bổ sung vào mô hình CP-SAT.
- Mỗi vị trí bit mang giá trị `0` (hoặc không truyền): Ràng buộc tương ứng **mặc định TẮT hoàn toàn**, solver hoàn toàn bỏ qua luật đó.

---

### 3.3. Hướng dẫn mở rộng ràng buộc theo mô hình Plugin (`.append()`)

Hệ thống được thiết kế theo kiến trúc cắm/rút hoàn toàn độc lập thông qua đối tượng `REGISTRY`:

1. **Chuẩn hóa chữ ký hàm:** Mọi ràng buộc mới phải tuân thủ đúng chữ ký 4 tham số: `func(model, x, y, data: Dict[str, Any])`.
2. **Cơ chế Inject bằng `.append()`:**
   - Để thêm một ràng buộc mới, chỉ cần gọi: `REGISTRY.append(func, name="TÊN_RÀNG_BUỘC")`.
   - Hệ thống tự động cấp phát bit nhị phân tiếp theo theo lũy thừa của 2 ($2^8 = 256$, $2^9 = 512$,...).
3. **Nguyên tắc cô lập:**
   - Khi chưa bật bit của luật mới (ví dụ vẫn dùng mask 8-bit `'11111111'`), luật mới mặc định TẮT 100%.
   - Không cần sửa đổi chữ ký hàm của `solver.py`, `preprocessor.py` hay `objective.py`.

---

### 3.4. Cơ chế truyền dữ liệu động (`**options` & Data Context)

Để tránh hiện tượng sửa đổi dây chuyền giữa các tệp khi thêm/bớt dữ liệu:
- Tất cả các hàm trung gian đều tiếp nhận tham số tùy biến mở rộng qua biến từ điển `**options`.
- Mọi dữ liệu phụ trợ được gom chung vào một cấu trúc dữ liệu duy nhất là `data: Dict[str, Any]`.
- Bất kỳ ràng buộc nào cần dữ liệu chỉ cần truy xuất qua phương thức an toàn: `data.get("tên_biến", giá_trị_mặc_định)`.
- Khi loại bỏ một loại dữ liệu: Chỉ cần không truyền biến đó nữa, hệ thống tự động bỏ qua an toàn mà không phát sinh lỗi biên dịch hay chạy sai.

---

### 3.5. Quy trình tự động chẩn đoán nguyên nhân vô nghiệm

Khi hệ thống trả về kết quả không tìm thấy lộ trình khả thi (`status == "INFEASIBLE"`):
1. **Kích hoạt hàm chẩn đoán:** Gọi hàm `diagnose_infeasibility()` từ gói `constraints_engine`.
2. **Cơ chế quét mặt nạ suy biến:** Hàm tự động chạy thử nghiệm lần lượt các mặt nạ nhị phân tắt từng nhóm ràng buộc:
   - Thử nghiệm tắt Lịch mở (`WITHOUT_OFFERING`).
   - Thử nghiệm tắt Tải tín chỉ (`WITHOUT_CREDIT_LOAD`).
   - Thử nghiệm tắt Tiên quyết (`WITHOUT_PREREQUISITES`).
   - Thử nghiệm tắt Chỉ tiêu CTĐT (`WITHOUT_CURRICULUM`).
3. **Kết luận nguyên nhân:** Xác định chính xác ràng buộc nào khi tắt đi làm cho bài toán có nghiệm trở lại, từ đó xuất báo cáo trực quan khuyến nghị hướng khắc phục cho sinh viên hoặc quản trị viên đào tạo.

---

### 3.6. Các quy tắc & luật lệ vận hành hệ thống bắt buộc

1. **Bất biến dữ liệu gốc (`mvp/`):** Tuyệt đối không can thiệp, chỉnh sửa hay ghi đè vào các tệp dữ liệu thô và schema trong thư mục `mvp/`. Dữ liệu chỉ được đọc vào bộ nhớ tạm.
2. **Quy ước chu kỳ 3 học kỳ/năm:** Ánh xạ thời gian học tập tuân theo quy tắc: $\text{term\_type} = (t \pmod 3) + 1$ (Học kỳ 1, Học kỳ 2, Học kỳ 3/Hè).
3. **Quy tắc khử trùng lặp CTĐT (De-duplication Contract):** Các môn học thuộc nhóm Bắt buộc Chuyên ngành (`CN_BB`) khi xuất hiện lại ở Tự chọn Chuyên ngành (`CN_TC`) phải được ưu tiên gán cố định cho nhóm bắt buộc dựa theo `group.id`, đảm bảo chuẩn xác tổng chỉ tiêu 118 tín chỉ tốt nghiệp.
4. **Trục đường ống thực thi chuẩn 6 bước:**
   $$\text{Dữ liệu thô } (mvp) \to \text{Tiền xử lý Siêu đồ thị } (\mathcal{H}) \to \text{Khởi tạo biến } (x, y) \to \text{Wrapper Bitmask} \to \text{Hàm mục tiêu 3 tầng} \to \text{CP-SAT Solver}$$

---
*Tài liệu kiến trúc nội bộ phục vụ đồ án Tư duy tính toán - Nhóm 3.*