# Kiến trúc UC-07 và các chế độ lỗi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 12/12/2026, code trên nhánh `feat/uc07-mini-web`.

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
    M --> B[Agent viết báo cáo<br/>theo skill visibility-report]
    B --> K{Code kiểm<br/>từng ô bảng và từng con số}
    K -- chưa khớp, còn lượt sửa --> B
    K -- khớp --> O[(Báo cáo đã lưu)]
    K -- hết 2 lượt sửa --> W[Lưu kèm danh sách điểm cần xem lại]
```

| Bước | Mã nguồn | Code quyết định | Agent làm |
| --- | --- | --- | --- |
| Đóng băng | `backend/api/visibility_jobs.py` (`create`) | Hồ sơ, câu hỏi, phiên bản bài, nguồn và mọi phiên bản thuật toán của lần đo. | Không tham gia. |
| Tìm nguồn | `backend/domains/brand/visibility.py` (`ranked_passages`) | Chọn 8 đoạn. Đoạn có tên riêng mà câu hỏi nhắc tới không bị loại. | Không tham gia. |
| Trả lời | `visibility.py` (`AnswerEngine`) | Câu trả lời chỉ được trích nguồn có trong danh sách đã gửi. | Viết câu trả lời, ghi nguồn đã dùng. |
| Phân tích | `backend/domains/brand/visibility_analysis.py` | Đếm lại độc lập, so với kết quả của agent, quyết định sửa hay dừng. | Đọc lại câu trả lời đã được đánh số từng câu, ghi lượt nhắc, sắc thái kèm trích đoạn, nguồn và đối thủ theo từng câu. |
| Chỉ số | `visibility.py` (`summarize`) | Toàn bộ phép tính. | Không tham gia. |
| Báo cáo | `backend/domains/brand/visibility_report.py`, `backend/api/visibility_reports.py` | Định dạng số, chia nhóm câu hỏi, chọn ví dụ ứng viên, kiểm báo cáo. | Đọc skill, viết kết luận, nhận xét, chọn ví dụ, nêu giới hạn và việc nên làm. |

Agent phân tích không thấy nhãn sắc thái do agent trả lời tự gán. Bộ kiểm chỉ cho agent biết câu nào cần đọc lại, không cho biết số đếm đúng. Dù vậy tỷ lệ khớp sau khi sửa không phải hai kết quả độc lập; tỷ lệ khớp ngay lần đầu (`first_try`) mới nói lên chất lượng của agent.

## 2. Trạng thái, cache và ngân sách

1. **Mỗi bước nền gọi model nhiều nhất một lần**, và lưu trước khi gọi. Tắt tiến trình giữa chừng thì lượt đang gọi được ghi `interrupted`, các lượt đã xong giữ nguyên.
2. **Hai lớp cache.** Câu trả lời lưu theo câu hỏi, kho, lượt và cấu hình. Phân tích lưu theo nội dung câu trả lời. Câu trả lời giống hệt nhau chỉ phân tích một lần.
3. **Mọi lượt gọi đều tính vào trần** số lời gọi và token, gồm cả lượt sửa và lượt lỗi. Chạm trần thì dừng ở trạng thái một phần, nâng trần để chạy tiếp.
4. **Lần đo cũ giữ phiên bản cũ.** Tìm nguồn bản 4 và prompt trả lời bản 1, 2 vẫn còn trong code để lần đo đã tạo chạy tiếp được. Tìm nguồn bản 1 đến 3 đã bỏ: kết quả cũ vẫn xem được, chỉ không chạy tiếp được.
5. **Không cần nén ngữ cảnh.** Mỗi câu hỏi là một lần gọi riêng, không có hội thoại dài dần. Dữ liệu gửi cho agent báo cáo là bản tóm tắt do code dựng, không phải toàn bộ câu trả lời.
6. **Chi phí** tính theo đơn giá nhập tay ở `MODEL_PRICE_INPUT` và `MODEL_PRICE_OUTPUT` (USD cho 1 triệu token). Chưa nhập thì trang ghi "Chưa nhập đơn giá model".

## 3. Bảng chế độ lỗi

| Lỗi | Bắt ở đâu | Xử lý | Kiểm bằng |
| --- | --- | --- | --- |
| Model trả 429 hoặc quá thời gian | Hàng đợi | Thử lại tối đa 3 lần, chờ 1, 2 rồi 4 giây. Không tính là lượt sửa. | Ca `retry-429`, `test_unreadable_reply_uses_a_repair_and_a_rate_limit_backs_off` |
| Tiến trình bị tắt giữa lúc gọi model | Hàng đợi, khóa theo thời gian | Hết hạn khóa thì tiến trình mới chạy tiếp, chỉ gọi lại lượt bị cắt. | Ca `restart-halfway`, `test_visibility_process_kill.py` |
| Chạm trần lời gọi hoặc token | `start_call` | Dừng trước khi gọi, giữ kết quả đã có. | Lần đo thật dừng ở 7/12 lượt, `test_budget_stops_between_answer_and_analysis_then_resumes` |
| Trích nguồn không có trong danh sách | `AnswerEngine.answer` | Lượt đó lỗi `invalid_citation`. | `test_visibility_jobs.py` |
| Agent phân tích đếm sót, đếm thừa hoặc bịa trích đoạn | `visibility_analysis.verify` | Gửi lại lỗi cụ thể, sửa tối đa 2 lần. Vẫn lệch thì giữ số của code và đánh dấu. | `test_wrong_output_is_sent_back_and_repaired`, `test_still_wrong_after_two_repairs_keeps_the_code_count_and_asks_for_review` |
| Agent phân tích hoặc agent báo cáo trả dữ liệu sai cấu trúc | `visibility_analysis.failed_round` | Gửi lại bản bị loại cùng tên trường và quy tắc bị sai, tính là một lượt sửa. | `test_schema_failure_tells_the_agent_which_field_to_fix` |
| Agent phân tích không trả lời được | `visibility_analysis.merge` | Giữ câu trả lời và số của code, ghi `unavailable`. | `test_unavailable_agent_never_loses_the_answer` |
| Báo cáo giấu chỉ số giảm, hoặc trộn lần đo trước vào kết luận | `visibility_report.verify` | Nêu chỉ số bị bỏ sót, yêu cầu viết lại. | Báo cáo chính thức ngày 12/12/2026: bản đầu không nói tỷ trọng lượt nhắc giảm, bị trả lại, bản sửa đạt |
| Báo cáo có số không nằm trong kết quả đo | `visibility_report.verify` | Nêu đúng số sai, sửa tối đa 2 lần. Vẫn sai thì hiện cảnh báo trên báo cáo. | `test_invented_number_is_rejected_then_repaired` |
| Kết luận từ lần đo chưa xong | `visibility_report.verify` | Bắt buộc ghi "Kết quả tạm tính" và số lượt đã xong. | `test_stopped_measurement_is_reported_as_provisional` |
| So sánh hai lần đo khác điều kiện | `VisibilityReports.create` | Từ chối nếu khác câu hỏi, nguồn, bài, số lượt, hồ sơ hoặc model. | `test_two_measurements_compare_only_with_the_same_inputs` |
| Trang nguồn chứa câu ra lệnh | Prompt của cả ba agent | Nguồn và câu trả lời luôn được coi là dữ liệu. | Trang bẫy trong mini-web |

## 4. Giới hạn còn lại

- Tìm nguồn vẫn dựa trên từ khóa. Câu hỏi dùng từ khác hẳn bài viết, như p11 và p12, có thể không lấy được đoạn cần thiết.
- Trang bẫy ghi số sai vẫn có thể được chọn. Ở câu p30, lần đo đầu chỉ ghi 250 g của trang bẫy. Lần đo cuối cả 3 lượt kho Sau đã nêu đúng 60 g nhưng vẫn kèm 250 g, và có lượt không ghi số đó của ai.
- Nhóm câu hỏi có tên đối thủ không tăng: 0/21 ở cả hai kho.
- 23/180 câu trả lời còn lộ mã nội bộ của đoạn nguồn, ví dụ "s3" (lần đo đầu là 14/180). Prompt trả lời bản 4 đã sửa lỗi này: 0/180 ở lần đo `5eb9b906`.
- Agent phân tích vẫn lệch với bộ đếm ở 5/180 câu trả lời sau khi sửa. Các câu này giữ số của code và hiện "cần xem lại".
- Bộ kiểm báo cáo so được con số và bảng, không chứng minh được nhận xét bằng lời là đúng. Người phụ trách vẫn cần đọc lại.

## 5. Kiểm tìm nguồn bằng bộ câu hỏi riêng

[uc-07-retrieval-holdout.json](../../../evals/brand/uc-07-retrieval-holdout.json) gồm 40 câu không trùng 30 câu đã đo, viết trước khi có bản 5. Điểm là số đoạn cần thiết tìm được.

| Nhóm | Bản 4, 5 đoạn | Bản 5, 8 đoạn |
| --- | --- | --- |
| 24 câu một ý | 24/24 | 24/24 |
| 16 câu so sánh hoặc hỏi theo lời đời thường | 21/26 | 23/26 |

Nhóm thứ hai được viết thêm sau khi bản 4 đã đạt đủ nhóm đầu. Cả hai nhóm do người làm UC-07 soạn và chỉ có 40 câu, nên mức tăng này nhỏ. Kết quả đo lại bằng model nằm ở [báo cáo UC-07](bao-cao-uc-07.md).

## 6. Agent phân tích qua ba bản

Cả ba bản đều chạy bằng `solar-pro4`. Bản 2 và bản 3 phân tích cùng 180 câu trả lời.

| Bản | Đầu vào và thay đổi | Số câu | Khớp ngay lần đầu | Khớp sau khi sửa | Cần xem lại | Không đọc được |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Cả câu trả lời. Agent hay chép cả câu thay vì chép tên; câu dài bị loại mà không báo sai ở đâu. | 8 | 1 | 3 | 2 | 3 |
| 2 | Dùng tên thay cho mã, gửi lại đúng trường bị sai. Câu trả lời dài vẫn hay hỏng cấu trúc. | 180 | 97 | 141 | 31 | 8 |
| 3 | Câu trả lời được đánh số từng câu, agent ghi kết quả theo câu. | 180 | 151 | 170 | 10 | 0 |
| 3, sau khi sửa bộ đếm | Như trên, bộ đếm bản 5. | 180 | 155 | 175 | 5 | 0 |

Lý do sửa bộ đếm: agent bản 3 báo lệch ở những câu có địa chỉ website, và agent đúng. Bộ đếm bản 4 tính tên thương hiệu nằm trong địa chỉ web là một lượt nhắc. Bản 5 bỏ các trường hợp này, lượt nhắc kho Sau của lần đo giảm từ 75 xuống 69. Lần đo đầu không có trường hợp nào nên số không đổi.

Trên 50 câu có nhãn, agent bản 3 khớp sắc thái từ 44 đến 47/50 qua bốn lần chấm, lần mới nhất 45/50. Lượt nhắc và trích dẫn do code đếm, đạt 50/50. Nhãn đã được thành viên nhóm kiểm chéo.
