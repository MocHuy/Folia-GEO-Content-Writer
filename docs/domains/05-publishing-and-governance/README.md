# Domain 5: Xuất bản, Quản trị & Mở rộng (Publishing & Governance)

**Thành viên Phụ trách Chính:** Nguyễn Hữu Nghĩa (`huunghiac`)

**Các Use Case Quản lý:**
- **UC-06:** Schema markup JSON-LD (Rich Results Engine)
- **UC-10:** Duyệt bài và xuất bản WordPress (Server Gate & CMS Publisher)
- **UC-11:** Model Context Protocol (MCP)

---

**Bàn giao N6:** [N6.5 · JSON-LD, xuất bản và MCP](../../README.md#phân-công-n6) · [Báo cáo UC-06](bao-cao-uc-06.md) · [Báo cáo UC-10](bao-cao-uc-10.md) · [Báo cáo UC-11](bao-cao-uc-11.md) · [Hồ sơ cá nhân `huunghiac`](../../members/huunghiac/README.md)

Khi bàn giao UC-06, UC-10 và UC-11, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |
| backend/agent/content.py | Facade reasons/can_approve, invalidate/touch | domains/editorial/approval_gate.py, units.py và shared/crypto_utils.py | N5API, workflow/verification và caller cũ | Giữ facade còn được gọi |
| backend/api/publishing.py | Dispatch và điều phối duyệt/schema/job | domains/publishing/publishing_service.py tách binding/gate | api/routers/publications.py chọn request.state.services.n5 | Giữ; chưa thay thế toàn bộ file |
| backend/storage/publication_repository.py | capture/record/audit/enqueue/claim/finish/recover | Chưa có repo thay thế toàn bộ | Store và N5API theo tòa soạn | Giữ; bảng audit là n5_audit |
| backend/integrations/wordpress/posts.py | target/render/read/write/result | Chưa có adapter thay thế | N5API.posts; wordpress.py quản lý OAuth | Giữ; lease thuộc repository |
| src/pages/ArticleDetail.tsx | Ghép giao diện báo cáo/xuất bản | src/features/articles/PublicationPanel.tsx | ArticleDetail render PublicationPanel | Giữ shell và component |
| backend/llm/provider.py | configured_client và facade tương thích | backend/llm/config.py, client.py, cleaner.py và backend/assets/contracts/llm_contracts.py | __main__, workflow/service/trial | Giữ facade; rà caller trước khi bỏ |


## 1. Mục tiêu Nghiệp vụ của Domain

Domain này chịu trách nhiệm cho các cổng ra cuối cùng của sản phẩm, bảo đảm tính pháp lý, tính toàn vẹn và tích hợp bên ngoài:
1. **Động cơ Sinh Siêu dữ liệu JSON-LD Schema.org (UC-06):**
   - Tự động phân tích nội dung đã được duyệt để đóng gói thành dữ liệu cấu trúc chuẩn JSON-LD theo Schema.org.
   - Hỗ trợ các kiểu cấu trúc tối quan trọng cho GEO:
     - `Article` / `BlogPosting`: Tác giả, nhà xuất bản, ngày đăng, tiêu đề, tóm tắt.
     - `FAQPage`: Danh sách các câu hỏi thường gặp và câu trả lời súc tích.
     - `HowTo`: Danh sách các bước thực hiện tuần tự kèm công cụ cần thiết.
   - Cơ chế kiểm định cú pháp tự động và vòng lặp tự sửa lỗi (Self-Repair Loop) nếu JSON-LD bị thiếu trường bắt buộc.
2. **Server Approval Gate & Xuất bản WordPress (UC-10):**
   - **Kiểm tra phía máy chủ:** Kiểm Fact-check, Editor và phiên bản khi duyệt nội dung. Dùng bản đã duyệt để sinh JSON-LD, rồi kiểm markup và xác nhận job trước khi gửi xuất bản.
   - **Tích hợp WordPress REST API:** Kết nối với WordPress thông qua tài khoản ủy quyền, hỗ trợ xuất bản ở các chế độ: `draft` (bản nháp trên CMS), `publish` (công khai).
   - **Bảo đảm Tính Bất biến & Chống trùng (Idempotency CMS):**
     - Quản lý phiên làm việc thông qua `requestId` và cơ chế lease lock.
     - Khi mạng bị chập chờn hoặc người dùng bấm nút nhiều lần, hệ thống dùng job/lease và ID/slug để chống trùng; mất phản hồi chuyển `uncertain`, chỉ đối soát bằng đọc trước khi xử lý tiếp. Kiểm chứng theo bộ ca lỗi, không cam kết exactly-once tuyệt đối trên dịch vụ ngoài.
   - **Nhật ký Kiểm toán Toàn diện (Audit Trail):** Toàn bộ hành vi (tạo bài, gửi duyệt, rút bài, duyệt, từ chối, xuất bản) đều được ghi nhận vào bảng `n5_audit` với danh tính người thực hiện, thời gian và lý do chi tiết.
3. **Model Context Protocol (UC-11 - Extension):**
   - Thiết kế kiến trúc cho phép các tác tử AI bên ngoài kết nối và sử dụng các công cụ của Folio (truy hồi kho tri thức, kiểm tra sự thật) thông qua giao thức chuẩn MCP của Anthropic.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/features/articles/PublicationPanel.tsx`<br>`src/features/articles/ArticleDetail.tsx`<br>`src/App.tsx` | Màn hình xem trước JSON-LD, nút gửi duyệt, nút phê duyệt của Reviewer, trạng thái kết nối WordPress |
| **API Endpoints** | `backend/api/publishing.py` | `POST /api/articles/{id}/schema`<br>`GET /api/articles/{id}/schema`<br>`POST /api/articles/{id}/submit`<br>`POST /api/articles/{id}/decide`<br>`POST /api/articles/{id}/publication`<br>`POST /api/publication-jobs/{id}/confirm` |
| **Core Logic** | `backend/domains/publishing/schema.py`<br>`backend/integrations/wordpress/posts.py`<br>`backend/storage/publication_repository.py`<br>`backend/domains/publishing/contracts.py` | Engine sinh JSON-LD, client gọi WordPress API, quản lý trạng thái job xuất bản, lưu trữ audit log |
| **Kiểm thử** | `backend/tests/publishing/test_n5_schema.py`<br>`backend/tests/publishing/test_n5_publication.py`<br>`backend/tests/storage/test_n5_repository.py`<br>`backend/tests/integrations/test_wordpress.py` | Kiểm thử validator JSON-LD, quy trình gửi duyệt, khóa chống trùng xuất bản, từ chối tự duyệt bài |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

- Bằng chứng kiểm thử tính hợp lệ của mã JSON-LD sinh ra trên công cụ **Google Rich Results Test**.
- Kịch bản mô phỏng lỗi mạng khi xuất bản sang WordPress để chứng minh tính Idempotency và khả năng tự phục hồi trạng thái (Reconciliation).


## Đợt A

Xem [baseline, đường gọi theo tòa soạn và contract chờ xác nhận](../../members/huunghiac/notes/A-baseline.md). Bản đồ trên ghi hiện trạng code; chưa di chuyển hay xóa module trong đợt A.

## Nền tảng MCP đợt E

`backend/mcp_gateway/` bọc retrieval, research, similarity, JSON-LD validator và N5API bằng SDK MCP qua stdio; contracts ở `backend/assets/contracts/mcp-v1/`. Các service hiện có tiếp tục được dùng; chưa chuyển workflow agent sang MCP. Xem [hướng dẫn và phần cần phối hợp](bao-cao-uc-11.md).
