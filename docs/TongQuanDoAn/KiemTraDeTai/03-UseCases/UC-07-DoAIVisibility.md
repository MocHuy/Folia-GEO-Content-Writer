# UC-07 - Đo AI visibility trước và sau khi có bài

Ngày đối chiếu: **27/10/2026**. Nguồn: [PDF đề tài, trang 13-14](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng K chính: **K2 (tools/skills), K4 (memory/state/context), K7 (verification/evaluation)**. Báo cáo chưa quy đổi thành điểm. PDF là bản nháp v1; rubric v3 ưu tiên nếu có mâu thuẫn.

## 1. Nội dung UC trong đề

Agent đi qua **sinh prompt → thu phản hồi → phân tích phản hồi → tính chỉ số**.

| Chế độ | Yêu cầu |
| --- | --- |
| Mô phỏng - **bắt buộc** | Answer engine = **LLM + retrieval trên mini-web snapshot**. Kho trước không chứa bài nhóm; kho sau thêm bài nhóm. Giữ cấu hình để cô lập tác động/tái lập. |
| API thật - tùy chọn | 1-2 LLM có web search qua API chính thức, tối đa 20 prompt, cache/ngân sách, tuân điều khoản và quy định 1.5.6. |

**Mỗi prompt chạy ít nhất 3 lần.** Agent phân tích từng câu trả lời thành thương hiệu được nhắc, vị trí, sắc thái, nguồn được trích và đối thủ được nhắc. Báo cáo ghi rõ công thức của 5 chỉ số:

| Chỉ số | Ý nghĩa theo đề |
| --- | --- |
| Brand Mentions | Số lần thương hiệu được nhắc. |
| Citation | Số lần website thương hiệu được trích dẫn. |
| Share of Voice (SoV) | Phần trăm lượt nhắc brand trên tổng brand + đối thủ ở cùng tập prompt. |
| Sentiment | Sắc thái tích cực/trung tính/tiêu cực khi nhắc brand. |
| Prominence | Vị trí và mức nổi bật của brand trong câu trả lời. |

Job dài phải lưu state **từng lời gọi**, cache theo `(model, prompt_id, lần, cấu hình kho)`, resume sau khi tắt chương trình và lưu lịch sử so sánh. Ví dụ 30 prompt ×3 lần ×2 cấu hình =180 lời gọi minh họa quy mô, không thay điều kiện số prompt/repeats của từng chế độ.

## 2. Repo hiện có gì

[measure_keywords](../../../backend/api/measurements.py) dùng **8 câu cố định**, so từ với keyword bài được duyệt local, match khi tỷ lệ từ ≥70%. Hàm gán `before=0`, `after=3` nếu match, lưu `mode=retrieval-simulation`, `total=24`, `repeats=3`. **Không gọi LLM, không thu câu trả lời, không đo mention/citation.** Hệ số 3 không phải ba lần lấy mẫu độc lập.

[Visibility](../../../src/pages/Visibility.tsx) đã ghi rõ "Mô phỏng - Không gọi AI", nói kết quả chỉ là so khớp từ khóa và giải thích hệ số lịch sử. Nhãn này trung thực; chưa biến phép so từ khóa thành answer engine LLM+retrieval bắt buộc của UC-07.

Lịch sử `measurements` được lưu cùng workspace. [Store hiện tại](../../../backend/storage/workspace.py) dùng **SQLite**, có import JSON cũ; việc lưu lịch sử này chưa phải state/cache từng lời gọi hoặc resume batch UC-07. [workflow.py](../../../backend/agent/workflow.py) có `maxRunCalls` cho **viết/kiểm bài**, còn [provider.py](../../../backend/llm/provider.py) có retry cho một số HTTP status; hai cơ chế đó chưa được dùng trong job visibility.

[gold.json](../../../evals/gold.json) chỉ có retrieval/claim/injection; chưa có 50 câu trả lời gán mention/citation/sentiment. [test_visibility](../../../backend/tests/core/test_backend.py) chỉ kiểm endpoint trả mode đúng, không đo accuracy hay resume của answer engine.

## 3. Đối chiếu từng tiêu chí chấp nhận

| # | Yêu cầu đề | Trạng thái | Bằng chứng hiện có | Thiếu cụ thể |
| --- | --- | --- | --- | --- |
| 1 | Mention accuracy ≥90% trên 50 câu trả lời gán tay, gồm viết tắt/không dấu/sai chính tả nhẹ. | **Chưa có** | Hàm normalize bỏ dấu dùng cho so keyword; brand kit có alias đối thủ. | Chưa có parser/mention detector câu trả lời, xử lý alias/fuzzy brand, dataset50 hoặc accuracy. |
| 2 | Trước-sau đủ 5 chỉ số, có mean/std qua các lần chạy. | **Chưa có** | Lưu before/after công thức keyword và lịch sử. | Answer engine trước/sau, phản hồi gốc, 3 lần độc lập, 5 chỉ số và mean/std. |
| 3 | Ngắt batch ~50%, resume với 0 call trùng phần đã xong, có cache log. | **Chưa có** | SQLite lưu workspace, chưa có bảng/job/call-key cho visibility. | Task state từng call, cache key đầy đủ và thử tắt/chạy lại ở giữa batch. |
| 4 | Trần số call/token; chạm trần dừng và báo phần thiếu. | **Chưa có cho UC-07** | Có budget cho article workflow, phép keyword hiện không gọi provider. | Budget/cost accounting cho job visibility và báo prompt/repeat/config chưa xong. |
| 5 | 429/timeout retry backoff tối đa 3 lần; lỗi khác ghi nhận, không hỏng toàn batch. | **Chưa có cho UC-07** | Provider bài viết retry HTTP429/502/503/504 trong 3 attempt (2 retry); timeout hiện ném lỗi ngay. | Chính sách retry visibility đúng yêu cầu, state lỗi từng task và tiếp tục các task khác. Generic adapter không chứng minh batch recovery. |

## 4. Sáu eval case tối thiểu

| Case đề yêu cầu | Hiện trạng | Bằng chứng cần tạo |
| --- | --- | --- |
| Câu trả lời nhắc rõ brand | Chưa phân tích câu trả lời AI. | Gold response và mention/citation/position parser. |
| Nhắc alias hoặc không dấu | Chỉ có normalize/alias dữ liệu, chưa có measurement response. | Ca alias/fuzzy response trong dataset50, chấm accuracy. |
| Chỉ nhắc đối thủ | Chưa có SoV/đối thủ trong output measurement. | Response gold và mẫu số SoV đúng, brand mention=0. |
| Nhắc brand với sắc thái tiêu cực | Chưa có sentiment. | Gold sentiment và parser/judge có rubric. |
| Batch bị ngắt rồi resume | SQLite persistence đơn thuần chưa có call-cache. | Ngắt ~50%, restart, so call ID/log để chứng minh không gọi lại call đã xong. |
| API429 | Có generic HTTP retry của writer, chưa có test visibility batch. | Stub429 cho một task, đo backoff/giới hạn, đảm bảo task khác tiếp tục và history không hỏng. |

Không gọi model trong lượt audit này. Chạy thêm writer bằng Upstage cũng không thay được phép đo visibility vì không tạo answer engine hay phản hồi trước/sau. Kết quả test/eval offline chung ở [tổng quan mục 3](../03-DanhSachUseCase.md) chỉ kiểm fixture/contract, không chứng minh các ngưỡng UC-07.

## 5. Kết luận U1/U2/U3 và backlog

| Mặt đánh giá | Hiện trạng |
| --- | --- |
| **U1 - Chức năng** | Chưa triển khai phép đo AI visibility đúng UC; có thử so keyword được gắn nhãn rõ. |
| **U2 - Harness K2/K4/K7** | Có provider/retrieval/storage làm nền, chưa có answer engine, batch state/call-cache/resume, parser hoặc budget measurement. |
| **U3 - Kiểm chứng** | Chưa có dataset50, 5 chỉ số, mean/std, accuracy≥90%, resume hoặc 6 case UC. |

Ưu tiên: chốt mini-web/prompt set; dựng answer engine LLM+retrieval bắt buộc; cố định snapshot trước/sau và cache key; lưu task/attempt/result/usage trong SQLite; parser 5 chỉ số và alias; chạy ≥3 lần/prompt; sau đó đo accuracy trên 50 đáp án và thử ngắt/resume/429/budget. Chế độ API có web search thật là phần tùy chọn và không cần làm trước mô phỏng bắt buộc.
