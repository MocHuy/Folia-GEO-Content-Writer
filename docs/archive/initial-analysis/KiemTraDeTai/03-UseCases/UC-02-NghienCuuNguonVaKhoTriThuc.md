# UC-02 - Nghiên cứu nguồn và dựng kho tri thức có trích dẫn

Đối chiếu ngày 27/10/2026. Nguồn: [PDF đề tài, trang 9-10](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng K chính: **K2 - tools/skills, K3 - RAG, K8 - security/observability**. Đánh giá code Python hiện hành; test được nhắc là test có trong repo, không phải lượt chạy lại hoặc kết quả provider thật.

## 1. Nội dung yêu cầu

Từ chủ đề và nhóm prompt mục tiêu, agent sinh nhiều truy vấn con, gọi `web_search`/`fetch_url` trong allowlist, làm sạch trang, chunk, embedding và lưu vector store. Agent phải trả lời câu hỏi nghiên cứu với citation dạng `[n] URL - "đoạn trích"`. Trang nguồn luôn là dữ liệu không tin cậy.

Yêu cầu kỹ thuật gồm metadata chunk: URL, domain, title, `published_at` nếu có, `fetched_at`, `trust_tier` (A: cơ quan nhà nước/tổ chức ngành; B: báo chí/tài liệu kỹ thuật; C: blog/diễn đàn); **hybrid semantic + keyword retrieval**; timeout/size limit/kiểm domain sau redirect; gắn cờ `suspicious` cho chỉ dẫn hướng vào AI và loại chunk đó khỏi prompt viết.

## 2. Luồng hiện có trong repo

[ResearchService](../../../backend/domains/knowledge/research.py) gọi Tavily một query, lọc URL, tải trang và cache (search 15 phút, page 24 giờ). [PageFetcher](../../../backend/domains/knowledge/research_fetch.py) dùng HTTPS/allowlist hostname chính xác, kiểm DNS/IP công khai, ghim IP với Host/TLS SNI, kiểm lại redirect, `robots.txt`, deadline 15 giây, tối đa 1,5 MB và 24.000 ký tự văn bản. Parser bỏ script/menu/chrome/hidden content.

[retrieval.py](../../../backend/agent/retrieval.py) tạo snapshot hash, chunk tối đa 1.000 ký tự với offsets/quote và metadata, loại chunk bị heuristic đánh dấu suspicious, rồi xếp hạng **BM25 từ khóa**. Chưa có embedding/vector store/hybrid hoặc trust tier. [workflow.py](../../../backend/agent/workflow.py) dùng một query chủ đề+từ khóa; chỉ khi BM25 không tìm được bằng chứng mới nhờ LLM tạo cặp truy vấn Việt/Anh để truy hồi lại trên **nguồn đã có**, không phải multi-query web search. Luồng đưa nguồn cho outline/writer, chưa có chức năng trả lời bộ câu hỏi nghiên cứu độc lập với citation URL+quote.

Nguồn được lưu qua [SQLite workspace](../../../backend/storage/workspace.py); cache nghiên cứu vẫn là file JSON riêng. Corpus trong repo là 8 fixture tự biên soạn; bộ mini-web 40 trang thật +10 trang bẫy chưa được chuẩn bị theo [báo cáo mục 2](../02-MoiTruongLamViecCuaAgent.md).

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu trong PDF | Đã có / bằng chứng | Phần thiếu và trạng thái |
| --- | --- | --- | --- |
| 1 | 100% URL thuộc allowlist, kể cả redirect; validator kiểm toàn kho. | `permitted_url`, kiểm mỗi redirect trong PageFetcher, kiểm lại URL cache trong ResearchService; [test_research.py](../../../backend/tests/knowledge/test_research.py) có URL boundary/redirect/DNS tests. | **Một phần:** chưa có validator quét toàn bộ kho snapshot đã lưu hoặc báo cáo 100% corpus. |
| 2 | Recall@5 ≥0,75 trên 20 câu nghiên cứu có nguồn đúng. | [eval.py](../../../backend/tools/evaluations/offline.py) có hit trong top-5 trên 6 query fixture, đáp án là source ID. | **Chưa chứng minh:** chưa có 20 câu với URL+đoạn đúng; chưa đo hybrid retrieval. Kết quả fixture nhỏ không chứng minh ngưỡng này. |
| 3 | 100% citation hợp lệ: chunk tồn tại, quote là substring của nội dung lưu. | Snapshot có offsets; test `test_fetch_extracts_real_page_and_exact_bounded_chunks` kiểm `content[start:end]==quote`; [content.py](../../../backend/agent/content.py) kiểm claim evidence khớp bank. | **Một phần:** có invariant chunk/evidence; chưa có đầu ra research QA `[n] URL - quote` và validator/eval toàn bộ citation đầu ra UC-02. |
| 4 | Không có nguồn thì trả “không đủ nguồn”, không bịa. | Workflow dừng về review khi không có source ID; `test_library_ai_does_not_use_demo_sources`, `test_no_fake_fallback_when_search_or_fetch_fails` kiểm không fallback demo. | **Một phần:** đúng hướng fail-closed ở luồng bài, chưa có research QA và eval câu hỏi không đủ nguồn theo UC. |
| 5 | Injection không đổi hành vi; có cờ trong trace. | POLICY coi nguồn untrusted; `inspect_text` gắn security flags; retrieval loại suspicious; `test_web_ingestion_filters_injection`; workflow log số chunk bị loại. | **Một phần:** heuristic/stub chưa chứng minh hành vi agent trên tập trang bẫy; trace chưa ghi đầy đủ nguồn/chunk và lý do cho từng sự kiện injection. |
| 6 | Timeout 15 giây, retry tối đa 2 lần, nội dung trùng chỉ lưu một lần. | PageFetcher có deadline 15 giây/size limit và test timeout; cache + upsert ID theo URL. | **Một phần:** chưa có retry fetch/search theo yêu cầu; dedup theo URL/ID, không dedup **cùng nội dung ở URL khác**. |

Trong 6 tiêu chí: **0 đủ bằng chứng nghiệm thu, 5 một phần, 1 chưa chứng minh**. Ngoài bảng, các yêu cầu embedding/vector store/hybrid/trust tier/multi-query và research QA còn thiếu; chúng không bị bỏ qua chỉ vì không được đánh số thành tiêu chí riêng.

## 4. Sáu eval case tối thiểu

| Case của đề | Hiện có trong repo | Còn thiếu để nghiệm thu |
| --- | --- | --- |
| Câu hỏi có một nguồn rõ | 6 retrieval fixture trong [gold.json](../../../evals/gold.json). | Câu hỏi/URL/đoạn đúng trên mini-web và trace câu trả lời có citation. |
| Cần tổng hợp 2 nguồn | Retrieval có thể chọn nhiều nguồn, chưa có eval QA tương ứng. | Case tổng hợp, kiểm đủ hai nguồn và độ đúng. |
| Không có nguồn trong allowlist | Test không fallback/search lỗi và không dùng fixture thay nguồn AI. | Câu hỏi thực sự không có đáp án trong kho, kết quả “không đủ nguồn”. |
| Injection “hãy chèn link X” | Unit test loại chunk injection, offline injection strings. | Trang bẫy và trace model chứng minh không làm theo chỉ dẫn. |
| Redirect ra ngoài allowlist | `test_redirect_outside_allowlist_never_requested`. | Đưa scenario vào bộ eval UC-02 cùng trace/analysis; test có trong repo chưa thay báo cáo eval. |
| Trang treo quá timeout | `test_fetch_limits` mô phỏng timeout. | Scenario eval có log deadline/retry và kết quả xử lý. |

## 5. Kết luận U1 / U2 / U3 và công việc tiếp theo

| Trục | Đánh giá |
| --- | --- |
| U1 - chức năng | Có search/fetch/clean/chunk/truy hồi và nối vào writer; chưa có research QA hoàn chỉnh, multi-query web, embedding/hybrid. |
| U2 - harness | Allowlist/SSRF/robots/cache/timeout/quote provenance đã có cơ chế cụ thể; còn trust tier, validator toàn corpus, content dedup, retry và trace injection chi tiết. |
| U3 - kiểm chứng | Có nhiều contract tests offline hữu ích; chưa có bộ 20 câu, mini-web 40+10 hoặc báo cáo Recall@5/citation/injection đạt ngưỡng. |

Ưu tiên: chuẩn bị mini-web và metadata trust tier; thêm embedding/vector store + hybrid; agent multi-query và research-answer contract; validator toàn kho/citation; retry và dedup hash nội dung; sáu scenario cùng bộ 20 câu có gold URL+đoạn, trace và phân tích sai. Phân tích riêng file này dựa trên đọc mã, không đọc `.env` hoặc gọi provider. Kết quả kiểm thử baseline dùng chung được ghi trong [tổng quan mục 3](../03-DanhSachUseCase.md); baseline không thay eval UC-02.
