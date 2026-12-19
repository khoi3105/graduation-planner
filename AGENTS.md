# CT Planner | Lập lộ trình từ bảng điểm cá nhân

Dùng hướng dẫn này khi sinh viên cần xếp các học kỳ còn lại, kiểm tra phương án hoặc thêm chương trình đào tạo (CTĐT). Với hồ sơ cá nhân, dùng `case=imported`, chỉ rõ ngành và khóa. Giữ nguyên dữ liệu mẫu, ràng buộc và mã nguồn khi yêu cầu chỉ là lập lịch.

## 1. Xác định đầu vào

- Đọc dữ liệu đã được cung cấp. Xác định **ngành, khóa nhập học, hệ đào tạo**, kỳ đã kết thúc gần nhất, môn đã đậu, môn còn rớt và giới hạn tín chỉ. Phân biệt yêu cầu bắt buộc với mong muốn như tốt nghiệp sớm hay học nhẹ hơn.
- Hỏi lại khi thiếu thông tin có thể đổi kết quả. Không suy ra sinh viên chưa học gì chỉ vì bảng điểm trống. Môn đang học, chưa có điểm hoặc đang chờ công nhận cần ghi riêng. Nếu cần dự báo, tách từng giả định thành một phương án.
- Chỉ dùng mã môn, kỳ và kết quả cần thiết. Bỏ tên, MSSV, email. Với dữ liệu thật, ưu tiên gọi Python cục bộ như mục 3. Tránh đưa bảng điểm vào URL, lịch sử lệnh, log, ảnh chụp, dịch vụ công khai hoặc Git. File xuất cũng có thể chứa lịch sử học tập.
- Trước khi sửa file, kiểm tra `git status --short`. Không ghi đè bảng điểm, kế hoạch cũ hay thay đổi có sẵn. Chỉ tạo file đầu ra tại nơi người dùng cho phép.

### Chuẩn hóa bảng điểm

Đánh số kỳ **từ 1, liên tục từ lúc nhập học**. Với hệ 3 kỳ/năm, kỳ 1 năm hai là kỳ 4. Giữ khoảng trống nếu nghỉ học. Dịch vụ lấy kỳ đã học cuối từ kỳ lớn nhất trong hai danh sách đậu và rớt. Nếu đã nghỉ thêm kỳ hoặc đang học dở, kiểm tra lịch có xếp vào quá khứ không. Không tạo môn giả để đẩy mốc thời gian.

Ví dụ giả lập dùng xuyên suốt hướng dẫn, KTPM khóa 2025, hệ CLC. Có thể nhập JSON này trên giao diện chính sau khi chọn đúng ngành và hệ.

```json
{
  "cohort": 2025,
  "completed_courses": {"CSC00004": 1, "CSC10012": 1},
  "failed_courses": {"CSC10004": 2}
}
```

Giao diện chính cũng nhận cùng hồ sơ dưới dạng CSV.

```csv
course_id,term,score
CSC00004,1,7.5
CSC10012,1,8
CSC10004,2,4
```

- Trong `frontend/js/importer.js`, điểm số từ 5 trở lên là đậu. Ghi chú rớt, không đạt hoặc cấm thi được xét trước. **Điểm trống có thể bị tính là đậu**. Tách các dòng chưa rõ kết quả trước khi nhập.
- Cột `term` giữ số kỳ tuyệt đối. Với `hoc ky` hoặc `semester`, giao diện đánh lại số theo các nhãn kỳ xuất hiện, có thể làm mất kỳ trống.
- Nếu một môn đã đậu sau lần rớt, giữ kỳ đậu và bỏ khỏi danh sách còn rớt. Với nhiều lần rớt chưa đậu, giữ kỳ rớt gần nhất. Giao diện lấy kỳ lớn nhất trong từng loại và ưu tiên đậu. Chuẩn hóa trước khi gọi API vì mã lặp trong cùng tham số lấy giá trị cuối.
- Đối chiếu mã với CTĐT và danh mục tương đương. Giao diện có thể bỏ qua mã ngoài danh mục. Liệt kê mã chưa khớp, xác minh quy đổi rồi mới tính tín chỉ. Không tự đổi mã theo tên gần giống.

