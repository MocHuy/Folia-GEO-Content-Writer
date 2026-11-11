# Báo cáo chi tiết tiến độ triển khai các đợt refactor

Tài liệu phục vụ rà soát nội bộ từng đợt tái cấu trúc. Không đưa vào git commit.

---

## 1. Bảng theo dõi tiến độ các đợt

| Đợt | Nội dung thực hiện | Trạng thái | Số file thay đổi | Kết quả kiểm thử |
|---|---|---|---|---|
| Đợt 1 | Documentation & Repository Cleanup | Hoàn thành (Commit eca9433) | 59 files | 896/896 passed (100%) |
| Đợt 2 | Backend Foundation & Shared Modules | Hoàn thành (Commit 137452c) | 7 files | 896/896 passed (100%) |
| Đợt 3 | API Routing & Application Composition | Hoàn thành (Commit d278b23) | 10 files | 896/896 passed (100%) |
| Đợt 4 | Domain Modularization & Boundaries | Hoàn thành (Commit b339a09) | 14 files | 896/896 passed (100%) |
| Đợt 5 | Storage Architecture & PostgreSQL | Hoàn thành (Commit 468b0f8, 226cc8c) | 7 files | 899/899 passed (100%), build OK, eval 100% |
| Đợt 6 | Frontend Modularization | Chưa bắt đầu (sau khi xong UC cốt lõi) | Dự kiến | Chưa bắt đầu |

---

## 2. Chi tiết triển khai Đợt 2: Backend Foundation & Shared Modules

### 2.1. Mục tiêu và giải pháp kỹ thuật
1. Triệt tiêu chu trình phụ thuộc vòng (Circular Import):
   - Chu trình trước refactor: backend.provider -> backend.llm.client -> backend.provider.
   - Giải pháp: Tạo module hợp đồng trung gian backend/contracts/llm_contracts.py chứa ProviderError, provider_request_schema, safe_error_identifiers, safe_diagnostic_status, safe_schema_issues, inspect_http_error, repair_data và validate.
   - Kết quả: backend/llm/client.py import trực tiếp tại module level; chu trình phụ thuộc vòng giảm về 0 cycle.
2. Phân rã điểm nóng kết dính content.py:
   - Tạo thư mục nền tảng backend/shared/ với backend/shared/crypto_utils.py.
   - Chuyển các hàm tiện ích băm và chuỗi: digest(), now(), clean(), content_hash(), evidence_hash().
   - backend/agent/content.py và backend/agent/retrieval.py re-export lại các hàm này nhằm bảo đảm tương thích ngược 100%.
3. Rà soát vị trí các script thử nghiệm:
   - Các file trial và debug (brief_trial, prompt_trial, semantic_dedup_trial,...) được các bài unit test monkeypatch trực tiếp theo namespace module (ví dụ backend.brief_output_debug.BriefOutputRecorder). Để bảo toàn tuyệt đối 100% test pass, các file này được giữ nguyên namespace tại backend/.

### 2.2. Danh sách file thay đổi trong Đợt 2
- Tạo mới:
  - backend/contracts/llm_contracts.py
  - backend/shared/__init__.py
  - backend/shared/crypto_utils.py
- Chỉnh sửa:
  - backend/agent/content.py (import từ shared/crypto_utils.py)
  - backend/agent/retrieval.py (import digest từ shared/crypto_utils.py)
  - backend/provider.py (re-export từ contracts/llm_contracts.py)
  - backend/llm/client.py (bỏ lazy import, import từ contracts/llm_contracts.py)

---

## 3. Chi tiết triển khai Đợt 3: API Routing & Application Composition

### 3.1. Mục tiêu và giải pháp kỹ thuật
1. Loại bỏ router nguyên khối catch-all trong backend/app.py:
   - Trước refactor: backend/app.py sử dụng một route bao quát duy nhất `@app.api_route("/api/{path:path}")` (40 dòng code xử lý thủ công stream JSON, size check, rẽ nhánh string).
   - Giải pháp: Chuyển đổi toàn bộ sang các FastAPI APIRouter độc lập theo từng miền nghiệp vụ trong package `backend/api/routers/`.
