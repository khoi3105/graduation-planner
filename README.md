<div align="center">

# 🎓 HCMUS Course Planner (RCPSP-SMTW)

**Hệ thống Quy hoạch Lộ trình Tốt nghiệp Cá nhân hóa bằng Google OR-Tools CP-SAT**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![OR-Tools](https://img.shields.io/badge/Solver-OR--Tools%20CP--SAT-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![Three.js](https://img.shields.io/badge/Graph-Three.js-000000?style=for-the-badge&logo=threedotjs&logoColor=white)](https://threejs.org/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue?style=for-the-badge)](LICENSE)
[![Web App (Railway)](https://img.shields.io/badge/Web%20App-Railway-0B0D0E?style=for-the-badge&logo=railway&logoColor=white)](https://graduation-planner.up.railway.app/)
[![Web App (Render)](https://img.shields.io/badge/Web%20App-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)](https://graduation-planner.onrender.com/)

*Đồ án môn học **CSC10014 – Tư duy tính toán (Computational Thinking)** · Nhóm 3 · Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM*

</div>

---

## 📖 Introduction

Việc lập kế hoạch học tập toàn khóa cho sinh viên đại học theo hệ thống tín chỉ thường gặp nhiều trở ngại: mạng lưới môn tiên quyết phức tạp, lịch mở môn thay đổi theo từng khóa và học kỳ, quy định sàn/trần tín chỉ, nhóm học phần thay thế tương đương, cũng như nguy cơ trễ tiến độ khi rớt môn.

**HCMUS Course Planner** mô hình hóa bài toán lập lộ trình học tập cá nhân hóa thành bài toán tối ưu tổ hợp **RCPSP-SMTW** (*Resource-Constrained Project Scheduling Problem with Selection Modulo Time Windows*) và giải bằng bộ giải **Google OR-Tools CP-SAT**. Hệ thống giúp sinh viên:

- Tự động xây dựng lộ trình học tập tối ưu toàn khóa dựa trên lịch sử điểm đã học, khóa tuyển sinh và chuyên ngành.
- Đảm bảo tuân thủ khung Chương trình Đào tạo (CTĐT), đồ thị tiên quyết (DAG), chu kỳ mở lớp và giới hạn tín chỉ mỗi kỳ.
- Phát hiện sớm xung đột và tự động kích hoạt cơ chế cứu nguy (**Fallback Relaxation**) để đề xuất phương án khả thi khi sinh viên rơi vào thế bế tắc tiến độ.

---

## ✨ Features

- **Quy hoạch lộ trình tối ưu theo CTĐT:** Hỗ trợ 9 chuyên ngành thuộc Khoa CNTT (CNTT, KTPM, KHMT, ATTT, HTTT, KHDL, CNGT, MMT & VT, TGMT) cho các khóa K2023–K2026.
- **Tương tác trực tiếp (Ghim & Loại trừ môn):** Cho phép sinh viên ghim môn vào học kỳ mong muốn hoặc loại trừ môn tự chọn, bộ giải sẽ tự động tính lại toàn bộ lộ trình theo thời gian thực.
- **Đồ thị tiên quyết tương tác 2D/3D:** Trực quan hóa mạng lưới quan hệ tiên quyết (DAG), làm nổi bật đường găng (*Critical Path*) và cho phép thao tác ghim/loại trừ ngay trên đồ thị bằng Three.js.
- **Nhập bảng điểm một chạm & Xuất kế hoạch:** Hỗ trợ trích xuất tự động điểm từ Portal HCMUS qua Bookmarklet, nhập file `.csv` / `.json`, và xuất lộ trình ra file `.json` hoặc in/lưu PDF.
- **Tùy biến tham số giải & Đa giao diện:** Cung cấp các preset cấu hình nhanh (*Default*, *Balanced*, *Light Load*), thanh trượt tinh chỉnh hàm mục tiêu, song ngữ Việt/Anh và 3 chế độ giao diện (*Bauhaus*, *Regular*, *Simple*).
- **Kiểm tra sớm & Tự động giải cứu (Fast Pre-check & Fallback Relaxation):** Chặn lỗi nghiệp vụ tức thì trước khi gọi solver và tự động nới lỏng ràng buộc theo thứ tự ưu tiên nếu bài toán vô nghiệm.

> 📌 Chi tiết kiến trúc toán học và hệ thống ràng buộc **9-Bitmask Controller** được trình bày đầy đủ tại [`constraints_engine/CONSTRAINTS_ARCHITECTURE.md`](constraints_engine/CONSTRAINTS_ARCHITECTURE.md).

---

## 🚀 Web App

- **Railway:** [https://graduation-planner.up.railway.app/](https://graduation-planner.up.railway.app/)
- **Render:** [https://graduation-planner.onrender.com/](https://graduation-planner.onrender.com/)

Hướng dẫn thao tác trên cả 3 giao diện: [Hướng dẫn sử dụng CT Planner](docs/HUONG_DAN_SU_DUNG.md).

---

## 🧠 How It Works

Hệ thống sử dụng bộ giải **Google OR-Tools CP-SAT** (*Constraint Programming - Satisfiability*) kết hợp *Conflict-Driven Clause Learning (CDCL)*, lan truyền ràng buộc và nới lỏng tuyến tính để giải bài toán lập lịch theo chu kỳ mở môn ($t \bmod 3$ hoặc $t \bmod 2$). Trên bộ kiểm thử 270 lượt chạy lạnh, thời gian giải trung vị đạt **~0.21s** (trung bình **~0.20s** ở cấu hình mặc định) cho toàn khóa 12 học kỳ và **~5ms** khi có cache.

### Chi tiết thuật toán

<details>
<summary>Xem hàm mục tiêu phân tầng (Hierarchical Objective) &amp; luồng xử lý 5 giai đoạn</summary>

#### Hàm mục tiêu phân tầng (Hierarchical Objective)

Bộ giải tối thiểu hóa hàm mục tiêu tuyến tính kết hợp 4 tầng với trọng số phân cấp:

$$\min Z = M_1 \cdot Z_{\text{main}} + M_2 \cdot Z_{\text{balance}} + Z_{\text{tie}} + Z_{\text{soft}}$$

Trong đó:
- $Z_{\text{main}}$ (trọng số $M_1 = 10000$): Phạt chi phí dời kỳ để ưu tiên xếp sớm các môn trọng yếu:
  $$Z_{\text{main}} = \sum_{i:\,P_i=0}\ \sum_{t=0}^{N_s-1} (t+1)\,\alpha_i\,x_{i,t}, \qquad \alpha_i = \big(w_1\,d_i + w_2\,r_i\big)\,W_i$$
  với $d_i = |\mathrm{Desc}(i)| + 1$ là số môn phụ thuộc vào $i$ trên đồ thị DAG cộng $1$, $r_i = \max(1, N_s - \sum_t O_{i,t} + 1)$ là điểm độ hiếm mở lớp và $W_i$ là số tín chỉ của môn $i$.
- $Z_{\text{balance}}$ (trọng số $M_2 = 100$): Giảm tổng độ lệch tải tín chỉ $|\ell_t - C_{\text{ideal}}|$ ở các kỳ đang học (miễn phạt tải nhẹ cho kỳ năm cuối khi đủ ngưỡng tích lũy và gán bằng $0$ cho kỳ sau khi tốt nghiệp).
- $Z_{\text{tie}}$ (trọng số $1$): Thành phần phá đối xứng $\sum_{i: P_i=0} i \cdot y_i$ giúp chọn ổn định giữa các phương án đồng hạng.
- $Z_{\text{soft}}$: Tổng phạt mềm cho phân bổ nhóm tự chọn chồng lấn (`CN_BB` $\rightarrow$ `CN_TC` $\rightarrow$ `CN_TD`) và các biến slack khi chạy chế độ nới lỏng chẩn đoán.

#### Luồng xử lý 5 giai đoạn

1. **Data Validation & Preprocessing (`prechecks.py`, `preprocessor.py`):** Kiểm tra schema dữ liệu CTĐT và phát hiện chu trình tiên quyết bằng DFS, sau đó quy đổi học phần tương đương, dựng ma trận lịch mở môn, đồ thị tiên quyết DAG, chỉ tiêu nhóm và định vị môn đã qua/môn nợ.
2. **Fast Pre-Check (`conflict_analyzer.py`):** Kiểm tra nhanh các điều kiện cần trong $O(N_c N_s + |E|)$ trước khi gọi CP-SAT, gồm tính hợp lệ của môn ghim, loại trừ môn bắt buộc, tổng sức chứa tín chỉ, quá tải ở kỳ bắt buộc và đường găng tiên quyết vượt số kỳ tối đa.
3. **CP-SAT Modeling & Solving (`solver.py`):** Khởi tạo biến quyết định $x_{i,t}, y_i, \mathrm{alloc}_{i,g}$, nạp 9 ràng buộc qua 9-Bitmask controller (`flags.py`), áp dụng ghim/loại trừ môn và tối ưu hàm mục tiêu phân tầng $Z$ (giới hạn 15s, 4 workers).
4. **Fallback Relaxation & Diagnosis (`conflict_analyzer.py`, `solver.py`):** Khi `INFEASIBLE`, kiểm tra cô lập môn ghim ở Tầng P, rồi thử nới lỏng tuần tự 10 tầng từ ít ảnh hưởng nhất đến sâu nhất (Tầng 0–9: cận sức chứa $\rightarrow$ liên tục $\rightarrow$ mốc tín chỉ $\rightarrow$ sàn/trần tín chỉ $\rightarrow$ kéo dài số kỳ $\rightarrow$ lịch mở môn $\rightarrow$ môn thay thế $\rightarrow$ tiên quyết $\rightarrow$ chỉ tiêu CTĐT $\rightarrow$ kết hợp nâng trần và mở môn) để tạo `DiagnosticReport`. Trên Web/API, hệ thống ẩn lịch giải cứu và trả về các phương án thông số đã kiểm chứng để sinh viên tự chọn áp dụng lại.
5. **Post-Processing & Explanation (`planner/service.py`, `exporter.py`):** Chuẩn hóa gán nhóm theo thứ tự ưu tiên, tính đường găng, sinh giải thích lý do xếp từng môn học và trả về JSON cho API/Web hoặc xuất ra file.

</details>

---

## 🏗️ Architecture & Tech Stack

| Lớp hệ thống | Công nghệ / Thư viện |
|---|---|
| **Optimization & Graph** | Python 3.11+, Google OR-Tools (CP-SAT), NetworkX, NumPy, Pandas |
| **Performance & Build** | Cython (biên dịch extension cho `constraints_engine` & `planner`), `uv` |
| **Backend & API** | Python `http.server` (`ThreadingHTTPServer`), LRU Cache, Rate Limiter |
| **Frontend & Visualization** | HTML5, CSS3 (Bauhaus / Regular / Simple), Vanilla JS (ES Modules), Three.js |
| **Testing & Deployment** | `pytest`, `hypothesis`, Docker (multi-stage build), Railway, Render |

<details>
<summary>Xem sơ đồ kiến trúc hệ thống (Mermaid)</summary>

```mermaid
flowchart TB
    subgraph Client["Frontend (Web UI)"]
        UI["Main UI (Bauhaus / Regular)<br/>frontend/index.html"]
        SimpleUI["Simple UI<br/>frontend/simple/"]
        Graph["2D/3D Prerequisite Graph<br/>Three.js (frontend/js/graph/)"]
    end

    subgraph Server["Web & Service Layer"]
        WebApp["HTTP Server & Static Host<br/>web_app.py (/api/run)"]
        CLI["CLI Runner<br/>run_planner.py"]
        Service["Planner Service & LRU Cache<br/>planner/service.py"]
    end

    subgraph Engine["Core Solver (constraints_engine/)"]
        Pre["Preprocessor<br/>preprocessor.py"]
        Precheck["Fast Pre-Check<br/>conflict_analyzer.py"]
        Bitmask["9-Bitmask Constraints<br/>flags.py & constraints/"]
        Obj["Hierarchical Objective<br/>objective.py"]
        CPSAT["CP-SAT Solver & Fallback<br/>solver.py & conflict_analyzer.py"]
    end

    subgraph Data["Data Layer (Data/curriculum/)"]
        CTDT["CTĐT các ngành (JSON)"]
        Offer["Kế hoạch mở môn (ke_hoach_mo_hp.json)"]
        Deps["Tiên quyết & Tương đương (JSON)"]
    end

    UI & SimpleUI & Graph -->|GET /api/run| WebApp
    WebApp --> Service
    CLI --> Service
    Data -->|prechecks.py| Service
    Service --> Pre
    Pre --> Precheck --> Bitmask --> Obj --> CPSAT
    CPSAT -->|JSON / Explanation| Service
```

</details>

---

## 💻 Getting Started

### Yêu cầu hệ thống
- **Python 3.11+** (khuyến nghị dùng [`uv`](https://docs.astral.sh/uv/) để quản lý môi trường nhanh và đồng bộ lockfile).

### Cài đặt và khởi chạy

```bash
# 1. Clone repository
git clone https://github.com/khoi3105/graduation-planner.git
cd graduation-planner

# 2. Cài đặt thư viện với uv (Khuyến nghị)
uv sync

# Hoặc cài đặt qua pip
pip install -r requirements.txt
```

Khởi chạy ứng dụng web hoặc giao diện dòng lệnh cơ bản:

```bash
# Khởi chạy Web App tại http://127.0.0.1:8000 (hoặc /simple/ cho giao diện tối giản)
python web_app.py

# Hoặc chạy nhanh trên dòng lệnh (mặc định Case 2)
python run_planner.py
```

> 📘 Để xem chi tiết các tham số dòng lệnh (`--case`, `--program`, `--showcase`, ...), cấu trúc dữ liệu JSON đầu vào và API `/api/run`, vui lòng tham khảo thêm tại [`AGENTS.md`](AGENTS.md).

---

## 📘 Usage Guide & Configuration

Trên giao diện web có sẵn 3 preset cấu hình nhanh (**Default** `10–20 TC`, **Balanced** `10–18 TC, Ideal 14`, **Light Load** `10–14 TC, Ideal 10`) cùng chức năng nhập bảng điểm Portal/CSV/JSON, ghim/loại trừ môn và đồ thị tiên quyết 2D/3D.

<details>
<summary>Hướng dẫn thao tác chi tiết trên giao diện web</summary>

1. **Chọn hồ sơ & chuyên ngành:** Mở nút **Menu** (hoặc bảng **Parameters**) để chọn Khóa (`K2023`–`K2026`), Chuyên ngành (`CNTT`, `KTPM`, `KHMT`, ...) hoặc các Test Case có sẵn.
2. **Nhập bảng điểm cá nhân:**
   - **Cách 1 (Khuyên dùng):** Kéo nút **HCMUS Import Courses** lên thanh dấu trang trình duyệt, đăng nhập `new-portal3.hcmus.edu.vn` và nhấn vào dấu trang để tự động lấy toàn bộ điểm.
   - **Cách 2:** Kéo thả file `.csv` (`ma hoc phan, hoc ky, diem`) hoặc `.json` vào mục **Open Courses or Saved Plan**.
3. **Xem & tương tác lộ trình:**
   - Chuyển đổi giữa **By category** (theo khối kiến thức CTĐT) và **By term** (theo từng học kỳ).
   - Ghim môn vào một học kỳ cố định hoặc loại trừ môn khỏi kế hoạch.
   - Bật **Show reasoning** để xem giải thích lý do solver xếp môn vào kỳ đó.
   - Mở **Prerequisite graph** để quan sát đồ thị tiên quyết 2D/3D và đường găng.
4. **Lưu & xuất kết quả:** Chọn **Save plan (.json)** để lưu lại toàn bộ cấu hình (bao gồm môn ghim/loại trừ) hoặc **Print / Save as PDF** để xuất bảng lộ trình theo học kỳ.

</details>

<details>
<summary>Bảng tham số cấu hình trên Web &amp; API <code>/api/run</code></summary>

| Tham số | Mặc định (CLC / Đại trà) | Mô tả |
|---|---|---|
| `program` | `clc` | Khung chương trình: `clc` / `tieng_anh` (12 kỳ, 3 kỳ/năm) hoặc `dai_tra` (8 kỳ, 2 kỳ/năm). |
| `terms` | `12` / `8` | Tổng số học kỳ dự kiến hoàn thành toàn khóa. |
| `min` / `max` | `10–20` / `14–25` | Sàn và trần tín chỉ cho phép trong mỗi học kỳ. |
| `c_ideal` | `20` | Mức tín chỉ lý tưởng mỗi kỳ mà bộ giải hướng tới cân bằng. |
| `m1`, `m2` | `10000`, `100` | Trọng số ưu tiên học sớm (`m1`) so với cân bằng tải tín chỉ (`m2`). |
| `w1`, `w2` | `10`, `5` | Trọng số ưu tiên môn có nhiều môn phụ thuộc trên DAG (`w1`) và môn hiếm mở (`w2`). |
| `fast_track` | `false` | Cho phép học vượt các môn thuộc năm trên nếu đã thỏa tiên quyết. |
| `fallback` | `true` | Tự động kích hoạt Fallback Relaxation khi bài toán gốc vô nghiệm. |

</details>

---

## 📂 Project Structure

<details>
<summary>Xem chi tiết cấu trúc thư mục dự án</summary>

```text
graduation-planner/
├── constraints_engine/          # Lõi giải toán CP-SAT, 9-Bitmask constraints & Fallback Relaxation
│   ├── constraints/             # Các module ràng buộc độc lập (uniqueness, offering, DAG, ...)
│   ├── CONSTRAINTS_ARCHITECTURE.md
│   ├── preprocessor.py          # Tiền xử lý dữ liệu thành siêu đồ thị
│   ├── objective.py             # Hàm mục tiêu phân tầng
│   └── solver.py                # Bộ giải CP-SAT & Fallback đa tầng
├── planner/                     # Tầng dịch vụ web: parse request, cache, giải thích & chẩn đoán
├── curriculum/                  # Schema dữ liệu (Course, Group, SolverOutput) & bộ chuyển đổi CTĐT
├── Data/                        # Dữ liệu CTĐT các chuyên ngành, lịch mở môn, tiên quyết & tương đương
├── frontend/                    # Giao diện web chính (Bauhaus/Regular), đồ thị Three.js & bản /simple/
├── tests/                       # Bộ kiểm thử pytest, Hypothesis property tests & test cases mẫu
├── docs/                        # Tài liệu báo cáo, đặc tả & hình ảnh minh họa
├── web_app.py                   # Entry point khởi chạy Web Server & API /api/run
├── run_planner.py               # Entry point chạy quy hoạch qua dòng lệnh (CLI)
├── prechecks.py                 # Kiểm tra hợp lệ dữ liệu & chu trình tiên quyết
├── Dockerfile                   # Cấu hình đóng gói container (Cython build + runtime)
├── AGENTS.md                    # Tài liệu hướng dẫn chi tiết cho dữ liệu tùy chỉnh & CLI/API
└── pyproject.toml               # Khai báo phụ thuộc và cấu hình môi trường Python
```

</details>

---

## 🤝 Contributing

Đồ án được thực hiện dưới sự hướng dẫn của **PhD. Le Trung Hoang**. Mọi đóng góp cải thiện bộ giải, dữ liệu CTĐT hoặc giao diện đều được hoan nghênh:

1. **Fork** repository và tạo nhánh mới (`git checkout -b feature/ten-tinh-nang`).
2. Thực hiện thay đổi và đảm bảo vượt qua toàn bộ kiểm thử trước khi gửi Pull Request:
   ```bash
   pytest
   python test_all_cn.py
   ```
3. Mở **Pull Request** mô tả rõ vấn đề giải quyết và kết quả kiểm thử.

---

## 👥 Contributors

| STT | Họ và Tên | MSSV |
|:---:|---|---|
| 1 | **Đào Vạn Đức** | `25127036` |
| 2 | **Nguyễn Minh Huân** | `25127050` |
| 3 | **Ngô Đăng Khôi** | `25127082` |
| 4 | **Trần Nguyễn Hồng Ngọc** | `25127216` |
| 5 | **Nguyễn Đăng Huỳnh Nhân** | `25127221` |
| 6 | **Đàm Anh Tuấn** | `25127542` |

---

## 📄 License

Mã nguồn dự án được phát hành theo giấy phép **GNU General Public License v3.0** — xem chi tiết tại [`LICENSE`](LICENSE).

> ⚠️ **Lưu ý về dữ liệu:** Giấy phép GPL-3.0 áp dụng cho mã nguồn phần mềm. Các tệp CTĐT, lịch mở môn và học phần tương đương trong [`Data/`](Data/) được tổng hợp từ tài liệu của Khoa CNTT, Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM nhằm mục đích học tập và tham khảo. Sinh viên cần đối chiếu thông tin chính thức từ nhà trường trước khi đăng ký học phần thực tế.

---

## 🙏 Acknowledgements

- **[Google OR-Tools](https://developers.google.com/optimization)** (Apache-2.0): Bộ giải CP-SAT cốt lõi của hệ thống.
- **[Three.js](https://threejs.org/)** (MIT License): Thư viện dựng đồ thị tiên quyết 2D/3D tương tác tại [`frontend/vendor/three/`](frontend/vendor/three/LICENSE).
- **[dtrung98/GPABookmarklet](https://github.com/dtrung98/GPABookmarklet)** (GPL-3.0): Tham khảo nguyên lý trích xuất bảng điểm từ Portal HCMUS trong [`frontend/js/importer.js`](frontend/js/importer.js).
- **[NetworkX](https://networkx.org/)**, **[NumPy](https://numpy.org/)**, **[Pandas](https://pandas.pydata.org/)** & **[Hypothesis](https://hypothesis.readthedocs.io/)**: Hỗ trợ xử lý đồ thị, dữ liệu và kiểm thử thuộc tính.


---
*© 2026 Nhóm 3 · CSC10014 Tư duy tính toán · FIT, HCMUS.*
