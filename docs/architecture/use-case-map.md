# Bản đồ use case

```mermaid
flowchart LR
    Brand["Thương hiệu và prompt · UC-01"] --> Writer["Dàn ý và bản thảo · UC-03"]
    Sources["Kho nguồn · UC-02"] --> Writer
    Sources --> Check["Kiểm chứng · UC-04"]
    Writer --> Check
    Check --> Editor["Biên tập · UC-05"]
    Editor --> Approval["Duyệt nội dung · UC-10"]
    Approval --> Schema["Sinh JSON-LD · UC-06"]
    Schema --> Publish["Xác nhận và gửi WordPress · UC-10"]
```

## Điểm vào của các luồng

| UC | Điểm vào | Lần theo backend |
| --- | --- | --- |
| UC-01 | `POST /api/brand-profiles/analyze`, `POST /api/b04/runs` | [Phân tích brief](../../backend/domains/brand/brand_brief.py) và [lọc trùng prompt](../../backend/api/prompt_dedup.py) |
| UC-02 | `POST /api/research/search`, `POST /api/research/fetch` | [Nghiên cứu nguồn](../../backend/domains/knowledge/research.py) → [lưu snapshot](../../backend/domains/knowledge/source_repository.py) → [truy xuất](../../backend/domains/knowledge/retrieval/service.py) |
| UC-03, UC-04, UC-05 | `POST /api/articles/{id}/run`, `/recheck`, `/editor` | [Xử lý thao tác bài](../../backend/api/articles.py) → [workflow](../../backend/agent/workflow.py) → [Writer](../../backend/agent/writer.py), [kiểm chứng](../../backend/agent/verification.py), [Editor](../../backend/domains/editorial/editor.py) |
| UC-06, UC-10 | `POST /api/articles/{id}/submit`, `/decide`, `/schema`, `/publication` và `POST /api/publication-jobs/{id}/confirm`, `/execute` | [Điều phối duyệt và xuất bản](../../backend/api/publishing.py), [sinh và kiểm tra JSON-LD](../../backend/domains/publishing/schema.py) |
| UC-07 | `POST /api/visibility` | [Phép đếm từ khóa](../../backend/api/measurements.py) |
| UC-08 | `POST /api/articles/{id}/edit`, `GET /api/articles/{id}/revisions` | [Sửa bài và kiểm lại](../../backend/api/articles.py), [lưu phiên bản](../../backend/storage/publication_repository.py) |
| UC-09 | `GET /api/workspace` | [Dữ liệu danh sách và trạng thái bài](../../backend/api/workspace.py), [rút gọn ngữ cảnh Writer](../../backend/agent/writer.py) |

Xem [ma trận use case](../project/use-case-matrix.md) để phân biệt luồng đã tích hợp, phần nền tảng và UC chưa triển khai.
