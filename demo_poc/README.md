# 🎓 ĐỒ ÁN TƯ DUY TÍNH TOÁN (CSC10014) - NHÓM 3
## ĐỀ TÀI: HỆ THỐNG QUY HOẠCH LỘ TRÌNH HỌC TẬP CÁ NHÂN HÓA VÀ TỰ ĐỘNG GIẢI THÍCH (EXPLAINABLE CURRICULUM SCHEDULING)

* **Giảng viên hướng dẫn:** TS. Lê Trung Hoàng
* **Môn học:** CSC10014 – Tư duy tính toán (Computational Thinking)
* **Khoa:** Công nghệ Thông tin – Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM (CTĐT Khóa 2025)

---

## ⚠️ 1. TUYÊN BỐ QUAN TRỌNG VỀ DỮ LIỆU (DISCLAIMER - ĐỌC KỸ TRƯỚC KHI XEM CODE)

> ### 📢 LƯU Ý DÀNH CHO CẢ NHÓM VÀ NGƯỜI ĐỌC:
> Các con số về **số lượng môn học (9 môn)** và **khung tín chỉ (4 – 8 tín chỉ/kỳ)** trong bản demo này là **dữ liệu mô phỏng có chủ đích theo phương pháp "Mô hình thu nhỏ" (Toy Model / Proof of Concept)**, hoàn toàn **KHÔNG PHẢI** là sai sót và **KHÔNG ÁNH XẠ 1:1** theo quy chế tín chỉ thực tế của Trường ĐH Khoa học Tự nhiên.

### ❓ Vì sao trường quy định tối thiểu 14 tín chỉ/kỳ mà mô hình lại chỉ để 4 – 8 tín chỉ?

| Tiêu chí | Quy định thực tế tại HCMUS | Dữ liệu Mô hình thu nhỏ (`demo_poc/`) | Lý do thiết kế của nhóm (Rất quan trọng) |
| :--- | :--- | :--- | :--- |
| **Quy mô môn học** | **183 môn học** trong CTĐT | **9 môn học cốt lõi** | Với 9 môn, bất kỳ ai cũng có thể **kiểm chứng bằng tay (White-box verification)** 100% đường đi của từng môn. |
| **Sàn & Trần tín chỉ mỗi kỳ** | **Tối thiểu 14 TC – Tối đa 24 TC/kỳ** (khoảng 4 – 7 môn/kỳ) | **Tối thiểu 4 TC – Tối đa 8 TC/kỳ** (khoảng 1 – 2 môn/kỳ) | Thực tế mỗi môn thường có 3–4 tín chỉ. Nếu đặt trần 24 TC như thực tế thì một kỳ chứa được tận 6–7 môn, khiến bài toán "xếp ba lô" (Knapsack) mất đi tính thách thức khi demo. **Nhóm cố ý hạ trần xuống 8 TC (tương đương 2 môn/kỳ)** để buộc thuật toán phải giải quyết bài toán: *Đầy tải kỳ này thì phải dời môn nào sang kỳ sau mà không làm trôi môn chu kỳ?* |
| **Thời gian lộ trình** | 8 – 12 học kỳ (4 – 6 năm) | **4 học kỳ** (tương đương 2 năm đầu) | Đủ để chứng minh một chuỗi găng (Critical Path) phụ thuộc liên tục qua 4 tầng: $\text{NMLT} \rightarrow \text{KTLT} \rightarrow \text{CTDL} \rightarrow \text{CSDL}$. |
| **Bản chất toán học** | Chu kỳ mở HK1, HK2 | Giữ nguyên: Kỳ 1, 3 (HK1) và Kỳ 2, 4 (HK2) | **Bảo toàn nguyên vẹn 100% tính chất chu kỳ mở môn thực tế của nhà trường.** |

👉 **Kết luận:** Đây là phương pháp luận khoa học chuẩn mực trong nghiên cứu: **Chứng minh tính đúng đắn trên mô hình tối tiểu (Minimal Working Example) trước khi mở rộng quy mô (Scale-up) ở giai đoạn cuối kỳ.**

---

## 📌 2. BỐI CẢNH VÀ VẤN ĐỀ THỰC TẾ (PROBLEM CONTEXT)