## 2. Chọn cách chạy

Chạy từ gốc repo bằng Python 3.11+. Nếu có `uv`, chạy `uv sync` rồi dùng `uv run python` thay cho `python` trong các lệnh dưới. Nếu dùng môi trường ảo đã kích hoạt, chạy `python -m pip install -r requirements.txt`. Bộ kiểm thử còn cần `pytest` và `hypothesis` theo `pyproject.toml`.

| Nhu cầu | Cách làm |
|---|---|
| Lập lịch cá nhân, kiểm tra dữ liệu | Gọi `solve_plan` trong mục 3. Không cần web server. |
| Xem và chỉnh lịch | `python web_app.py --host 127.0.0.1 --port 8000`. Mở `http://127.0.0.1:8000/` hoặc `/simple/`. Nếu cổng đã bận, chọn cổng khác. |
| Kiểm tra tích hợp | `GET /api/run` trên server cục bộ. Dùng dữ liệu giả cho ví dụ URL. |
| Chạy mẫu bằng CLI | `python run_planner.py --case 2`. Chỉ nhận case 1, 2, 3. Xem `python run_planner.py -h` cho `--showcase`, `--ctdt` và giới hạn kỳ, tín chỉ. |

**Kiểm tra file trước khi chạy CLI.** Bước xuất lịch có thể ghi đè `lo_trinh_tot_nghiep.json` ở gốc repo, kể cả khi chạy từ thư mục khác. Dùng bản sao làm việc riêng nếu cần giữ kết quả cũ, kể cả khi chạy `test_all_cn.py` hoặc bộ test gọi CLI.

## 3. Chạy và đối chiếu một hồ sơ

Chạy ví dụ sau bằng Python tại gốc repo. Khi dùng dữ liệu thật, lấy các biến từ hồ sơ đã chuẩn hóa. Giữ cả hai danh sách dù một trong hai rỗng.

```python
from planner.request import PlanRequest, resolve_horizon
from planner.service import load_inputs, solve_plan
from planner.sources import resolve_curriculum_path

major, cohort, program = "ktpm", 2025, "clc"
passed = {"CSC00004": 1, "CSC10012": 1}
failed = {"CSC10004": 2}

path, resolved = resolve_curriculum_path(major)
if resolved != major or not path.is_file():
    raise ValueError(f"Kiểm tra lại ngành {major} và file CTĐT")
if program not in {"clc", "tieng_anh", "dai_tra"} or passed.keys() & failed.keys():
    raise ValueError("Sai hệ đào tạo hoặc trùng môn đậu và rớt")

req = PlanRequest(
    case="imported", major=major, cohort=cohort, program=program,
    completed=tuple(sorted(passed.items())), failed=tuple(sorted(failed.items())),
    auto_fallback=False,
)
horizon = resolve_horizon(req)
for term in [*passed.values(), *failed.values()]:
    if type(term) is not int or not 1 <= term <= horizon.terms:
        raise ValueError("Kiểm tra số kỳ và tổng số kỳ toàn khóa")

inputs = load_inputs(req, path, resolved)
unknown = (passed.keys() | failed.keys()) - {c.id for c in inputs.all_courses}
if unknown:
    raise ValueError(f"Cần đối chiếu mã và môn tương đương: {sorted(unknown)}")
if inputs.completed != passed or inputs.failed != failed:
    raise ValueError("Hồ sơ nạp vào khác bảng điểm")

plan = solve_plan(req)
actual = (plan["limits"]["major"], plan["cohort"], plan["completed_count"], plan["failed_count"])
if actual != (major, cohort, len(passed), len(failed)):
    raise ValueError("Kết quả dùng sai hồ sơ")
print(actual, plan["status"], plan["warnings"], plan["error"], plan["diagnostics"])
if plan["status"] in {"OPTIMAL", "FEASIBLE"}:
    for row in plan["timeline"]:
        if row["term"] > inputs.last_done_term:
            print(row["term"], row["credits"], [c["id"] for c in row["courses"]])
```

