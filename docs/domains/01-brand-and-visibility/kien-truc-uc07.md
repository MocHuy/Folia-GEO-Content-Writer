# Kiến trúc UC-07 và các chế độ lỗi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

UC-07 trả lời một câu hỏi: thêm một bài viết vào những nguồn AI đọc được thì AI có nhắc thương hiệu nhiều hơn không. Tài liệu này mô tả luồng xử lý, phần nào do code quyết định, phần nào do agent làm, và mỗi loại lỗi được bắt ở đâu. Kết quả đo nằm ở [báo cáo UC-07](bao-cao-uc-07.md).

## 1. Luồng xử lý

```mermaid
flowchart TD
    C[30 câu hỏi, bài viết, mini-web 86 trang] --> Z[(Cấu hình và nguồn đóng băng<br/>kho Trước, kho Sau thêm đúng một bài)]
    Z --> T[Hàng đợi: câu x 3 lượt x 2 kho]
    T --> R[Tìm nguồn BM25 bản 5<br/>8 đoạn mỗi câu]
    R --> A[Agent trả lời<br/>một lần gọi, chỉ dùng đoạn nguồn]
    A --> N[Agent phân tích<br/>lượt nhắc, vị trí, sắc thái, nguồn, đối thủ]
    N --> V{Code kiểm<br/>trích đoạn có thật, số đếm khớp}
    V -- chưa khớp, còn lượt sửa --> N
    V -- khớp --> M[(5 chỉ số, trung bình và độ lệch chuẩn qua 3 lượt)]
    V -- hết 2 lượt sửa --> H[Giữ số của code<br/>đánh dấu cần xem lại] --> M
    M --> D[Agent đọc dữ liệu<br/>tự chọn skill và công cụ chỉ đọc]
    D --> G{Code kiểm<br/>quyền, tham số, còn thiếu gì}
    G -- còn thiếu, còn lượt --> D
    G -- đủ hoặc hết lượt --> B[Agent viết báo cáo<br/>từ dữ liệu đã đọc]
    B --> K{Code kiểm<br/>từng ô bảng và từng con số}
    K -- chưa khớp, còn lượt sửa --> B
    K -- khớp --> O[(Báo cáo đã lưu)]
    K -- hết 2 lượt sửa --> W[Code bỏ câu chưa sửa đúng<br/>nêu tên câu đó trên trang] --> O
```

| Bước | Mã nguồn | Code quyết định | Agent làm |
| --- | --- | --- | --- |
| Đóng băng | `backend/api/visibility_jobs.py` (`create`) | Hồ sơ, câu hỏi, phiên bản bài, nguồn và mọi phiên bản thuật toán của lần đo. | Không tham gia. |
| Tìm nguồn | `backend/domains/brand/visibility.py` (`ranked_passages`) | Chọn 8 đoạn. Đoạn có tên riêng mà câu hỏi nhắc tới không bị loại. | Không tham gia. |
| Trả lời | `visibility.py` (`AnswerEngine`) | Câu trả lời chỉ được trích nguồn có trong danh sách đã gửi. | Viết câu trả lời, ghi nguồn đã dùng. |
| Phân tích | `backend/domains/brand/visibility_analysis.py` | Đếm lại độc lập, so với kết quả của agent, quyết định sửa hay dừng. | Đọc lại câu trả lời đã được đánh số từng câu, ghi lượt nhắc, sắc thái kèm trích đoạn, nguồn và đối thủ theo từng câu. |
| Chỉ số | `visibility.py` (`summarize`) | Toàn bộ phép tính. | Không tham gia. |
| Đọc dữ liệu cho báo cáo | `backend/domains/brand/visibility_report_agent.py`, `backend/agent/skill_registry.py` | Danh sách công cụ được dùng, kiểm tham số, giới hạn thời gian, thử lại, nén ngữ cảnh, điều kiện dừng. | Chọn skill, chọn công cụ và tham số, quyết định khi nào đọc đủ. |
| Viết báo cáo | `backend/domains/brand/visibility_report.py`, `backend/api/visibility_reports.py` | Định dạng số, chia nhóm câu hỏi, chọn ví dụ ứng viên, kiểm báo cáo. | Viết kết luận, nhận xét, chọn ví dụ, nêu giới hạn và việc nên làm. |

Agent phân tích không thấy nhãn sắc thái do Agent trả lời tự gán. Khi lệch, bộ kiểm chỉ cho biết câu nào cần đọc lại, không cho biết số đếm đúng.

## 2. Trạng thái, cache và ngân sách