Sinh viên theo học hệ thống tín chỉ thường xuyên gặp phải 3 khó khăn mang tính cấu trúc:
1. **Chuỗi tiên quyết đan xen (DAG - Directed Acyclic Graph):** Các môn học phụ thuộc chặt chẽ lẫn nhau. Rớt một môn tiên quyết từ năm nhất có thể kéo theo việc bị hoãn hàng loạt môn ở năm 3 và năm 4.
2. **Cửa sổ mở môn theo chu kỳ (Modulo-Time Windows):** Rất nhiều môn chuyên ngành **mỗi năm nhà trường chỉ mở 1 lần** (hoặc chỉ mở HK1, hoặc chỉ mở HK2). Nếu sinh viên bỏ lỡ hoặc không kịp đăng ký, sinh viên buộc phải đợi tròn **1 năm sau** mới mở lại $\rightarrow$ Đây là nguyên nhân hàng đầu khiến sinh viên bị trễ hạn tốt nghiệp.
3. **Giới hạn tải học tập (Knapsack Capacity):** Mỗi kỳ bị chặn trên bởi trần tín chỉ. Sinh viên không thể đăng ký dồn tất cả các môn vào một kỳ.

---

## 🏗️ 3. HAI CẤP ĐỘ GIẢI PHÁP: MACRO VÀ MICRO

Hệ thống kết nối giữa **Tầm nhìn Chiến lược 4 năm** và **Hành động Tác nghiệp từng kỳ**:

### 1. Tầng MACRO (Chiến lược toàn khóa)
- Hệ thống nhìn toàn bộ bức tranh 4 năm (hoặc 4 kỳ demo).
- Sử dụng mô hình toán Lập trình ràng buộc (**CP-SAT**) để tìm một phương án xếp lịch khả thi, đảm bảo sinh viên hoàn thành toàn bộ môn học trong thời gian ngắn nhất, không bao giờ vi phạm tiên quyết hay trần tín chỉ.
- **Tự sinh lời giải thích (Explainability):** Với mỗi môn được xếp, hệ thống tự động giải trình lý do (ví dụ: do tiên quyết bắt buộc, hay do kỳ trước đã đầy tải tín chỉ).

### 2. Tầng MICRO (Tác nghiệp tại cổng Portal đăng ký môn)
- Khi bước vào đầu mỗi học kỳ, nhà trường mở cổng portal với một danh sách các lớp học phần hiện có.
- Hệ thống đối chiếu danh sách môn trên portal với kế hoạch dài hạn của Macro để đưa ra khuyến nghị:
  - **Môn BẮT BUỘC CHỌN NGAY:** Là môn mà nếu bỏ qua ở kỳ này, kỳ kế tiếp trường sẽ **đóng lớp** (môn mở 1 năm/lần), sinh viên sẽ bị trôi môn và trễ tiến độ.
  - **Môn CÓ THỂ HOÃN LẠI:** Là môn mà kỳ kế tiếp trường **vẫn tiếp tục mở lớp** (môn mở quanh năm), nên có thể nhường chỗ trong ba lô tín chỉ cho môn cấp bách hơn.

---

## 💡 4. PHƯƠNG PHÁP LUẬN VÀ GIẢI THUẬT CỐT LÕI

Hệ thống kết hợp 2 kỹ thuật nền tảng của Khoa học máy tính:

```
[ Dữ liệu JSON ] 
      │
      ▼
[ BƯỚC 1: DUYỆT ĐỒ THỊ (Topological Sort & Critical Path) ]
      │  - Nhóm tự hiện thực bằng Python thuần O(V + E)
      │  - Kiểm tra chu trình (Cycle detection)
      │  - Tính thời gian sớm nhất (ES), muộn nhất (LS), độ chùng (Slack)
      │  - Tính điểm mở khóa tương lai (Unlock Score)
      ▼
[ BƯỚC 2: BỘ GIẢI RÀNG BUỘC (Google OR-Tools CP-SAT) ]
      │  - Lập trình ràng buộc số nguyên (Constraint Programming)
      │  - Cơ chế học từ xung đột (CDCL) đảm bảo tìm ra nghiệm tối ưu toàn cục
      │  - Không bao giờ rơi vào ngõ cụt như thuật toán tham lam (Greedy)
      ▼
[ BƯỚC 3: ENGINE TỰ ĐỘNG GIẢI THÍCH (Explainable Decision Engine) ]
         - Đối chiếu kết quả với các ràng buộc để sinh văn bản giải thích tự động (0% hardcode)
```

