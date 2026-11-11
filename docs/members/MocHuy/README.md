# Không gian Làm việc: Lai Mộc Huy

- **GitHub Username:** `MocHuy`
- **Domain Nghiệp vụ Chính:** **5. Publishing & Governance**
- **Use Cases Phụ trách Chính:**
  - **UC-06:** Schema markup JSON-LD (Rich Results Engine)
  - **UC-10:** Duyệt bài và xuất bản WordPress (Server Gate & CMS Publisher)
  - **UC-11:** Model Context Protocol (MCP Server Interface - Mở rộng)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Storage Engine:** [`backend/storage/workspace.py`](../../backend/storage/workspace.py)
  - **Server Approval Gate:** [`backend/agent/content.py`](../../backend/agent/content.py)
  - **Contract Specifications:** [`contracts/domain.ts`](../../contracts/domain.ts), [`backend/n5_contracts.py`](../../backend/n5_contracts.py)
  - **Frontend Integration Lead:** Điều phối toàn bộ luồng kết nối giữa giao diện React và Backend API.

---

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **JSON-LD Schema Engine** | [`backend/n5_schema.py`](../../backend/n5_schema.py) | Tự động sinh JSON-LD Article, FAQPage, HowTo có vòng lặp tự sửa lỗi. |
| **WordPress Integration** | [`backend/n5_wordpress.py`](../../backend/n5_wordpress.py) | Kết nối WordPress REST API, quản lý lease token, chống trùng idempotency. |
| **Server Approval Gate** | [`backend/agent/content.py`](../../backend/agent/content.py) | Logic `can_approve()`, kiểm soát 3 chìa khóa vàng: Fact-check 0 lỗi, Editor $\ge 80$, JSON-LD valid. |
| **Audit Repository** | [`backend/n5_repository.py`](../../backend/n5_repository.py) | Quản lý bảng `n5_audits`, `n5_records`, `n5_revisions`, ghi vết toàn bộ hành vi xuất bản. |
| **API Dispatcher** | [`backend/n5_api.py`](../../backend/n5_api.py) | Xử lý các request liên quan đến submit, review, decide, schema, publication. |
| **Frontend Publishing** | [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx) | Điều phối giao diện gửi duyệt, màn hình phê duyệt của Reviewer, nút xuất bản CMS. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Nắm vững cơ chế Server Gate:** Giải thích cặn kẽ tại sao không thể gian lận duyệt bài ở client (`reasons()` và `can_approve()`).
2. **Nắm vững cơ chế Idempotency CMS:** Giải thích cách thức sử dụng `requestId` và lease lock để ngăn chặn tạo duplicate post khi mạng chập chờn.
3. **Nắm vững cơ chế kiểm soát phiên bản (Optimistic Locking):** Giải thích cách dùng `revisionId` để phát hiện và ngăn chặn xung đột ghi đè giữa tác giả và biên tập viên.

