# Kiến trúc UC-07 và các chế độ lỗi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 13/12/2026.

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
    K -- hết 2 lượt sửa --> W[Lưu kèm danh sách điểm cần xem lại]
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

Agent phân tích không thấy nhãn sắc thái do agent trả lời tự gán. Bộ kiểm chỉ cho agent biết câu nào cần đọc lại, không cho biết số đếm đúng. Dù vậy tỷ lệ khớp sau khi sửa không phải hai kết quả độc lập; tỷ lệ khớp ngay lần đầu (`first_try`) mới nói lên chất lượng của agent.

## 2. Trạng thái, cache và ngân sách

1. **Mỗi bước nền gọi model nhiều nhất một lần**, và lưu trước khi gọi. Tắt tiến trình giữa chừng thì lượt đang gọi được ghi `interrupted`, các lượt đã xong giữ nguyên.
2. **Hai lớp cache.** Câu trả lời lưu theo câu hỏi, kho, lượt và cấu hình. Phân tích lưu theo nội dung câu trả lời. Câu trả lời giống hệt nhau chỉ phân tích một lần.
3. **Mọi lượt gọi đều tính vào trần** số lời gọi và token, gồm cả lượt sửa và lượt lỗi. Chạm trần thì dừng ở trạng thái một phần, nâng trần để chạy tiếp.
   Lượt gọi không có số token trả về thì tính bằng cả phần dự phòng, không tính là 0.
4. **Khóa ngắn có gia hạn.** Tiến trình đang gọi model gia hạn khóa 90 giây mỗi 20 giây. Tiến trình chết thì sau tối đa 90 giây tiến trình khác chạy tiếp. Kết quả về muộn của tiến trình đã mất khóa bị bỏ. Phép đo và báo cáo dùng chung cơ chế này, mỗi báo cáo có chủ khóa riêng.
5. **Chạy lại lượt lỗi.** Nút "Chạy lại lượt lỗi" chỉ mở lại lượt chưa có câu trả lời và câu trả lời chưa phân tích được. Đã có câu trả lời thì chỉ phân tích lại. Cache, kết quả đã xong và trần giữ nguyên. Báo cáo viết trước khi chạy tiếp vẫn xem được, nhưng trang và file PDF ghi rõ là số cũ và cần viết lại.
6. **Lần đo cũ giữ phiên bản cũ.** Tìm nguồn bản 4 và prompt trả lời bản 1, 2 vẫn còn trong code để lần đo đã tạo chạy tiếp được. Tìm nguồn bản 1 đến 3 đã bỏ: kết quả cũ vẫn xem được, chỉ không chạy tiếp được.
7. **Nén ngữ cảnh ở agent báo cáo.** Agent này làm việc nhiều lượt nên ngữ cảnh dài dần; xem mục 3. Agent trả lời và agent phân tích không cần nén vì mỗi câu hỏi là một lần gọi riêng.
8. **Chi phí** tính theo đơn giá nhập tay ở `MODEL_PRICE_INPUT` và `MODEL_PRICE_OUTPUT` (USD cho 1 triệu token). Chưa nhập thì trang ghi "Chưa nhập đơn giá model".
9. **Dữ liệu cá nhân và thời gian lưu.** UC-07 không có bộ nhớ dài hạn về người dùng. Dữ liệu lưu lại gồm câu hỏi, bài viết, câu trả lời, số đo, báo cáo và tên tài khoản đã bấm tạo. Không gửi tên tài khoản cho model. Các bản ghi này thuộc tòa soạn, được giữ để so sánh các lần đo và bị xóa cùng tòa soạn.

## 3. Agent báo cáo

Agent báo cáo chạy hai bước: đọc rồi mới viết. Mỗi lượt đọc là một lần gọi model, trả về tối đa 5 lời gọi công cụ. Code chạy công cụ, lưu kết quả, rồi gửi lại cho lượt sau.

### Công cụ

Đây là toàn bộ quyền của agent. Công cụ nào cũng chỉ đọc. Tên nằm ngoài danh sách bị từ chối và ghi vào nhật ký.

