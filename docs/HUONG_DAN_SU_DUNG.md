# Hướng dẫn sử dụng CT Planner

CT Planner giúp xếp các môn còn lại vào từng học kỳ cho tới khi tốt nghiệp, dựa trên môn đã học, chuyên ngành, lịch mở môn và điều kiện tiên quyết.

## 1. Mở web

Bạn có thể dùng một trong hai địa chỉ:

- https://graduation-planner.up.railway.app/
- https://graduation-planner.onrender.com/

Web có 3 giao diện: Simple, Bauhaus và Regular. Nếu mới dùng, bạn có thể chọn Simple để thao tác bằng biểu mẫu và danh sách.

Để chạy trên máy, cần Python 3.11 trở lên. Mở PowerShell trong thư mục dự án và chạy:

```powershell
python -m pip install -r requirements.txt
$env:PYTHONUTF8=1
python web_app.py
```

Sau đó mở `http://127.0.0.1:8000/`. Simple nằm ở `http://127.0.0.1:8000/simple/index.html`.

## 2. Bắt đầu với dữ liệu của bạn

1. Mở Menu nếu dùng Bauhaus hoặc Regular, hoặc bấm Nhập môn đã học nếu dùng Simple.
2. Nhập các môn đã học từ portal hoặc từ tệp theo mục 3.
3. Kiểm tra đúng Khóa và Chuyên ngành của mình.
4. Đợi web tính xong, xem các môn theo từng học kỳ.
5. Ghim, gỡ hoặc thêm môn nếu muốn điều chỉnh, rồi lưu lộ trình thành tệp.

Web có dữ liệu sinh viên mẫu để xem thử. Dữ liệu mẫu không phải bảng điểm của bạn. Simple có dòng thông báo trên lộ trình khi đang xem mẫu.

Hiện có các khóa K2023 đến K2026 và 9 ngành: CNTT, KTPM, KHMT, ATTT, HTTT, KHDL, CNGT, MMT & VT và TGMT.

## 3. Nhập các môn đã học

### Lấy từ portal HCMUS

1. Mở Menu hoặc Nhập môn đã học.
2. Nhấn `Ctrl+Shift+B` để hiện thanh dấu trang của trình duyệt.
3. Kéo nút HCMUS Import Courses lên thanh dấu trang. Chỉ cần làm một lần. Không bấm nút này ngay trong web planner.
4. Đăng nhập `https://new-portal3.hcmus.edu.vn`.
5. Bấm dấu trang vừa tạo. Planner mở ở tab mới với dữ liệu lấy từ portal.
6. Chọn đúng Khóa và Chuyên ngành, rồi bấm Xác nhận và nhập môn. Web chỉ nhập sau khi bạn xác nhận.

Nếu không kéo được nút, bấm Sao chép mã, tạo dấu trang mới và dán mã vào ô địa chỉ của dấu trang đó.

Nếu trình duyệt chặn tab mới, cho phép cửa sổ bật lên rồi bấm lại dấu trang trên portal. Nếu không khớp môn nào, kiểm tra Khóa và Chuyên ngành. Nếu không đọc được dữ liệu, lấy lại từ portal. Đóng phần xác nhận sẽ không nhập dữ liệu mới.

### Nhập từ tệp

- Simple: mở Nhập môn đã học, bấm Chọn tệp.
- Bauhaus và Regular: mở Menu, chọn hoặc kéo thả tệp vào mục 2.

Web nhận CSV, JSON hồ sơ sinh viên và JSON lộ trình đã lưu. Có thể tạo tệp CSV mã hóa UTF-8 theo mẫu:

```csv
course_id,term,score
CSC10004,1,7.5
MTH00009,2,4
```

`course_id` là mã môn, `term` là số thứ tự học kỳ từ khi nhập học, `score` là điểm thang 10. Ví dụ kỳ 4 của hệ 3 kỳ mỗi năm là kỳ đầu của năm thứ hai. Web cũng nhận GPA.csv từ GPABookmarklet.

