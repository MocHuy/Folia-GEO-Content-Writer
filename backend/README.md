# Cấu trúc backend

Thư mục gốc chỉ giữ `__init__.py`, `__main__.py`, `app.py` và `paths.py`. Khởi chạy từ thư mục gốc dự án bằng `npm start` hoặc `.venv/bin/python -m backend`.

| Thư mục | Trách nhiệm |
| --- | --- |
| `api/` | HTTP handlers, FastAPI routers, xác thực đầu vào và preview/xuất Markdown. |
| `core/` | Chạy workflow nền, nhật ký vận hành và xử lý lỗi. `fixtures.py` phục vụ chế độ demo xác định, không gọi provider. |
| `security/` | Phiên đăng nhập, tài khoản, email xác thực và chính sách bảo mật web/production. |
| `domains/brand/` | Brief, hồ sơ thương hiệu, prompt và AI Visibility. `evaluation/` chứa dịch vụ đánh giá có client được truyền vào, chỉ mục báo cáo và runner tình huống. |
| `domains/knowledge/` | Nguồn, crawl, kiểm chứng và retrieval. Implementation retrieval chính thức nằm trong `retrieval/` tại đây. |
| `domains/authoring/` | Soạn thảo và làm mới bài. |
| `domains/editorial/` | Biên tập, lịch nội dung, phiên bản và điều kiện duyệt. |
| `domains/publishing/` | Điều kiện xuất bản, schema JSON-LD và hợp đồng biên tập. |
| `domains/newsroom/` | Tòa soạn, thành viên và giới hạn dữ liệu theo tòa soạn. |
| `agent/` | Điều phối các bước nghiên cứu, viết, kiểm chứng và sửa bài. |
| `integrations/wordpress/` | Kết nối OAuth và thao tác bài viết WordPress. |
| `llm/` | Client, cấu hình, fallback, usage log và embeddings. |
| `storage/` | Adapter PostgreSQL/SQLite, migration và repository xuất bản. |
| `backend/assets/contracts/`, `shared/` | Hợp đồng dùng chung và tiện ích nền tảng. |
| `mcp_gateway/` | Server, client và ranh giới công cụ MCP. |
| `tools/` | Các công cụ chạy có chủ đích: `demos/`, `trials/`, `diagnostics/`, `evaluations/`. |
| `tests/` | Kiểm thử theo nhóm nghiệp vụ, dùng fixture và stub provider. Xem [cấu trúc kiểm thử](tests/README.md). |

Import trực tiếp từ module định nghĩa chức năng. Ví dụ:

```python
from backend.storage.workspace import Store
from backend.core.fixtures import TEMPLATE
from backend.domains.brand.prompt_generation import generate_prompts
from backend.domains.knowledge.retrieval.service import RetrievalService
from backend.llm.provider import configured_client
```

Các đường dẫn chuyển tiếp cũ như `backend.store`, `backend.provider`, `backend.research` và `backend.retrieval` đã được bỏ. Không thêm lại lớp chuyển tiếp ở thư mục gốc. Dùng `backend.paths.ROOT` để truy cập tài nguyên dự án khi module thay đổi độ sâu thư mục.

Chạy các kiểm tra từ thư mục gốc dự án:

```sh
npm test
npm run build
npm run eval
npm run lint:ui
```

`npm run eval` chạy `backend.tools.evaluations.offline`, là bộ đánh giá nhỏ bằng fixture và không gọi provider. Ví dụ chạy demo offline: `.venv/bin/python -m backend.tools.demos.n5_demo`. Các trial có provider cần được người vận hành chủ động cấu hình và cho phép; việc import module không tự chạy trial. Dữ liệu chạy lưu trong `.local/`, dữ liệu đáp án chỉ phục vụ evaluator và không được đưa vào đầu vào runtime của agent/retriever.
