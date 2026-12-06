# Báo cáo hiện trạng UC-02 và UC-04

Bản cập nhật quản lý nguồn, giao diện, danh mục file UC2 và cấu hình Docker/Torch: [Cập nhật ngày 04/12/2026](source-management-update-2026-12-04.md).

Cập nhật: 04/12/2026, múi giờ Asia/Saigon. Người phụ trách: Trần Ánh Dương (`elaine-tran-24`). Báo cáo phản ánh branch `uc2-uc4-update` sau khi đưa riêng UC2 từ stash vào nền `main`. Các thay đổi đang được stage, chưa commit/push tại thời điểm kiểm tra.

## 1. Mức độ hoàn thiện

| Use case | Hiện trạng | Kết luận |
| --- | --- | --- |
| **UC-02: Nghiên cứu nguồn và kho tri thức (RAG)** | Đã khôi phục và nối các module nghiên cứu, crawl, snapshot, chính sách nguồn, retrieval, API và giao diện vào branch hiện tại. Bộ test tập trung: **149 passed**. | Đã tích hợp phần triển khai và kiểm tra offline cốt lõi. **Chưa hoàn tất nghiệm thu toàn bộ**, còn lỗi kiểm tra mở rộng và chưa xác nhận trên môi trường chạy thật. |
| **UC-04: Kiểm chứng sự thật** | Giữ luồng kiểm chứng của `main`; những cải tiến UC4 trong stash chưa được tích hợp. Một số file UC4 vẫn là untracked. | **Chưa hoàn thiện bản tích hợp UC4**. Không dùng số liệu fixture từ các báo cáo cũ để khẳng định UC4 hiện tại đã đạt. |

Không gán phần trăm hoàn thành vì chưa có bộ tiêu chí đã được kiểm chứng đầy đủ trên branch này.

## 2. UC-02 đã có những gì?

| Nhóm chức năng | Phần đã đưa vào code | Giới hạn hiện tại |
| --- | --- | --- |
| Chính sách nguồn | Danh sách domain/tier/topics trong `config/allowlist.json`; API xem/sửa policy; kiểm quyền và version; áp dụng theo tòa soạn. | Chưa xác nhận triển khai PostgreSQL và thao tác trên trình duyệt trong lượt tích hợp này. |
| Tìm kiếm nguồn | Tạo truy vấn từ chủ đề và câu hỏi; tìm web; mở rộng truy vấn Việt/Anh khi thiếu nguồn; ghi trace và budget. | Test dùng stub/mock; chưa đo chất lượng sinh truy vấn và tìm kiếm bằng provider thật sau tích hợp. |
| Đọc trang và thu thập website | Fetch trong allowlist; kiểm URL, địa chỉ mạng, redirect, robots, timeout và kích thước; trích nội dung; thu thập website thương hiệu. | Chưa nghiệm thu độ đầy đủ khi trích nội dung trên toàn bộ corpus hoặc website thật. |
| Kho tri thức | Lưu nguồn, raw HTML và snapshot bất biến; chia chunk và metadata; quản lý phiên bản, xóa nguồn/snapshot khỏi danh sách sử dụng; giữ phạm vi tòa soạn. | Kiểm tra offline/SQLite không thay thế kiểm tra hạ tầng PostgreSQL thực tế. |
| Retrieval/RAG | BM25, vector, RRF; lọc nguồn trùng; relevance và coverage; lưu nguồn đã crawl để dùng lại. | Chưa có benchmark model trên tập gold được review độc lập; không coi điểm fixture là chất lượng AI. |
| Hỏi đáp có trích dẫn | API nghiên cứu/trả lời dựa vào nguồn, xác minh snapshot và trích dẫn. | Các fixture endpoint mở rộng còn cần đối chiếu với contract snapshot/relevance mới; chưa xác nhận luồng hỏi đáp end-to-end thật. |
| Giao diện và API | Kho tri thức, tìm nguồn, policy, thu thập website, chi tiết nguồn và màn hình đánh giá UC2; nối bước nghiên cứu vào article workflow. | Build và lint đạt; chưa kiểm tra bằng browser trong lượt này. |

Các vị trí chính:

- `backend/domains/knowledge/`: `research.py`, `research_answers.py`, `research_fetch.py`, `domain_policy.py`, `source_repository.py`, `source_retrieval.py`, `source_audit.py`, `relevance.py`, `website_collection.py`, `brand_knowledge.py` và thư mục `retrieval/`.
- `backend/api/workspace.py`, `backend/api/routers/sources.py`, `backend/api/routers/admin.py`: các endpoint UC2.
- `backend/agent/workflow.py`: phần nghiên cứu trước khi lập dàn ý/viết bài; phần kiểm chứng và viết bài giữ theo nền `main`.
- `src/pages/Knowledge.tsx`, `src/SourceDetails.tsx`, `src/features/research/`, `src/features/admin/KnowledgeModelEvaluation.tsx`: giao diện UC2.

## 3. UC-04 đang ở đâu?

Luồng kiểm chứng đang nối trong ứng dụng là phần của `main`, chủ yếu ở `backend/agent/claim_extraction.py`, `backend/agent/evidence_policy.py`, `backend/agent/fact_checker.py`, `backend/agent/verification.py` và các bước kiểm chứng trong workflow.

Bản làm việc cũ có thêm cải tiến về extraction, tìm bằng chứng cho claim, chính sách 1A/2B, xử lý mâu thuẫn, vòng sửa bài và đánh giá fact-check. **Các cải tiến này chưa được ghép vào branch để nghiệm thu UC4.** Chúng còn trong `stash@{0}` và một số file untracked; sự hiện diện của file trong thư mục không chứng minh ứng dụng đang gọi chúng.

Phần dùng chung đã bổ sung cho UC2 gồm tier hiệu lực theo policy và kiểm tra bằng chứng/snapshot đã lưu. Những thay đổi đó không đồng nghĩa đã tích hợp toàn bộ UC4.

`claimEdits.ts` cũ được cất ngoài repo tại `C:\Users\anhdu\senhom19\uc4-preserved\src\features\articles\claimEdits.ts` để tránh bị TypeScript quét vào build UC2. Stash gốc vẫn được giữ.

## 4. Kết quả kiểm tra gần nhất

Các kết quả dưới đây là của lượt tích hợp UC2 trong cuộc trao đổi ngày 04/12/2026, không phải một lượt test mới khi dọn tài liệu.

| Kiểm tra | Kết quả và phạm vi |
| --- | --- |
| Bộ test UC2 tập trung | **149 passed, 1 warning**. Gồm pipeline UC2, research, source snapshots, crawl, website collection, query generation, discovery repairs, knowledge deletion và brand knowledge. Toàn bộ chạy offline. |
| TypeScript typecheck | Đạt. |
| Production build | Đạt; còn cảnh báo bundle lớn. |
| UI lint | Đạt, 0 lỗi. |
| Kiểm tra retrieval/QA mở rộng | Một lượt đạt 177 test nhưng dừng ở lỗi fixture endpoint và thiếu dataset; dataset 30 câu đã được khôi phục sau đó. **Chưa có kết quả chạy lại toàn bộ bộ mở rộng sau thay đổi cuối.** |
| Snapshot acceptance | Bị chặn bởi `Original corpus hash mismatch` giữa corpus và manifest. Chưa sửa dữ liệu/gold/hash để làm test qua. |
| `npm test` toàn dự án | Chưa đạt; dừng ở bước nạp một số test UC4/provider chưa được tích hợp từ stash. |
| `npm run eval` | Chưa đạt; lỗi xử lý timestamp kết thúc bằng `Z` ở phần lịch biên tập trên Python 3.10. |
| Provider/model thật, PostgreSQL và browser | Chưa chạy xác nhận trong lượt tích hợp này. |

## 5. Những phần chưa đủ điều kiện chốt hoàn thành

**UC2:** cần xử lý mismatch corpus/manifest, đối chiếu các fixture endpoint với contract hiện tại, chạy lại bộ kiểm tra mở rộng, kiểm tra browser và PostgreSQL, rồi đánh giá chất lượng nguồn/câu trả lời bằng provider thật trên dữ liệu đã review. Hiện có code và regression offline, chưa đủ bằng chứng để ghi “hoàn thiện 100%”.