Điểm từ 5 trở lên là đạt, dưới 5 là rớt. Nếu điểm trống và không có ghi chú rớt, web hiện tính môn đó là đã đạt. Hãy bỏ môn đang học chưa có kết quả khỏi tệp nếu muốn lập lộ trình chỉ từ các môn đã đậu.

Tệp JSON hồ sơ sinh viên có thể viết như sau:

```json
{
  "cohort": 2025,
  "completed_courses": {"CSC10004": 1},
  "failed_courses": {"MTH00009": 2}
}
```

`completed_courses` là môn đã đạt, `failed_courses` là môn rớt. Số sau mã môn là kỳ đã học môn đó. Mã môn cần đúng với dữ liệu của ngành bạn chọn. Đọc thông báo sau khi nhập để biết có môn nào không khớp.

### Xóa môn đã nhập

Mở lại Nhập môn đã học hoặc Menu, bấm Xóa môn đã nhập. Việc này xóa dữ liệu nhập trong planner, không thay đổi bảng điểm trên portal hay tệp gốc trên máy. Hãy lưu lộ trình trước nếu muốn giữ lại.

## 4. Đổi ngôn ngữ và giao diện

Bấm nút bánh răng, chọn Tiếng Việt hoặc English, và chọn Simple, Bauhaus hoặc Regular.

Các lựa chọn lộ trình được chuyển theo khi đổi giao diện. Nên lưu thành tệp trước nếu cần giữ chính xác một phương án để mở lại sau. Trong đồ thị tiên quyết, quay về danh sách môn trước khi mở cài đặt.

## 5. Giao diện Simple

### Lập lộ trình

1. Chọn Khóa và Chuyên ngành.
2. Nhập môn đã học, hoặc dùng sinh viên mẫu để xem thử.
3. Mở Tùy chọn khác để chọn mẫu khác, đổi tín chỉ tối thiểu, tối đa hoặc tổng số học kỳ.
4. Bấm Lập lộ trình.

Lưu ý: nút Lập lộ trình tính lại từ đầu, xóa các ghim và các lựa chọn gỡ môn trước đó. Chọn sinh viên mẫu khác sẽ chuyển khỏi dữ liệu môn đã nhập của bạn.

### Xem và sửa môn

Có hai tab: Theo học kỳ và Theo nhóm môn. Nếu chưa thấy nút trên thẻ môn, rê chuột hoặc dùng phím Tab để chọn nút.

| Thao tác | Cách dùng |
|---|---|
| Xem lý do | Bấm nút i trên thẻ môn. |
| Gỡ môn | Bấm nút gỡ trên thẻ. Mở Môn đã gỡ cuối trang để hoàn tác. |
| Ghim môn | Ở tab Theo nhóm môn, bấm nút hình ghim, chọn kỳ. Bấm lại để bỏ ghim. |
| Thêm môn vào kỳ | Bấm + Thêm môn dưới kỳ, tìm mã hoặc tên, lọc nhóm nếu cần rồi bấm Thêm. |

Web tính lại khi thay đổi môn. Nếu thay đổi không thực hiện được, đọc thông báo và thử kỳ khác hoặc bỏ bớt ghim.

### Môn rớt

Môn được xếp học lại có chữ (học lại). Một số môn tự chọn rớt có thể không cần học lại nếu đã có phương án đáp ứng chương trình. Chúng nằm trong Môn rớt không xếp học lại. Muốn học một môn trong đó, bấm nút ghim và chọn kỳ.

## 6. Giao diện Bauhaus và Regular

Hai giao diện có cùng cách thao tác, khác màu sắc và cách trình bày.

### Menu và các cách xem

Khi mở địa chỉ gốc không có tham số, Menu tự hiện. Menu dùng để nhập môn, chọn Khóa và Chuyên ngành, mở tệp, lưu và in. Bấm nút đóng hoặc nhấn `Esc` để đóng, bấm Menu để mở lại.

