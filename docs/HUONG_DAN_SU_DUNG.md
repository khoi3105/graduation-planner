# Hướng dẫn sử dụng web Lộ trình học tập

Web giúp bạn xếp các môn còn lại vào từng học kỳ cho tới khi tốt nghiệp. Có 3 giao diện: **Simple**, **Bauhaus** và **Regular**.

## Phần chung

### Mở web
Trong thư mục dự án, chạy (PowerShell, dòng đầu chỉ cần cho lần đầu):

```
pip install ortools networkx numpy
$env:PYTHONUTF8=1
python web_app.py
```

- Bauhaus và Regular: `http://127.0.0.1:8000/`
- Simple: `http://127.0.0.1:8000/simple/index.html`

### Đổi ngôn ngữ và giao diện
Bấm nút **bánh răng** ở góc trên bên phải, chọn **Ngôn ngữ** hoặc **Giao diện**. Lộ trình đang làm được giữ nguyên khi đổi.

### Lấy điểm từ portal
1. Nhấn `Ctrl+Shift+B` để hiện thanh dấu trang.
2. Kéo nút **HCMUS Import Scores** lên thanh đó (làm một lần). Nút nằm trong **Nhập điểm** (Simple) hoặc **Menu** (Bauhaus, Regular).
3. Đăng nhập `new-portal3.hcmus.edu.vn`.
4. Bấm dấu trang vừa tạo. Tab mới mở ra với lộ trình của bạn, đúng giao diện nơi bạn lấy nút.

Nếu trình duyệt chặn cửa sổ bật lên, hãy cho phép rồi bấm lại.

Cũng có thể nạp tệp điểm `.json` hoặc `.csv` ở cùng chỗ đó.

> Lưu ý: môn **đang học, chưa có điểm** hiện được tính là đã đạt.

## Giao diện Simple (dễ dùng nhất)

### Lập lộ trình
1. Chưa nhập điểm thì chọn một sinh viên mẫu ở ô **Sinh viên**.
2. Chọn **Chuyên ngành**.
3. Muốn đổi tín chỉ mỗi kỳ hoặc số kỳ: mở **Tùy chọn khác**.
4. Bấm **Lập lộ trình** (nút này tính lại từ đầu, xóa môn đã ghim và đã gỡ).

### Xem và chỉnh
Có 2 tab: **Theo học kỳ** và **Theo nhóm môn**. Rê chuột vào một môn để thấy nút:

| Nút | Tác dụng |
|---|---|
| **i** | Xem vì sao môn được xếp ở đó |
| **✕** | Gỡ môn (hoàn tác ở mục **Môn đã gỡ** cuối trang) |
| **📌** | Ghim môn vào một kỳ (ở tab Theo nhóm môn). Bấm lại để bỏ ghim |

Thêm môn vào một kỳ: bấm **+ Thêm môn** dưới kỳ đó, tìm hoặc lọc theo nhóm, rồi bấm **Thêm**.

### Môn rớt
- Môn cần học lại có chữ **(học lại)**.
- Môn tự chọn rớt mà không cần học lại nằm ở mục **Môn rớt không xếp học lại**. Muốn học thì bấm 📌.

### Xóa điểm đã nhập
**Nhập điểm** → **Xóa điểm đã nhập**.

## Giao diện Bauhaus và Regular

Hai giao diện thao tác giống nhau, chỉ khác hình thức.

### Bắt đầu
Mở trang gốc thì bảng **Menu** tự bật. Chọn **Sinh viên mẫu**, **Khóa**, **Chuyên ngành** hoặc nhập điểm, rồi đóng bằng **×** hoặc `Esc`. Mở lại bằng nút **Menu**.

### Ba cách xem
| Cách xem | Mở bằng | Dùng để |
|---|---|---|
| Theo nhóm môn | Màn hình đầu | Xem toàn bộ môn trong chương trình |
| Theo học kỳ | Nút **Theo học kỳ** | Xem mỗi kỳ học gì (kỳ cuối nằm trên cùng) |
| Đồ thị tiên quyết | Nút **Đồ thị tiên quyết** | Xem môn nào phải học trước môn nào |

Ở đầu danh sách nhóm môn, cuộn lên tiếp cũng chuyển sang học kỳ.

### Chỉnh lộ trình
Mỗi thẻ môn có hai nút:
- **Ghim:** giữ môn ở một kỳ. Nếu có nhiều kỳ hợp lệ, web hỏi bạn chọn kỳ nào.
- **×:** loại môn. Ở màn hình học kỳ là loại khỏi kỳ đó, ở màn hình nhóm môn là loại khỏi cả chương trình.

Môn đã ghim và đã loại hiện thành hàng ở đầu trang. Bấm **×** trên từng mục để bỏ.

Ở màn hình học kỳ:
- Thẻ **Thêm môn** để thêm môn vào kỳ đó.
- **Ẩn môn chưa chọn:** bật hoặc tắt các môn không nằm trong lộ trình.
- **Hiện lý do:** xem vì sao môn được xếp như vậy.

### Chú thích màu
Dải **Trạng thái môn** phía dưới: Đạt, Rớt, Đã xếp, Chưa chọn, Không mở, Đường quan trọng (môn học trễ sẽ làm tốt nghiệp trễ).

### Thông số
Bảng **Thông số** góc dưới bên phải (bấm **+**):
- Chọn mẫu có sẵn: **Mặc định**, **Cân bằng**, **Tải nhẹ**.
- Hoặc kéo thanh trượt để đổi số tín chỉ tối thiểu, tối đa và các ưu tiên.

### Đồ thị tiên quyết
- Chuyển **2D / 3D** ở góc trên bên phải.
- Phóng to, thu nhỏ bằng **+ / −**. Di chuyển bằng phím mũi tên hoặc `W A S D`.
- Bấm vào một môn để ghim hoặc loại.
- Quay lại bằng **Về danh sách môn**. Muốn đổi cài đặt thì quay lại trước, vì nút bánh răng không có ở đồ thị.

## Câu hỏi thường gặp

**Tải lại trang có mất dữ liệu không?** Simple lưu trong trình duyệt. Bauhaus và Regular giữ lựa chọn trong địa chỉ trang, nên tải lại (F5) vẫn còn, nhưng gõ lại địa chỉ gốc sẽ về mặc định.

**Web tính lâu?** Trường hợp khó cần thêm thời gian, bạn chờ một chút.

**Báo không lập được lộ trình?** Đọc lý do trong khung báo lỗi, thường là số kỳ quá ít hoặc tín chỉ mỗi kỳ quá thấp. Thử bỏ bớt môn đã ghim hoặc đã loại.
