# Hồ sơ bàn giao: Nguyễn Hữu Nghĩa (`huunghiac`)

- **Phụ trách chính:** Domain 5 — Xuất bản, Quản trị và Mở rộng (`UC-06`, `UC-10`, `UC-11`)
- **Hạ tầng dùng chung:** LLM Gateway & Provider Client (`backend/llm/client.py`, `config.py`, `provider.py`)
- **Giao diện phụ trách:** Khu quản trị hệ thống (`src/features/admin/`) và luồng gửi duyệt/xuất bản (`src/features/articles/PublicationPanel.tsx`)

---

## 1. Báo cáo UC và kết quả kiểm thử

| Use case | Phạm vi đã triển khai | Kết quả kiểm thử & nghiệm thu | Báo cáo chuẩn |
| --- | --- | --- | --- |
| **UC-06** | Sinh & kiểm định JSON-LD (`Article`, `Organization`, `FAQPage`, `HowTo`) có vòng tự sửa tối đa 2 lần, chống bịa rating/review và kiểm lại trước khi xuất bản | Eval offline đạt **9/9 ca** (**6/6** hợp lệ, **0** trường sai nguồn); **53 test** publishing/schema pass | [Báo cáo UC-06](../../domains/05-publishing-and-governance/bao-cao-uc-06.md) |
| **UC-10** | Luồng gửi duyệt, quyết định duyệt/trả sửa, tạo/xác nhận/thực thi job WordPress (idempotency `requestId`, lease lock, đối soát `uncertain`, audit append-only, cô lập tòa soạn) | **71 test** WordPress/xuất bản + **7/7 E2E** + **3/3 eval offline** pass; đã nghiệm thu thành công trên site thật **`geofolia.wordpress.com`** (14/12/2026) | [Báo cáo UC-10](../../domains/05-publishing-and-governance/bao-cao-uc-10.md) |
| **UC-11** | MCP Server & Client qua Python SDK chính thức (`mcp==1.30.0`, transport `stdio`), đủ 5 tools + 3 resources theo JSON Schema, kiểm scope/membership/tenant, chặn lộ secret và audit | **12/12 test MCP** pass; kết nối thành công từ **MCP Inspector CLI 2.15.0** bên ngoài và tích hợp `kb_search` trong worker tòa soạn | [Báo cáo UC-11](../../domains/05-publishing-and-governance/bao-cao-uc-11.md) |

## 2. Đóng góp chính theo hạng mục

| Hạng mục | Mô tả phần việc | Mã nguồn chính |
| --- | --- | --- |
| **JSON-LD Schema Engine (UC-06)** | Sinh và kiểm định JSON-LD theo dữ liệu thực của bài/thương hiệu, vòng sửa giới hạn và vô hiệu hóa khi sửa bài/đổi profile | [`backend/domains/publishing/schema.py`](../../../backend/domains/publishing/schema.py), [`backend/tools/evaluations/eval_n5_schema.py`](../../../backend/tools/evaluations/eval_n5_schema.py) |
| **Duyệt & Xuất bản WordPress (UC-10)** | Adapter WordPress REST/OAuth, chốt chặn duyệt phía máy chủ, hàng đợi job có lease lock/idempotency và nhật ký `n5_audit` | [`backend/api/publishing.py`](../../../backend/api/publishing.py), [`backend/domains/publishing/publishing_service.py`](../../../backend/domains/publishing/publishing_service.py), [`backend/integrations/wordpress/posts.py`](../../../backend/integrations/wordpress/posts.py), [`backend/storage/publication_repository.py`](../../../backend/storage/publication_repository.py) |
| **MCP Gateway (UC-11)** | Server/client `stdio`, 5 tools (`kb_search`, `fetch_url`, `check_similarity`, `validate_schema`, `wp_create_draft`), 3 resources và hợp đồng JSON Schema | [`backend/mcp_gateway/`](../../../backend/mcp_gateway/), [`scripts/mcp_server.py`](../../../scripts/mcp_server.py), [`backend/assets/contracts/mcp-v1/`](../../../backend/assets/contracts/mcp-v1/) |
| **LLM Gateway & Giao diện** | Cổng gọi model thống nhất hỗ trợ đa provider, giao diện xuất bản và màn hình quản trị | [`backend/llm/`](../../../backend/llm/), [`src/features/articles/PublicationPanel.tsx`](../../../src/features/articles/PublicationPanel.tsx), [`src/features/admin/`](../../../src/features/admin/) |

## 3. Mục lục tài liệu và ghi chú cá nhân

- **Tài liệu domain:** [Tổng quan Domain 5](../../domains/05-publishing-and-governance/README.md) · [Báo cáo UC-06](../../domains/05-publishing-and-governance/bao-cao-uc-06.md) · [Báo cáo UC-10](../../domains/05-publishing-and-governance/bao-cao-uc-10.md) · [Báo cáo UC-11](../../domains/05-publishing-and-governance/bao-cao-uc-11.md)
- **Ghi chú theo đợt (`notes/`):**
  - [Đợt A — Baseline và hợp đồng bàn giao N6.5](notes/A-baseline.md)
  - [Đợt B — Rà soát LLM Gateway](notes/B-gateway.md)
  - [Checklist theo dõi N6.5](notes/TODO.md)

## 4. Trọng tâm trình bày bảo vệ

- Nguyên tắc **hai chốt chặn tách biệt**: duyệt nội dung (server-enforced `can_approve`) và xác nhận gửi CMS (`confirm` → `execute`), chống ghi trùng bằng `requestId` + lease lock và xử lý trạng thái `uncertain` bằng đối soát chỉ đọc.
- Ranh giới bảo mật của **MCP Server**: cấp quyền theo `scope` ở host (`read` không gọi được `wp_create_draft`), chặn domain/redirect ngoài allowlist ở `fetch_url`, không nhận danh tính/quyền qua tool arguments và ghi vết đầy đủ vào `n5_audit`.
