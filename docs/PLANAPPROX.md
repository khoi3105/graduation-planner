# PLANAPPROX — Outline chứng minh Approximation Guarantee cho RCPSP-SMTW

> **Phạm vi:** Chỉ lý thuyết, không đổi code, không chạy code.  
> **Mục tiêu:** (1) Giải thích vì sao cần chứng minh tỷ lệ $\rho = \mathrm{ALG}/\mathrm{OPT}$. (2) Lập luận vì sao Greedy (List Scheduling) chính là "phiên bản đa thức" của bài toán nhóm đang giải. (3) Đưa khung chứng minh cận $\rho$ theo từng tầng ràng buộc.  
> **Tài liệu liên quan:** [NP-hard.md](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/NP-hard.md) (phần chứng minh NP-hard), [Answer.md](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/Answer.md).

---

## 0. Pipeline ý tưởng tổng thể

```mermaid
flowchart TD
    A["Bài toán gốc RCPSP-SMTW<br/>(9 bit ràng buộc + hàm mục tiêu Z phân tầng)"] --> B["Đã chứng minh: Strongly NP-hard<br/>(NP-hard.md)"]
    B --> C["Hệ quả thực tế: CP-SAT có worst-case hàm mũ<br/>-> có thể chạm time limit (treo 6s / 15s / lâu hơn)"]
    C --> D["Câu hỏi: nếu CP-SAT không kịp,<br/>dùng thuật toán đa thức thì tệ nhất là bao nhiêu?"]
    D --> E{"Có thể có rho hữu hạn cho bài toán đầy đủ không?"}
    E -->|"Ns cố định, có C_min, liên tục..."| F["KHÔNG: Feasibility đã NP-complete<br/>=> không có rho hữu hạn (trừ khi P=NP)"]
    E -->|"Nới lỏng: tối thiểu số kỳ T_finish,<br/>horizon tự do, tập môn cố định"| G["CÓ: đưa về bài toán lập lịch kinh điển"]
    G --> H["Ánh xạ: kỳ = time slot / thùng,<br/>C_max = số máy / sức chứa, môn = job,<br/>tiên quyết = precedence"]
    H --> I["Greedy = List Scheduling theo ưu tiên alpha_i<br/>(chính là Tầng 1 của objective.py)"]
    I --> J["Chứng minh 2 cận dưới của OPT:<br/>LB1 = chuỗi găng h, LB2 = ceil(sum W / C_max)"]
    J --> K["Phân loại kỳ của Greedy: kỳ 'đầy' vs kỳ 'không đầy'<br/>-> đếm từng loại theo LB1, LB2"]
    K --> L["Định lý 1-4: rho tăng dần theo số ràng buộc<br/>(2 - 1/m) -> 2 -> 1 + C/(C - w_max) -> + p"]
    L --> M["Ví dụ chặt (tight) + counterexample<br/>chứng tỏ cận không cải thiện được nhiều"]
    M --> N["Kết luận kiến trúc: CP-SAT (exact) + Greedy (fallback có bảo đảm)<br/>+ LB đa thức để báo gap theo từng instance"]
```

---

## 1. Vì sao phải chứng minh Approximation Guarantee?

1. **NP-hard ⇒ không có thuật toán đa thức luôn tối ưu** (trừ khi P = NP). CP-SAT là bộ giải *exact*: đúng tối ưu khi xong, nhưng **không bảo đảm thời gian**. Khi bị cắt bởi time limit, nó trả `FEASIBLE` (chưa chắc tối ưu) hoặc `UNKNOWN` (không có lịch).
2. **Khi CP-SAT không kịp thì hệ thống phải trả lời bằng gì?** Một thuật toán nhanh (Greedy). Nhưng câu "Greedy thường cho kết quả khá tốt" chỉ là *empirical* — thầy sẽ hỏi: *"Tệ nhất là bao nhiêu?"*. Approximation Guarantee trả lời đúng câu đó:
   $$\rho = \sup_{I} \frac{\mathrm{ALG}(I)}{\mathrm{OPT}(I)} \quad (\text{bài toán cực tiểu hóa})$$
   Đây là **cam kết worst-case trên mọi đầu vào**, không phải trung bình trên 27 kịch bản.