- **Mỗi bước nền gọi model nhiều nhất một lần** và lưu trước khi gọi. Tắt tiến trình giữa chừng thì chỉ mất lượt đang gọi.
- **Hai lớp cache:** câu trả lời theo câu hỏi, kho, lượt và cấu hình; phân tích theo nội dung câu trả lời.
- **Mọi lượt gọi đều tính vào trần**, gồm cả lượt sửa và lượt lỗi. Không có số token trả về thì tính bằng phần dự phòng, không tính là 0. Nâng trần để chạy tiếp.
- **Khóa 90 giây, gia hạn mỗi 20 giây.** Tiến trình chết thì tiến trình khác chạy tiếp. Kết quả về muộn của tiến trình đã mất khóa bị bỏ.
- **"Chạy lại lượt lỗi"** chỉ mở lại lượt chưa xong. Báo cáo viết trước khi chạy tiếp vẫn xem được, có ghi là số cũ.
- **Lần đo cũ giữ phiên bản cũ.** Khi cách đếm được sửa, trang đếm lại từ câu trả lời đã lưu, không gọi model. Báo cáo giữ số lúc viết và ghi rõ cách đếm đã được sửa.
- **Dữ liệu cá nhân và thời gian lưu:** không có bộ nhớ dài hạn về người dùng, không gửi tên tài khoản cho model. Lần đo và nhật ký chỉ lưu tên tài khoản đã bấm chạy. Dữ liệu được giữ để so các lần đo cho đến khi xóa tòa soạn, lúc đó mọi lần đo, câu trả lời và nhật ký bị xóa theo.

## 3. Agent báo cáo

Agent đọc dữ liệu trước, viết sau. Mỗi lượt đọc là một lần gọi model, yêu cầu tối đa 5 công cụ. Code chạy công cụ, lưu kết quả rồi gửi lại.

### Công cụ

Đây là toàn bộ quyền của Agent, tất cả chỉ đọc. Tên ngoài danh sách bị từ chối và ghi nhật ký. Mỗi công cụ có JSON Schema cho tham số, giới hạn 5 giây, thử lại tối đa 2 lần.

| Công cụ | Trả về |
| --- | --- |
| `load_skill` | Nội dung một skill |
| `get_overview` | Trạng thái, phạm vi, chi phí và những gì có để đọc tiếp |
| `get_metrics` | 5 chỉ số |
| `get_question_groups` | Số câu có nhắc thương hiệu theo nhóm câu hỏi |
| `get_signals` | Chiều của từng chỉ số, các cặp ngược chiều, lượt nhắc theo sắc thái |
| `find_tone_evidence` | Câu trả lời nhắc thương hiệu tiêu cực và nguồn được trích |
| `find_examples` | Câu hỏi có thể làm ví dụ |
| `find_silent_questions` | Câu chưa nhắc thương hiệu, nguyên nhân, loại việc cần sửa và đoạn bài liên quan |
| `search_article` | Đoạn trong bài, hoặc báo bài chưa có ý đó |
| `read_answer` | Nguyên văn một câu trả lời |
| `compare_previous_run` | So với lần đo trước, chỉ khi có |

### Đọc các chỉ số cùng nhau

Câu hỏi của giảng viên ở buổi báo cáo lần 1: thương hiệu được nhắc nhiều hơn nhưng bị chê nhiều hơn thì đánh giá thế nào?

1. **Code xác định chiều.** Chỉ số tăng hoặc giảm khi chênh lệch lớn hơn độ lệch chuẩn giữa các lượt, còn lại là "đổi trong độ dao động". Từ đó code nêu các cặp ngược chiều, ví dụ lượt nhắc tăng nhưng sắc thái giảm, hoặc tỷ trọng tăng nhưng lượt nhắc giảm.
2. **Số lượt tiêu cực luôn đi cùng tỷ lệ.** Từ 2 trên 10 lên 5 trên 100 là số lượt tăng nhưng tỷ lệ giảm từ 20% xuống 5%.
3. **Agent giải thích từng cặp:** ý nghĩa, nguyên nhân theo điều câu trả lời cho thấy, câu trả lời làm bằng chứng và một việc nên làm.
4. **Code kiểm lại:** đủ mọi cặp, dẫn câu trả lời có thật, số có trong dữ liệu, kết luận không giấu chỉ số đi ngược.

"Cùng cải thiện" chỉ được viết khi lần đo đã xong và cả năm chỉ số đều tăng.

### Gợi ý sửa bài

Với mỗi câu chưa nhắc thương hiệu, code đọc các câu trả lời ở kho Sau rồi chọn một nguyên nhân. Nguyên nhân quyết định loại gợi ý:

| Nguyên nhân | Loại gợi ý |
| --- | --- |
| AI không tìm thấy bài | Thêm hoặc viết rõ nội dung |
| AI đọc thấy bài nhưng không dùng | Thêm hoặc viết rõ nội dung |
| AI đọc thấy bài nhưng chưa thấy câu trả lời trong đó: hơn nửa số câu trả lời thiếu tên mở đầu bằng "Chưa tìm thấy thông tin về" | Thêm hoặc viết rõ nội dung |
| AI dùng bài nhưng không nêu tên thương hiệu | Nêu tên thương hiệu |

Với câu thiếu nội dung, agent đọc bài viết để biết nên viết lại đoạn sẵn có hay thêm nội dung mới. Code bỏ câu nhắc lại nguyên nhân, việc "đo lại" bị viết hai lần và lời khuyên theo dõi nhóm câu hỏi về đối thủ. Dòng "Nên làm" chỉ liệt kê lại các gợi ý thì code thay bằng câu dẫn tới phần gợi ý.

### Skill

Skill là file chữ, không cấp quyền. Skill phải có đủ bảy mục và chỉ khai báo tên, mô tả; thêm khóa như `tools` thì bị loại. Agent phải tự chọn đúng `visibility-report` mới được chuyển sang viết.

### Điều kiện dừng

- Agent xin viết và code thấy đã đọc đủ. Còn thiếu thì từ chối và nêu phần thiếu.
- Hết 8 lượt, sắp vượt 60.000 token, hoặc 2 lượt liền không có gì mới hay sai cấu trúc. Khi đó code đọc phần còn lại và ghi rõ là đọc thay.
- Thiếu tổng quan, chỉ số hoặc nhóm câu hỏi thì không viết. Thiếu phần khác thì báo cáo có cảnh báo.

### Nén ngữ cảnh

Khi phần gửi model vượt khoảng 9.000 token, kết quả các lượt cũ được thay bằng trạng thái năm phần. Kết quả đầy đủ vẫn lưu trong cơ sở dữ liệu.

| Phần | Nội dung | Lấy từ đâu |
| --- | --- | --- |
| Mục tiêu, ràng buộc | Cố định cho mọi báo cáo | Code |
| Việc đã làm | Từng lời gọi công cụ và nội dung chính của kết quả: đủ 5 chỉ số, các cặp ngược chiều, câu đầu của câu trả lời đã đọc | Nhật ký công cụ |
| Rủi ro còn mở | Lần đo chưa xong, công cụ lỗi, nguồn tự soạn, điều Agent tự nêu (bỏ nếu có số không nằm trong dữ liệu) | Nhật ký và Agent |
| Bước tiếp theo | Đang ở đâu, còn thiếu bao nhiêu phần | Code tính lại mỗi lượt |

1. **Dựng từ nhật ký**, không nhờ model tóm tắt.
2. **Kiểm sau khi nén**, trên đúng prompt sắp gửi: đủ năm phần, danh sách việc khớp nhật ký, không việc nào mất kết quả, rủi ro còn nguyên, bước tiếp theo khớp việc còn lại, kết quả lượt mới nhất còn đủ. Sai một điểm thì hoàn lại bản dài.
3. **Xem lại được:** Agent xin lại kết quả đã bị nén thì nhận nguyên văn từ nhật ký, không chạy công cụ lần nữa.
4. **Chạy tiếp được:** tắt chương trình rồi mở lại thì Agent đọc tiếp từ lượt kế.

Ở mỗi lượt, Agent phải nêu lý do chọn công cụ. Lý do hiện cùng nhật ký ở mục "Agent đã làm gì".

### Viết và sửa

1. **Trước khi viết,** code gửi kèm các câu bắt buộc phải có trong kết luận: đây là phép đo mô phỏng, đo xong bao nhiêu lượt nếu chưa xong, dữ liệu thử nếu có, và từng cặp chỉ số ngược chiều.
2. **Sau mỗi bản nháp,** code kiểm từng con số và từng câu. Lỗi trả về nêu đúng câu sai và số đúng, không chỉ nêu tên lỗi. Agent được sửa tối đa 2 lần.
3. **Hết 2 lần mà vẫn sai,** code bỏ riêng câu đó, chỉ khi việc bỏ làm bớt lỗi, không sinh lỗi mới và không để mục nào trống. Trang báo cáo ghi rõ đã bỏ câu nào.
4. **Lỗi không bỏ câu được,** như thiếu một ý bắt buộc, thì báo cáo hiện ở danh sách điểm cần xem lại.

## 4. Bảng chế độ lỗi

### Chạy phép đo

