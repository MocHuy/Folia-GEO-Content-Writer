# Domain 3: Khởi tạo & Tái sinh Nội dung (Authoring & Refresh)

**Thành viên Phụ trách Chính:** Võ Thị Xuân Quỳnh (`wuindapoet`)  
**Các Use Case Quản lý:**
- **UC-03:** Dàn ý và viết bài chuẩn GEO (Outline & Writing)
- **UC-08:** Làm mới bài viết cũ (Content Refresh & Revision)

---

**Bàn giao N6** [N6.3 · Soạn thảo và làm mới bài viết](../../project/n6-ban-giao-nghiep-vu.md) · [Báo cáo cá nhân](../../members/wuindapoet/README.md)

Khi bàn giao UC-03 và UC-08, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

Cập nhật UC08 ngày 12/12/2026: `backend/domains/authoring/refresh_sources.py` quản lý nguồn riêng của đề xuất,
gồm lựa chọn snapshot cùng tòa soạn, kiểm nguồn an toàn theo policy knowledge, đọc URL ngoài workspace lock
và áp dụng membership sau duyệt. `GET /api/articles/{id}/refresh-sources` trả danh sách nguồn được phép chọn;
`POST /api/articles/{id}/refresh` với `mode=ai` nhận `savedSources: [{sourceId, snapshotId}]` và `sourceUrls: [URL]`.
Giữ API gắn nguồn thông thường chặn bài published; đường UC08 không sửa bài hoặc nguồn đang dùng khi chờ.
`refresh_service.py` lưu snapshot nội dung/nguồn cũ và gắn nguồn vào bản sao trước khi áp dụng.
`backend/storage/publication_repository.py` giữ evidence và membership trong revision để khôi phục đúng nguồn.
API chịu trách nhiệm quyền writer/reviewer, kiểm phiên bản và policy trước khi duyệt;
domain knowledge tiếp tục chịu trách nhiệm tải URL, domain policy và lưu snapshot. Không bỏ module cũ của knowledge.

Cập nhật UC03 ngày 11/12/2026: `src/features/articles/ArticleComposer.tsx` cho chọn chế độ nguồn,
kiểm nguồn dùng chung đã lưu và lưu nháp để gắn nguồn riêng trước khi chạy. Không tự nhập nguồn của bài khác.
`backend/agent/workflow.py` tiếp tục dùng `sources_for_article` để giới hạn nguồn theo bài và thương hiệu;
không thay bước kiểm policy hoặc yêu cầu bằng chứng. Giữ điều kiện 30 câu hỏi và rule nguyên cụm từ khóa.
`backend/tests/agent/test_n4_writer.py` kiểm retry tại checkpoint dàn ý với snapshot đã gắn hợp lệ;
`tests/e2e/article-composer.spec.ts` kiểm chế độ kho nguồn, nguồn không dùng được, lưu nháp và điều kiện 30 câu hỏi.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |
| `backend/tools/trials/n4_live.py` | Chạy thử model trên dữ liệu mẫu | `backend/agent/writer.py` và `workflow.py` thực hiện luồng viết trong ứng dụng | API tạo bài và runtime | Giữ runner để lưu trace khi chạy thử. |
| `backend/api/articles.py` | Sửa và kiểm lại bản thảo | `backend/domains/authoring/refresh_service.py` xử lý đề xuất cho bài published | Các action `refresh*` trên Article Detail | Giữ edit/recheck cho bản thảo và giữ API adapter cho bài published. |

## 1. Mục tiêu Nghiệp vụ của Domain

Domain này là "công xưởng sáng tạo nội dung", chịu trách nhiệm biến các chỉ dẫn thương hiệu và tài liệu nghiên cứu thành các bài viết hoàn chỉnh:
1. **Dàn ý & Viết bài Định hướng GEO (UC-03):**
   - **Lập Dàn ý Thông minh (`OutlinePlan`):** Xác định cấu trúc tiêu đề H1/H2/H3 hợp lý, phân bổ các câu hỏi người dùng mục tiêu, cấu trúc phần hỏi đáp nhanh (FAQ) và các bước hướng dẫn (How-To).
   - **Mẫu Thiết kế Answer-First (Answer-First Pattern):** Đưa câu trả lời súc tích, trực diện (Direct Summary) lên đầu mỗi mục con trước khi diễn giải chi tiết, giúp các Answer Engine dễ dàng trích dẫn làm đoạn trích nổi bật (Featured Snippet).
   - **Viết theo Phân đoạn Song song (Batching Execution):** Chia nhỏ bài viết dài (800 - 2.000 từ) thành các batch nhỏ (2 sections/lần gọi LLM) để kiểm soát nghiêm ngặt token limit, tránh hiện tượng mô hình bị cắt cụt văn bản hoặc suy giảm chất lượng ở phần cuối bài.
   - **Gắn Trích dẫn Nguồn Tự động (Citations):** Mỗi đoạn khẳng định sự thật đều được gắn thẻ nguồn tương ứng từ kết quả truy hồi của Domain 2.
   - **Kiểm soát Văn phong & Chống Đạo văn:** Tuân thủ giọng văn thương hiệu và giới hạn trùng lặp câu chữ (n-gram repetition $\le 5\%$).
