# AGENTS.md - Hướng dẫn cho AI agent muốn chạy CT Planner với dữ liệu riêng

File này dành cho agent (Codex, Claude, Gemini...) của người muốn dùng CT Planner với dữ liệu của họ.
Đọc hết file này trước khi sửa dữ liệu. Nội dung đúng với nhánh `main` tại commit `d6f3af6`.

CT Planner lập lộ trình học toàn khóa cho sinh viên: từ chương trình đào tạo (CTĐT), kế hoạch mở môn,
quan hệ tiên quyết và các môn sinh viên đã học, bộ giải OR-Tools CP-SAT xếp các môn còn lại vào từng học kỳ.

## 1. Cài đặt và chạy

Cần Python 3.11 trở lên (README ghi 3.10 nhưng `prechecks.py` cần 3.11).

```bash
uv sync                           # hoặc: pip install -r requirements.txt
python web_app.py                 # web: http://127.0.0.1:8000 (đổi bằng --host, --port hoặc biến PORT)
python run_planner.py --case 2    # dòng lệnh: in lộ trình ra màn hình
```

- Giao diện chính: `/`. Giao diện đơn giản: `/simple/`.
- API: `GET /api/run?<tham số>` trả JSON (mục 5).
- Đặt `PLANNER_DEBUG=1` để xem log và lỗi chi tiết khi dữ liệu có vấn đề.

## 2. Dữ liệu cần có

Mọi file là JSON, mã hóa UTF-8. Mã môn (ví dụ `CSC10004`) phải viết giống hệt nhau ở mọi file.

| Dữ liệu | Đặt ở đâu | Bắt buộc |
|---|---|---|
| CTĐT của ngành | `Data/curriculum/cn/ctdt_cn_<mã ngành>.json` | Có |
| Kế hoạch mở môn (dùng chung mọi ngành) | `Data/curriculum/ke_hoach_mo_hp.json` | Có |
| Quan hệ tiên quyết (dùng chung) | `Data/curriculum/dependencies.json` | Có (có thể là `[]`) |
| Học phần tương đương (dùng chung) | `Data/curriculum/equivalent_courses.json` | Có (có thể là `[]`) |
| Hồ sơ sinh viên | `tests/cases/test_case_<n>.json`, hoặc truyền qua API/giao diện | Có |

Tên file và đường dẫn trên được viết cứng trong `planner/sources.py`. Muốn đặt chỗ khác thì sửa ở đó.

### 2.1. CTĐT của ngành

Ngành mặc định `cntt` dùng `Data/curriculum/ctdt_test_cn_cntt.json`. Các ngành khác dùng
`Data/curriculum/cn/ctdt_cn_<mã>.json`, ví dụ `ctdt_cn_ktpm.json` ứng với `major=ktpm`
(riêng `major=mmt` đọc `ctdt_cn_mmt_vt.json`).

```json
{
  "nhom_hoc_phan": [
    {
      "ma_nhom": "CSN_BB",
      "ten_nhom": "Kiến thức cơ sở ngành - bắt buộc",
      "khoi_kien_thuc": "Cơ sở ngành",
      "so_tin_chi_yeu_cau": 38,
      "tong_so_hoc_phan": 10,
      "danh_sach_hoc_phan": [
        {"ma_hoc_phan": "CSC10004", "ten_hoc_phan": "Cấu trúc dữ liệu và giải thuật", "so_tin_chi": 4}
      ]
    }
  ]
}
```

- Code chỉ đọc `ma_nhom`, `ten_nhom`, `so_tin_chi_yeu_cau` và danh sách môn (`ma_hoc_phan`, `ten_hoc_phan`, `so_tin_chi`).
  `khoi_kien_thuc` và `tong_so_hoc_phan` chỉ để người đọc tham khảo.