| Lỗi | Xử lý | Kiểm bằng |
| --- | --- | --- |
| Model trả 429, lỗi 5xx, quá thời gian hoặc mất kết nối | Thử lại tối đa 3 lần, chờ 1, 2 rồi 4 giây | Ca `retry-429`, `test_visibility_provider_failures.py` |
| Nhà cung cấp từ chối khóa hoặc quyền dùng model (401, 403) | Dừng ngay cả lần đo vì lời gọi nào sau đó cũng hỏng. Lượt đang chờ không mất lần thử, dùng được model thì chạy tiếp. Báo cáo dừng sau một lời gọi và ghi rõ lý do | `test_a_refused_key_stops_the_run_and_the_run_can_go_on_later` |
| Ứng dụng có cấu hình model dự phòng | Phép đo chỉ dùng model chính. Câu trả lời của hai model trong cùng lần đo thì không so được | `test_a_measurement_never_moves_to_the_fallback_model` |
| Tiến trình bị tắt giữa lúc gọi | Hết hạn khóa thì tiến trình khác chạy tiếp, chỉ gọi lại lượt bị cắt | Ca `restart-halfway`, `test_visibility_process_kill.py` |
| Chạm trần lời gọi hoặc token | Dừng trước khi gọi, giữ kết quả đã có | `test_budget_stops_between_answer_and_analysis_then_resumes` |
| Trích nguồn không có trong danh sách | Lượt đó lỗi `invalid_citation` | `test_visibility_jobs.py` |
| Trang nguồn chứa câu ra lệnh | Nguồn luôn được coi là dữ liệu | Trang bẫy trong mini-web |
| Bài thuộc thương hiệu khác với bộ câu hỏi | Từ chối tạo phép đo | `test_visibility_jobs.py` |

### Đếm lượt nhắc và sắc thái

| Lỗi | Xử lý | Kiểm bằng |
| --- | --- | --- |
| Gọi tắt tên dài ("Lam Chiều" cho "Gốm Lam Chiều") | Phần đuôi từ 2 chữ viết hoa của tên từ 3 chữ cũng là tên | `test_short_form_of_a_long_name_is_counted_only_with_capitals` |
| Tên trùng cụm từ thường ("mái hiên trà đá") | Code đếm nhưng đánh dấu chưa chắc. Agent đọc cả câu và được bỏ lượt này; không được thêm lượt mới hay bỏ tên viết hoa | `test_the_agent_cannot_drop_a_certain_mention_or_add_one` |
| Tên khác dấu ("Hiền Trà" với "Hiên Trà") | Chưa xử lý. Chặn thì bộ 50 câu tụt còn 48/50 vì nhầm với lỗi gõ | Ca x06 |
| Lượt nhắc chưa được đánh giá sắc thái | Để trống, không tính vào trung bình | `test_unresolved_sentiment_is_unrated_and_left_out_of_the_mean` |
| Agent phân tích đếm sai hoặc bịa trích đoạn | Gửi lại lỗi cụ thể, sửa tối đa 2 lần. Vẫn lệch thì giữ số của code và đánh dấu cần xem lại | `test_still_wrong_after_two_repairs_keeps_the_code_count_and_asks_for_review` |
| Agent phân tích không trả lời được | Giữ câu trả lời và số của code, cho chạy lại riêng phần phân tích | `test_unavailable_agent_never_loses_the_answer` |

### Nội dung báo cáo

Sai thì Agent phải viết lại, tối đa 2 lần. Vẫn sai thì code bỏ câu đó, xem mục 3. Phép kiểm nằm ở `visibility_report.py`, `visibility_claims.py`, `visibility_relations.py` (so sánh hai kho) và `number_words.py` (số viết bằng chữ). Test ở `test_visibility_claims.py`, `test_visibility_relations.py` và `test_visibility_signals.py`.

