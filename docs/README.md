# Tài liệu dự án Folia GEO Content Studio (SE373)

Bộ tài liệu kỹ thuật, báo cáo 11 Use Case và hồ sơ bàn giao cuối kỳ của **Nhóm 19** cho đề tài **GEO Content Writer Agent**. Xem [README gốc](../README.md) để cài đặt và chạy ứng dụng.

## Cấu trúc thư mục `docs/`

```text
docs/
├── README.md                           # Mục lục tổng, ma trận 11 UC và phân công thành viên
├── UI_RULES.md                         # Quy chuẩn thiết kế giao diện Folia
├── TongQuanDoAn/                       # Đề bài, rubric chấm điểm và giới thiệu đồ án gốc (PDF)
├── architecture/                       # Kiến trúc tổng thể, bản đồ 11 UC, xác thực, LLM, UX và tối ưu pipeline
├── platform/                           # Hạ tầng dùng chung (lưu trữ, LLM gateway, chốt duyệt máy chủ, contracts)
├── domains/                            # Báo cáo chuẩn 11 UC (bao-cao-uc-01.md .. bao-cao-uc-11.md) theo 5 domain
├── members/                            # Hồ sơ bàn giao cá nhân và nhật ký chi tiết (notes/) của 5 thành viên
├── traces/                             # Minh chứng trace mẫu có kiểm soát (UC-01, UC-07)
└── archive/                            # Sprints cũ (N2–N5), kế hoạch giai đoạn, phân tích ban đầu và ảnh cũ
```

## Bản đồ tài liệu nhanh

- **Đề bài & tiêu chí:** [Đề tài 04 (PDF)](TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf) · [Rubric đánh giá cuối kỳ (PDF)](TongQuanDoAn/2026-10-06_rubric_danh_gia_do_an_cuoi_ky.md.pdf) · [Giới thiệu đồ án (PDF)](TongQuanDoAn/2026-10-07_SE373_DoAn_GioiThieu.pdf)
- **Kiến trúc & vận hành:** [Tổng quan kiến trúc](architecture/overview.md) · [Bản đồ 11 Use Case](architecture/use-case-map.md) · [Mạng lưới phụ thuộc](architecture/dependencies.md) · [Xác thực & phân quyền](architecture/authentication.md) · [Cấu hình LLM](architecture/llm-providers.md) · [Luồng tòa soạn & giao diện](architecture/bao-cao-toa-soan-va-giao-dien.md) · [Tối ưu tốc độ pipeline](architecture/pipeline-performance.md) · [Nghiên cứu bổ sung](architecture/supplemental-research.md)
- **Hạ tầng lõi (`platform/`):** [Storage Engine](platform/storage-engine.md) · [LLM Gateway](platform/llm-gateway.md) · [Server Approval Gate](platform/server-approval-gate.md) · [Contract Specifications](platform/contract-specifications.md) · [Quy chuẩn UI](UI_RULES.md)
- **Minh chứng & lưu trữ:** [Minh chứng trace mẫu](traces/README.md) · [Kho lưu trữ lịch sử dự án](archive/README.md)

## Tra nhanh 11 Use Case (UC-01 → UC-11)