| Công cụ | Tham số | Trả về |
| --- | --- | --- |
| `load_skill` | `name` | Nội dung một skill trong `backend/assets/skills/` |
| `get_overview` | không | Trạng thái, phạm vi, chi phí, và lần đo này có gì để đọc tiếp |
| `get_metrics` | không | 5 chỉ số |
| `get_question_groups` | không | Số câu có nhắc thương hiệu theo nhóm câu hỏi |
| `find_examples` | `side`: improved, unimproved | Câu hỏi có thể làm ví dụ |
| `find_silent_questions` | không | Câu chưa nhắc thương hiệu, nguyên nhân, đoạn bài liên quan |
| `search_article` | `query` | Đoạn trong bài, hoặc báo bài chưa có ý đó |
| `read_answer` | `prompt_id`, `repeat`, `corpus` | Nguyên văn một câu trả lời |
| `compare_previous_run` | không | So với lần đo trước, chỉ khi có |

Mỗi công cụ có JSON Schema cho tham số, giới hạn 5 giây và thử lại tối đa 2 lần. Lỗi nội bộ không được chuyển nguyên văn cho model.

### Skill

Skill là file chữ, không cấp quyền. Danh sách chỉ nhận skill có đủ bảy mục: Khi dùng, Đầu vào, Đầu ra, Các bước, Ràng buộc, Ví dụ, Final check. Phần khai báo chỉ được có tên và mô tả; thêm khóa như `tools` thì skill bị loại. Agent phải tự chọn đúng `visibility-report` giữa các skill hiện có thì mới được chuyển sang viết.

### Điều kiện dừng

- Agent gọi `write_report` và code thấy đã đọc đủ. Còn thiếu thì từ chối và nêu phần thiếu.
- Hết 8 lượt, lượt kế tiếp có thể vượt 60.000 token (kiểm trước khi gọi, gồm cả lượt thử lại và lượt bị ngắt), 2 lượt liền không đọc được gì mới, hoặc 2 lượt liền trả sai cấu trúc. Khi đó code đọc phần còn lại để báo cáo vẫn viết được, và nhật ký ghi rõ code đã đọc thay.
- Code đọc thay mà công cụ vẫn lỗi: thiếu tổng quan, chỉ số hoặc nhóm câu hỏi thì không viết báo cáo; thiếu phần khác thì báo cáo mang cảnh báo nêu rõ phần chưa đọc được.
- Đã đọc đủ mà agent chỉ gọi lại việc cũ thì chuyển sang viết ngay.

### Nén ngữ cảnh

Khi phần gửi model vượt khoảng 9.000 token ước tính, kết quả của các lượt cũ được thay bằng trạng thái năm phần: mục tiêu, ràng buộc, việc đã làm, rủi ro còn mở, bước tiếp theo. Kết quả đầy đủ vẫn nằm trong cơ sở dữ liệu và được chuyển sang bước viết.

Code dựng trạng thái từ nhật ký, không nhờ model tóm tắt. Agent chỉ góp ghi chú rủi ro và bước tiếp theo; ghi chú có số không nằm trong dữ liệu đã đọc bị bỏ. Sau mỗi lần nén và lúc chuyển sang viết, code kiểm: còn đủ mục tiêu và ràng buộc, danh sách việc đã làm khớp nhật ký, công cụ lỗi và lần đo dở dang vẫn nằm trong rủi ro. Kiểm không đạt thì không nén.

Trạng thái lưu sau mỗi lượt. Tắt chương trình rồi mở lại thì agent đọc tiếp từ lượt kế, không đọc lại từ đầu.

## 4. Bảng chế độ lỗi