| Cách xem | Cách mở | Nội dung |
|---|---|---|
| Theo nhóm môn | Màn hình ban đầu hoặc nút Theo nhóm môn | Các môn chia theo nhóm của chương trình đào tạo. |
| Theo học kỳ | Nút Theo học kỳ | Các môn từng kỳ, kỳ cuối ở phía trên. |
| Đồ thị tiên quyết | Nút Đồ thị tiên quyết | Quan hệ giữa môn học trước và môn học sau. |

Ở đầu danh sách nhóm môn, cuộn lên tiếp cũng chuyển sang cách xem theo học kỳ.

### Ghim, loại và thêm môn

- Ghim: bấm nút hình ghim trên môn và chọn kỳ hợp lệ nếu web hỏi. Bấm lại để bỏ ghim.
- Loại: bấm nút loại trên thẻ môn. Trong cách xem theo học kỳ, chỉ loại khỏi kỳ đó. Trong cách xem theo nhóm, loại khỏi toàn lộ trình.
- Hoàn tác: bấm nút xóa trên mục tương ứng trong hàng môn đã ghim hoặc đã loại ở đầu trang. Có nhiều mục thì có nút xóa tất cả.
- Thêm: trong cách xem theo học kỳ, bấm thẻ Thêm môn, tìm theo mã hoặc tên rồi chọn môn.

Thêm hoặc ghim môn vẫn phải thỏa tiên quyết, lịch mở môn và giới hạn của lộ trình. Nếu web không giữ được thay đổi, đọc thông báo lỗi.

### Ẩn môn và xem lý do

- Trong cách xem theo nhóm, tắt Ẩn môn không mở để xem cả môn không có lịch mở phù hợp.
- Trong cách xem theo học kỳ, tắt Ẩn môn chưa chọn để xem cả môn ngoài lộ trình hiện tại.
- Bật Hiện lý do để xem vì sao từng môn được xếp vào kỳ đó.

Dải Trạng thái môn giải thích màu: Đạt, Rớt, Đã xếp, Chưa chọn, Không mở và Đường quan trọng. Màu khác nhau giữa hai giao diện nên đọc chú thích ngay trên trang.

Không mở nghĩa là không có lịch mở trong phạm vi lộ trình hoặc chỉ mở ở các kỳ đã qua. Đường quan trọng đánh dấu chuỗi môn ảnh hưởng tới tiến độ tốt nghiệp.

### Chỉnh thông số

Bảng Thông số ở phía dưới được mở sẵn. Thu gọn hoặc mở lại bằng nút ở đầu bảng. Khóa và Chuyên ngành được chọn trong Menu.

| Mẫu có sẵn | Tín chỉ mỗi kỳ | Mục đích |
|---|---|---|
| Mặc định | 10 đến 20 | Ưu tiên xếp sớm các môn quan trọng. |
| Cân bằng | 10 đến 18 | Ưu tiên tải học đều hơn, mức lý tưởng 14 tín chỉ. |
| Tải nhẹ | 10 đến 14 | Ưu tiên tải học nhẹ, mức lý tưởng 10 tín chỉ. |

Mở Nâng cao để chọn sinh viên mẫu và chỉnh thêm:

| Mục | Ý nghĩa |
|---|---|
| Số học kỳ | Tổng số kỳ từ khi nhập học, gồm cả kỳ đã học. |
| Tín chỉ tối thiểu, tối đa | Giới hạn tải học mỗi kỳ theo các điều kiện của bộ lập kế hoạch. |
| Tín chỉ lý tưởng | Mức tải muốn hướng tới khi cân bằng các kỳ. |
| Early (M1) | Tăng để ưu tiên xếp sớm các môn quan trọng. |
| Balance (M2) | Tăng để ưu tiên tải tín chỉ gần mức lý tưởng. |
| Depth (w1) | Tăng để ưu tiên môn có nhiều môn phụ thuộc phía sau. |
| Rarity (w2) | Tăng để ưu tiên môn ít kỳ mở hơn. |