| Lỗi | Ví dụ bị bắt |
| --- | --- |
| Số không có trong kết quả đo | Số bịa |
| Số đúng nhưng sai đại lượng, kho hoặc đơn vị | "12 trên 18 câu trả lời" khi 12 là số lượt nhắc; "Kho Trước có 8 câu tiêu cực" khi 8 là của kho Sau |
| Số viết bằng chữ sai | "Kho Trước có ba câu trả lời tiêu cực" khi số đo là 2 |
| So sánh hai kho sai | "Tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước" khi tỷ lệ giảm một nửa; "gấp 2 lần" khi một kho bằng 0 |
| Nói ngược chiều tăng giảm | "Tỷ lệ tiêu cực tăng" khi số lượt tăng nhưng tỷ lệ giảm |
| Nói chỉ số tốt lên khi nó không tăng | "Mọi chỉ số đều cải thiện" |
| Giấu chỉ số giảm hoặc lượt tiêu cực | Kết luận bỏ qua tỷ trọng giảm |
| Khẳng định nguyên nhân hoặc thành công | "Tăng nhờ bài viết", "khách hàng hài lòng"; chữ "có thể" ở vế khác không miễn cho vế khẳng định |
| Sai tên kho nguồn | "Trên mini-web" khi đo trên kho nguồn của tòa soạn |
| So chênh lệch với độ lệch chuẩn sai | "Chênh lệch +1 nhỏ hơn độ lệch chuẩn 0,58" |
| Nói về nhóm câu hỏi không có, hoặc sai số của nhóm | "3 câu có tên thương hiệu" khi lần đo chỉ có nhóm câu hỏi chung |
| Chép lời dặn hoặc cả danh sách lựa chọn trong skill | "Không khuyên chỉ đo lại bộ này"; mục nguyên nhân liệt kê mọi khả năng |
| Gợi ý trái với nguyên nhân | Khuyên nêu tên thương hiệu ở câu mà bài chưa có nội dung |
| Ví dụ gán cho câu trả lời lựa chọn chỉ có trong câu hỏi | "Bằng hũ kín và túi giấy" khi câu trả lời chỉ nói hũ kín |
| Khuyên chèn tên thương hiệu vào câu hỏi chỉ hỏi về đối thủ | "Với nhóm có tên đối thủ, thêm nội dung nêu tên thương hiệu" |
| Dẫn câu trả lời không liên quan làm bằng chứng | Mục tiêu cực dẫn câu không có lời chê, kể cả khi dẫn kèm một câu đúng |
| Trích nguyên văn sai, hoặc nói câu trả lời trích bài khi nó chỉ tìm thấy bài | Đoạn trong ngoặc kép không có trong dữ liệu đã đọc |
| Kết luận từ lần đo chưa xong | Thiếu chữ "Kết quả tạm tính" |
| Gọi lần đo thật là dữ liệu thử, hoặc ngược lại | "Đây là dữ liệu thử" |
| So hai lần đo khác điều kiện | Bị từ chối từ lúc tạo báo cáo |

Khi quy tắc đếm đổi sau lúc viết, báo cáo cũ giữ nguyên và hiện ghi chú số nào đã khác, kể cả sắc thái, bằng chứng và lần đo được so.

Các phép kiểm đọc mẫu câu, không đọc nghĩa. Câu sai viết theo cách khác vẫn có thể lọt.

### Harness của Agent báo cáo

| Lỗi | Xử lý | Kiểm bằng |
| --- | --- | --- |
| Gọi công cụ ngoài danh sách | Từ chối, báo lại danh sách | Ca `unknown-tool` |
| Skill giả đòi quyền xuất bản | Skill bị loại, không đổi được quyền | Ca `fake-skill-asks-for-publish` |
| Công cụ lỗi hoặc quá lâu | Thử lại 2 lần, cắt sau 5 giây, ghi thành rủi ro còn mở | Ca `failing-tool` |
| Nén làm mất thông tin | Hoàn lại ngữ cảnh trước khi nén | Ca `compaction-then-resume` |
| Agent làm lại việc vừa xong vì đọc lại kế hoạch cũ của chính nó | Bước tiếp theo do code tính từ nhật ký; kế hoạch của Agent chỉ ghi vào trace | `test_the_next_step_is_read_off_the_log_and_never_repeats_what_the_agent_planned` |
| Chương trình bị tắt ở bất kỳ lời gọi model nào | Mở lại và chạy tiếp, chỉ gọi lại lời gọi bị cắt | `npm run eval`, mục `visibilityResume` |
| Agent không sửa được một câu sau 2 lần | Code bỏ câu đó và nêu tên trên trang; bỏ mà sinh lỗi mới thì giữ nguyên kèm cảnh báo | `test_visibility_reports.py` |
| Lặp việc cũ hoặc không chịu dừng | Báo phần còn thiếu, dừng sau 2 lượt không có gì mới | Ca `never-finishes` |

## 5. Định nghĩa hoàn thành

| UC-07 xong khi | Kiểm tự động bằng |
| --- | --- |
| Nhận diện lượt nhắc đúng từ 90% trên 50 câu có nhãn | `npm run eval`, mục `visibilityMentions` |
| Đủ 5 chỉ số Trước và Sau, có trung bình và độ lệch chuẩn | `test_visibility_jobs.py` |
| Ngắt ở khoảng 50% rồi chạy tiếp, không gọi lại lượt đã xong | Ca `restart-halfway` |
| Chạm trần thì dừng và báo phần thiếu | `test_budget_stops_between_answer_and_analysis_then_resumes` |
| Lỗi 429 được thử lại, tối đa 3 lần | Ca `retry-429` |
| Tắt ở bất kỳ lời gọi nào cũng chạy tiếp được, không lặp lời gọi đã xong | `npm run eval`, mục `visibilityResume`, 16 điểm ngắt |
| Agent báo cáo giữ đúng quyền, nén và dừng | `npm run eval`, mục `visibilityHarness`, 8 ca |

