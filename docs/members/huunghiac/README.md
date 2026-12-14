# Không gian Làm việc: Nguyễn Hữu Nghĩa

- **GitHub Username:** `huunghiac`
- **Domain Nghiệp vụ Chính:** **5. Publishing & Governance**
- **Use Cases Phụ trách Chính:**
  - **UC-06:** Schema markup JSON-LD (Rich Results Engine)
  - **UC-10:** Duyệt bài và xuất bản WordPress (Server Gate & CMS Publisher)
  - **UC-11:** Model Context Protocol (MCP).
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **LLM Gateway & Client:** [`backend/llm/client.py`](../../../backend/llm/client.py), [`backend/llm/config.py`](../../../backend/llm/config.py), [`backend/llm/provider.py`](../../../backend/llm/provider.py)

---

## Giao diện phụ trách

Khu quản trị gồm quản lý người dùng, quản lý agent, nhật ký lỗi và đánh giá UC. [Khu quản trị](../../../src/features/admin/)

## Bàn giao N6.5

Phạm vi UC-06, UC-10 và UC-11. Xem [công việc và cách kiểm thử N6](../../README.md#phân-công-n6) và cập nhật [bản đồ mã nguồn của domain](../../domains/05-publishing-and-governance/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-06 | | | |
| UC-10 | | | |
| UC-11 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **JSON-LD Schema Engine** | [`backend/domains/publishing/schema.py`](../../../backend/domains/publishing/schema.py) | Tự động sinh JSON-LD Article, FAQPage, HowTo có vòng lặp tự sửa lỗi. |
| **WordPress Integration** | [`backend/integrations/wordpress/posts.py`](../../../backend/integrations/wordpress/posts.py) | Adapter WordPress REST API; lease/job/requestId do n5_repository.py và N5API quản lý. |
| **Server Approval Gate** | [`backend/agent/content.py`](../../../backend/agent/content.py) | Facade gate editorial: Fact-check, Editor và phiên bản được kiểm khi duyệt nội dung; JSON-LD kiểm sau duyệt và trước xác nhận publication. |
| **Audit Repository** | [`backend/storage/publication_repository.py`](../../../backend/storage/publication_repository.py) | Quản lý bảng `n5_audit`, `n5_records`, `n5_revisions`, ghi vết toàn bộ hành vi xuất bản. |
| **API Dispatcher** | [`backend/api/publishing.py`](../../../backend/api/publishing.py) | Xử lý các request liên quan đến submit, review, decide, schema, publication. |
| **MCP (UC-11)** | `backend/mcp_gateway/`, `backend/assets/contracts/mcp-v1/` | Server/client stdio, năm tools và ba resources; đã có Inspector CLI; còn ghép workflow và quay video. Xem [đợt E](E-mcp.md). |
| **Frontend Publishing** | [`src/features/articles/ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx) | Điều phối giao diện gửi duyệt, màn hình phê duyệt của Reviewer, nút xuất bản CMS. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Nắm vững cơ chế Server Gate:** Giải thích cặn kẽ tại sao không thể gian lận duyệt bài ở client (`reasons()` và `can_approve()`).
2. **Nắm vững cơ chế Idempotency CMS:** Giải thích cách thức sử dụng `requestId` và lease lock để ngăn chặn tạo duplicate post khi mạng chập chờn.
3. **Nắm vững cơ chế kiểm soát phiên bản (Optimistic Locking):** Giải thích cách dùng `revisionId` để phát hiện và ngăn chặn xung đột ghi đè giữa tác giả và biên tập viên.


## Đợt A — Baseline và hợp đồng bàn giao

Xem [báo cáo A](A-baseline.md) và [checklist](TODO.md). Những điểm chờ owner xác nhận trong báo cáo chưa phải quyết định của nhóm.
