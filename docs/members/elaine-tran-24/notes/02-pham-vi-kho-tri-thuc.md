# Task 2: Phạm vi kho tri thức theo tòa soạn và bài viết

Ngày rà soát: 05/12/2026. So sánh file với HEAD `5be876c`; khi stage sau task 1 chỉ lấy các hunk còn lại của task 2. Đọc [task 1](01-search-tu-do.md) để cấu hình và hiểu dependency đã đưa vào commit trước.

## Mục đích và phạm vi thực tế

Mỗi tòa soạn có phạm vi dữ liệu riêng, tránh trộn nguồn giữa các tòa soạn có chủ đề giống nhau. HEAD đã có cơ chế tenant trong app; thay đổi này bổ sung helper scope và áp dụng ranh giới vào nguồn/retrieval, không phải xây mới toàn bộ hệ thống nhiều tòa soạn.

Trong từng tòa soạn, mã hiện tại còn thu hẹp nguồn dùng chung:

| Loại | Phạm vi sử dụng |
| --- | --- |
| Hồ sơ thương hiệu và trang trên host website thương hiệu được cấu hình | Dùng chung trong tòa soạn. |
| Nguồn bên ngoài | Gắn vào bài đích; không tự động trở thành kho dùng chung cho mọi bài. |
| Snapshot/blob lưu vật lý | Cache và lịch sử đối chiếu, không tự cấp quyền dùng nguồn cho bài khác. |
| Snippet khám phá | Ứng viên, không phải bằng chứng hay nguồn đã gắn. |

Research, viết lại và visibility baseline dùng nguồn của bài cộng tài liệu thương hiệu hợp lệ. MCP `kb_search` có `articleId` tìm trong phạm vi bài đó; không có `articleId` chỉ tìm tài liệu thương hiệu. Dùng cùng URL ở hai bài vẫn là hai quan hệ gắn nguồn, có thể chọn phiên bản riêng.

## Hướng dẫn sử dụng

1. Chọn đúng tòa soạn trước khi tạo bài, thêm nguồn hoặc xem danh sách.
2. Cập nhật hồ sơ thương hiệu và website của thương hiệu. Hồ sơ được đồng bộ thành tài liệu truy xuất; có thể thu thập website thương hiệu, tối đa 10 trang/lượt.
3. Với URL ngoài thương hiệu, mở bài rồi thêm nguồn, hoặc chọn rõ bài nhận nguồn từ màn hình quản lý. Không lưu URL ngoài thành tài liệu dùng chung bằng cách đổi nhãn.
4. Muốn dùng lại nguồn ở bài khác, chọn thao tác thêm vào bài khác và chọn bài đích. Đối chiếu snapshot trước khi sử dụng.
5. Chuyển tòa soạn để kiểm tra danh sách/bài/nguồn tương ứng; không dùng ID nguồn ở tòa soạn khác để truy cập nội dung.
6. Khi dùng chế độ nguồn đã lưu, kiểm tra nguồn riêng của bài và tài liệu thương hiệu, không kỳ vọng tự tìm được nguồn ngoài chỉ gắn ở bài khác.

API: `/api/research/ingest` nhận `articleIds` và URL hoặc `sourceId`/`snapshotId`. Search/fetch/answer lưu nguồn cần `articleId`; riêng fetch tài liệu thương hiệu được phép thiếu `articleId` nhưng cả host đầu vào và host đích đều phải thuộc website thương hiệu. Preview search là trường hợp xem trước, không tự lưu/gắn nguồn. `/api/workspace.sources` chỉ trả tài liệu thương hiệu dùng chung; `sourceMembershipCount` đếm quan hệ nguồn đang hoạt động của bài.

## File thay đổi và lý do so với HEAD