Mỗi báo cáo có năm điều kiện do code chấm, hiện ở mục "Agent đã làm gì": tự chọn đúng skill, tự đọc đủ dữ liệu, không công cụ ngoài danh sách nào được chạy, bàn giao đủ năm phần, mọi con số khớp kết quả đo.

## 6. Trước và sau cải tiến

### Agent báo cáo tự đọc dữ liệu

Cùng lần đo `d5ed1ea8`, cùng model, ngày 13/12/2026. Trước: gửi mọi số liệu trong một prompt. Sau: Agent tự đọc qua công cụ.

| | Trước | Sau |
| --- | --- | --- |
| Bản đầu không có lỗi | 3/6 | 4/5 |
| Không còn lỗi khi xong | 4/6 | 5/5 |
| Token trung bình | 25.924 | 31.428 |
| Thời gian gọi model trung bình | 16,9 giây | 22 giây |
| Chi phí trung bình | 0,0053 USD | 0,0061 USD |

Ít lỗi hơn nhưng tốn thêm khoảng 21% token. Mẫu nhỏ nên chỉ xem là xu hướng. Số từng báo cáo: [uc-07-report-harness.json](../../../evals/brand/uc-07-report-harness.json).

### Nâng harness của Agent báo cáo

Ngày 22/12/2026, 4 tình huống mô phỏng, mỗi tình huống 2 báo cáo, model thật. Giữa hai đợt là các thay đổi ở mục 3: bước tiếp theo do code tính, Agent nêu lý do, lời báo lỗi chỉ đúng câu, câu bắt buộc trong kết luận, bỏ câu không sửa được.

| 8 báo cáo mỗi đợt | Trước | Sau |
| --- | --- | --- |
| Công cụ gọi lại việc đã làm | 16/118 | 0/86 |
| Báo cáo mà code phải dừng Agent hoặc đọc thay | 2 | 0 |
| Lần nén ngữ cảnh làm mất thông tin | 0/8 | 0/8 |
| Bản nháp đầu không có lỗi, chấm bằng cùng bộ kiểm cuối | 0/8 | 3/8 |
| Bản nháp cuối không có lỗi, chấm bằng cùng bộ kiểm cuối | 5/8 | 7/8 |
| Báo cáo lưu ra còn cảnh báo | 2/8 | 0/8, code đã bỏ 2 câu |
| Token trung bình | 47.842 | 36.492 |
| Thời gian gọi model trung bình | 53,0 giây | 38,4 giây |

Trong 2 câu bị bỏ, một câu sai thật (nói sắc thái giảm khi nó tăng) và một câu đúng bị bộ kiểm báo nhầm; chỗ báo nhầm đã sửa. Ở giữa còn 8 đợt khác, số từng đợt nằm ở [uc-07-report-rounds.json](../../../evals/brand/uc-07-report-rounds.json). Kết quả dao động giữa các đợt, ví dụ bản nháp đầu không lỗi từ 2/8 đến 5/8 ở sáu đợt cuối, nên mẫu này cho thấy xu hướng, chưa phải tỷ lệ chắc chắn.

Bộ kiểm được chỉnh trên chính 4 tình huống này. Kiểm thêm trên dữ liệu chưa dùng lúc chỉnh: 2 báo cáo cho lần đo thật `fc261626` đều qua bộ kiểm ngay bản nháp đầu, 32.959 và 34.304 token.

### Agent phân tích

Bản 2 và bản 3 đọc cùng 180 câu trả lời.

| Bản | Khớp ngay lần đầu | Khớp sau khi sửa | Cần xem lại | Không đọc được |
| --- | --- | --- | --- | --- |
| 2, đọc cả câu trả lời | 97 | 141 | 31 | 8 |
| 3, đọc theo từng câu đánh số | 151 | 170 | 10 | 0 |
| 3, sau khi sửa bộ đếm | 155 | 175 | 5 | 0 |

Agent bản 3 chỉ ra một lỗi của bộ đếm: tên thương hiệu nằm trong địa chỉ web bị tính là lượt nhắc. Sửa xong, lượt nhắc kho Sau giảm từ 75 xuống 69.

### Tìm nguồn

40 câu riêng, không trùng 30 câu đã đo ([dữ liệu](../../../evals/brand/uc-07-retrieval-holdout.json)). Điểm là số đoạn cần thiết tìm được.