---

## 📂 5. KIẾN TRÚC DỮ LIỆU HƯỚNG DỮ LIỆU (DATA-DRIVEN)

Mã nguồn được tổ chức tách biệt hoàn toàn giữa **Dữ liệu (JSON)** và **Giải thuật (Python)**:

```text
ComputationalThinking_Group3/
├── README.md               <-- Tài liệu này (Bối cảnh, giải thích dữ liệu cho cả nhóm)
├── .gitignore              <-- Chặn các file rác môi trường
└── demo_poc/               <-- THƯ MỤC BẢN DEMO THU NHỎ (PoC)
    ├── README.md           <-- Thuyết minh chi tiết dữ liệu mẫu
    ├── courses.json        <-- 9 môn học, số tín chỉ, các kỳ trường mở lớp
    ├── dependencies.json   <-- Đồ thị tiên quyết (DAG)
    ├── regulations.json    <-- Bảng quy chế (trần tín chỉ, số kỳ tối đa)
    ├── student.json        <-- Hồ sơ sinh viên mẫu (môn đã đậu, portal kỳ 3)
    └── main.py             <-- Engine giải thuật: Topo + CP-SAT + Tự sinh giải thích
```

---

## 🎯 6. CÂU HỎI THƯỜNG GẶP KHI PHẢN BIỆN (DÀNH CHO CẢ NHÓM)

### ❓ 1. Nếu Thầy Cô hoặc bạn nhóm khác hỏi: "Tại sao trường mở tối thiểu 14 tín chỉ mà trong demo chỉ để 8 tín chỉ?"
* **Trả lời:** Đây là thiết kế mô hình thu nhỏ có chủ đích (Toy Model). Vì demo chỉ có 9 môn (khoảng 3–4 tín chỉ/môn), nếu để trần 24 tín chỉ như thực tế thì chỉ cần 1 kỳ là nhét hết toàn bộ các môn, bài toán tối ưu hóa ba lô tín chỉ sẽ không còn ý nghĩa. Nhóm hạ trần xuống 8 tín chỉ để minh họa rõ nét cách giải thuật giải quyết sự xung đột khi số môn muốn học vượt quá sức chứa của học kỳ.

### ❓ 2. "Trong code có thuật toán đồ thị không hay đẩy hết cho thư viện CP-SAT?"
* **Trả lời:** Có đầy đủ. Nhóm tự viết bằng tay thuật toán **Kahn's Topological Sort** ở Bước 1 để kiểm tra chu trình DAG, tính toán thời gian sớm nhất ($ES$), trễ nhất ($LS$) và chuỗi găng (Critical Path) trước khi chuyển dữ liệu cho CP-SAT giải bài toán phân bổ kỳ.

### ❓ 3. "Phần giải thích lý do (explanation) có phải nhóm tự gõ chữ sẵn (hardcode) không?"
* **Trả lời:** Hoàn toàn tự động 100%. Hàm `generate_explanations()` trong code tự động kiểm tra xem môn học đó bị chặn bởi môn tiên quyết nào, trường mở vào kỳ nào, và kỳ trước đó có bị đầy trần tín chỉ hay không để sinh ra câu giải thích tương ứng.

### ❓ 4. "Tại sao trên portal Kỳ 3 trường đang mở môn mà hệ thống lại khuyên sinh viên hoãn?"
* **Trả lời:** Portal Kỳ 3 mở cùng lúc 4 môn với tổng 14 tín chỉ, vượt quá trần cho phép (8 tín chỉ). Hệ thống nhìn trước kế hoạch Kỳ 4: môn nào sang Kỳ 4 bị đóng lớp thì bắt buộc phải chọn ngay ở Kỳ 3; môn nào sang Kỳ 4 vẫn mở lớp thì có thể an tâm hoãn lại kỳ sau.

---

## 👥 THÀNH VIÊN NHÓM 3
* Đồ án môn học CSC10014 - Tư duy tính toán (Học kỳ 1 / 2025-2026)
* Giảng viên: TS. Lê Trung Hoàng
