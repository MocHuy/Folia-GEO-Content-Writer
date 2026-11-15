# Domain 5: Xuất bản, Quản trị & Mở rộng (Publishing & Governance)

**Thành viên Phụ trách Chính:** Nguyễn Hữu Nghĩa (`huunghiac`)

**Các Use Case Quản lý:**
- **UC-06:** Schema markup JSON-LD (Rich Results Engine)
- **UC-10:** Duyệt bài và xuất bản WordPress (Server Gate & CMS Publisher)
- **UC-11:** Model Context Protocol (MCP)

---

**Bàn giao N6** [N6.5 · JSON-LD, xuất bản và MCP](../../project/n6-ban-giao-nghiep-vu.md) · [Báo cáo cá nhân](../../members/huunghiac/README.md)

Khi bàn giao UC-06, UC-10 và UC-11, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |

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
     - Khi mạng bị chập chờn hoặc người dùng bấm nút nhiều lần, hệ thống bảo đảm chỉ tạo duy nhất 1 bài viết trên WordPress, không bao giờ sinh ra bài viết nhân bản (Duplicate Post).
   - **Nhật ký Kiểm toán Toàn diện (Audit Trail):** Toàn bộ hành vi (tạo bài, gửi duyệt, rút bài, duyệt, từ chối, xuất bản) đều được ghi nhận vào bảng `n5_audits` với danh tính người thực hiện, thời gian và lý do chi tiết.
3. **Model Context Protocol (UC-11 - Extension):**
   - Thiết kế kiến trúc cho phép các tác tử AI bên ngoài kết nối và sử dụng các công cụ của Folio (truy hồi kho tri thức, kiểm tra sự thật) thông qua giao thức chuẩn MCP của Anthropic.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/pages/ArticleDetail.tsx` (Schema Tab & Publish flow)<br>`src/App.tsx` | Màn hình xem trước JSON-LD, nút gửi duyệt, nút phê duyệt của Reviewer, trạng thái kết nối WordPress |
| **API Endpoints** | `backend/n5_api.py` | `POST /api/articles/{id}/schema`<br>`GET /api/articles/{id}/schema`<br>`POST /api/articles/{id}/submit`<br>`POST /api/articles/{id}/decide`<br>`POST /api/articles/{id}/publication`<br>`POST /api/publication-jobs/{id}/confirm` |
| **Core Logic** | `backend/n5_schema.py`<br>`backend/n5_wordpress.py`<br>`backend/n5_repository.py`<br>`backend/n5_contracts.py` | Engine sinh JSON-LD, client gọi WordPress API, quản lý trạng thái job xuất bản, lưu trữ audit log |
| **Kiểm thử** | `backend/tests/test_n5_schema.py`<br>`backend/tests/test_n5_publication.py`<br>`backend/tests/test_n5_repository.py`<br>`backend/tests/test_wordpress.py` | Kiểm thử validator JSON-LD, quy trình gửi duyệt, khóa chống trùng xuất bản, từ chối tự duyệt bài |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

- Bằng chứng kiểm thử tính hợp lệ của mã JSON-LD sinh ra trên công cụ **Google Rich Results Test**.
- Kịch bản mô phỏng lỗi mạng khi xuất bản sang WordPress để chứng minh tính Idempotency và khả năng tự phục hồi trạng thái (Reconciliation).