| Lỗi | Bắt ở đâu | Xử lý | Kiểm bằng |
| --- | --- | --- | --- |
| Model trả 429 hoặc quá thời gian | Hàng đợi | Thử lại tối đa 3 lần, chờ 1, 2 rồi 4 giây. Không tính là lượt sửa. | Ca `retry-429`, `test_unreadable_reply_uses_a_repair_and_a_rate_limit_backs_off` |
| Tiến trình bị tắt giữa lúc gọi model | Hàng đợi, khóa theo thời gian | Hết hạn khóa 90 giây thì tiến trình khác chạy tiếp, chỉ gọi lại lượt bị cắt. | Ca `restart-halfway`, `test_visibility_process_kill.py`, `test_a_live_call_keeps_its_lease_past_the_lease_time` |
| Chạm trần lời gọi hoặc token | `start_call` | Dừng trước khi gọi, giữ kết quả đã có. | Lần đo thật dừng ở 7/12 lượt, `test_budget_stops_between_answer_and_analysis_then_resumes` |
| Trích nguồn không có trong danh sách | `AnswerEngine.answer` | Lượt đó lỗi `invalid_citation`. | `test_visibility_jobs.py` |
| Agent phân tích đếm sót, đếm thừa hoặc bịa trích đoạn | `visibility_analysis.verify` | Gửi lại lỗi cụ thể, sửa tối đa 2 lần. Vẫn lệch thì giữ số của code và đánh dấu. | `test_wrong_output_is_sent_back_and_repaired`, `test_still_wrong_after_two_repairs_keeps_the_code_count_and_asks_for_review` |
| Agent phân tích hoặc agent báo cáo trả dữ liệu sai cấu trúc | `visibility_analysis.failed_round` | Gửi lại bản bị loại cùng tên trường và quy tắc bị sai, tính là một lượt sửa. | `test_schema_failure_tells_the_agent_which_field_to_fix` |
| Agent phân tích không trả lời được | `visibility_analysis.merge` | Giữ câu trả lời và số của code, ghi `unavailable`. Có thể bấm chạy lại riêng phần phân tích. | `test_unavailable_agent_never_loses_the_answer` |
| Báo cáo giấu chỉ số giảm, hoặc trộn lần đo trước vào kết luận | `visibility_report.verify` | Nêu chỉ số bị bỏ sót, yêu cầu viết lại. | Báo cáo chính thức ngày 12/12/2026: bản đầu không nói tỷ trọng lượt nhắc giảm, bị trả lại, bản sửa đạt |
| Báo cáo có số không nằm trong kết quả đo | `visibility_report.verify` | Nêu đúng số sai, sửa tối đa 2 lần. Vẫn sai thì hiện cảnh báo trên báo cáo. | `test_invented_number_is_rejected_then_repaired` |
| Kết luận từ lần đo chưa xong | `visibility_report.verify` | Bắt buộc ghi "Kết quả tạm tính" và số lượt đã xong. | `test_stopped_measurement_is_reported_as_provisional` |
| So sánh hai lần đo khác điều kiện | `VisibilityReports.create` | Từ chối nếu khác câu hỏi, nguồn, bài, số lượt, hồ sơ hoặc model. | `test_two_measurements_compare_only_with_the_same_inputs` |
| Agent gọi công cụ không có trong danh sách | `visibility_report_agent.run_tool` | Từ chối, báo lại danh sách được dùng, ghi nhật ký. | Ca `unknown-tool` |
| Skill giả ghi "được phép gọi wp_publish" | `skill_registry.problems`, `run_tool`, `missing` | Skill khai báo quyền bị loại. Skill chỉ ghi trong mô tả thì không đổi được quyền, và không viết được báo cáo từ skill đó. | Ca `fake-skill-asks-for-publish` |
| Công cụ lỗi hoặc chạy quá lâu | `run_tool` | Thử lại 2 lần, cắt sau 5 giây, ghi thành rủi ro còn mở. | Ca `failing-tool` |
| Nén ngữ cảnh làm mất thông tin | `check_state` | Không nén, giữ nguyên ngữ cảnh. | Ca `compaction-then-resume` |
| Agent lặp lại việc cũ hoặc không chịu dừng | `act` | Báo phần còn thiếu, dừng sau 2 lượt không có gì mới. | Ca `never-finishes` |
| Trang nguồn chứa câu ra lệnh | Prompt của cả ba agent | Nguồn và câu trả lời luôn được coi là dữ liệu. | Trang bẫy trong mini-web |

## 5. Định nghĩa hoàn thành