2. Phân chia router theo 7 nhóm chức năng chuyên biệt:
   - `backend/api/routers/dependencies.py`: Tiện ích dùng chung `parse_body` xử lý giới hạn kích thước payload (413), tính hợp lệ JSON (400), định dạng dictionary (400) và lưu trữ ngữ cảnh request.
   - `backend/api/routers/system.py`: Quản lý `/api/health`, `/api/workspace`, `/api/ai/test`.
   - `backend/api/routers/sources.py`: Quản lý `/api/sources/{source_id}`, `/api/research/search`, `/api/research/fetch`.
   - `backend/api/routers/visibility.py`: Quản lý `/api/visibility`.
   - `backend/api/routers/brand.py`: Quản lý `/api/brand`, `/api/brand/schema-profile`, `/api/brand-profiles` và các phiên bản phân tích/kích hoạt.
   - `backend/api/routers/prompts.py`: Quản lý `/api/b04/config`, `/api/b04/inputs`, `/api/b04/runs`.
   - `backend/api/routers/publications.py`: Quản lý `/api/admin/users`, `/api/wordpress/publication-config`, `/api/publication-jobs/{job_id}`, `/api/articles/{article_id}/(revisions|structure|schema|submission|submit|withdraw|decide|publication|audit)`.
   - `backend/api/routers/articles.py`: Quản lý `/api/articles`, `/api/articles/{article_id}`, `/api/articles/{article_id}/export`, `/api/articles/{article_id}/(run|edit|recheck|editor|validate|approve|reject)`.
   - `backend/api/routers/__init__.py`: Đăng ký toàn bộ router miền và fallback route `fallback_catchall` trả về mã lỗi 404 nhất quán khi không tìm thấy đường dẫn.
3. Thu gọn backend/app.py thành Application Composition Root:
   - File backend/app.py giảm từ 176 dòng xuống 140 dòng, loại bỏ hoàn toàn logic rẽ nhánh dispatcher thủ công.
   - Tập trung duy nhất vào cấu hình ứng dụng: nạp dịch vụ nền tảng (Store, Auth, N5, BrandProfiles, PromptDedup), thiết lập middleware bảo mật (Origin, Host, Cookie, Role Authorization), đăng ký các router miền và web static.

### 3.2. Danh sách file thay đổi trong Đợt 3
- Tạo mới:
  - backend/api/routers/__init__.py
  - backend/api/routers/dependencies.py
  - backend/api/routers/system.py
  - backend/api/routers/sources.py
  - backend/api/routers/visibility.py
  - backend/api/routers/brand.py
  - backend/api/routers/prompts.py
  - backend/api/routers/publications.py
  - backend/api/routers/articles.py
- Chỉnh sửa:
  - backend/app.py (kết nối register_domain_routers, loại bỏ monolithic dispatcher)

### 3.3. Kết quả xác minh Đợt 3
- Pytest suite: 896/896 tests passed (100%).
- Frontend build: Hoàn tất không có lỗi (841ms).
- Offline eval: 100% retrieval, 100% claims (12/12), 100% injection defense (8/8), 100% writer constraints (10/10).

---

## 4. Chi tiết triển khai Đợt 4: Domain Modularization & Dependency Boundaries

### 4.1. Mục tiêu và giải pháp kỹ thuật
1. Thiết lập cấu trúc package 5 nghiệp vụ miền trong `backend/domains/`:
   - `backend/domains/brand/`: Module `brand_service.py` xử lý logic sanitize hồ sơ thương hiệu, đánh giá projection và blockers.
   - `backend/domains/knowledge/`: Module `retrieval_service.py` quản lý lọc nguồn sạch và tạo fingerprint nguồn dữ liệu.
   - `backend/domains/authoring/`: Module `authoring_service.py` quản lý tiện ích tổng hợp từ và cấu trúc bài viết.
   - `backend/domains/editorial/`: Tách ranh giới Server Approval Gate với:
     - `units.py`: Bóc tách đơn vị nội dung (`units`) và khởi tạo cấu trúc kiểm chứng (`claim`).
     - `approval_gate.py`: Đóng gói logic cổng duyệt phía server (`can_approve`, `approval_current`, `approve`, `reasons`, `touch`, `invalidate`), đảm bảo không có bất kỳ phê duyệt tự động ngoài luồng nào.
   - `backend/domains/publishing/`: Module `publishing_service.py` quản lý tính toán ràng buộc báo cáo xuất bản (`calculate_report_binding`) và kiểm tra điều kiện xuất bản đa tầng (`evaluate_publication_gate`).
2. Bảo toàn tương thích ngược thông qua Facade Shim:
   - `backend/agent/content.py` re-export các hàm từ `backend.domains.editorial` (giảm độ dài từ 183 dòng xuống còn 57 dòng).
   - `backend/n5_api.py` sử dụng hàm từ `backend.domains.publishing`.
   - AST Cycle Analysis xác nhận duy trì 0 chu trình phụ thuộc vòng trên toàn bộ 150+ module backend.