Với file JSON đã chuẩn hóa theo mục 1, thay ba dòng gán `major`, `passed`, `failed` bằng đoạn sau. Nhập đường dẫn khi chương trình hỏi. Đổi ngành và hệ theo hồ sơ vì file ví dụ chỉ lưu khóa và lịch sử học.

```python
import json
from pathlib import Path

profile = json.loads(Path(input("File JSON: ")).read_text(encoding="utf-8-sig"))
major, cohort, program = "ktpm", profile["cohort"], "clc"
passed = profile["completed_courses"]
failed = profile["failed_courses"]
```

Kết quả cần đối chiếu **với hồ sơ mẫu** là `('ktpm', 2025, 2, 1)`. Kiểm tra từ kỳ 3 và tìm kỳ học lại `CSC10004`. Kỳ trống vẫn chiếm một vị trí trong toàn khóa. Đoạn mã dừng để kiểm tra thủ công nếu gặp mã ngoài CTĐT, kể cả mã cũ có thể được công nhận. Không xóa mã đó để vượt kiểm tra.

Có thể gửi cùng yêu cầu mẫu qua API cục bộ.

```text
/api/run?case=imported&major=ktpm&cohort=2025&program=clc&completed=CSC00004:1,CSC10012:1&failed=CSC10004:2&fallback=0
```

### Tránh trộn hồ sơ mẫu

| Tình huống | Tham số sau `case=imported&major=ktpm&cohort=2025&program=clc` |
|---|---|
| Sinh viên mới, xác nhận chưa học môn nào | Bỏ cả `completed` và `failed`. Kiểm tra hai số đếm đều bằng 0. |
| Chỉ có môn rớt | `&failed=CSC10004:2`. Kiểm tra 0 đậu, 1 rớt. |
| Rớt kỳ 2 rồi đậu kỳ 4 | `&completed=CSC10004:4`. Kiểm tra 1 đậu, 0 rớt. |

`planner/service.py:load_inputs` dùng hồ sơ nhập khi có `completed` khác rỗng hoặc `case=imported`. Chỉ truyền `failed` có thể trộn với 16 môn đậu của case 2 rồi loại mất môn rớt trùng mã. Case không tồn tại cũng có thể lấy dữ liệu case 2. Không dựa vào mỗi `case_id` trả về. Khi thiếu `cohort`, dữ liệu mẫu có thể quyết định khóa.

## 4. Đọc kết quả trước khi giao

1. **Đúng hồ sơ và đúng ngành.** So khớp `limits.major`, `cohort`, `completed_count`, `failed_count` và từng mã, kỳ. Kiểm tra `limits.terms`, `terms_per_year`, trần tín chỉ và các môn ghim, loại trừ. Nếu sai, sửa đầu vào trước khi giải tiếp.
2. **Có lịch hay chưa.** `OPTIMAL` là tối ưu theo mô hình, `FEASIBLE` là đã tìm được phương án khả thi. Cả hai vẫn cần đối chiếu CTĐT. Với `INFEASIBLE`, đọc `error`, `diagnostics` và các phương án gợi ý. Trạng thái khác như `UNKNOWN` chưa chứng minh vô nghiệm. Nếu API chỉ trả lỗi, kiểm tra dữ liệu và tham số trước khi đọc `limits`.
3. **Không bỏ sót môn.** `timeline` có cả các kỳ đã học. Tách phần tương lai, so `courses[].term` với `offered_terms`, tra `edges` để kiểm tra thứ tự tiên quyết. Đối chiếu môn rớt qua `failed`, `failed_term` và kỳ học lại. Nếu còn thiếu, nêu mã và lý do từ `reasons`, `unselected_courses` và `warnings`.
4. **Kiểm tra tốt nghiệp.** Cộng tín chỉ theo từng nhóm, tránh tính đôi môn chung hoặc tương đương. Kiểm tra điều kiện tốt nghiệp, kỳ trống, kỳ ít tín chỉ và các yêu cầu riêng. Ví dụ ở mục 3 có thể đạt `OPTIMAL` dù một số nhóm mất lựa chọn do thiếu lịch mở môn.
5. **Giữ nguyên yêu cầu gốc.** Chạy lần đầu với `fallback=0`. Nếu cần, thử riêng `fallback=1` để tìm gợi ý. `without_rescue_plan` trong `planner/service.py` ẩn lịch cứu nguy khi trạng thái gốc không khả thi. So sánh từng thay đổi như tăng số kỳ hoặc bỏ ghim, công khai điều kiện đã đổi và giải lại với các giá trị cụ thể. Không báo phương án đã nới là đáp ứng yêu cầu ban đầu.

