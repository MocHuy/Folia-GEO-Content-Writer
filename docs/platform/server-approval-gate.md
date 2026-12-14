# Platform Foundation: Chốt chặn Duyệt bài Phía Máy chủ (Server Approval Gate)

**Owner Kỹ thuật Chính:** Lai Mộc Huy (`MocHuy`)  
**Người Phối hợp:** Đặng Bá Đông (`donguit2006`)  
**Mã nguồn Triển khai:** [`backend/agent/content.py`](../../backend/agent/content.py), [`backend/api/publishing.py`](../../backend/api/publishing.py)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

Server Approval Gate là **chốt chặn an toàn nghiệp vụ tối cao (Highest Business Guard)** của hệ thống Folio. Nó đảm bảo rằng:
1. **Không thể gian lận từ phía Client (Server-Enforced):** Dù người dùng cố tình gửi request duyệt bài hoặc xuất bản thông qua Postman / curl, server sẽ kiểm tra lại toàn bộ điều kiện. Nếu không thỏa mãn, request sẽ bị từ chối với mã lỗi `409 Conflict`.
2. **Nguyên tắc "3 Chìa Khóa Vàng" để Phê duyệt (`can_approve()`):**
   Bài viết chỉ có thể được phê duyệt khi hội đủ 3 điều kiện đồng thời:
   - **Chìa khóa 1 — Fact-Checking Sạch:** Không chứa bất kỳ claim nào bị gán nhãn `contradicted` (bịa đặt hoặc sai lệch so với nguồn tin cậy). Toàn bộ số liệu bắt buộc phải có ít nhất 1 nguồn Tier A hoặc 2 nguồn Tier B độc lập chứng thực.
   - **Chìa khóa 2 — Điểm Biên tập Đạt Chuẩn:** Báo cáo từ Editor độc lập (UC-05) phải đạt tổng điểm $\ge 80/100$, không vi phạm các lỗi nghiêm trọng về cấu trúc Answer-First hoặc trùng lặp văn bản 8-gram $\ge 5\%$.
   - **Chìa khóa 3 — Schema Hợp lệ:** Đã sinh thành công siêu dữ liệu cấu trúc JSON-LD hợp lệ (Article / FAQPage / HowTo) và vượt qua bộ validator schema.
3. **Mã băm Ràng buộc Nội dung (Content & Report Binding):**
   - Server tính toán mã băm SHA-256 trên nội dung bài viết và các báo cáo kiểm định liên quan:
     $$\text{binding} = \text{SHA256}(\text{content\_hash} + \text{verification\_id} + \text{editor\_id} + \text{schema\_id})$$
   - Nếu tác giả bí mật sửa lại nội dung sau khi gửi duyệt, `binding` sẽ bị lệch và server lập tức thu hồi phiên gửi duyệt, yêu cầu chạy lại toàn bộ quy trình kiểm định.
4. **Quy tắc Kiểm soát Phân quyền (RBAC Separation of Duties):**
   - Tác giả (`writer`) tuyệt đối **không được tự duyệt bài của chính mình**. Quyết định duyệt bắt buộc phải do một tài khoản mang vai trò `reviewer` khác thực hiện.

---

## 2. Kiểm thử Tự động Bảo vệ Gate

Bộ kiểm thử tự động nghiêm ngặt đã được thiết lập để đảm bảo không ai có thể vô tình làm vô hiệu hóa Gate:
- `backend/tests/core/test_backend.py:test_gate_rejects_bad_claim`
- `backend/tests/core/test_backend.py:test_gate_rejects_draft`
- `backend/tests/core/test_backend.py:test_tamper_revokes_preview`
- `backend/tests/publishing/test_n5_publication.py:test_missing_or_stale_artifact_blocks_before_any_cms_call`