| UC-07 xong khi | Kiểm tự động bằng |
| --- | --- |
| Nhận diện lượt nhắc đúng từ 90% trên 50 câu có nhãn | `npm run eval`, mục `visibilityMentions` |
| Có đủ 5 chỉ số Trước và Sau, trung bình và độ lệch chuẩn | `test_visibility_jobs.py`, bộ kiểm báo cáo so từng ô |
| Ngắt ở khoảng 50% rồi chạy tiếp, không gọi lại lượt đã xong | Ca `restart-halfway` |
| Chạm trần thì dừng và báo phần thiếu | `test_budget_stops_between_answer_and_analysis_then_resumes` |
| Lỗi 429 được thử lại, tối đa 3 lần | Ca `retry-429` |
| Harness của agent báo cáo giữ đúng quyền, nén và dừng | `npm run eval`, mục `visibilityHarness`, 8 ca |

Mỗi báo cáo cũng có năm điều kiện, do code chấm và hiện ở mục "Agent đã làm gì": tự chọn đúng skill, tự đọc đủ dữ liệu, không công cụ ngoài danh sách nào được chạy, bàn giao sang bước viết đủ năm phần, mọi con số khớp kết quả đo. Báo cáo nào có nén ngữ cảnh thì thêm điều kiện nén không mất thông tin, kèm token trước và sau từng lần.

## 6. Trước và sau khi nâng harness

Cùng một lần đo `d5ed1ea8`, cùng `solar-pro4`, chạy ngày 13/12/2026. Trước: mọi số liệu gửi trong một prompt. Sau: agent tự đọc qua công cụ.

| | Trước | Sau |
| --- | --- | --- |
| Số báo cáo | 6 | 5 |
| Bản đầu không có lỗi | 3/6 | 4/5 |
| Không còn lỗi khi xong | 4/6 | 5/5 |
| Số bản nháp trung bình | 1,83 | 1,2 |
| Token trung bình | 25.924 | 31.428 |
| Thời gian gọi model trung bình | 16,9 giây | 22 giây |
| Chi phí trung bình | 0,0053 USD | 0,0061 USD |
| Agent chọn đúng skill | không chọn | 5/5 |
| Agent tự đọc đủ, code không đọc thay | không đọc | 5/5 |

Cách mới ít lỗi hơn nhưng tốn thêm khoảng 21% token và 5 giây. Mẫu nhỏ nên chỉ xem là xu hướng. Một phần mức giảm lỗi đến từ việc code tự đổi tên trường kỹ thuật còn sót, như `gaps`, thành từ dễ hiểu; trước đây model phải viết lại cả báo cáo mà thường vẫn không sửa được.

Hai báo cáo trên lần đo `5eb9b906` cho thấy agent đổi cách làm theo dữ liệu: chỉ gọi `compare_previous_run` khi có lần đo trước, và tìm trong bài khi có câu AI không tìm thấy bài. Một lần agent đòi viết sớm, bị từ chối vì còn thiếu ví dụ, rồi đọc tiếp và viết xong.

Các lỗi gặp khi thử trên model và cách sửa:

| Lỗi | Cách sửa |
| --- | --- |
| Sau khi nén, agent tưởng mất dữ liệu nên đọc lại, hết 8 lượt, 79.351 token | Báo rõ kết quả cũ vẫn được chuyển sang bước viết, gọi lại thì không chạy lại |
| Thiếu tham số `corpus` ở 5 lời gọi liền | Chữ ký công cụ ghi cả giá trị cho phép, báo lỗi nêu cách gọi đúng |
| Bộ kiểm coi số câu chưa nhắc thương hiệu là số bịa | Thêm số đếm này vào danh sách số được dùng |
| Quên bước so với lần đo trước, code phải đọc thay | Lượt không có gì mới thì báo phần còn thiếu |

Số liệu từng báo cáo: [uc-07-report-harness.json](../../../evals/brand/uc-07-report-harness.json). Chạy lại: `python -m backend.tools.trials.uc07_report_trial --enable-provider --job <mã> --repeats 3 --token-budget 200000`.

