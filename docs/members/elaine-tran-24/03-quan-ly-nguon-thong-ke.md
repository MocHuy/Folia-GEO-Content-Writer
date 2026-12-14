# Task 3: Chuyển kho tri thức thành quản lý nguồn và thống kê

Ngày rà soát: 05/12/2026. Mốc so sánh file: HEAD `5be876c`. Commit sau [task 1](01-search-tu-do.md) và [task 2](02-pham-vi-kho-tri-thuc.md); chỉ stage phần còn lại thuộc task này.

## Mục đích và thay đổi

Màn hình Quản lý nguồn tổng hợp quan hệ nguồn với bài viết, quản lý domain và xem mức sử dụng thực tế. Phần tài liệu thương hiệu dùng chung vẫn có chỗ riêng. Nguồn đã crawl không tự động được coi là đã trích dẫn; trạng thái sử dụng và thống kê lấy từ trích dẫn có thật trong bài.

HEAD đã có `SourceManager` và trang thống kê. Task này hoàn thiện màn hình/quy tắc thống kê, không mô tả mọi chức năng quản lý nguồn là hoàn toàn mới.

## Hướng dẫn sử dụng

1. Vào tòa soạn, mở Quản lý nguồn. Chọn danh sách URL hoặc domain, tìm kiếm/lọc theo các tiêu chí trên màn hình. Danh sách toàn tòa soạn có phân trang; trong bài hiển thị nguồn của bài đó.
2. Chọn URL để xem nội dung đang dùng, tác giả, ngày, chủ đề, tier, bản lưu và trích đoạn đã dùng. Nội dung đầy đủ và chunk truy xuất là hai mức hiển thị khác nhau.
3. Sửa thông tin/chủ đề hoặc chọn nhanh chủ đề trên hàng. Đổi tier theo quyền được cấp và kèm trích đoạn căn cứ/lý do khi ghi đè; không suy tier từ cảm tính.
4. Bấm Kiểm tra cập nhật để lấy bản ứng viên; đọc đối chiếu rồi bấm Dùng phiên bản mới. Bản đã được trích dẫn trước đó vẫn giữ bằng chứng cũ. Nguồn cũ bóc tách kém được cảnh báo cần làm mới và bị loại khỏi lần retrieval tiếp theo.
5. Muốn trích dẫn: mở bài, bấm Gắn trích dẫn, chọn vị trí và chunk nguồn trong phần Trích dẫn rồi lưu bản thảo. Quyền chỉnh sửa phụ thuộc người được giao bài/người duyệt và trạng thái bài.
6. Chọn domain để xem đánh giá, URL và bài có dùng nguồn. Các thao tác chặn/lưu trữ/đổi policy cần đúng quyền và kiểm tra tác động tới bài liên quan.
7. Mở Thống kê, áp dụng bộ lọc, bấm số liệu/hàng để xem bản ghi tạo nên con số. Dùng Xem tất cả/Thu gọn với nhóm dài.

## Cách đọc thống kê

- Domain/URL được trích dẫn nhiều nhất tính theo việc sử dụng trong bài, không theo số lần gọi search hoặc số lượt tải trang.
- Mỗi domain/URL chỉ tính một lần cho mỗi bài có trích dẫn phù hợp bộ lọc; nhiều trích dẫn trong cùng bài không cộng thành nhiều bài. Nhóm URL theo chủ đề đếm URL chuẩn hóa duy nhất, nhóm domain đếm domain và nhóm bài đếm bài duy nhất.
- Các nhóm theo chủ đề gồm domain, URL và bài viết. Chủ đề bài tách khỏi chủ đề nguồn/domain; phân loại tự động không ghi đè lựa chọn thủ công.
- Một URL gắn ở hai bài là hai quan hệ nguồn. Số quan hệ trên sidebar không phải số URL duy nhất hay số blob lưu vật lý.
- Nguồn gỡ khỏi bài vẫn giữ lịch sử đối chiếu, nhưng không tính như quan hệ nguồn đang hoạt động. Xem chú thích Cách tính thống kê và bản ghi drill-down khi đối chiếu.

API quản lý dưới `/api/research/manage/`, gồm danh sách, thống kê, chi tiết, tác động và thao tác cập nhật theo quyền. Google key và luồng duyệt domain xem task 1; ranh giới dữ liệu xem task 2.

## File thay đổi và lý do so với HEAD