### 4.2. Danh sách file thay đổi trong Đợt 4
- Tạo mới:
  - backend/domains/__init__.py
  - backend/domains/brand/__init__.py
  - backend/domains/brand/brand_service.py
  - backend/domains/knowledge/__init__.py
  - backend/domains/knowledge/retrieval_service.py
  - backend/domains/authoring/__init__.py
  - backend/domains/authoring/authoring_service.py
  - backend/domains/editorial/__init__.py
  - backend/domains/editorial/units.py
  - backend/domains/editorial/approval_gate.py
  - backend/domains/publishing/__init__.py
  - backend/domains/publishing/publishing_service.py
- Chỉnh sửa:
  - backend/agent/content.py (re-export từ domains/editorial)
  - backend/n5_api.py (sử dụng domains/publishing)

### 4.3. Kết quả xác minh Đợt 4
- Pytest suite: 896/896 tests passed (100%).
- Frontend build (tsc -b && vite build): 776ms, 0 lỗi.
- Offline eval: 100% đạt chuẩn (retrieval 6/6, claims 12/12, injection 8/8, writer 10/10).
- Circular import check: 0 cycles.

---

## 5. Chi tiết triển khai Đợt 5: Storage Architecture & PostgreSQL Preparation

### 5.1. Mục tiêu và giải pháp kỹ thuật
1. Trừu tượng hóa tầng truy cập dữ liệu (DAL Protocols):
   - Xây dựng `backend/storage/interfaces/workspace.py` định nghĩa các Protocol: `WorkspaceStoreProtocol`, `BrandRepositoryProtocol`, `PublicationRepositoryProtocol`, `SourceRepositoryProtocol`.
   - Đảm bảo `Store` hiện tại tuân thủ hoàn toàn interface này, giữ SQLite hoạt động ổn định 100% trong môi trường phát triển local.
2. Chuẩn bị Schema và Ràng buộc toàn vẹn PostgreSQL:
   - Xây dựng `backend/storage/postgres_schema.py` chứa định nghĩa DDL chuẩn của toàn bộ 17 bảng dữ liệu (16 bảng workspace + 1 bảng retrieval vectors) với kiểu dữ liệu tối ưu cho PostgreSQL (`JSONB`, `BIGSERIAL`, `BYTEA`, `TIMESTAMPTZ`, `DOUBLE PRECISION`).
   - Thiết lập trigger hàm PL/pgSQL `prevent_modification()` cho 12 trigger bảo đảm tính bất biến (immutable) và chỉ ghi thêm (append-only) cho audit, snapshots, revisions và records.
   - Thiết lập chỉ mục B-Tree và GIN tương ứng (`idx_sessions_expiry`, `idx_n5_revisions_article`, `idx_n5_jobs_scope`,...).
   - Định nghĩa skeleton adapter `PostgresWorkspaceAdapter` chuẩn bị sẵn sàng cho driver PostgreSQL khi triển khai production.
3. Công cụ chuyển đổi dữ liệu SQLite sang PostgreSQL:
   - Xây dựng `backend/storage/export_to_postgres.py` cho phép xuất toàn bộ cơ sở dữ liệu SQLite sang file dump SQL tương thích hoàn toàn với PostgreSQL, tự động chuyển đổi chuỗi JSON sang JSONB và dữ liệu nhị phân BLOB sang chuỗi hex `\x...::bytea`.
4. Storage Factory trừu tượng:
   - `backend/storage/factory.py` cung cấp hàm `get_workspace_store(path_or_url)` tự động nhận diện URL để điều phối giữa SQLite `Store` và `PostgresWorkspaceAdapter`.

### 5.2. Danh sách file thay đổi trong Đợt 5
- Tạo mới:
  - backend/storage/interfaces/__init__.py
  - backend/storage/interfaces/workspace.py
  - backend/storage/postgres_schema.py
  - backend/storage/export_to_postgres.py
  - backend/storage/factory.py
- Chỉnh sửa:
  - backend/storage/__init__.py (re-export protocols và factory)

### 5.3. Kết quả xác minh Đợt 5
- Pytest suite: 899/899 tests passed (100%).
- Bổ sung backend/tests/test_postgres_storage.py kiểm tra schema DDL, trigger, indexes, export dump và storage factory.
- Frontend build (tsc -b && vite build): 776ms, 0 lỗi.
- Offline eval: 100% đạt chuẩn (retrieval 6/6, claims 12/12, injection 8/8, writer 10/10).
- Migration export test: Xuất thành công database SQLite sang dump PostgreSQL (.local/workspace_postgres_dump.sql).