Web tự tính lại khi đổi thông số. Nếu chưa quen, dùng một mẫu rồi chỉ chỉnh số kỳ và giới hạn tín chỉ. Chọn sinh viên mẫu khác sẽ chuyển khỏi dữ liệu môn đã nhập của bạn.

### Đồ thị tiên quyết

- Chọn 2D hoặc 3D để đổi cách nhìn.
- Bấm nút cộng hoặc trừ, hoặc dùng con lăn chuột để phóng to, thu nhỏ.
- Dùng phím mũi tên hoặc `W A S D` để di chuyển vùng nhìn.
- Khi bị lạc vị trí, bấm nút đưa toàn bộ đồ thị vào khung nhìn. Bauhaus ghi FIT; trong Regular, nút này nằm cạnh nút thu nhỏ.
- Bấm một môn để xem quan hệ tiên quyết và thao tác ghim, loại. Nhấn `Esc` để bỏ chọn môn.
- Bấm Về danh sách môn để thoát đồ thị.

Đồ thị cần trình duyệt có WebGL 2. Nếu không hỗ trợ, vẫn có thể xem theo nhóm môn hoặc học kỳ.

## 7. Lưu, mở lại và in

| Việc cần làm | Simple | Bauhaus và Regular |
|---|---|---|
| Lưu để làm tiếp | Lưu lộ trình | Menu, mục 3, Lưu lộ trình (.json). |
| Mở tệp đã lưu | Mở lộ trình | Menu, mục 2, chọn hoặc kéo thả tệp JSON. |
| In hoặc lưu PDF | In / PDF | Menu, mục 3, In / lưu PDF. |

JSON lưu thông số, môn đã đạt, môn rớt, ghim, môn đã loại và lịch xếp môn. Có thể chép sang máy khác để mở lại. Khi mở, web kiểm tra với dữ liệu chương trình hiện tại. Nếu báo tệp không còn phù hợp, đọc cảnh báo và tính lại trước khi sử dụng.

Để lưu PDF, bấm nút in rồi chọn Save as PDF hoặc Lưu dưới dạng PDF trong hộp thoại trình duyệt. Bản in là bảng môn theo kỳ. Có thể nhấn `Ctrl+P`.

Nếu web báo đang tính, lộ trình cũ hoặc chưa hợp lệ, đợi tính xong hoặc tính lại trước khi lưu hay in. PDF dùng để đọc và in; muốn mở lại để sửa trong planner, hãy giữ JSON.

## 8. Khi gặp vấn đề

**Không lập được lộ trình:** Đọc lý do và gợi ý trên trang. Thử bỏ ghim, hoàn tác môn đã loại, tăng số kỳ hoặc trần tín chỉ theo gợi ý. Các thông số đang chọn có thể không đủ để xếp hết môn.

**Web tính lâu:** Đợi thông báo tính xong. Trường hợp nhiều điều kiện cần thêm thời gian. Nếu báo lỗi kết nối, kiểm tra mạng rồi thử lại.

**Môn muốn thêm không xuất hiện:** Kiểm tra ngành, mã môn, lịch mở và tiên quyết. Ở giao diện chính, thử tắt các tùy chọn ẩn môn.

**Tải lại trang có mất không:** Simple lưu trạng thái trong trình duyệt. Bauhaus và Regular giữ lựa chọn trong địa chỉ trang; tải lại cùng địa chỉ sẽ dùng lại các lựa chọn đó. Nhập lại địa chỉ gốc không có tham số sẽ về mặc định. Hãy lưu JSON để giữ lâu dài hoặc chuyển máy.

**Môn chưa có điểm lại được tính đạt:** Web hiện xử lý điểm trống như vậy. Bỏ môn đó khỏi tệp rồi nhập lại, hoặc chỉ nhập môn có kết quả chính thức.

**Có thể dùng để đăng ký học phần ngay không:** Đây là công cụ tham khảo. Trước khi đăng ký, kiểm tra lịch mở môn, điều kiện học phần và quy định chính thức của trường. Tổng tín chỉ có thể gồm môn dự kiến, không có nghĩa bạn đã tích lũy đủ ở hiện tại.