### Bàn giao

Trả bảng theo kỳ gồm mã, tên môn, tín chỉ, môn học lại và tổng tải. Ghi kỳ kết thúc dự kiến, giả định, cảnh báo còn ảnh hưởng và việc cần xác minh với trường. Nếu chưa có phương án hợp lệ, nêu nguyên nhân và lựa chọn gần nhất đã thử. Lịch mở môn dự kiến không đảm bảo đăng ký được.

| Đầu ra | Cách lấy và mục đích |
|---|---|
| JSON dịch vụ | `solve_plan` hoặc `/api/run`. Đọc `timeline[].term`, `credits`, `courses[].id`. Khi cần CSV hoặc Excel, chuyển từ kết quả này. |
| Kế hoạch mở lại trên web | **Save plan (.json)** trên giao diện chính. `frontend/js/plan_export.js` ghi `format=hcmus-ct-planner-plan`, `version=1`, `params`, `summary`, `lo_trinh_theo_hoc_ky`. Trạng thái từng môn là `passed`, `failed`, `retake` hoặc `scheduled`. |
| Bản in | Dùng **Print / Save as PDF** trên giao diện chính. Kiểm tra ngắt trang và thông tin cá nhân trước khi chia sẻ. |
| Lịch CLI | `constraints_engine/exporter.py` ghi `so_hoc_ky`, `tong_tin_chi`, `lo_trinh_theo_hoc_ky`. Đọc môn qua `lo_trinh_theo_hoc_ky[].danh_sach_mon[].ma_mon`. File này không lưu đủ cấu hình để khôi phục như bản web. |

## 5. Tra cứu tham số API

Nguồn kiểm tra là `planner/request.py`. Dùng dấu phẩy giữa các môn. Kiểm tra số kỳ trước khi gửi vì kỳ lịch sử thiếu hoặc sai có thể thành kỳ 1, còn kỳ loại trừ không hợp lệ có thể thành loại ở mọi kỳ.

| Tham số | Ý nghĩa |
|---|---|
| `major` hoặc `cn`, `cohort` | Mã ngành, năm nhập học 4 chữ số. Ngành mặc định là `cntt`. |
| `program` | `clc` (mặc định) và `tieng_anh` có 12 kỳ, 3 kỳ/năm, 10–20 TC. `dai_tra` có 8 kỳ, 2 kỳ/năm, 14–25 TC. Mã hệ lạ có thể dùng cấu hình mặc định. |
| `terms`, `years`, `tpy` | Tổng kỳ toàn khóa, số năm và kỳ/năm. `terms` ưu tiên hơn `years * tpy`. Chỉ đổi `tpy` không tự đổi tổng kỳ. |
| `min`, `max`, `c_ideal` | Mức tối thiểu, trần và tải lý tưởng. Kiểm tra thực tế từng kỳ vì có cơ chế giảm tải cuối khóa và sàn mềm tùy cấu hình. |
| `pin=CSC14003:3`, `include=CSC13003` | Ghim vào kỳ cụ thể hoặc yêu cầu chọn môn. `include` kèm kỳ cũng tạo ghim. |
| `exclude=CSC13008,CSC13102:6` | Loại môn đầu khỏi mọi kỳ, môn sau chỉ khỏi kỳ 6. |
| `fast_track=1`, `fallback=0` | Bật học vượt, tắt tự tìm phương án nới điều kiện. Mặc định lần lượt là tắt và bật. |
| `m1`, `m2`, `w1`, `w2` | Trọng số mục tiêu. Giữ mặc định nếu người dùng chỉ cần lập lịch thông thường. |