3. **Biện minh kiến trúc**: chứng minh xong ta nói được: *"Nếu CP-SAT không kịp, hệ thống vẫn trả về lịch tốt nghiệp không trễ quá $\rho$ lần so với tối ưu"* — một cam kết có thể kiểm chứng toán học.
4. **Chỉ ra giới hạn**: chứng minh cũng cho thấy chỗ nào **không thể** có bảo đảm (khi cố định số kỳ $N_s$) ⇒ giải thích vì sao vẫn cần CP-SAT + Fallback Relaxation.

---

## 2. Kiểm tra: CP-SAT có thể "treo" lâu hơn 5–6s không? (đọc code, chưa đo)

> [!NOTE]
> Phần này chỉ dựa trên đọc mã nguồn (không chạy code). Các con số là **cận trên lý thuyết** từ các tham số time limit, không phải số đo thực tế.

### 2.1. Các giới hạn thời gian có trong code

| Vị trí | Tham số | Giá trị |
|---|---|---|
| [solver.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/constraints_engine/solver.py#L381-L394) `solve_academic_plan` | `time_limit_seconds`, `num_workers` | **15s**, 4 luồng (web `planner/service.py` không truyền giá trị khác ⇒ dùng mặc định) |
| [solver.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/constraints_engine/solver.py#L425) `ConflictAnalysisLayer(...)` | `time_limit_per_trial` | `min(15, 6)` = **6s cho mỗi lần giải thử** |
| [conflict_analyzer.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/constraints_engine/conflict_analyzer.py#L905-L962) Tầng P (môn ghim) | 1 lần giải bỏ hết ghim + 1 lần cho mỗi ghim (leave-one-out) | $1 + k$ lần giải thử |
| [solver.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/constraints_engine/solver.py#L668-L700) `diagnose_and_relax` | Tầng 0A, 0B, Tầng 1…8 | khoảng 10 lần giải thử |
| [conflict_analyzer.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/constraints_engine/conflict_analyzer.py#L783-L849) `_explain_for_user` | quét trần (tối đa 2 sàn × khoảng 6 giá trị) + quét số kỳ (2 sàn × 6 giá trị) | tối đa khoảng 24 lần giải thử |
| [service.py](file:///C:/Users/Nhan/Desktop/Computational%20Thinking/ComputationalThinking_Group3/planner/service.py#L40) | `MAX_CONCURRENT_SOLVES = 2` | request thứ 3 phải **xếp hàng chờ** |

### 2.2. Nhận định

- **"Treo 5–6s" gần như khớp với `time_limit_per_trial = 6s`**: nhiều khả năng là một lần giải thử trong Fallback chạm trần 6s (CP-SAT không chứng minh được vô nghiệm kịp ⇒ `UNKNOWN`). Trường hợp *có nghiệm* thường xong trong khoảng 0.1s.
- **Có thể lâu hơn nhiều.** Cận trên lý thuyết của một request vô nghiệm, nếu mọi lần thử đều chạm trần:
  $$T_{\max} \approx 15 + 6 \times \big[(1 + k) + 10 + 24\big] \text{ giây} \;\approx\; 15 + 6 \times 35 \approx 225\text{s} \;(\approx 4 \text{ phút, với } k \text{ nhỏ})$$
  cộng thêm thời gian chờ nếu đang có 2 request khác chiếm slot.
- **Không có time limit thì không có cận đa thức**: do bài toán Strongly NP-hard, thời gian worst-case của CP-SAT là hàm mũ theo $N_c \cdot N_s$. Thêm chuyên ngành, thêm kỳ (Đại trà → CLC 12 kỳ, kéo dài horizon ở Tầng 4/0B), thêm môn ghim đều làm không gian tìm kiếm lớn hơn.
- **Rủi ro ngữ nghĩa**: `UNKNOWN` (hết giờ) bị coi như "không cứu được" (`_is_rescue` = False) ⇒ chẩn đoán có thể báo sai tầng. Đây chính là chỗ một **Greedy có bảo đảm $\rho$** lấp vào được.

> [!TIP]
> Cách xác nhận (khi nhóm cho phép chạy): log `solver.StatusName` và `solver.WallTime()` của từng lần giải thử; lần nào ra `UNKNOWN` với khoảng 6.0s là thủ phạm.

---

## 3. Chuẩn hóa bài toán để có thể nói về $\rho$

### 3.1. Vì sao không chứng minh $\rho$ trực tiếp trên $Z$ của `objective.py`?

- $Z = M_1 Z_{\text{chính}} + M_2 Z_{\text{balance}} + Z_{\text{tie}} + Z_{\text{soft}}$ là tổ hợp trọng số kỹ thuật (có phạt mềm, có tie-breaker) ⇒ tỷ lệ $\mathrm{ALG}/\mathrm{OPT}$ trên $Z$ **không có ý nghĩa nghiệp vụ** và phụ thuộc cách chọn $M_1, M_2$.
- Ý nghĩa thật của Tầng 1 là **tốt nghiệp sớm**. Vì vậy chọn mục tiêu chuẩn:
  $$\textbf{min } T_{\text{finish}} = \max\{\, t : \exists i,\ x_{i,t} = 1 \,\} \quad (\text{số kỳ còn lại đến khi tốt nghiệp — makespan})$$

### 3.2. Bài toán được xấp xỉ (ký hiệu $\Pi$)

| Thành phần | Giữ / Nới | Lý do |
|---|---|---|
| Tập môn phải học $S$ (bắt buộc + tự chọn **đã chọn trước**) | Cố định | Tách phần "chọn môn" (giống set cover) khỏi phần "xếp lịch"; $\mathrm{OPT}$ so trên cùng $S$ |
| Bit 0 – mỗi môn 1 lần, môn đã đỗ cố định | Giữ | |
| Bit 2 – trần $C = C_{\max}$ | Giữ | Nguồn gốc NP-hard |
| Bit 2 – sàn $C_{\min}$ | **Bỏ** ($C_{\min} = 0$) | Có sàn thì riêng việc tìm lịch hợp lệ đã NP-complete (xem 3.3) |
| Bit 3 – tiên quyết DAG | Giữ | |
| Bit 1 – lịch mở môn chu kỳ $p$ ($p = 3$ CLC, $p = 2$ Đại trà) | Giữ ở Định lý 4 | Phần khó nhất |
| Bit 7 – liên tục, $N_s$ cố định | **Bỏ** (horizon tự do) | Như trên |
| Giả thiết kỹ thuật | $w_{\max} = \max_i W_i \le C$; mỗi môn mở ít nhất 1 lần trong mỗi chu kỳ $p$ kỳ | Không có thì có thể không tồn tại lịch |

### 3.3. Vì sao bắt buộc phải nới (định lý "không xấp xỉ được")

**Mệnh đề 0.** Nếu cố định $N_s$ (ví dụ 12 kỳ CLC) thì không tồn tại thuật toán đa thức nào có $\rho < \infty$ (trừ khi P = NP).  
*Ý chứng minh:* Phiên bản quyết định "có lịch hợp lệ trong $N_s$ kỳ không?" là NP-complete (Bin Packing / Ullman, xem NP-hard.md). Nếu có thuật toán $\rho$-xấp xỉ, nó phải trả về **một lịch hợp lệ** mỗi khi lịch hợp lệ tồn tại ⇒ giải được bài toán quyết định trong thời gian đa thức ⇒ P = NP. ∎

⇒ Đây chính là lý do **chỉ có thể** chứng minh $\rho$ trên $\Pi$ (horizon tự do, không sàn).

---

## 4. Liên hệ Greedy ↔ bài toán của nhóm (lập luận "cầu nối")

### 4.1. Bảng ánh xạ sang lập lịch kinh điển

| RCPSP-SMTW (đồ án) | Lập lịch kinh điển | Bin Packing |
|---|---|---|
| Học kỳ $t$ | Bước thời gian (time slot) | Thùng |
| Môn $i$, tín chỉ $W_i$ | Job đơn vị thời gian, nhu cầu tài nguyên $W_i$ | Vật kích thước $W_i$ |
| Trần $C_{\max}$ | Tài nguyên tái tạo dung lượng $C$ mỗi slot (nếu $W_i = 1$: $m = C$ máy) | Sức chứa thùng |
| Tiên quyết $u \to v$: $x_{v,t} \le \sum_{k<t} x_{u,k}$ | Precedence $u \prec v$ | — |
| Lịch mở môn $O_{i,t}$ chu kỳ $p$ | Cửa sổ thời gian tuần hoàn (periodic time windows) | — |
| $T_{\text{finish}}$ | Makespan $C_{\max}^{\text{sched}}$ | Số thùng |

Hai trường hợp riêng: không tiên quyết ⇒ **Bin Packing**; $W_i = 1$ ⇒ **$P \mid prec, p_j = 1 \mid C_{\max}$** (Ullman). Cả hai đều có thuật toán tham lam kinh điển với cận đã biết ⇒ ta **kế thừa kỹ thuật chứng minh** của chúng.

### 4.2. Greedy cụ thể (List Scheduling theo ưu tiên)

```text
GREEDY-LS(S, C, prereq, O, priority α):
  t ← kỳ hiện tại + 1
  while còn môn chưa xếp:
      A_t ← { i chưa xếp : mọi tiên quyết của i đã xếp ở kỳ < t  và  O[i,t] = 1 }   // "khả dụng"
      load ← 0
      for i in A_t theo thứ tự α_i giảm dần:            // duyệt HẾT danh sách, không dừng ở môn đầu tiên không vừa
          if load + W_i ≤ C: xếp i vào kỳ t; load += W_i
      t ← t + 1
```

- **Thứ tự ưu tiên** $\alpha_i = [w_1 d_i + w_2 \cdot \text{rarity}_i] \cdot W_i$ **chính là hệ số của Tầng 1** trong `objective.py` ⇒ Greedy là "phiên bản cục bộ, từng kỳ một" của cùng một mục tiêu mà CP-SAT tối ưu toàn cục. Đây là lập luận nối giữa hai cách giải: **cùng mục tiêu, khác phạm vi nhìn** (cục bộ ↔ toàn cục).
- **Thời gian chạy:** $O\big(T \cdot (N_c \log N_c + |E|)\big)$ — đa thức, nên không bao giờ "treo".
- **Tính chất then chốt dùng trong mọi chứng minh** (tính "work-conserving"):
  > **(★)** Nếu ở kỳ $t$ còn dư ít nhất $w_{\max}$ tín chỉ, thì **mọi môn khả dụng tại $t$ đều đã được xếp vào $t$.**  
  > (Vì Greedy duyệt hết $A_t$, và môn nào cũng có $W_i \le w_{\max}$ nên vừa chỗ trống.)

> [!IMPORTANT]
> Các cận $\rho$ ở dưới đúng với **mọi** thứ tự ưu tiên (kể cả $\alpha_i$). Thứ tự $\alpha_i$ chỉ giúp kết quả thực nghiệm tốt hơn, không làm cận worst-case xấu đi.

---

## 5. Khung chứng minh (lý thuyết)

### 5.1. Hai cận dưới của OPT (dùng cho mọi định lý)

- **LB1 – Chuỗi găng:** gọi $h$ = số môn trên chuỗi tiên quyết dài nhất (chỉ tính môn chưa học). Mỗi môn trên chuỗi phải ở một kỳ khác nhau, tăng dần ⇒ $\mathrm{OPT} \ge h$.
- **LB2 – Dung lượng:** mỗi kỳ chứa tối đa $C$ tín chỉ ⇒ $\mathrm{OPT} \ge \left\lceil \sum_{i \in S} W_i / C \right\rceil$.

(Cả hai tính được trong thời gian đa thức — đã có sẵn ý tưởng trong `_min_terms_for_critical_path` và `_required_credits` của `conflict_analyzer.py`.)

### 5.2. Bổ đề chuỗi (Chain Lemma) — trái tim của chứng minh

> **Bổ đề.** Gọi một kỳ của Greedy là **"thoáng"** nếu tải $< C - w_{\max} + 1$ (còn chỗ cho bất kỳ môn nào), ngược lại là **"chật"**. Khi không có lịch mở môn ($p = 1$), tồn tại một chuỗi tiên quyết $j_1 \prec j_2 \prec \dots \prec j_r$ sao cho **mỗi kỳ thoáng chứa ít nhất một $j_k$**. Do đó $\#\text{kỳ thoáng} \le r \le h \le \mathrm{OPT}$.

*Ý chứng minh (dựng chuỗi ngược, mỗi "đoạn" neo vào một kỳ thoáng cố định):*
1. Bắt đầu từ một môn $j_0$ ở kỳ cuối $T$. Mỗi đoạn dưới đây xử lý một kỳ thoáng; gọi kỳ thoáng đang nhắm tới là $t$.
2. **Cố định $t$ = kỳ thoáng muộn nhất trước kỳ của $j_0$** (kỳ hiện tại đầu đoạn) **— $t$ không đổi trong suốt đoạn.** Đặt $j \leftarrow j_0$.
3. Nếu $j$ khả dụng tại $t$ thì theo (★) $j$ đã bị xếp ở $t$ — mâu thuẫn (vì $j$ đang ở một kỳ sau $t$). Vậy có tiên quyết $j'$ của $j$ **chưa xong trước $t$**, tức $j'$ nằm ở kỳ trong khoảng $[t, \text{kỳ của } j)$.
4. **Vì sao kỳ thoáng muộn nhất trước $j'$ vẫn là $t$ (bất biến giữ nguyên trong đoạn):** theo định nghĩa ở bước 2, $t$ là kỳ thoáng muộn nhất **trước kỳ của $j_0$**; mọi kỳ nằm chặt giữa $t$ và kỳ của $j_0$ do đó đều là kỳ **chật** (không có kỳ thoáng nào bị bỏ qua). Vì $j'$ nằm trong khoảng $[t, \text{kỳ của } j)\subseteq[t,\text{kỳ của } j_0)$, mọi kỳ chặt giữa $t$ và kỳ của $j'$ cũng là kỳ chật — nên kỳ thoáng muộn nhất trước $j'$ vẫn đúng là $t$, không bị "trôi" sang một kỳ thoáng khác.
5. Nếu $j'$ nằm đúng ở kỳ $t$: đoạn này đã "chạm" kỳ thoáng $t$, dừng đoạn. Nếu $j'$ ở một kỳ chật strictly sau $t$: đặt $j \leftarrow j'$ và lặp lại bước 3 (vẫn với $t$ cố định, theo bất biến ở bước 4). Vì kỳ giảm ngặt qua mỗi lần lặp và chỉ có hữu hạn kỳ, đoạn này kết thúc hữu hạn bước tại kỳ $t$.
6. Khi một đoạn chạm $t$, bắt đầu đoạn kế tiếp: đặt $j_0 \leftarrow j'$ (đang ở kỳ $t$) và lặp lại từ bước 2 để nhắm tới kỳ thoáng kế tiếp phía trước $t$. Mỗi đoạn tiêu thụ đúng một kỳ thoáng mới, nối các môn tiên quyết lại thành một chuỗi $j_1 \prec j_2 \prec \dots \prec j_r$ đi qua mọi kỳ thoáng. ∎

### 5.3. Các định lý (từ dễ đến sát thực tế)

#### Định lý 1 — Tín chỉ đơn vị + tiên quyết ($W_i = 1$, $m = C$; Graham 1966)
$$T_G \le \left(2 - \tfrac{1}{m}\right)\mathrm{OPT}$$
*Chứng minh:* Kỳ chật = đủ $m$ môn ($F$ kỳ), kỳ thoáng ($U$ kỳ) có $\ge 1$ môn. Đếm số môn: $n \ge mF + U \Rightarrow F \le (n - U)/m$.  
$T_G = F + U \le \frac{n}{m} + U\left(1 - \frac{1}{m}\right) \le \mathrm{OPT} + \mathrm{OPT}\left(1 - \frac{1}{m}\right)$ (dùng LB2: $n/m \le \mathrm{OPT}$ và Bổ đề chuỗi: $U \le \mathrm{OPT}$). ∎

#### Định lý 2 — Tín chỉ khác nhau, không tiên quyết, mở mọi kỳ (Bin Packing, First-Fit)
$$T_{FF} \le 2\,\mathrm{OPT}$$
*Chứng minh:* Với First-Fit, không có hai kỳ nào đều có tải $\le C/2$ (môn của kỳ sau lẽ ra đã vừa kỳ trước). Ghép các kỳ thành cặp ⇒ tổng tín chỉ $> (T_{FF} - 1)\cdot C/2$ ⇒ $T_{FF} < 2\sum W_i / C + 1 \le 2\,\mathrm{OPT} + 1$; tinh chỉnh tính nguyên được $\le 2\,\mathrm{OPT}$. ∎  
*(Trích dẫn, không cần chứng minh: First-Fit-Decreasing $\le \frac{11}{9}\mathrm{OPT} + \frac{6}{9}$; không có thuật toán đa thức nào $< 3/2$ — vì phân biệt OPT = 2 với OPT = 3 là bài toán Partition.)*

#### Định lý 3 — Tín chỉ khác nhau + tiên quyết (lõi thực tế, $p = 1$)
$$T_G \le \left(1 + \frac{C}{C - w_{\max}}\right)\mathrm{OPT}$$
*Chứng minh:*
- Kỳ thoáng: theo Bổ đề chuỗi, $U \le \mathrm{OPT}$.
- Kỳ chật: mỗi kỳ chật có tải $> C - w_{\max}$ ⇒ $B\,(C - w_{\max}) < \sum W_i \le C \cdot \mathrm{OPT}$ ⇒ $B < \frac{C}{C - w_{\max}}\mathrm{OPT}$.
- Cộng lại: $T_G = U + B$. ∎

*Thay số đồ án (CLC, $C = 20$):*

| Trường hợp | $w_{\max}$ | $\rho$ |
|---|---|---|
| Môn thường (2–4 TC) | 4 | $1 + 20/16 = \mathbf{2.25}$ |
| Có Khóa luận 10 TC | 10 | $1 + 20/10 = \mathbf{3}$ |
| Đại trà ($C = 25$), môn 4 TC | 4 | $1 + 25/21 \approx \mathbf{2.19}$ |

*(Mẹo trình bày: xử lý Khóa luận riêng — luôn ở kỳ cuối vì Bit 6 mốc tín chỉ — rồi áp dụng Định lý 3 cho phần còn lại với $w_{\max} = 4$, cộng thêm 1 kỳ.)*

#### Định lý 4 — Thêm lịch mở môn tuần hoàn chu kỳ $p$ (bài toán sát đồ án nhất)
$$T_G \le \left(p + \frac{C}{C - w_{\max}}\right)\mathrm{OPT}$$
*Ý chứng minh (sửa Bổ đề chuỗi):* Ở bước 2, môn $j$ không được xếp tại kỳ thoáng $t$ có thể do **(a)** tiên quyết chưa xong, hoặc **(b)** trường không mở $j$ ở kỳ $t$. Lấy $t^*$ = kỳ thoáng muộn nhất trước $j$ **mà $j$ có mở**; tại $t^*$ chỉ còn lý do (a) ⇒ có tiên quyết ở kỳ $\ge t^*$. Giữa $t^*$ và kỳ của $j$, các kỳ thoáng đều là kỳ $j$ không mở; vì $j$ mở ít nhất 1 lần mỗi $p$ kỳ, có **tối đa $p - 1$** kỳ như vậy. Vậy mỗi mắt xích của chuỗi "phủ" tối đa $p$ kỳ thoáng ⇒ $U \le p \cdot h \le p \cdot \mathrm{OPT}$. Kỳ chật đếm như Định lý 3. ∎

*Thay số CLC ($p = 3$, $C = 20$, $w_{\max} = 4$):* $\rho \le 3 + 1.25 = \mathbf{4.25}$. Với $p = 1$ ta thu lại đúng Định lý 3 ⇒ chứng minh **nhất quán, tổng quát hóa dần**.

> [!WARNING]
> Định lý 4 là cận **an toàn nhưng lỏng**. Chỉ cần trình bày ý tưởng "mỗi mắt xích mất tối đa $p - 1$ kỳ chờ mở lớp". Có thể tinh chỉnh bằng LB chặt hơn $h_O$ = kỳ sớm nhất khi tính cả tiên quyết **và** lịch mở (ES có offering) — ngoài phạm vi outline.

### 5.4. Ví dụ chặt / phản chứng (chứng tỏ cận "có thật")

| Ví dụ | Mô tả | Kết quả |
|---|---|---|
| **Graham tight** ($W_i = 1$) | Danh sách ưu tiên xấu xếp các môn "lá" trước, môn đầu chuỗi dài bị đẩy lùi | Tỷ lệ tiến tới $2 - 1/m$ ⇒ Định lý 1 chặt |
| **Packing trap** (Bin Packing) | Môn lớn được ưu tiên trước để lại khoảng trống lẻ không lấp được | Greedy 3 kỳ vs OPT 2 kỳ ($1.5\times$) |
| **Modulo + DAG trap** (Answer.md) | Greedy lấy môn mở nhiều kỳ, chiếm chỗ môn găng chỉ mở 1 lần/năm | Greedy 7 kỳ vs OPT 4 kỳ ($1.75\times$), minh họa vì sao Định lý 4 có thêm hạng tử $p$ |

---

## 6. Kết nối ngược về kiến trúc đồ án (đề xuất — không đổi code ở bước này)

```mermaid
flowchart LR
    REQ["Request"] --> LB["Tính LB = max(h, ceil(sum W / C))<br/>O(Nc + E), đa thức"]
    REQ --> GR["GREEDY-LS<br/>đa thức, bảo đảm T_G <= rho * OPT"]
    GR -->|"hint / warm start"| CP["CP-SAT (time limit)"]
    CP -->|"OPTIMAL"| OUT1["Trả lịch tối ưu (rho = 1)"]
    CP -->|"FEASIBLE"| OUT2["Trả lịch + gap = T / LB"]
    CP -->|"UNKNOWN / hết giờ"| OUT3["Trả lịch Greedy<br/>+ cam kết T_G / OPT <= rho<br/>+ gap thực = T_G / LB"]
    LB --> OUT2
    LB --> OUT3
```

- **Cam kết lý thuyết:** $T_G \le \rho \cdot \mathrm{OPT}$ (Định lý 3/4).
- **Cam kết theo từng instance (thường tốt hơn nhiều):** vì $\mathrm{OPT} \ge \mathrm{LB}$ nên $\frac{T_G}{\mathrm{OPT}} \le \frac{T_G}{\mathrm{LB}}$ — tính được ngay, không cần CP-SAT.
- **Phân biệt khi bảo vệ:** $\rho$ = worst-case lý thuyết; $T_G / \mathrm{LB}$ = gap theo instance; +6.31% trong Answer.md = empirical gap trung bình.

---

## 7. Outline báo cáo đề xuất (để viết bản chính thức)

1. **Động lực**: NP-hard ⇒ CP-SAT có thể chạm time limit (mục 2) ⇒ cần thuật toán đa thức có bảo đảm.
2. **Định nghĩa**: $\rho$-approximation, worst-case, phân biệt empirical gap.
3. **Mệnh đề 0**: $N_s$ cố định ⇒ không có $\rho$ hữu hạn ⇒ chuẩn hóa bài toán $\Pi$ (mục 3).
4. **Cầu nối**: bảng ánh xạ + GREEDY-LS với ưu tiên $\alpha_i$ (Tầng 1) + tính chất (★) (mục 4).
5. **Cận dưới** LB1, LB2 + **Bổ đề chuỗi** (mục 5.1–5.2).
6. **Định lý 1 → 4** theo thứ tự thêm ràng buộc (mục 5.3).
7. **Ví dụ chặt / phản chứng** (mục 5.4).
8. **Kết luận kiến trúc**: CP-SAT + Greedy fallback + LB gap (mục 6).

### Tài liệu tham khảo chính
- Graham, R. L. (1966/1969). *Bounds on multiprocessing timing anomalies* — List Scheduling $2 - 1/m$.
- Ullman, J. D. (1975). *NP-complete scheduling problems*, JCSS 10(3).
- Garey, M. R., Graham, R. L., Johnson, D. S., Yao, A. C. (1976). *Resource constrained scheduling as generalized bin packing*, JCTA 21 — gần nhất với Định lý 3.
- Williamson & Shmoys (2011). *The Design of Approximation Algorithms* — Bin Packing (FF, FFD, cận 3/2), List Scheduling.
- CLRS, Chương 34–35.