| UC | Tên Use Case | Domain | Báo cáo UC chuẩn | Phụ trách | Đánh giá / Minh chứng |
| --- | --- | --- | --- | --- | --- |
| **UC-01** | Phân tích thương hiệu và sinh bộ câu hỏi | [Domain 1](domains/01-brand-and-visibility/README.md) | [bao-cao-uc-01.md](domains/01-brand-and-visibility/bao-cao-uc-01.md) | [Đặng Bá Đông](members/donguit2006/README.md) | [evals/brand](../evals/brand/README.md) · [traces/uc01](traces/uc01/README.md) |
| **UC-02** | Nghiên cứu nguồn và dựng kho tri thức (RAG) | [Domain 2](domains/02-knowledge-and-verification/README.md) | [bao-cao-uc-02.md](domains/02-knowledge-and-verification/bao-cao-uc-02.md) | [Trần Ánh Dương](members/elaine-tran-24/README.md) | [evals/knowledge](../evals/knowledge/README.md) |
| **UC-03** | Lập dàn ý và viết bài chuẩn GEO | [Domain 3](domains/03-authoring-and-refresh/README.md) | [bao-cao-uc-03.md](domains/03-authoring-and-refresh/bao-cao-uc-03.md) | [Võ Thị Xuân Quỳnh](members/wuindapoet/README.md) | [test_n4_writer.py](../backend/tests/agent/test_n4_writer.py) |
| **UC-04** | Fact-checker kiểm chứng từng khẳng định | [Domain 2](domains/02-knowledge-and-verification/README.md) | [bao-cao-uc-04.md](domains/02-knowledge-and-verification/bao-cao-uc-04.md) | [Trần Ánh Dương](members/elaine-tran-24/README.md) | [evals/knowledge](../evals/knowledge/README.md) |
| **UC-05** | Editor SEO-GEO độc lập (15 tiêu chí) | [Domain 4](domains/04-editorial-and-lifecycle/README.md) | [bao-cao-uc-05.md](domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) | [Lai Mộc Huy](members/MocHuy/README.md) | [evals/editorial](../evals/editorial/README.md) |
| **UC-06** | Schema markup JSON-LD có kiểm định | [Domain 5](domains/05-publishing-and-governance/README.md) | [bao-cao-uc-06.md](domains/05-publishing-and-governance/bao-cao-uc-06.md) | [Nguyễn Hữu Nghĩa](members/huunghiac/README.md) | [eval_n5_schema.py](../backend/tools/evaluations/eval_n5_schema.py) |
| **UC-07** | Đo AI Visibility Trước/Sau | [Domain 1](domains/01-brand-and-visibility/README.md) | [bao-cao-uc-07.md](domains/01-brand-and-visibility/bao-cao-uc-07.md) | [Đặng Bá Đông](members/donguit2006/README.md) | [evals/brand](../evals/brand/README.md) · [traces/uc07](traces/uc07/README.md) |
| **UC-08** | Làm mới bài viết cũ có diff & duyệt | [Domain 3](domains/03-authoring-and-refresh/README.md) | [bao-cao-uc-08.md](domains/03-authoring-and-refresh/bao-cao-uc-08.md) | [Võ Thị Xuân Quỳnh](members/wuindapoet/README.md) | [evals/authoring](../evals/authoring/README.md) · [ONLINE-EVALUATION](domains/03-authoring-and-refresh/ONLINE-EVALUATION.md) |
| **UC-09** | Lịch nội dung 4 tuần và bộ nhớ thương hiệu | [Domain 4](domains/04-editorial-and-lifecycle/README.md) | [bao-cao-uc-09.md](domains/04-editorial-and-lifecycle/bao-cao-uc-09.md) | [Lai Mộc Huy](members/MocHuy/README.md) | [evals/editorial](../evals/editorial/README.md) |
| **UC-10** | Duyệt bài và xuất bản WordPress an toàn | [Domain 5](domains/05-publishing-and-governance/README.md) | [bao-cao-uc-10.md](domains/05-publishing-and-governance/bao-cao-uc-10.md) | [Nguyễn Hữu Nghĩa](members/huunghiac/README.md) | [evals/publishing](../evals/publishing/README.md) |
| **UC-11** | MCP Server & Client (`stdio`) | [Domain 5](domains/05-publishing-and-governance/README.md) | [bao-cao-uc-11.md](domains/05-publishing-and-governance/bao-cao-uc-11.md) | [Nguyễn Hữu Nghĩa](members/huunghiac/README.md) | [test_mcp_gateway.py](../backend/tests/integrations/test_mcp_gateway.py) |

## Phân công N6

| Mã | Thành viên | Use case | Tài liệu domain | Hạ tầng & tích hợp dùng chung |
| --- | --- | --- | --- | --- |
| N6.1 | [Đặng Bá Đông (`donguit2006`)](members/donguit2006/README.md) | UC-01, UC-07 | [Domain 1 · Thương hiệu & AI Visibility](domains/01-brand-and-visibility/README.md) | Hệ thống giao diện nền & CSS dùng chung |
| N6.2 | [Trần Ánh Dương (`elaine-tran-24`)](members/elaine-tran-24/README.md) | UC-02, UC-04 | [Domain 2 · Kho tri thức & Kiểm chứng](domains/02-knowledge-and-verification/README.md) | Hybrid Retrieval, quản lý snapshot & model fallback |
| N6.3 | [Võ Thị Xuân Quỳnh (`wuindapoet`)](members/wuindapoet/README.md) | UC-03, UC-08 | [Domain 3 · Soạn thảo & Làm mới](domains/03-authoring-and-refresh/README.md) | Workflow tác tử (`backend/agent/workflow.py`) |
| N6.4 | [Lai Mộc Huy (`MocHuy`)](members/MocHuy/README.md) | UC-05, UC-09 | [Domain 4 · Biên tập & Vòng đời bài viết](domains/04-editorial-and-lifecycle/README.md) | Lưu trữ, Server Approval Gate, UI/UX biên tập & tổng hợp tích hợp N6.6 |
| N6.5 | [Nguyễn Hữu Nghĩa (`huunghiac`)](members/huunghiac/README.md) | UC-06, UC-10, UC-11 | [Domain 5 · JSON-LD, Xuất bản & MCP](domains/05-publishing-and-governance/README.md) | LLM Gateway và provider client |