## 6. Khi cần thay dữ liệu hoặc thêm ngành

Dùng JSON UTF-8, giữ đúng mã môn. Chỉ sửa bộ dữ liệu dùng chung khi nhiệm vụ yêu cầu. Khi thử CTĐT riêng bằng Python, có thể dùng `PlanRequest(ctdt=...)` với đường dẫn đã xác minh. Kiểm tra đường dẫn thực tế do `resolve_curriculum_path` trả về vì file không tồn tại có thể dẫn về ngành mặc định. Với đường dẫn tường minh, tên nhận diện là tên file bỏ đuôi. Trong ví dụ mục 3, truyền cùng đường dẫn cho `resolve_curriculum_path(ctdt=...)` và `PlanRequest(ctdt=...)`, đối chiếu `path.resolve()` với file yêu cầu rồi dùng `resolved` làm tên ngành khi kiểm tra kết quả.

### CTĐT và lịch mở môn

- `planner/sources.py` ánh xạ `cntt` tới `Data/curriculum/ctdt_test_cn_cntt.json`, dù thư mục `cn/` cũng có file CNTT. `mmt` dùng `cn/ctdt_cn_mmt_vt.json`. Các ngành còn lại dùng `Data/curriculum/cn/ctdt_cn_<mã>.json`.
- Ví dụ sau minh họa **một nhóm** đủ 4 TC. Khi tạo ngành, nhập đầy đủ các nhóm theo CTĐT chính thức. Kiểm tra môn trùng có cùng tên và số tín chỉ.

```json
{
  "nhom_hoc_phan": [{
    "ma_nhom": "CSN_BB",
    "ten_nhom": "Cơ sở ngành bắt buộc",
    "so_tin_chi_yeu_cau": 4,
    "danh_sach_hoc_phan": [
      {"ma_hoc_phan": "CSC10004", "ten_hoc_phan": "Cấu trúc dữ liệu và giải thuật", "so_tin_chi": 4}
    ]
  }]
}
```

- `curriculum/convert_data.py` dùng `_BB` để gán loại môn. Khi lập ma trận ràng buộc, `build_curriculum_matrices` trong `constraints_engine/preprocessor.py` đánh dấu toàn bộ môn được xét là bắt buộc nếu tổng TC của chúng **nhỏ hơn hoặc bằng** ngưỡng nhóm. Nhóm 6 TC yêu cầu 3 TC vẫn có lựa chọn dù mang hậu tố `_BB`. Nếu tổng TC dưới ngưỡng, kiểm tra thiếu dữ liệu. Chú ý nhóm tự do `CN_TD` và môn thuộc nhiều nhóm.
- `Data/curriculum/ke_hoach_mo_hp.json` là danh sách dạng `[{"cohort":2025,"term":1,"course_id":"CSC10004","course_type":"BB"}]`. Dùng số nguyên cho khóa và kỳ **trong năm**, khác số kỳ toàn khóa của bảng điểm. Khi nhập từ Excel, kiểm tra kết quả của `Data/parsing_excel_to_json.py`, nhất là khóa và kỳ.
- Dịch vụ ưu tiên lịch đúng khóa theo từng môn. Môn thiếu lịch ở khóa đó có thể dùng lịch khóa khác. Nếu cả khóa không có dòng nào, dịch vụ giữ toàn bộ các dòng. Khi đổi niên khóa, kiểm tra cả `max_cohort` suy ra từ dữ liệu lẫn các mốc `2026` trong bộ tiền xử lý. Xác minh kỳ thực tế thay vì thay hàng loạt số năm.
- Môn không có lịch có thể bị loại khỏi tập xếp lịch nhưng vẫn hiện trong `courses`. Cảnh báo `group_mandatory_due_to_no_offering` chỉ phát sinh khi nhóm có môn bị loại và phần còn lại bị coi là bắt buộc toàn bộ. Kiểm tra cả trạng thái `unavailable` và các kỳ còn mở.
- Môn thuộc `TN_TC` thiếu dòng mở riêng được gán các kỳ xuất hiện trong kế hoạch mở môn. Mô hình có mốc mặc định **110 TC tích lũy trước kỳ đăng ký** và giới hạn chọn giữa các phương án tốt nghiệp. Đối chiếu quy định khi áp dụng cho ngành khác.

