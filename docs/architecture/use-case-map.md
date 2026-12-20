# Bản đồ 11 Use Case

```mermaid
flowchart LR
    Brand["Thương hiệu & Prompt · UC-01"] --> Writer["Dàn ý & Bản thảo · UC-03"]
    Calendar["Lịch & Bộ nhớ · UC-09"] --> Writer
    Sources["Kho tri thức & RAG · UC-02"] --> Writer
    Sources --> Check["Kiểm chứng · UC-04"]
    Writer --> Check
    Check --> Editor["Biên tập · UC-05"]
    Editor --> Approval["Duyệt nội dung · UC-10"]
    Approval --> Schema["JSON-LD · UC-06"]
    Schema --> Publish["Xuất bản WordPress · UC-10"]
    Publish --> Refresh["Làm mới bài cũ · UC-08"]
    Publish --> Visibility["Đo AI Visibility · UC-07"]
    MCP["MCP Server · UC-11"] -.-> Sources
    MCP -.-> Publish
```

## Điểm vào API và mã nguồn theo từng Use Case

| UC | Điểm vào chính | Luồng xử lý backend | Báo cáo UC |
| --- | --- | --- | --- |
| **UC-01** | `POST /api/brand-profiles/analyze`, `POST /api/b04/runs` | [Phân tích brief](../../backend/domains/brand/brand_brief.py), [sinh prompt](../../backend/domains/brand/prompt_generation.py), [lọc trùng B04](../../backend/api/prompt_dedup.py) | [UC-01](../domains/01-brand-and-visibility/bao-cao-uc-01.md) |
| **UC-02** | `POST /api/research/search`, `/fetch`, `/api/research/manage/*` | [Khám phá](../../backend/domains/knowledge/discovery.py) → [nghiên cứu](../../backend/domains/knowledge/research.py) → [snapshot](../../backend/domains/knowledge/source_repository.py) → [Hybrid RAG](../../backend/domains/knowledge/retrieval/service.py) | [UC-02](../domains/02-knowledge-and-verification/bao-cao-uc-02.md) |
| **UC-03** | `POST /api/articles`, `POST /api/articles/{id}/run`, `/revise` | [API bài viết](../../backend/api/articles.py) → [workflow](../../backend/agent/workflow.py) → [Writer & Outline](../../backend/agent/writer.py) | [UC-03](../domains/03-authoring-and-refresh/bao-cao-uc-03.md) |
| **UC-04** | `POST /api/articles/{id}/recheck` (và bước kiểm chứng trong `run`) | [Verification](../../backend/agent/verification.py) → [chính sách bằng chứng](../../backend/agent/evidence_policy.py) → [nghiên cứu bổ sung](../../backend/agent/supplemental_research.py) | [UC-04](../domains/02-knowledge-and-verification/bao-cao-uc-04.md) |
| **UC-05** | `POST /api/articles/{id}/editor` | [Editor Bé Cám](../../backend/domains/editorial/editor.py), [bộ luật 15 tiêu chí](../../backend/domains/editorial/validators.py), [so trùng 8-gram](../../backend/domains/editorial/similarity.py) | [UC-05](../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) |
| **UC-06** | `POST /api/articles/{id}/schema` | [Sinh & kiểm định JSON-LD](../../backend/domains/publishing/schema.py) | [UC-06](../domains/05-publishing-and-governance/bao-cao-uc-06.md) |
| **UC-07** | `POST /api/visibility/jobs`, `POST /api/visibility/jobs/{id}/reports` | [Job API](../../backend/api/visibility_jobs.py) → [tìm nguồn, đếm, tính chỉ số](../../backend/domains/brand/visibility.py) → [agent phân tích](../../backend/domains/brand/visibility_analysis.py) → [agent báo cáo](../../backend/domains/brand/visibility_report_agent.py) | [UC-07](../domains/01-brand-and-visibility/bao-cao-uc-07.md) |
| **UC-08** | `POST /api/articles/{id}/refresh`, `/refresh-approve`, `/refresh-reject`, `/refresh-restore` | [Refresh service](../../backend/domains/authoring/refresh_service.py), [AI refresh](../../backend/domains/authoring/ai_refresh.py), [nguồn bổ sung](../../backend/domains/authoring/refresh_sources.py) | [UC-08](../domains/03-authoring-and-refresh/bao-cao-uc-08.md) |
| **UC-09** | `/api/content-calendars/*`, `/api/brand-memory/*` | [Lịch nội dung 4 tuần](../../backend/domains/editorial/content_calendar.py), [bộ nhớ thương hiệu](../../backend/domains/editorial/brand_memory.py) | [UC-09](../domains/04-editorial-and-lifecycle/bao-cao-uc-09.md) |
| **UC-10** | `POST /api/articles/{id}/submit`, `/decide`, `/publication`, `/api/publication-jobs/{id}/confirm`, `/execute` | [Publishing API](../../backend/api/publishing.py), [publishing service](../../backend/domains/publishing/publishing_service.py), [WordPress adapter](../../backend/integrations/wordpress/posts.py) | [UC-10](../domains/05-publishing-and-governance/bao-cao-uc-10.md) |
| **UC-11** | MCP `stdio` (`scripts/mcp_server.py`) & nội bộ `GeoToolsClient` | [MCP Server](../../backend/mcp_gateway/server.py), [boundary & scopes](../../backend/mcp_gateway/boundary.py), [contracts](../../backend/assets/contracts/mcp-v1/tools.json) | [UC-11](../domains/05-publishing-and-governance/bao-cao-uc-11.md) |

Xem [tổng quan kiến trúc](overview.md) để nắm bố cục tầng và [mục lục tài liệu](../README.md) để tra báo cáo từng thành viên.