| File/nhóm file | Thay đổi và lý do |
| --- | --- |
| `backend/domains/newsroom/scope.py` (mới, dependency đã stage task 1) | Chuẩn hóa mã tòa soạn, lọc nguồn và cấp ID theo scope. |
| `backend/domains/knowledge/newsroom_retrieval.py`, `backend/domains/knowledge/newsroom_corpus.py` (mới) | Adapter retrieval đúng tòa soạn/bài; fixture hai tòa soạn được ghi nhãn dữ liệu tự soạn và dọn nguồn mẫu cũ từng bị gắn nhãn web thật. |
| `backend/domains/knowledge/source_scope.py`, `brand_knowledge.py`, `website_collection.py` (mới) | Nhận diện tài liệu thương hiệu, đồng bộ hồ sơ, thu thập website đúng host và giới hạn số trang. |
| `backend/domains/knowledge/article_sources.py` | Hợp nhất nguồn riêng của bài với tài liệu thương hiệu và giữ quan hệ snapshot. |
| `backend/domains/knowledge/source_management.py` | Chỉ lấy hunk ingest/đích bài/loại nguồn và scope; phân loại hàng loạt và hiển thị chi tiết thuộc task 3. File import `article_categories.py`, dependency đã đi ở task 1. |
| `backend/api/workspace.py` | Kiểm tra bài đích, nguồn thương hiệu và trạng thái bài; chỉ gắn nguồn được chọn; workspace trả đúng phạm vi và số quan hệ nguồn. |
| `backend/api/articles.py`, `backend/agent/workflow.py` | Chỉ lấy hunk chuyển `attached_sources` sang `sources_for_article`; tránh bỏ sót nhánh viết lại/làm mới/nghiên cứu. Các hunk nghiên cứu đã đi ở task 1. |
| `backend/api/visibility_jobs.py`, `src/features/visibility/VisibilityPanel.tsx` | Baseline lấy evidence đúng bài và thương hiệu; giao diện diễn đạt đúng phạm vi. |
| `backend/api/brand_profiles.py` | Đồng bộ tri thức khi khởi tạo/kích hoạt hồ sơ và thu thập sau lưu phù hợp. |
| `backend/storage/workspace.py`, `backend/storage/postgres_schema.py` | Dọn fixture sai nhãn; bổ sung blob nội dung bất biến dùng chung vật lý, không đồng nghĩa dùng chung nghiệp vụ. |
| `backend/mcp_gateway/boundary.py`, `backend/assets/contracts/mcp-v1/tools.json` | Thêm `articleId` và thực thi phạm vi `kb_search`; schema trace đi cùng contract trả về. |
| `backend/mcp_gateway/runtime.py`, `backend/tests/integrations/test_mcp_gateway.py` | Fixture policy offline tường minh và kiểm thử contract, không gọi Safe Browsing thật. |
| `src/api.ts` | Export `currentNewsroomId` để liên kết và trạng thái nguồn dùng đúng tòa soạn. |
| `src/features/research/WebsiteCollection.tsx`, `DomainPolicy.tsx` (mới), `AttachSource.tsx`, `ResearchPanel.tsx` | Thu thập website thương hiệu, xem policy và thêm/tìm nguồn có bài đích. Helper `source-url.ts` đã đi cùng task 1. |
| `src/features/articles/ArticleComposer.tsx`, `ArticleDetail.tsx`, `src/App.tsx`, `src/types.ts` | Chỉ lấy hunk tên/phạm vi nguồn và số lượng theo bài/tòa soạn; phần UI quản lý còn lại dành task 3. `sourceMembershipCount` phải có type cùng nơi sử dụng. |
| `backend/tests/newsroom/test_newsroom_scope.py`, `test_article_source_scope.py`, `test_shared_kb.py`, `test_brand_knowledge.py`, `test_website_collection.py`, `test_knowledge_deletion.py` (mới) | Ranh giới tòa soạn/bài, thương hiệu, thu thập website và xóa khỏi phạm vi truy xuất. Tên rút gọn cùng thư mục `backend/tests/`. |
| `tests/e2e/website-collection.spec.ts` (mới) | Kiểm tra thao tác thu thập tài liệu website thương hiệu. |

## Stage và kiểm tra

Cập nhật sau rà test: `backend/domains/newsroom/service.py` kiểm tra mã tòa soạn trước khi tạo đường dẫn. Test được chuyển khỏi API fixture đã ngừng dùng sang API hiện tại, nguồn ngoài phải có bài đích, domain thử nghiệm được duyệt tường minh và Safe Browsing dùng stub. Làm mới chỉ tạo bản ứng viên; test phải chọn bản mới trước khi kỳ vọng evidence thay đổi. Các thay đổi nối luồng nghiên cứu còn lại được bàn giao ở commit riêng theo [ghi chú bổ sung](04-research-integration.md). Lỗi kiểm chứng snapshot thuộc UC04 được sửa trong commit riêng.

Stage theo thứ tự task 1 rồi task 2; dùng `git add -p` với các file được chia hunk ở bảng. Các file `backend/app.py` và research cần helper scope nên một phần hạ tầng đã xuất hiện trong task 1. Không stage lại nguyên file để kéo theo hunk task 3/UC04.

Đối chiếu test scope với chính sách hiện tại: một số test cũ còn kỳ vọng mọi nguồn web hiện trong workspace, trong khi workspace bây giờ chỉ trả tài liệu thương hiệu. Không coi test cũ là đặc tả thay cho chính sách mới. Chưa chạy/khẳng định pass các commit đã tách trong lần cập nhật doc này.

Commit message:

```text
Scope article and newsroom knowledge separately

Read docs/members/elaine-tran-24/02-pham-vi-kho-tri-thuc.md for usage and changed files
```
