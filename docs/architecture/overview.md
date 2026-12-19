# Tổng quan kiến trúc Folia

Folia là tòa soạn biên tập nội dung chuẩn GEO. Frontend React + TypeScript hiển thị bản thảo, tiến độ 6 tác tử, bằng chứng kiểm chứng và quy trình duyệt xuất bản; Backend Python/FastAPI điều phối tác tử, thực thi chốt chặn quyền trên máy chủ và quản lý xuất bản.

| Tầng | Vai trò |
| --- | --- |
| Giao diện | [`src/App.tsx`](../../src/App.tsx) điều phối điều hướng và phiên làm việc. Các màn hình và tính năng nằm trong [`src/pages/`](../../src/pages/) và [`src/features/`](../../src/features/). |
| API | [`backend/app.py`](../../backend/app.py) khởi tạo dịch vụ, đăng ký router và kiểm tra phiên, thành viên cùng quyền theo từng tòa soạn. |
| Nghiệp vụ | [`backend/domains/`](../../backend/domains/) tổ chức 5 domain nghiệp vụ độc lập. [`backend/agent/`](../../backend/agent/) điều phối lập dàn ý, viết bài, kiểm chứng và nghiên cứu bổ sung. [`backend/domains/knowledge/retrieval/`](../../backend/domains/knowledge/retrieval/) xử lý truy xuất lai BM25 + vector. |
| Hạ tầng | [`backend/llm/`](../../backend/llm/) kết nối đa provider LLM. [`backend/storage/`](../../backend/storage/) quản lý PostgreSQL/SQLite. [`backend/integrations/wordpress/posts.py`](../../backend/integrations/wordpress/posts.py) tích hợp WordPress và [`backend/mcp_gateway/`](../../backend/mcp_gateway/) cung cấp MCP Server (`stdio`). |

[`python -m backend`](../../backend/__main__.py) dùng PostgreSQL qua `DATABASE_URL` ([Docker Compose](../../docker-compose.yml) chạy PostgreSQL 16). Bộ kiểm thử tự động tạo ứng dụng với SQLite qua [storage factory](../../backend/storage/factory.py) mà không đọc `.env` hay gọi provider thật.

Duyệt nội dung và xuất bản WordPress là hai chốt chặn tách biệt trên máy chủ. Mọi yêu cầu duyệt/xuất bản đều được xác thực phiên bản, báo cáo kiểm chứng/biên tập và quyền thành viên: [Điều kiện duyệt và xuất bản](../../backend/domains/publishing/publishing_service.py) · [Xử lý job xuất bản](../../backend/api/publishing.py).

## Tài liệu kiến trúc liên quan

- [Bản đồ 11 Use Case](use-case-map.md) — luồng xử lý và điểm vào API/code của từng UC.
- [Mạng lưới phụ thuộc](dependencies.md) — ranh giới import và luồng dữ liệu giữa các tầng.
- [Xác thực, mật khẩu và phiên](authentication.md) — mô hình tài khoản, RBAC và cấu hình HTTPS.
- [Cấu hình LLM](llm-providers.md) — biến môi trường và cơ chế chọn/fallback model.
- [Luồng tòa soạn và giao diện](bao-cao-toa-soan-va-giao-dien.md) — sơ đồ thao tác người dùng theo vai trò.
- [Tối ưu tốc độ pipeline](pipeline-performance.md) & [Nghiên cứu bổ sung](supplemental-research.md) — cơ chế tăng tốc và tự bổ sung bằng chứng.
- [Mục lục tổng & phân công N6](../README.md#phân-công-n6).