2. **Làm mới Bài viết Cũ (UC-08):**
   - Tiếp nhận phản hồi từ Editor Agent hoặc yêu cầu cập nhật khi có dữ liệu/sự thật mới từ Kho tri thức.
   - Tự động viết lại (Rewrite) có định hướng cho các đoạn vi phạm mà vẫn giữ nguyên vẹn cấu trúc và những phần thông tin chuẩn xác đã có.
   - Lưu trữ các bản nháp theo lịch sử phiên bản bất biến (`n5_revisions`).

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/features/articles/ArticleEditor.tsx`<br>`src/features/articles/ArticleDetail.tsx` (Draft view) | Trình soạn thảo văn bản, giao diện xem dàn ý, thanh tiến độ sinh bài theo từng batch |
| **API Endpoints** | `backend/api/articles.py` | `POST /api/articles/{id}/run`<br>`POST /api/articles/{id}/edit`<br>`POST /api/articles/{id}/recheck` |
| **Core Logic** | `backend/agent/writer.py`<br>`backend/agent/workflow.py`<br>`backend/agent/writer_contracts.py`<br>`backend/tools/trials/n4_live.py` | Pipeline sinh dàn ý, bộ nạp skill GEO, cơ chế section batching, thuật toán kiểm tra lặp từ |
| **Kiểm thử** | `backend/tests/agent/test_n4_writer.py`<br>`backend/tests/agent/test_writer_contract.py`<br>`backend/tests/tools/test_n4_live.py` | Kiểm thử sinh dàn ý hợp lệ, batching hoàn chỉnh, bắt lỗi token limit và trích dẫn chuẩn |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

- Chuẩn bị ít nhất **5 kịch bản sinh bài hoàn chỉnh** từ các tập prompt khác nhau để đo lường độ phủ của prompt (Prompt Coverage) và tính tự nhiên của bài viết.

## UC-08 implementation note

The refresh pipeline now lives in `backend/domains/authoring/refresh_service.py`. `POST /api/articles/{id}/refresh` analyses a published article against stored sources and returns a `keep`, `patch`, or `rewrite` proposal with findings, block diffs, reasons, evidence, and a base content version/hash. It does not mutate the article.

Writer gửi bản viết lại qua `refresh` với `proposalId`, `edits` (vị trí → nội dung mới) và `reason`. Server lưu diff và cấp mã đề xuất mới. Reviewer xem hết các thay đổi rồi gửi duy nhất `proposalId` tới `refresh-approve`. Với patch/rewrite, server lưu snapshot cũ và chuyển bài về `review`. `refresh-restore` tạo phiên bản mới từ revision N5 đã chọn. Ngưỡng patch dùng số đoạn thân bài thay đổi chia tổng số đoạn thân bài. Kiểm tra link dựa vào metadata đã lưu.

Test: `.venv\\Scripts\\python.exe -m pytest backend/tests/authoring/test_authoring_refresh.py -q`.

### AI làm mới toàn bài hoặc một phần

- `backend/domains/authoring/ai_refresh.py` dùng model đã cấu hình, hai skill Writer và nguồn an toàn để sinh bản sửa cho các block của bài đã đăng. Cấu trúc section của bài được giữ để đối chiếu từng vị trí.
- `POST /api/articles/{id}/refresh` với `mode=ai`, `scope=all|selected`, `locations`, `instruction`, `contentVersion`, `contentHash` tạo proposal. Model chạy ngoài lock; server kiểm phiên bản, nguồn, brand và proposal trước khi lưu.
- `AIRefreshForm.tsx` cho chọn phạm vi và yêu cầu. Người dùng xem diff rồi chấp nhận/từ chối; owner có thể làm cả hai bằng một tài khoản. Apply tạo version mới ở `review` cho bước kiểm chứng tiếp theo.
- Nguồn cập nhật được truy hồi từ kho đã lưu. Cần bổ sung nguồn mới vào kho khi muốn cập nhật dữ kiện. Các bài kiểm thử dùng model stub và giữ eval answer keys ngoài ngữ cảnh model.
- Kiểm thử bổ sung ở `backend/tests/authoring/test_ai_refresh.py` và ca AI trong `tests/e2e/authoring-refresh.spec.ts` (bật `E2E_REFRESH_AI=1` để dùng stub offline).