| File/nhóm file | Thay đổi và lý do |
| --- | --- |
| `src/pages/Knowledge.tsx` | Tài liệu thương hiệu riêng, bỏ cách thêm nguồn ngoài vào kho dùng chung; cải thiện vùng đọc/empty state. |
| `src/features/research/SourceManager.tsx`, `source-manager.css` | Danh sách theo bài, sửa nhanh chủ đề, phân trang, hiển thị thống kê và drill-down, cảnh báo nguồn cần tải lại, nội dung đang dùng và thao tác trích dẫn. |
| `src/features/research/QuickTopics.tsx` (mới), `ArticleCategories.tsx` | Chọn nhanh chủ đề và phân biệt lựa chọn thủ công với tự động. Backend classifier đã đi ở task 1. |
| `src/SourceDetails.tsx` | Đọc nội dung đầy đủ/chunk, thông tin và lịch sử snapshot rõ hơn. |
| `src/features/articles/ArticleDetail.tsx`, `CitationFields.tsx`, `editorial-desk.css` | Chỉ lấy phần còn lại về nút Gắn trích dẫn, nhãn/vị trí phần trích dẫn và cập nhật panel nguồn khi evidence thay đổi; phần nghiên cứu và scope đã đi ở task 1/2. |
| `src/App.tsx`, `src/types.ts` | Nếu còn hunk đếm nguồn/kiểu phục vụ quản lý thì đưa vào cùng nơi dùng; tránh lặp hunk đã đi ở task 2. |
| `backend/domains/knowledge/source_management.py` | Phần còn lại về sửa chủ đề, phân loại, thông tin bản lưu và dữ liệu cho màn hình quản lý; phần ingest/scope đã đi task 2. |
| `backend/tests/knowledge/test_source_management.py`, `test_article_auto_categories.py`, `test_quick_source_categories.py` | Test sửa metadata/chủ đề và bảo toàn phân loại thủ công. Hai file sau là file mới trong `backend/tests/`. |
| `tests/e2e/source-management.spec.ts` | Cập nhật kiểm thử thao tác quản lý nguồn theo hành vi hiện tại. |
| `tests/e2e/article-sources.config.ts`, `article-sources.spec.ts`, `fixtures/article-sources.tsx` (mới) | Fixture và kiểm tra panel nguồn của bài. Các đường dẫn rút gọn cùng gốc `tests/e2e/`. |
| `docs/members/elaine-tran-24/README.md` | Chỉ mục dẫn tới đúng ba tài liệu bàn giao, ghi env cần bổ sung và liên hệ hỗ trợ. Stage cùng task 3 để các link đều đã tồn tại sau commit. |

## Phần không gom vào ba commit này

Không dùng `git add .` hoặc stage cả `backend/domains/knowledge/`. Working tree còn thay đổi UC04 (claim extraction, fact-check, revision, report, evaluation), trang admin đánh giá, tập eval/snapshot, scripts thử live và provider failover. Chúng cần task riêng; ba task ở đây không tự cho phép gom hết những file đó.

Giữ ngoài các thay đổi riêng Writer/Bé Mè trong `backend/agent/writer.py`, phần không cần cho research của `context_manager.py`, `backend/llm/fallback.py`, `backend/llm/provider.py`, `backend/contracts/llm_contracts.py`, DNS trong `docker-compose.yml`/`.env.example`, `.dirac-cache/` và file lạ tên bắt đầu `ource workflow`. Không stage `.env` hoặc dữ liệu runtime/key. Test liên quan các phần ngoài phạm vi cũng không được gom chỉ vì tên có UC02/UC04.

## Kiểm tra và commit

Chạy `git diff --cached --check` và xem toàn bộ `git diff --cached` trước mỗi commit. Với trạng thái code đã tách cần chạy test phù hợp, `npm run lint:ui`, `npm test`, `npm run build`, `npm run eval` theo hướng dẫn repo. Test/eval dùng stub, không đọc env hoặc gọi provider thật. Tài liệu này không khẳng định bộ test hoặc ba index dự kiến đã pass.

Kết quả kiểm tra trong lần cập nhật doc: `git diff --check` không báo lỗi whitespace; `npm run lint:ui` báo một vi phạm C2 (raw hex ngoài token) tại `src/features/research/source-manager.css:230`. Chưa sửa CSS vì yêu cầu lần này là tài liệu và đề xuất lệnh commit. Chưa chạy test/build/eval cho ba trạng thái commit.

Commit message:

```text
Improve source management and manage usage and statistics

Read docs/members/elaine-tran-24/03-quan-ly-nguon-thong-ke.md for more
```
