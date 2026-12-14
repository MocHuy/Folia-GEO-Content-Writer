# Tổng quan kiến trúc Folio

Folio là tòa soạn GEO. React hiển thị bản thảo, bằng chứng và tiến độ. FastAPI điều phối tác tử, kiểm tra quyền và quản lý các thao tác xuất bản.

| Tầng | Vai trò |
| --- | --- |
| Giao diện | [`src/App.tsx`](../../src/App.tsx) điều phối giao diện. Các màn hình và tính năng nằm trong [`src/pages/`](../../src/pages/) và [`src/features/`](../../src/features/). |
| API | [`backend/app.py`](../../backend/app.py) khởi tạo dịch vụ, đăng ký router và kiểm tra phiên, thành viên cùng quyền của từng tòa soạn. |
| Nghiệp vụ | [`backend/domains/`](../../backend/domains/) chứa các phần xử lý đã tách theo domain. [`backend/agent/`](../../backend/agent/) điều phối viết, kiểm chứng và biên tập. [`backend/domains/knowledge/retrieval/`](../../backend/domains/knowledge/retrieval/) xử lý truy xuất nguồn. |
| Hạ tầng | [`backend/llm/`](../../backend/llm/) kết nối model. [`backend/storage/`](../../backend/storage/) quản lý dữ liệu và [`backend/integrations/wordpress/posts.py`](../../backend/integrations/wordpress/posts.py) gọi WordPress. |

[`python -m backend`](../../backend/__main__.py) yêu cầu `DATABASE_URL` trỏ đến PostgreSQL. [Docker Compose](../../docker-compose.yml) dùng PostgreSQL 16. Bộ kiểm thử có thể tạo ứng dụng với SQLite qua [storage factory](../../backend/storage/factory.py).

Duyệt nội dung và gửi WordPress là hai bước riêng. Máy chủ kiểm phiên bản, báo cáo và quyền thao tác. Với job đăng bài, người có quyền xác nhận yêu cầu rồi chủ động gửi. [Điều kiện duyệt và xuất bản](../../backend/domains/publishing/publishing_service.py) · [Xử lý job](../../backend/api/publishing.py)

- [Bản đồ use case](use-case-map.md) để lần theo luồng và điểm vào API.
- [Ma trận use case](../project/use-case-matrix.md) để xem trạng thái và bài kiểm thử.
- [Phân công N6](../README.md#phân-công-n6) để tìm người phụ trách và tài liệu từng domain.