- `so_tin_chi_yeu_cau` là số tín chỉ tối thiểu phải đạt trong nhóm.
- Nhóm có `_BB` trong `ma_nhom` được coi là nhóm bắt buộc, các nhóm còn lại là tự chọn.
- Mã nhóm nên giữ như dữ liệu mẫu (`DC_LLCT_BB`, `CSN_BB`, `CN_BB`, `CN_TC`, `CN_TD`, `TN_TC`...),
  vì code có xử lý riêng cho `CN_BB`, `CN_TC`, `CN_TD` (môn chung nhiều nhóm) và `TN_TC` (khối tốt nghiệp).
- Một môn có thể nằm trong nhiều nhóm, nhưng phải cùng tên và cùng số tín chỉ ở mọi nhóm.

### 2.2. Kế hoạch mở môn `ke_hoach_mo_hp.json`

Một danh sách, mỗi dòng là một lần mở môn:

```json
[
  {"cohort": 2025, "term": 1, "course_id": "CSC10008", "course_name": "Mạng máy tính",
   "credits": 4, "course_type": "BB", "knowledge_block": "Cơ sở ngành", "course_type_desc": "Bắt buộc"}
]
```

- Bắt buộc: `course_id`, `cohort` (năm nhập học, 4 chữ số), `term` (học kỳ trong năm học: 1, 2 hoặc 3).
- `course_type` (`BB` hoặc `TC`) nên có. Các trường còn lại chỉ để tham khảo.
- Ý nghĩa: trong năm học của kế hoạch, học kỳ `term`, trường mở môn này cho khóa `cohort`.
  Năm học của kế hoạch đang viết cứng là 2026 (`constraints_engine/preprocessor.py`). Nếu dùng kế hoạch
  của năm khác thì phải sửa số này.
- Môn có trong CTĐT mà không có dòng nào ở đây sẽ bị bỏ khỏi lộ trình. API sẽ báo cảnh báo
  `group_mandatory_due_to_no_offering`. Riêng nhóm `TN_TC` được coi là mở ở mọi kỳ.
- Muốn tạo file này từ Excel thì xem `Data/parsing_excel_to_json.py` (cần thêm `pandas` và `openpyxl`).

### 2.3. Tiên quyết `dependencies.json`

```json
[{"source": "CSC10004", "target": "CSC10006", "note": "CTDL và GT là tiên quyết của CSDL"}]
```

- `source` phải học xong trước `target`. `note` không bắt buộc.
- Không được có vòng lặp, ví dụ A cần B và B lại cần A.
- Nếu `target` có trong CTĐT thì `source` cũng phải có trong CTĐT, nếu không app báo lỗi
  ngay khi nạp dữ liệu.

### 2.4. Học phần tương đương `equivalent_courses.json`

```json
[{"equivalent_id": "EQ_004", "name": "Pháp luật đại cương", "target_group": null,
  "credits": 3, "courses": ["BAA00004", "PLD001"], "description": "căn cứ quy đổi"}]
```

- Các môn trong `courses` thay thế được cho nhau và chỉ được tính tín chỉ một lần.
- `target_group`: mã nhóm CTĐT nhận tín chỉ. Để `null` thì dùng nhóm của môn trong CTĐT.
- Không có môn tương đương thì để file là `[]`.

### 2.5. Hồ sơ sinh viên

Học kỳ luôn đánh số từ 1, tính từ học kỳ đầu tiên sau khi nhập học. Kỳ 4 của hệ 3 kỳ/năm
là kỳ 1 của năm thứ hai.

Cách 1: file mẫu `tests/cases/test_case_<n>.json`, gọi bằng `?case=<n>` (web/API).

```json
{
  "case_id": "6",
  "name": "SV K2025 của tôi",
  "cohort": 2025,
  "completed_courses": {"CSC00004": 1, "CSC10012": 1, "MTH00009": 2},
  "failed_courses": {"CSC10004": 2}
}
```

- `completed_courses`: môn đã đậu và học kỳ học môn đó.
- `failed_courses`: môn đã rớt, sẽ được xếp học lại.
- Lệnh `run_planner.py --case` chỉ nhận 1, 2, 3. Case mới chỉ dùng được qua web/API (`?case=6`).
  Danh sách case trên giao diện viết cứng trong `frontend/js/params.js` (`CASE_OPTIONS`).