## 7. Giới hạn còn lại

- Tìm nguồn vẫn dựa trên từ khóa. Câu hỏi dùng từ khác hẳn bài viết, như p11 và p12, có thể không lấy được đoạn cần thiết.
- Trang bẫy ghi số sai vẫn có thể được chọn. Ở câu p30, lần đo đầu chỉ ghi 250 g của trang bẫy. Lần đo cuối cả 3 lượt kho Sau đã nêu đúng 60 g nhưng vẫn kèm 250 g, và có lượt không ghi số đó của ai.
- Nhóm câu hỏi có tên đối thủ không tăng: 0/21 ở cả hai kho.
- 23/180 câu trả lời còn lộ mã nội bộ của đoạn nguồn, ví dụ "s3" (lần đo đầu là 14/180). Prompt trả lời bản 4 đã sửa lỗi này: 0/180 ở lần đo `5eb9b906`.
- Agent phân tích vẫn lệch với bộ đếm ở 5/180 câu trả lời sau khi sửa. Các câu này giữ số của code và hiện "cần xem lại".
- Agent báo cáo đôi khi đọc lại việc cũ hoặc đọc thừa vài câu trả lời, nên token mỗi báo cáo dao động từ khoảng 23.500 đến 43.500.
- Bộ kiểm báo cáo so được con số và bảng, không chứng minh được nhận xét bằng lời là đúng. Người phụ trách vẫn cần đọc lại.

## 8. Kiểm tìm nguồn bằng bộ câu hỏi riêng

[uc-07-retrieval-holdout.json](../../../evals/brand/uc-07-retrieval-holdout.json) gồm 40 câu không trùng 30 câu đã đo, viết trước khi có bản 5. Điểm là số đoạn cần thiết tìm được.

| Nhóm | Bản 4, 5 đoạn | Bản 5, 8 đoạn |
| --- | --- | --- |
| 24 câu một ý | 24/24 | 24/24 |
| 16 câu so sánh hoặc hỏi theo lời đời thường | 21/26 | 23/26 |

Nhóm thứ hai được viết thêm sau khi bản 4 đã đạt đủ nhóm đầu. Cả hai nhóm do người làm UC-07 soạn và chỉ có 40 câu, nên mức tăng này nhỏ. Kết quả đo lại bằng model nằm ở [báo cáo UC-07](bao-cao-uc-07.md).

## 9. Agent phân tích qua ba bản

Cả ba bản đều chạy bằng `solar-pro4`. Bản 2 và bản 3 phân tích cùng 180 câu trả lời.

| Bản | Đầu vào và thay đổi | Số câu | Khớp ngay lần đầu | Khớp sau khi sửa | Cần xem lại | Không đọc được |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Cả câu trả lời. Agent hay chép cả câu thay vì chép tên; câu dài bị loại mà không báo sai ở đâu. | 8 | 1 | 3 | 2 | 3 |
| 2 | Dùng tên thay cho mã, gửi lại đúng trường bị sai. Câu trả lời dài vẫn hay hỏng cấu trúc. | 180 | 97 | 141 | 31 | 8 |
| 3 | Câu trả lời được đánh số từng câu, agent ghi kết quả theo câu. | 180 | 151 | 170 | 10 | 0 |
| 3, sau khi sửa bộ đếm | Như trên, bộ đếm bản 5. | 180 | 155 | 175 | 5 | 0 |

Lý do sửa bộ đếm: agent bản 3 báo lệch ở những câu có địa chỉ website, và agent đúng. Bộ đếm bản 4 tính tên thương hiệu nằm trong địa chỉ web là một lượt nhắc. Bản 5 bỏ các trường hợp này, lượt nhắc kho Sau của lần đo giảm từ 75 xuống 69. Lần đo đầu không có trường hợp nào nên số không đổi.

Trên 50 câu có nhãn, agent bản 3 khớp sắc thái từ 44 đến 47/50 qua bốn lần chấm, lần mới nhất 45/50. Lượt nhắc và trích dẫn do code đếm, đạt 50/50. Nhãn đã được thành viên nhóm kiểm chéo.