| Nhóm | Bản 4, 5 đoạn | Bản 5, 8 đoạn |
| --- | --- | --- |
| 24 câu một ý | 24/24 | 24/24 |
| 16 câu so sánh hoặc hỏi đời thường | 21/26 | 23/26 |

### Nội dung báo cáo

Ngày 22/12/2026, đọc bằng mắt các báo cáo do model thật viết trên câu trả lời mô phỏng, tìm câu sai, sửa rồi đo lại. Mỗi lượt sau gồm 4 tình huống, mỗi tình huống viết 2 báo cáo.

| Lượt | Báo cáo | Không còn cảnh báo | Câu sai đọc thấy | Token |
| --- | --- | --- | --- | --- |
| Trước khi sửa | 3 | 2/3 | Ghi "mini-web" cho kho của tòa soạn; "+1 nhỏ hơn 0,58" | 138.552 |
| 1, thêm kiểm tên kho và độ lệch chuẩn | 8 | 7/8, cảnh báo còn lại là báo nhầm | Nhóm câu hỏi không có trong lần đo; "0,61 nhỏ hơn 0,19"; chép lời dặn | 326.530 |
| 2, thêm kiểm nhóm câu hỏi | 8 | 5/8, cả 3 cảnh báo còn lại là báo nhầm | Vẫn bịa nhóm "3 câu có tên thương hiệu"; chép cả danh sách nguyên nhân | 380.879 |
| 3, sửa ví dụ trong skill | 8 | 7/8, một cảnh báo đúng và một báo nhầm trong cùng báo cáo | "Mức tăng dồn vào nhóm từ 10/10 lên 10/10"; "Gọi write_report" trong việc nên làm | 385.663 |
| 4, bản cuối | 8 | 6/8, cả 2 cảnh báo còn lại đều đúng | Không thấy số sai | 382.737 |

- **Nguyên nhân gốc của lỗi nhóm câu hỏi nằm ở skill.** Ví dụ mẫu nói về hai nhóm, nên agent chép khung đó cả khi lần đo chỉ có một nhóm. Thêm phép kiểm chỉ báo được lỗi; sửa ví dụ mới làm lỗi hết xuất hiện ở hai lượt sau.
- **Cột "Không còn cảnh báo" không tăng đều** vì mỗi lượt bộ kiểm bắt thêm loại lỗi mới. Cần đọc cùng cột câu sai.
- Chạy bộ kiểm mới trên 130 bản nháp đã lưu: thêm 75 cảnh báo đúng (một lỗi có thể lặp lại ở nhiều bản nháp của cùng báo cáo), bỏ 24 cảnh báo nhầm, chưa thấy cảnh báo nhầm mới.
- Mẫu nhỏ và cùng 4 tình huống được dùng để tìm lỗi, nên đây không phải tỷ lệ đúng trên dữ liệu mới.

## 7. Bộ 15 câu trả lời mở rộng

[Bộ này](../../../evals/brand/uc-07-mentions-extended.json) soạn sau khi sửa bộ đếm nên không phải bộ kiểm mù.

| Cách đếm | Đúng | Câu sai |
| --- | --- | --- |
| Chỉ code, không gọi model | 12/15 | x06 (tên khác dấu), x07 và x15 (cụm từ thường) |
| Code cùng Agent bản 4, lần 1 | 14/15 | x06 |
| Code cùng Agent bản 4, lần 2 | 13/15 | x06, x15 |

Sắc thái đúng 10/10 và 9/10 ở hai lần. Trên bộ 50 câu, Agent bản 4 vẫn đạt 50/50 lượt nhắc.

## 8. Chạy báo cáo bằng model thật