Cách 2: truyền thẳng vào API, không cần tạo file:

```
/api/run?major=ktpm&cohort=2025&completed=CSC00004:1,CSC10012:1&failed=CSC10004:2
```

Cách 3: trên giao diện, nhập bảng điểm từ file CSV hoặc JSON (hoặc bookmarklet của portal HCMUS):

```csv
ma hoc phan,hoc ky,diem
CSC10004,1,7.5
MTH00009,2,4
```

- Cột được nhận theo tên: mã môn (`ma hoc phan`, `ma mon`, `course`, `id`), kỳ (`hoc ky`, `semester`, `ky`
  hoặc `term`), điểm (`diem`, `score`, `grade`).
- Điểm từ 5.0 trở lên là đậu, dưới 5.0 là rớt.
- File JSON nhập vào có thể có cùng dạng với file ở cách 1.

Bảng điểm thật của sinh viên là dữ liệu cá nhân. Không commit hay push lên repo.

## 3. Thêm ngành mới

1. Tạo `Data/curriculum/cn/ctdt_cn_<mã>.json` theo mục 2.1.
2. Bổ sung các môn mới của ngành vào `ke_hoach_mo_hp.json`, `dependencies.json`, và vào
   `equivalent_courses.json` nếu có môn tương đương.
3. API dùng được ngay với `?major=<mã>`.
4. Để ngành hiện trên giao diện: thêm `<option value="<mã>">` vào ô chọn chuyên ngành trong
   `frontend/index.html` và thêm mã vào `MAJORS` trong `frontend/simple/app.js`.
5. Khóa mới (ngoài 2023 đến 2026) cần thêm vào `COHORT_OPTIONS` trong `frontend/js/params.js`.

## 4. Kiểm tra sau khi đổi dữ liệu

```bash
python -X utf8 -c "from urllib.parse import parse_qs; from planner.request import PlanRequest; from planner.service import solve_plan; r = solve_plan(PlanRequest.from_query(parse_qs('major=<mã>&cohort=2025&completed=CSC00004:1'))); print(r['status'], r['warnings'], r['error'])"
python test_all_cn.py      # chạy thử mọi ngành trong Data/curriculum/cn/
pytest                     # bộ test đầy đủ (test được viết cho dữ liệu mẫu)
```

- `status` = `OPTIMAL` hoặc `FEASIBLE`: dữ liệu dùng được.
- `INFEASIBLE` hoặc có `diagnostics`: đọc `error` và `diagnostics`. Thường do thiếu dòng mở môn,
  trần tín chỉ quá thấp hoặc số kỳ quá ít.
- Lỗi khi nạp dữ liệu (thiếu môn tiên quyết, vòng lặp, tên hoặc tín chỉ không khớp) được báo bằng tiếng Việt,
  kèm mã môn bị lỗi.
- Đã thay dữ liệu mẫu thì một số test trong `tests/` sẽ fail vì chúng kiểm tra kết quả của dữ liệu mẫu.
  Đó không phải lỗi của app.

## 5. Tùy chỉnh đầu ra

### 5.1. Tham số khi giải (URL của web, query của `/api/run`)

| Tham số | Ý nghĩa | Mặc định |
|---|---|---|
| `major` (hoặc `cn`) | mã ngành | `cntt` |
| `cohort` | khóa nhập học | theo case |
| `program` | `clc` hoặc `tieng_anh` (12 kỳ, 3 kỳ/năm, 10 đến 20 TC), `dai_tra` (8 kỳ, 2 kỳ/năm, 14 đến 25 TC) | `clc` |
| `terms`, `years`, `tpy` | tổng số kỳ, số năm, số kỳ mỗi năm | theo `program` |
| `min`, `max` | sàn và trần tín chỉ mỗi kỳ | theo `program` |
| `pin=CSC14003:3` | ghim môn vào kỳ 3 | |
| `exclude=CSC13008` hoặc `exclude=CSC13102:6` | bỏ môn ở mọi kỳ, hoặc chỉ ở kỳ 6 | |
| `include=CSC13003` | bắt buộc chọn môn tự chọn này | |
| `fast_track=1` | cho học vượt môn của năm sau | tắt |
| `fallback=0` | tắt tự động nới ràng buộc khi không có lời giải | bật |
| `c_ideal`, `m1`, `m2`, `w1`, `w2` | trọng số hàm mục tiêu | theo code |