**UC4:** cần tích hợp riêng thay đổi từ stash, xử lý lỗi đang có và chạy lại extraction/checker, provenance/độc lập nguồn, stale report, giới hạn vòng sửa và approval gate. Chưa xác nhận recall/accuracy trên bài đầy đủ, khả năng sửa sạch claim lỗi hoặc luồng Writer/checker thật.

Thư mục `experiments/` giữ các JSON/script bằng chứng lịch sử. Chúng không thay thế kết quả hiện tại ở mục 4. Tài liệu kế hoạch và báo cáo cũ đã được đưa ra khỏi thư mục domain; báo cáo này cùng tài liệu cập nhật được liên kết ở đầu trang mô tả hiện trạng đang làm việc.

## 6. Quản lý nguồn và tri thức từng bài (04/12/2026)

Đã bổ sung `SourceManager.tsx` cho tòa soạn và bài, `ArticleCategories.tsx` cho nhiều nhãn do người viết chọn hoặc LLM đề xuất rồi lưu. Màn tòa soạn có danh sách tên miền, URL theo bài và thống kê; kho tài liệu dùng chung và luồng thu thập website được giữ trong mục riêng. URL gốc vẫn dùng để hiển thị. Khóa chuẩn hóa chỉ dùng chống trùng và gộp thống kê, giữ nguyên đường dẫn và query, bỏ fragment.

`source_management.py` cung cấp các thao tác dưới `/api/research/manage/`: `list`, `detail`, `stats`, `impact`, `domain`, `member`, `categories`, `suggest-categories`. Phân quyền và phạm vi tòa soạn được kiểm tra phía server. Mọi thay đổi tên miền cần token của bản xem trước ảnh hưởng; nguồn của bài có token chống ghi đè. Lưu trữ loại tên miền khỏi nghiên cứu mới nhưng giữ bằng chứng cũ. Khôi phục đưa về trạng thái bị chặn để xét duyệt lại.

Membership giữ `selectedSource` và `snapshotId`. Tải nội dung khác tạo `candidateSource`; thao tác `adopt` mới chọn bản đó cho nghiên cứu tiếp theo. UC2 kiểm tra lại kết quả retrieval với phiên bản được chọn. Trích dẫn đang có vẫn tra đúng bản bằng chứng cũ; gỡ membership không xóa văn bản hay citation. Cảnh báo thay đổi nguồn thuộc bài, không tạo thêm trạng thái nội dung URL.

Thống kê mặc định chỉ tính citation trong phiên bản hiện tại của bài tòa soạn, không tính lần tìm/tải/gắn nguồn. Chế độ lịch sử đọc `sourceUsage`. Domain/URL được tính theo số bài khác nhau; URL chuẩn hóa gộp qua các bài. Nhiều nhãn được tính một lần ở mỗi nhãn; nhãn bài lấy từ chính bài. Nguồn bên ngoài là mặc định, có lựa chọn tài liệu thương hiệu hoặc gộp. Ngày theo giờ Việt Nam: citation dùng `usedAt`, tên miền dùng `registeredAt`, URL dùng `addedAt`, bài dùng `createdAt`. Bản ghi cũ thiếu ngày không được gán ngày giả và không xuất hiện khi lọc ngày.

Kiểm tra của thay đổi này: **74 test backend đạt** trong `test_source_management`, `test_source_discovery`, `test_source_snapshots`, `test_expanded_source_policy`, `test_research`; **2 test giao diện Edge đạt** trên bản build với backend offline và dữ liệu nguồn giả lập. Test giao diện nằm ở `tests/e2e/source-management.spec.ts`, cấu hình chạy bản build ở `source-management.config.ts`. Build, TypeScript và UI lint đạt. Chưa gọi provider thật hoặc xác nhận PostgreSQL trong lượt này. `npm test` vẫn dừng ở lỗi import của các test provider/UC4; `npm run eval` vẫn lỗi timestamp ISO kết thúc `Z` trong `brand_memory.py` trên Python 3.10. Bộ kiểm tra mở rộng còn lỗi ở source audit và các contract newsroom cũ; các kết quả tập trung ở trên không đồng nghĩa toàn bộ dự án đã đạt.