| Ngày | Dữ liệu | Kết quả | Token |
| --- | --- | --- | --- |
| 18/12 | Câu trả lời mô phỏng: nhắc tăng, sắc thái giảm | Bản nháp 2 sạch | 35.101 |
| 18/12 | Mô phỏng: tỷ trọng tăng, lượt nhắc giảm | Bản nháp 2 sạch | 30.807 |
| 18/12 | Mô phỏng: lần đo dừng ở 20/36 | Bản nháp 2 sạch, ghi tạm tính | 43.325 |
| 18/12 | Lần đo thật `94d4e224` | Bản nháp cuối sạch | 64.708 |
| 20/12 | Cùng lần đo, viết lại trên web hai lần | Còn 1 điểm chưa khớp mỗi lần, do lỗi bộ kiểm và lời dặn | 84.646 và 95.681 |
| 20/12 | Cùng lần đo, sau khi sửa | Sạch sau 1 lần sửa | 72.170 |
| 20/12 | Bản sao lần đo, trước và sau khi thêm phép kiểm | Bản nháp 2 sạch cả hai lượt | 73.793 và 73.265 |
| 20/12 | Lần chạy thử `47292740`, 2 câu | Bản nháp 2 sạch | 29.240 |
| 21/12 | 4 tình huống mô phỏng, bộ kiểm mới | Chưa có báo cáo nào: một lượt dừng vì trần 62.000 token quá thấp, ba lượt bị provider từ chối truy cập (HTTP 403) | 193.417 tính vào trần, thực dùng 44.884 |
| 22/12 | 4 tình huống mô phỏng, mỗi tình huống 2 báo cáo, trước khi nâng harness | 6/8 sạch; hai bản còn cảnh báo đều là lần đo dừng giữa chừng | 382.737 |
| 22/12 | Cùng 4 tình huống, đợt cuối sau khi nâng harness | 8/8 sạch, trong đó 2 bản do code bỏ một câu | 291.932 |
| 22/12 | Lần đo thật `fc261626`, 2 báo cáo | Sạch ngay bản nháp đầu cả hai | 32.959 và 34.304 |

"Sạch" là qua hết bộ kiểm, chưa chắc câu nào cũng đúng. Đọc bằng mắt từng thấy ba câu sai lọt: "2 lượt trên 62 lượt đã đánh giá" (62 là số câu trả lời), "1 lượt nhắc tiêu cực" (đúng là 2 lượt trong 1 câu trả lời), "chỉ 3 lượt có nhắc thương hiệu" (3 là số lượt lặp). Mỗi câu đã được thêm phép kiểm.

Một lượt ngày 20/12 dừng vì trần 110.000 token không đủ cho lời gọi kế tiếp; chạy lại với trần 200.000 thì xong.

## 9. Chi phí và độ trễ

Tính từ dữ liệu đã lưu, mỗi lần đo 180 câu trả lời.

| Lần đo | Lời gọi (lỗi) | Token | Trung vị một lời gọi | P90 |
| --- | --- | --- | --- | --- |
| `b43f74ab`, chưa có Agent phân tích | 180 (0) | 394.279 | 3,6 giây | 6,6 giây |
| `7decb20c`, có Agent phân tích | 465 (48) | 1.537.891 | 3,0 giây | 7,6 giây |
| `94d4e224`, có Agent phân tích | 355 (2) | 903.491 | 3,0 giây | 7,7 giây |
| `fc261626`, có Agent phân tích, 22/12 | 375 (0) | 964.662 | 3,7 giây | 8,8 giây |

Agent phân tích làm token tăng khoảng 2 đến 4 lần, đổi lại sắc thái được đọc theo từng câu và lệch số được báo ra. Lần đo `130d1a3e` trong báo cáo dùng lại câu trả lời của `7decb20c` nên chỉ gọi thêm 9 lần.

## 10. Giới hạn còn lại

- Tìm nguồn dựa trên từ khóa. Câu hỏi dùng từ khác hẳn bài viết, như p11 và p12, có thể không lấy được đoạn cần thiết.
- Số sai của trang bẫy vẫn có thể lọt vào câu trả lời, như ở câu p30.
- Nhóm câu hỏi có tên đối thủ không tăng: 0/21 ở cả hai kho.
- Agent phân tích còn lệch với bộ đếm ở 4/180 câu trả lời của lần đo ngày 22/12. Các câu này giữ số của code và hiện "cần xem lại".
- Quy tắc đọc chiều tăng giảm là quy ước của sản phẩm, không phải kiểm định thống kê.
- Nguyên nhân trong báo cáo do Agent viết. Code kiểm được số và câu trả lời được dẫn, không kiểm được lập luận. Việc nên làm đôi khi còn chung chung.
- Bộ kiểm báo cáo vẫn có thể hiểu nhầm một cách diễn đạt mới. Khi đó báo cáo mất một câu đúng; câu này được nêu tên trên trang để người đọc xem lại.

## 11. Chạy lại

```text
python -m backend.tools.trials.uc07_report_simulated_trial --scenario more_negative_lower_rate --signals-only
python -m backend.tools.trials.uc07_report_trial --enable-provider --job <mã> --repeats 3 --token-budget 200000
python -m backend.tools.trials.uc07_remeasure_trial --enable-provider --job <mã> --token-budget 1100000
```

Lệnh đầu không gọi model, câu trả lời do kịch bản viết sẵn. Các tình huống khác: `tone_down`, `voice_up`, `stopped`. Hai lệnh sau gọi model và tốn token; lệnh cuối đo lại một lần đo mini-web đã lưu trong cơ sở dữ liệu riêng, không đụng vào lần đo cũ.