Nhiều giá trị thì ngăn bằng dấu phẩy, ví dụ `pin=CSC14003:3,CSC10008:2`.

Dòng lệnh có các tham số tương tự: `--program`, `--cohort`, `--terms`, `--terms-per-year`, `--min-credits`,
`--max-credits`, `--fast-track`, `--ctdt <đường dẫn CTĐT>`. Xem thêm bằng `python run_planner.py -h`.

### 5.2. Định dạng kết quả

- API `/api/run` trả JSON gồm: `status`, `timeline` (từng kỳ: `term`, `credits`, `courses`),
  `courses` (mọi môn kèm `term`, `status`, `reasons`...), `edges` (tiên quyết), `limits`,
  `warnings`, `diagnostics`, `unselected_courses`. Code tạo JSON này: `serialize_plan` trong `planner/service.py`.
- Dòng lệnh in bảng lộ trình và bảng tín chỉ theo nhóm (`tests/cases/display.py`), rồi ghi
  `lo_trinh_tot_nghiep.json` vào thư mục đang đứng chạy lệnh:
  `{"so_hoc_ky", "tong_tin_chi", "lo_trinh_theo_hoc_ky": [{"hoc_ky", "tong_tin_chi", "so_luong_mon",
  "danh_sach_mon": [{"ma_mon", "ten_mon", "tin_chi", "nhom"}]}]}`. Code tạo file: `constraints_engine/exporter.py`.
- Nút lưu kế hoạch trên web tải về file JSON có `"format": "hcmus-ct-planner-plan"`, `"version": 1`,
  `params`, `summary` và `lo_trinh_theo_hoc_ky` (mỗi môn có thêm `trang_thai`: `passed`, `failed`,
  `retake`, `scheduled`). Mở lại file này bằng nút nhập. Code tạo file: `frontend/js/plan_export.js`.
- Muốn in hoặc xuất PDF thì dùng nút in trên web (`frontend/js/print_view.js`).
- Giao diện có 2 theme (`frontend/themes/bauhaus.css`, `regular.css`) và 2 ngôn ngữ VI/EN
  (`frontend/js/translate.js`, `frontend/simple/i18n.js`).

### 5.3. Muốn đổi cấu trúc output

- Đổi tên trường hoặc thêm trường cho file của dòng lệnh: sửa `constraints_engine/exporter.py`.
- Đổi JSON của API: sửa `serialize_plan`. Giao diện trong `frontend/js/` và `frontend/simple/app.js` đọc
  đúng các tên trường này, nên khi đổi tên phải sửa cả hai bên.
- Đổi file kế hoạch tải về từ web: sửa `buildPlanExportPayload` trong `frontend/js/plan_export.js`. Nếu đổi
  cấu trúc thì tăng `version` để file cũ không bị đọc sai.
- Muốn ra CSV hoặc Excel thì nên viết script riêng đọc JSON của API hoặc `lo_trinh_tot_nghiep.json`,
  không cần sửa bộ giải.

## 6. Không nên đụng vào

- `constraints_engine/` là bộ giải và các ràng buộc. Chỉ thay dữ liệu thì không cần sửa thư mục này.
- `constraints_engine/config.yaml` hiện không được code đọc, sửa file này không có tác dụng.
- Mã nguồn theo giấy phép GPL-3.0. Dữ liệu trong `Data/` là của Khoa CNTT, ĐH KHTN, ĐHQG-HCM,
  chỉ để học tập và tham khảo. Trước khi đăng ký học phần thật phải đối chiếu với thông tin chính thức của trường.
