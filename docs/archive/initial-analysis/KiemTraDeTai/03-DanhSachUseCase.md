# Kiểm tra đề tài 04 - Phần 3: Danh sách use case

Ngày đối chiếu: **27/10/2026**. Nguồn yêu cầu: [mục 3 của PDF, trang 6-18](../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Đây là trang đọc chung cho **11 báo cáo UC riêng** trong thư mục `03-UseCases/`.

## 1. Cách đọc và quy định của mục 3

Đề có 11 UC, mỗi UC tối đa 1,5 điểm, tổng phần agent tối đa 7,5 điểm. Năm UC trọn điểm đủ đạt trần; đề khuyến nghị làm 6-7 UC để dự phòng. Tập UC nộp phải phủ đủ K1-K8; đề nêu thiếu mỗi mảng trừ 0,5 điểm. Mỗi sinh viên phải sở hữu ít nhất một UC. Đây là điều kiện đề nêu, **không phải điểm mà repo hiện tại đã đạt**.

Mỗi UC được chấm theo U1 (chức năng), U2 (thiết kế harness theo mảng K chính), U3 (kiểm chứng: ít nhất 5 eval case, trace và phân tích). UC nào có danh sách 6 eval case trong đề thì báo cáo riêng giữ đủ cả 6. Kiểm thử hợp đồng bằng stub hoặc eval heuristic nhỏ không tự chứng minh các ngưỡng accuracy/recall của agent.

Ba agent kiểm tra song song các nhóm UC-01-03, UC-04-07, UC-08-11; mỗi UC có file riêng, ghi lại yêu cầu, bằng chứng mã nguồn, các điều kiện còn thiếu và eval case. Đã kiểm đủ **58 tiêu chí chấp nhận được đánh số** và **59 eval case tối thiểu** trong 11 UC; các yêu cầu kỹ thuật/schema không đánh số cũng được ghi riêng. Kết luận dựa vào runtime hiện hành, không lấy `legacy/node-backend/` làm bằng chứng đang chạy. Store hiện đã dùng **SQLite**; việc lưu state trong SQLite cần được phân biệt với resume đúng checkpoint hoặc tránh lặp lời gọi model.

## 2. Mục lục và tình trạng từng UC

| UC | Báo cáo riêng | K chính | Nhận định tổng quát |
| --- | --- | --- | --- |
| 01 | [Phân tích thương hiệu và sinh tập prompt](03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md) | K1 | Có brand kit/form nhập; chưa có pipeline BrandProfile → PromptSet theo contract của UC. |
| 02 | [Nghiên cứu nguồn và kho tri thức](03-UseCases/UC-02-NghienCuuNguonVaKhoTriThuc.md) | K2, K3, K8 | Có tải/tìm nguồn, allowlist, snapshot và BM25; thiếu hybrid/vector retrieval, metadata đầy đủ và nghiệm thu trên mini-web. |
| 03 | [Dàn ý và viết bài GEO](03-UseCases/UC-03-DanYVaVietBaiGEO.md) | K1, K2 | Có outline/writer, hai skill và citation; contract OutlinePlan/validator GEO, chống đạo văn và eval còn thiếu. |
| 04 | [Fact-checker](03-UseCases/UC-04-FactChecker.md) | K3, K6, K7 | Có stage/prompt kiểm claim, evidence guard và gate; thiếu trust tier, một số trường báo cáo và số đo recall/accuracy theo đề. |
| 05 | [Editor SEO-GEO](03-UseCases/UC-05-EditorSEO-GEO.md) | K6, K7 | Có review/score trong output fact-check và vài luật bản thảo; chưa có Editor độc lập với checklist ≥15 mục và eval 10 bài. |
| 06 | [Schema markup JSON-LD](03-UseCases/UC-06-SchemaMarkupJSON-LD.md) | K1, K7 | Chưa có pipeline JSON-LD. JSON Schema kiểm output LLM hiện tại phục vụ mục đích khác. |
| 07 | [Đo AI visibility](03-UseCases/UC-07-DoAIVisibility.md) | K2, K4, K7 | Có thử nghiệm từ khóa và lịch sử; chưa có answer engine LLM + retrieval, 5 chỉ số, batch/cache/resume theo UC. |
| 08 | [Làm mới bài cũ](03-UseCases/UC-08-LamMoiBaiCu.md) | K3, K5 | Có sửa/kiểm lại bản thảo và lưu một số phiên bản; chưa có workflow làm mới bài đã đăng, diff chờ duyệt và restore theo UC. |
| 09 | [Lịch nội dung và bộ nhớ dài hạn](03-UseCases/UC-09-LichNoiDungVaBoNho.md) | K4, K5 | Có lưu trạng thái bài/brand; chưa có lịch 4 tuần ≥8 bài, compaction và bộ nhớ biên tập liên phiên theo yêu cầu. |
| 10 | [Duyệt và xuất bản WordPress](03-UseCases/UC-10-DuyetVaXuatBanWordPress.md) | K5, K8 | Gate duyệt local có nhiều kiểm tra; WordPress mới OAuth/đọc site, chưa có publish, approval resume và idempotency CMS đầy đủ. |
| 11 | [MCP server](03-UseCases/UC-11-MCPServer.md) | K6, K8 | Có hàm/API nội bộ; chưa có server MCP, interface/scopes và client interoperability theo UC. |

Chưa có căn cứ để ghi một UC đã nghiệm thu trọn vẹn U1-U3. Điều này không có nghĩa các phần đã làm không có giá trị: UC-02/03/04/10 có nền tảng triển khai cụ thể, còn mức đạt phải dựa vào từng bảng chấp nhận và phép đo tương ứng.

## 3. Bảng phủ kiến thức theo đề

| Mảng | Nội dung | UC có thể dùng để phủ theo bảng đề |
| --- | --- | --- |
| K1 | Model, structured output, agent loop | 01, 03, 06 |
| K2 | Tool use và skills | 02, 03, 07 |
| K3 | RAG | 02, 04, 08 |
| K4 | Memory, state, context | 07, 09 |
| K5 | Workflow, human-in-the-loop | 08, 09, 10 |
| K6 | Multi-agent / MCP | 04, 05, 11 |
| K7 | Verification, evaluation | 04, 05, 06, 07 |
| K8 | Security, observability | 02, 10, 11 |

Việc một UC xuất hiện trong bảng không chứng minh repo đã phủ mảng K đó. Cần hiện vật thiết kế và kiểm chứng của UC mà nhóm thực sự chọn. Đặc biệt, **SQLite/workspace history chưa tự đủ K4 của UC-07/09**, và dùng một model với nhiều nhãn stage chưa tự chứng minh đầy đủ coordination của các agent ở K6.

## 4. Bằng chứng kiểm thử chung của lượt rà soát

Đã chạy ngày **27/10/2026**:

| Kiểm tra | Kết quả | Giới hạn |
| --- | --- | --- |
| `npm test` | **97 passed**, 1 cảnh báo deprecation Starlette/httpx | Test API, store, workflow và contract với stub/transport giả; không chứng minh chất lượng LLM hoặc toàn bộ eval case của môn. |
| `npm run eval` | `providerCalls=0`; retrieval **6/6**, guard claim **12/12**; injection **5 TP, 3 TN, 0 FP, 0 FN** | Fixture nhỏ với BM25/guard heuristic; không phải Recall@5 trên 20 câu hỏi nghiên cứu hay accuracy fact-checker trên 40 claim. |

Lần chạy test ban đầu trong sandbox gặp lỗi quyền truy cập thư mục tạm của pytest trên Windows; chạy lại ngoài sandbox hoàn tất với kết quả trên. Không đọc `.env` hoặc gọi model/search provider. Báo cáo eval được ghi trong `.local/eval-report.json`. Không chạy build vì lượt này chỉ bổ sung Markdown, không sửa chức năng frontend/backend.

## 5. Các thiếu hụt dùng chung cần giải quyết

1. **Dữ liệu nghiệm thu:** mini-web ≥40 trang thật + ≥10 trang bẫy, đáp án riêng, và các tập eval đúng quy mô ở [báo cáo mục 2](02-MoiTruongLamViecCuaAgent.md).
2. **Contract và validator:** bổ sung schema/field của từng UC, kiểm nội dung bằng code ở những điều kiện định lượng; tránh chỉ đặt yêu cầu trong prompt.
3. **Trace và số đo:** lưu trace đủ để phân tích lỗi; đo đúng đối tượng, số lượng case, công thức và ngưỡng trong từng UC; không gán tỷ lệ fixture cho hiệu năng LLM.
4. **Quy trình dài và tác động ra ngoài:** chứng minh resume/idempotency ở UC-07/09/10 bằng kịch bản ngắt, lỗi và retry; kiểm quyền, đích CMS và người duyệt ở server.

Chỉ bổ sung tài liệu kiểm tra trong lượt này; đề gốc trong `doc/` được giữ nguyên.
