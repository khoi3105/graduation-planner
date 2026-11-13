# 📚 ĐẶC TẢ KỸ THUẬT: QUY ĐỔI & ÁNH XẠ HỌC PHẦN TƯƠNG ĐƯƠNG (EQUIVALENCE MAPPING)
**Môn học:** CSC10014 – Tư duy tính toán (Computational Thinking)  
**Tác giả phụ trách:** Ngọc (Module 4 & Equivalence Engine)  
**Tài liệu tham khảo chính thức:** [Quy định học phần tương đương - ĐH KHTN ĐHQG-HCM](https://www.ctda.hcmus.edu.vn/wp-content/uploads/2024/01/CLC_Danh-sach-hoc-phan-tuong-duong.pdf)

---

## 1. BỐI CẢNH & Ý NGHĨA THỰC TIỄN
Trong chương trình đào tạo tín chỉ tại Trường ĐH Khoa học Tự nhiên:
1. **Học ghép Đại trà - CLC - TCTA:** Sinh viên hệ Chất lượng cao/Đề án có thể học lớp Đại trà (hoặc ngược lại) khi bị trùng lịch hoặc trường không mở lớp đúng hệ. Hai môn khác mã nhưng được công nhận tương đương.
2. **Chuyển tiếp qua các khóa tuyển sinh (K2020 $\leftrightarrow$ K2025):** Mã môn thay đổi theo thời gian (ví dụ: `CSC10001` đổi thành `CSC10012`).
3. **Môn Chuyên ngành Tự chọn (`CN_TC`):** Sinh viên có thể chọn học môn chuyên ngành định hướng khác nếu môn đó được công nhận thay thế tương đương.

---

## 2. MÔ HÌNH TOÁN HỌC TÍCH HỢP CP-SAT SOLVER

Giả sử có tập hợp các nhóm môn tương đương $\mathcal{E} = \{ E_1, E_2, \dots, E_m \}$.  
Mỗi nhóm tương đương $E_k = \{ c_{k1}, c_{k2}, \dots, c_{kn} \}$ đại diện cho các môn học có thể thay thế cho nhau.

### 2.1. Ràng buộc 1: Tính loại trừ - Không học trùng lặp (Mutual Exclusion - SOS1)
Sinh viên **không được phép** học nhiều hơn một môn trong cùng một nhóm tương đương để lấy tín chỉ 2 lần:
$$\sum_{c \in E_k} y_c \le 1 \quad \forall E_k \in \mathcal{E}$$
*Trong đó $y_c \in \{0, 1\}$ là biến quyết định môn $c$ có được hoàn thành hay không.*  
*(Quy tắc này kế thừa trực tiếp từ Bit 5: `MUTUALLY_EXCLUSIVE`).*

### 2.2. Ràng buộc 2: Thỏa mãn chuẩn đầu ra CTĐT (Group Coverage)
Nếu một môn bắt buộc $c_{\text{req}}$ có nhóm tương đương $E_k$ chứa nó, điều kiện hoàn thành môn bắt buộc chuyển thành:
$$\sum_{c \in E_k} y_c \ge 1$$
Sinh viên chỉ cần đỗ **ít nhất một** môn trong nhóm $E_k$ là được công nhận hoàn thành môn bắt buộc đó.

Đối với nhóm Tự chọn chuyên ngành (`CN_TC`):  
Tín chỉ đóng góp của nhóm tương đương $E_k$ vào nhóm $g$ được tính là:
$$W(E_k) = \sum_{c \in E_k} W_c \cdot y_c \le W_{\max}(E_k)$$
Đảm bảo khi đỗ một môn tương đương, số tín chỉ $W_c$ được cộng trực tiếp vào tiến độ của nhóm CTĐT đích (`target_group`).

### 2.3. Ràng buộc 3: Hợp nhất Lịch mở môn (Expanded Offering Windows)
Nếu sinh viên chưa hoàn thành nhóm tương đương $E_k$, cơ hội học môn của sinh viên tại học kỳ $t$ được mở rộng thành:
$$O_{E_k, t} = \bigvee_{c \in E_k} O_{c, t}$$
Nếu môn $A$ đóng lớp ở kỳ $t$ nhưng môn tương đương $B$ mở lớp, sinh viên hoàn toàn có thể đăng ký $B$ để trả nợ.

### 2.4. Ràng buộc 4: Xử lý môn đã đỗ trong quá khứ (Historical Transcript)
Nếu sinh viên đã có điểm đỗ môn $c \in E_k$ trong quá khứ ($P_c = 1$):
* Toàn bộ các môn $c' \in E_k \setminus \{c\}$ tự động bị cấm xếp lịch ở tương lai:
  $$x_{c', t} = 0 \quad \forall t, \quad y_{c'} = 0$$
* Môn $c$ được ghi nhận hoàn thành: $y_c = 1$.

---

## 3. CẤU TRÚC DỮ LIỆU TỆP `mvp/equivalent_courses.json`

```json
[
  {
    "equivalent_id": "EQ_008",
    "name": "Giải tích B1 / Vi tích phân 1B / Vi tích phân 1",
    "target_group": null,
    "credits": 3,
    "courses": ["MTH00005", "MTH00003", "TTH026"],
    "description": "STT 8 - Danh mục các học phần tương đương/thay thế - CTĐT Chất lượng cao ngành CNTT (Khoa CNTT, 01/08/2023)."
  }
]
```

* Tệp gồm 140 nhóm, chép theo đúng 141 dòng của danh mục chính thức (STT 13 gộp vào STT 14). Mỗi nhóm liệt kê mã mới nhất trước: HP03, HP02, HP01.
* `target_group: null` nghĩa là tín chỉ được tính vào nhóm CTĐT của môn trong nhóm đang có mặt trong danh mục (nhóm này khác nhau theo từng chuyên ngành).
* Hai quan hệ không phải 1-1 trong danh mục **chưa được mô hình hóa**: STT 1 (BAA00001 được thay bằng cả ba môn BAA00101 + BAA00102 + BAA00103) và STT 16-17 (CSC00004 thay chung cho CSC00001 và CSC00002).
* Danh mục ban hành ngày 01/08/2023 nên chưa có các mã môn mới của khóa 2025 (ví dụ `CSC10012`).

---

## 4. HƯỚNG DẪN TÍCH HỢP CODE
1. **Tại `mvp/schema.py`:** Khai báo dataclass `EquivalentGroup(equivalent_id, name, target_group, credits, courses)`.
2. **Tại `constraints_engine/preprocessor.py`:** Nạp `equivalent_courses.json`, bổ sung ma trận ánh xạ tương đương vào `data_bundle`.
3. **Tại `constraints_engine/constraints/constraints_mutually_exclusive.py`:** Thêm các ràng buộc $\sum_{c \in E_k} y_c \le 1$.
4. **Tại `constraints_engine/constraints/constraints_curriculum.py`:** Ánh xạ tín chỉ môn tương đương vào đúng nhóm mục tiêu.
