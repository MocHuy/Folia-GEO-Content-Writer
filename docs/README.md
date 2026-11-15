# Tài liệu dự án Folio GEO Content Studio (SE373)

Tài liệu kỹ thuật và bàn giao của nhóm 19 cho đề tài **GEO Content Writer Agent**. Xem [README gốc](../README.md) để cài đặt và chạy ứng dụng.

## Cấu trúc tài liệu

```text
docs/
├── architecture/                       # Kiến trúc, phụ thuộc và điểm vào của các UC
│   ├── overview.md
│   ├── dependencies.md
│   ├── use-case-map.md
│   └── llm-providers.md
├── project/                            # Tổng quan, ma trận UC và quy tắc phối hợp
│   ├── overview.md
│   ├── use-case-matrix.md
│   └── team-coordination-rules.md
├── platform/                           # Hạ tầng dùng chung
│   ├── llm-gateway.md
│   ├── storage-engine.md
│   ├── server-approval-gate.md
│   └── contract-specifications.md
├── domains/                            # Luồng nghiệp vụ và bản đồ mã nguồn của 5 domain
├── members/                            # Báo cáo cá nhân và kết quả kiểm thử
├── phases/                             # Tiêu chí nghiệm thu và kế hoạch theo giai đoạn
├── archive/                            # Ghi chép sprint, đặc tả cũ và ảnh giao diện
├── TongQuanDoAn/                       # Đề bài, rubric và đặc tả từng UC
└── bao-cao-toa-soan-va-giao-dien.md     # Luồng tòa soạn và giao diện
```

- Đọc [tổng quan dự án](project/overview.md) để nắm phạm vi. Dùng [ma trận 11 UC](project/use-case-matrix.md) và [bản đồ use case](architecture/use-case-map.md) để tìm mã nguồn và bài kiểm thử.
- Xem [tổng quan kiến trúc](architecture/overview.md), [cấu hình LLM](architecture/llm-providers.md) và [quy tắc phối hợp](project/team-coordination-rules.md) khi sửa phần dùng chung.
- Xem [báo cáo tòa soạn và giao diện](bao-cao-toa-soan-va-giao-dien.md) khi cần lần theo thao tác của người dùng.
- Đối chiếu [đề bài](TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf), [rubric](TongQuanDoAn/2026-10-06_rubric_danh_gia_do_an_cuoi_ky.md.pdf) và tiêu chí [Phase 1](phases/phase-1-foundation.md), [Phase 2](phases/phase-2-core-capabilities.md), [Phase 3](phases/phase-3-defense-ready.md) khi chuẩn bị nghiệm thu. Xem [mục lục tài liệu lưu trữ](archive/README.md) để tra các đợt trước.

## Phân công N6

| Issue | Thành viên | Use case | Tài liệu domain | Hạ tầng dùng chung |
| --- | --- | --- | --- | --- |
| N6.1 | [Đặng Bá Đông (`donguit2006`)](members/donguit2006/README.md) | UC-01, UC-07 | [Thương hiệu và AI Visibility](domains/01-brand-and-visibility/README.md) | Giao diện và CSS dùng chung |
| N6.2 | [Trần Ánh Dương (`elaine-tran-24`)](members/elaine-tran-24/README.md) | UC-02, UC-04 | [Kho tri thức và kiểm chứng](domains/02-knowledge-and-verification/README.md) | Hybrid Retrieval |
| N6.3 | [Võ Thị Xuân Quỳnh (`wuindapoet`)](members/wuindapoet/README.md) | UC-03, UC-08 | [Soạn thảo và làm mới bài viết](domains/03-authoring-and-refresh/README.md) | Workflow tác tử |
| N6.4 | [Lai Mộc Huy (`MocHuy`)](members/MocHuy/README.md) | UC-05, UC-09 | [Biên tập và vòng đời bài viết](domains/04-editorial-and-lifecycle/README.md) | Lưu trữ, kiểm tra điều kiện duyệt và tích hợp giao diện |
| N6.5 | [Nguyễn Hữu Nghĩa (`huunghiac`)](members/huunghiac/README.md) | UC-06, UC-10, UC-11 | [JSON-LD, xuất bản và MCP](domains/05-publishing-and-governance/README.md) | LLM Gateway và provider client |

### Bàn giao

Mỗi thành viên tự rà soát và kiểm thử các UC được giao. Ghi phần đã sửa, cách chạy lại, kết quả và PR trong báo cáo cá nhân. Trong README của domain, ghi nghiệp vụ đã thay thế, file cũ, file mới, nơi gọi hiện tại và đề xuất giữ hoặc bỏ.

Sau khi ghép N6.1–N6.5, Huy phụ trách **N6.6**. Đối chiếu báo cáo của các domain với mã nguồn, xác nhận phần nào của file cũ còn được gọi và tổng hợp kết quả kiểm tra.