### Tiên quyết và tương đương

- `Data/curriculum/dependencies.json` có dạng `[{"source":"CSC10004","target":"CSC10006"}]`. Học xong `source` trước `target`. Nếu đích thuộc CTĐT, nguồn cũng phải có. Kiểm tra vòng lặp và quan hệ trùng bằng `prechecks.py`. Khi thiếu file, bộ nạp có thể bỏ qua cả bước kiểm tra này. Dùng `[]` khi đã xác nhận không có quan hệ.
- `Data/curriculum/equivalent_courses.json` chứa các nhóm có `equivalent_id`, `courses`, `credits`, `target_group` và thông tin mô tả. Ví dụ mã cũ `MTH00003` có thể quy về `MTH00005` theo dữ liệu mẫu. Kiểm tra nhóm nhận tín chỉ và tránh xếp lại môn đã được công nhận. Dịch vụ có thể tiếp tục với danh sách rỗng nếu file thiếu hoặc lỗi. Nếu kết quả phụ thuộc vào quy đổi, xác minh file trước khi kết luận.

### Tích hợp và kiểm thử

1. **Ngành mới.** Thêm CTĐT và cập nhật lịch mở môn, tiên quyết, tương đương nếu có. Kiểm tra `limits.major` đúng mã mới. Cập nhật danh sách ngành trong `frontend/index.html`, `MAJORS` ở `frontend/simple/app.js` và nhãn dịch tương ứng. Với khóa mới, kiểm tra `COHORT_OPTIONS` ở `frontend/js/params.js` và các ô chọn ở cả hai giao diện.
2. **Case thử mới.** Chỉ dùng dữ liệu giả. Tạo `tests/cases/test_case_6.json` theo mẫu mục 1, thêm `"case_id": "6"` và tên riêng nếu mã 6 còn trống. Gọi `/api/run?case=6&major=ktpm`. `tests/cases/test_cases.py` đọc các file JSON. Giao diện chính đồng bộ danh sách từ `cases` của API, còn `CASE_OPTIONS` cung cấp giá trị mặc định. CLI vẫn giới hạn case 1–3.
3. **Tránh kết quả cũ.** Khóa cache trong `planner/service.py` không theo dõi thời điểm sửa file case. Chạy tiến trình Python mới hoặc gọi `clear_caches()` trong đúng tiến trình thử. Kiểm tra `cache_hit` và hồ sơ nạp lại. Muốn xem log cục bộ, dùng `PLANNER_DEBUG=1` với dữ liệu giả.
4. **Kiểm thử theo phạm vi.** Chạy lại ví dụ mục 3, thử thêm hồ sơ trống, chỉ rớt, đã học lại, sai mã ngành và thiếu lịch mở môn. Phân biệt lỗi môi trường, thay đổi dữ liệu mẫu và lỗi logic trước khi sửa kỳ vọng.
5. **Nếu đổi định dạng.** Kiểm tra `serialize_plan` và cả hai giao diện khi đổi API. Với file kế hoạch web, kiểm tra cả xuất và nhập, xử lý tương thích khi thay đổi phiên bản. Khi chỉ cần báo cáo khác, chuyển đổi kết quả sau khi giải.

Chạy các bài kiểm tra liên quan đến dữ liệu và hồ sơ bằng lệnh sau.

```bash
python -m pytest tests/test_prechecks.py tests/test_service_equivalence.py tests/test_failed_courses.py tests/test_planner.py
```

Khi thay đổi diện rộng, chạy `python -m pytest`. Để kiểm tra riêng các file trong `cn/`, dùng `python test_all_cn.py` (gọi CLI với case 2 và 3 theo mặc định). Ghi rõ phần đã chạy, kết quả và giới hạn còn lại.

Xem [README](README.md) về cách dùng giao diện và giấy phép GPL-3.0. Dữ liệu mẫu của Khoa CNTT, Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM dùng cho học tập và tham khảo. Xác minh với thông báo chính thức trước khi đăng ký học phần.
