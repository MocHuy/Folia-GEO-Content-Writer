# Platform Foundation: Động cơ Lưu trữ & Quản lý Trạng thái (Storage Engine)

**Owner Kỹ thuật Chính:** Lai Mộc Huy (`MocHuy`)  
**Người Phối hợp:** Đặng Bá Đông (`donguit2006`), Trần Ánh Dương (`elaine-tran-24`)  
**Mã nguồn Triển khai:** [`backend/storage/workspace.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/storage/workspace.py), [`backend/domains/knowledge/retrieval/vector_store.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/domains/knowledge/retrieval/vector_store.py), [`backend/paths.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/paths.py)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

Storage Engine chịu trách nhiệm bảo đảm tính bền vững (Persistence), nhất quán dữ liệu và kiểm soát toàn vẹn cho toàn bộ hệ thống Folio:
1. **Thread-Safe Lock & Concurrency Control:**
   - Toàn bộ thao tác đọc/ghi vào workspace state được đồng bộ thông qua `store.lock` (sử dụng `threading.RLock`), bảo đảm không có race condition giữa tiến trình nền của Agent (`tick_seconds`) và các request HTTP từ người dùng.
2. **Mô hình Lưu trữ SQLite Kép Cục bộ (Dual Local SQLite Databases):**
   - **Workspace Database (`.local/workspace.sqlite3`):** Do `Store` ([`backend/storage/workspace.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/storage/workspace.py)), `SourceRepository` ([`backend/domains/knowledge/source_repository.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/domains/knowledge/source_repository.py)), `N5Repository` ([`backend/storage/publication_repository.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/storage/publication_repository.py)) và `PromptDedupAPI` ([`backend/api/prompt_dedup.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/api/prompt_dedup.py)) quản lý.
   - **Vector Database (`.local/retrieval_vectors.sqlite3`):** Do `SQLiteBlobVectorStore` ([`backend/domains/knowledge/retrieval/vector_store.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/domains/knowledge/retrieval/vector_store.py)) quản lý riêng biệt, lưu trữ dense embeddings của các chunk bài viết.
3. **Atomic Transactions & Cơ chế Bất biến (Immutability Enforced by Triggers):**
   - Áp dụng các SQLite Triggers chặt chẽ để cấm hoàn toàn hành vi `UPDATE` và `DELETE` trên các bảng lịch sử kiểm toán, bản chụp bằng chứng nguồn và phiên bản bài viết.
   - Đảm bảo tính nguyên tử qua khối `with store.connect() as conn:` và `atomic_change()`.

---

## 2. Kết quả Kiểm toán Thực tế Cơ sở Dữ liệu Hiện tại (Database Audit)

> [!IMPORTANT]
> **Giải quyết triệt để điểm bất nhất trong các báo cáo cũ:**
> Các báo cáo sơ thảo trước đây từng ghi nhầm *"14 bảng SQLite"* nhưng lại liệt kê danh sách 17 tên bảng.
> Kết quả kiểm tra trực tiếp trên các file SQLite vật lý trong `.local/` xác nhận cấu trúc chính xác như sau:
> - **Workspace Database (`.local/workspace.sqlite3`)**: Chứa chính xác **16 bảng người dùng** + **1 bảng hệ thống `sqlite_sequence`** (tổng cộng 17 bảng vật lý), **12 Triggers bất biến** và **7 Indexes hiện diện**.
> - **Vector Database (`.local/retrieval_vectors.sqlite3`)**: Chứa chính xác **1 bảng người dùng (`chunk_embeddings`)**, **0 Triggers** và **1 Index**.
> - **Tổng cộng toàn hệ thống có 17 bảng người dùng thực tế** trên 2 tập tin cơ sở dữ liệu độc lập.

### 2.1. Danh mục Chi tiết 16 Bảng Người dùng trong Workspace Database

| STT | Tên bảng SQLite | Module quản lý | Khóa chính & Ràng buộc | Mục đích & Kiểu dữ liệu lưu trữ |
|---|---|---|---|---|
| 1 | `workspace_meta` | `storage/workspace.py` | `key TEXT PRIMARY KEY` | Lưu cấu hình workspace, `schemaVersion`, brand profile ref dạng key-value. |
| 2 | `articles` | `storage/workspace.py` | `id TEXT PRIMARY KEY` | Danh sách bài viết đầy đủ; `position INTEGER`, `data TEXT` (JSON lưu toàn bộ content, outline, FAQ, review, validation). |
| 3 | `sources` | `storage/workspace.py` | `id TEXT PRIMARY KEY` | Danh mục nguồn web; `position INTEGER`, `data TEXT` (JSON metadata, URL, tier, status). |
| 4 | `users` | `storage/workspace.py` | `username TEXT PRIMARY KEY` | Quản lý người dùng; `salt BLOB`, `password_hash BLOB`, `role TEXT` (`admin`, `editor`, `reviewer`, `writer`). |
| 5 | `sessions` | `storage/workspace.py` | `token_hash BLOB PRIMARY KEY`<br>`REFERENCES users(username)` | Quản lý phiên đăng nhập; `expires_at INTEGER`. Index: `sessions_expiry(expires_at)`. |
| 6 | `source_snapshots` | `source_repository.py` | `id TEXT PRIMARY KEY` | Lưu snapshot văn bản/HTML bất biến của nguồn cào; `source_id TEXT`, `version INTEGER`, `content_hash TEXT`, `data TEXT`. **Có 2 Triggers cấm sửa/xóa.** |
| 7 | `source_fetch_log` | `source_repository.py` | `id INTEGER PRIMARY KEY AUTOINCREMENT` | Ghi vết mọi lượt cào web (audit log cào); `fetch_call_id TEXT`, `domain TEXT`, `at TEXT`, `outcome TEXT`, `data TEXT`. **Có 2 Triggers cấm sửa/xóa.** |
| 8 | `n5_meta` | `n5_repository.py` | `key TEXT PRIMARY KEY` | Lưu số thế hệ `generation INTEGER` phục vụ Optimistic Locking toàn workspace. |
| 9 | `n5_revisions` | `n5_repository.py` | `id TEXT PRIMARY KEY` | Lịch sử phiên bản bài viết bất biến; `article_id TEXT`, `version INTEGER`, `created_at TEXT`, `data TEXT`. **Có 2 Triggers cấm sửa/xóa.** |
| 10 | `n5_records` | `n5_repository.py` | `id TEXT PRIMARY KEY` | Lưu vết artifacts phê duyệt (`submission`, `content-decision`, `schema`); `kind TEXT`, `article_id TEXT`, `data TEXT`. **Có 2 Triggers cấm sửa/xóa.** |
| 11 | `n5_jobs` | `n5_repository.py` | `id TEXT PRIMARY KEY` | Quản lý hàng đợi job xuất bản CMS không đồng bộ; `kind TEXT`, `scope TEXT`, `state TEXT`, `lease_until REAL`, `data TEXT`. Index: `n5_job_scope(scope, state)`. |
| 12 | `n5_attempts` | `n5_repository.py` | `id TEXT PRIMARY KEY` | Lịch sử các lần thực thi/thử lại job xuất bản CMS; `job_id TEXT`, `data TEXT`. |
| 13 | `n5_audit` | `n5_repository.py` | `seq INTEGER PRIMARY KEY AUTOINCREMENT` | Nhật ký kiểm toán toàn diện cho mọi thao tác nhạy cảm (duyệt, rút, xuất bản). **Có 2 Triggers cấm sửa/xóa.** |
| 14 | `n5_brand_profiles` | `n5_repository.py` | `PRIMARY KEY(id, version)` | Lưu trữ các phiên bản hồ sơ thương hiệu bất biến; `data TEXT`. **Có 2 Triggers cấm sửa/xóa.** |
| 15 | `b04_inputs` | `api/prompt_dedup.py` | `key TEXT PRIMARY KEY`<br>`UNIQUE(set_id, version)` | Snapshot đầu vào cho pipeline sinh prompt & lọc trùng; `set_id TEXT`, `version INTEGER`, `data TEXT`. |
| 16 | `b04_runs` | `api/prompt_dedup.py` | `id TEXT PRIMARY KEY`<br>`UNIQUE(owner, token)`<br>`UNIQUE(fingerprint)` | Nhật ký chạy lọc trùng B04 bất biến; `input_key TEXT`, `status TEXT`, `data TEXT`. |

### 2.2. Danh mục 1 Bảng Người dùng trong Vector Database

| STT | Tên bảng SQLite | Module quản lý | Khóa chính & Ràng buộc | Mục đích & Kiểu dữ liệu lưu trữ |
|---|---|---|---|---|
| 17 | `chunk_embeddings` | `retrieval/vector_store.py` | `PRIMARY KEY(chunk_id, model_id)` | Lưu vector embeddings dạng nhị phân; `dim INTEGER`, `embedding BLOB`, `created_at TIMESTAMP`. Index: `idx_chunk_embeddings_model(model_id)`. |

### 2.3. Danh mục 12 Triggers Bất biến trong Workspace Database

Tất cả 12 Triggers đều sử dụng cơ chế `BEFORE UPDATE / DELETE` kết hợp `SELECT RAISE(ABORT, ...)` để bảo vệ nghiêm ngặt tính toàn vẹn dữ liệu:

1. `source_snapshots_no_update` ON `source_snapshots`: Chặn sửa snapshot nguồn (`RAISE(ABORT, 'immutable snapshot')`).
2. `source_snapshots_no_delete` ON `source_snapshots`: Chặn xóa snapshot nguồn (`RAISE(ABORT, 'immutable snapshot')`).
3. `source_fetch_log_no_update` ON `source_fetch_log`: Chặn sửa nhật ký cào web (`RAISE(ABORT, 'append-only fetch log')`).
4. `source_fetch_log_no_delete` ON `source_fetch_log`: Chặn xóa nhật ký cào web (`RAISE(ABORT, 'append-only fetch log')`).
5. `n5_revision_no_update` ON `n5_revisions`: Chặn sửa phiên bản bài viết (`RAISE(ABORT, 'immutable revision')`).
6. `n5_revision_no_delete` ON `n5_revisions`: Chặn xóa phiên bản bài viết (`RAISE(ABORT, 'immutable revision')`).
7. `n5_record_no_update` ON `n5_records`: Chặn sửa bản ghi phê duyệt (`RAISE(ABORT, 'immutable record')`).
8. `n5_record_no_delete` ON `n5_records`: Chặn xóa bản ghi phê duyệt (`RAISE(ABORT, 'immutable record')`).
9. `n5_brand_no_update` ON `n5_brand_profiles`: Chặn sửa hồ sơ thương hiệu (`RAISE(ABORT, 'immutable brand profile')`).
10. `n5_brand_no_delete` ON `n5_brand_profiles`: Chặn xóa hồ sơ thương hiệu (`RAISE(ABORT, 'immutable brand profile')`).
11. `n5_audit_no_update` ON `n5_audit`: Chặn sửa nhật ký kiểm toán (`RAISE(ABORT, 'append-only audit')`).
12. `n5_audit_no_delete` ON `n5_audit`: Chặn xóa nhật ký kiểm toán (`RAISE(ABORT, 'append-only audit')`).

### 2.4. Danh mục 8 Explicit Indexes across Databases

- `sessions_expiry` ON `sessions(expires_at)`
- `idx_source_snapshots_hash` ON `source_snapshots(content_hash)`
- `idx_source_snapshots_source` ON `source_snapshots(source_id, version)`
- `idx_source_fetch_log_call` ON `source_fetch_log(fetch_call_id)`
- `idx_source_fetch_log_domain` ON `source_fetch_log(domain)`
- `n5_revision_article` ON `n5_revisions(article_id, version)`
- `n5_job_scope` ON `n5_jobs(scope, state)`
- `idx_chunk_embeddings_model` ON `chunk_embeddings(model_id)` *(trong vector DB)*

### 2.5. Cơ chế PRAGMA & Concurrency

- `PRAGMA foreign_keys=ON`: Kích hoạt kiểm tra khóa ngoại (ví dụ: `sessions.username` trỏ về `users.username`).
- `PRAGMA busy_timeout=10000`: Chờ tối đa 10 giây khi database bị khóa bởi luồng khác trước khi ném lỗi `OperationalError: database is locked`.

---

## 3. Hiện trạng Thực tế của PostgreSQL trong Toàn bộ Codebase

> [!CAUTION]
> **Xác nhận Độc lập từ Mã nguồn:**
> - Thư viện ORM (`SQLAlchemy 2.x`): **0% (Chưa cài đặt, không có trong requirements.txt)**.
> - PostgreSQL Driver (`psycopg 3` hoặc `asyncpg`): **0% (Chưa cài đặt)**.
> - Quản lý di chuyển schema (`Alembic`): **0% (Chưa khởi tạo, không có file migrations/)**.
> - Tiện ích vector (`pgvector`): **0% (Chưa cài đặt)**.
> - PostgreSQL Models / Tables: **0% (Không tồn tại bất kỳ class SQLAlchemy Model nào)**.
> - Biến môi trường kết nối: Không có `DATABASE_URL` trong `.env.example`.
> - Tình trạng hiện thời: **Hoàn toàn mới chỉ ở cấp độ Đề án Kiến trúc và Đặc tả Kỹ thuật (Technical Specification)**. Chưa có một dòng mã nào can thiệp vào runtime.

---

## 4. Kiến trúc Mục tiêu PostgreSQL (Target Deployment Architecture)

Khi chuyển đổi sang môi trường Production, PostgreSQL sẽ đóng vai trò là cơ sở dữ liệu tập trung duy nhất, thay thế cả 2 file SQLite cục bộ:

```text
PostgreSQL 16+ Database (Production)
├── Database: folio_production
│   ├── Extension: vector (pgvector cho Dense Vector Search)
│   ├── Schemas:
│   │   ├── public / workspace  (Chứa 16 bảng nghiệp vụ hiện tại)
│   │   └── vectors             (Chứa bảng chunk_embeddings với pgvector type)
│   ├── ORM & Driver: SQLAlchemy 2.0 (async/sync mapped) + psycopg 3
│   ├── Migrations: Alembic
│   └── Trigger Functions: 6 PL/pgSQL Functions thay thế 12 SQLite Triggers
```

### 4.1. Bản đồ Chuyển đổi Kiểu Dữ liệu SQLite $\rightarrow$ PostgreSQL

| Kiểu dữ liệu SQLite | Kiểu dữ liệu PostgreSQL Mục tiêu | Ghi chú chuyển đổi & Tối ưu |
|---|---|---|
| `data TEXT` (chứa JSON) | `data JSONB` | Cho phép lập chỉ mục GIN trên các trường con, truy vấn nhanh các trường trạng thái mà không cần deserialize toàn bộ chuỗi. |
| `salt BLOB`, `password_hash BLOB` | `BYTEA` | Giữ nguyên dữ liệu nhị phân mật mã. |
| `token_hash BLOB` | `BYTEA` (hoặc `VARCHAR(64)`) | Khóa chính phiên làm việc. |
| `embedding BLOB` | `vector(dim)` | Sử dụng extension `pgvector` với chỉ mục `HNSW` hoặc `IVFFlat` phục vụ tìm kiếm khoảng cách Cosine `cosine_distance(a, b)`. |
| `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGSERIAL` / `IDENTITY` | Tương thích chuẩn SQL:2003 cho `n5_audit(seq)` và `source_fetch_log(id)`. |
| `lease_until REAL` | `DOUBLE PRECISION` / `TIMESTAMPTZ` | Chuyển đổi epoch timestamp sang mốc thời gian có timezone. |

### 4.2. Chuyển đổi 12 Triggers sang PL/pgSQL Functions

Trong PostgreSQL, lệnh `RAISE(ABORT, ...)` của SQLite được thay thế bằng hàm PL/pgSQL chuẩn:
```sql
CREATE OR REPLACE FUNCTION prevent_immutable_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Table % is immutable: % operation not allowed', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

-- Áp dụng cho 6 bảng bất biến:
CREATE TRIGGER trg_n5_audit_immutable
BEFORE UPDATE OR DELETE ON n5_audit
FOR EACH ROW EXECUTE FUNCTION prevent_immutable_mutation();

CREATE TRIGGER trg_source_snapshots_immutable
BEFORE UPDATE OR DELETE ON source_snapshots
FOR EACH ROW EXECUTE FUNCTION prevent_immutable_mutation();
```

---

## 5. Kế hoạch Chuyển dịch 4 Giai đoạn An toàn (Migration Roadmap)

```mermaid
flowchart TD
    G1["Giai đoạn 1: Chuẩn hóa DAL & Repository Interfaces (Giữ nguyên SQLite)"]
    G2["Giai đoạn 2: Xây dựng Postgres Models, Alembic & Script ETL"]
    G3["Giai đoạn 3: Dual-Mode Testing (Chạy song song SQLite & Postgres)"]
    G4["Giai đoạn 4: Chuyển đổi Production & Rollback Dự phòng"]

    G1 --> G2 --> G3 --> G4
```

### Giai đoạn 1: Chuẩn hóa DAL & Repository Interfaces (Thực hiện tại Đợt 4 & 5 của Refactor)
- **Mục tiêu:** Tách hoàn toàn các câu truy vấn SQL thô ra khỏi business logic (`Store`, `SourceRepository`, `N5Repository`, `PromptDedupAPI`).
- **Triển khai:** Định nghĩa các Python `Protocol` trong `backend/storage/interfaces/`:
  - `WorkspaceRepositoryProtocol`
  - `SourceRepositoryProtocol`
  - `PublicationRepositoryProtocol`
  - `VectorStoreProtocol`
- **An toàn:** SQLite tiếp tục là adapter mặc định. 896 tests vẫn chạy 100% trên SQLite in-memory `:memory:` mà không cần cài đặt thêm bất kỳ service nào.

### Giai đoạn 2: Xây dựng PostgreSQL Adapter & Alembic Migrations
- **Mục tiêu:** Tạo adapter PostgreSQL hoàn chỉnh mà không chạm vào SQLite adapter hiện hành.
- **Triển khai:**
  1. Thêm `sqlalchemy>=2.0`, `psycopg[binary]>=3.1`, `alembic>=1.13` vào file cấu hình môi trường tùy chọn.
  2. Tạo thư mục `backend/storage/postgres/` chứa SQLAlchemy Models phản chiếu đúng 17 bảng.
  3. Khởi tạo thư mục `alembic/` quản lý migration versioning.
  4. Viết script ETL độc lập `scripts/migrate_sqlite_to_pg.py`:
     - Kết nối đồng thời SQLite `.local/workspace.sqlite3` và PostgreSQL `DATABASE_URL`.
     - Đọc tuần tự 16 bảng dữ liệu, parse chuỗi JSON sang JSONB và nạp vào Postgres trong transaction lớn.
     - Đọc bảng `chunk_embeddings`, chuyển đổi `BLOB` nhị phân thành kiểu `vector` của pgvector.

### Giai đoạn 3: Kiểm thử Hồi quy Kép (Dual-Run Matrix Testing)
- **Mục tiêu:** Đảm bảo mọi Use Case hoạt động tương đương trên cả SQLite và PostgreSQL.
- **Cấu hình:** Cung cấp biến môi trường điều khiển:
  ```bash
  # Chạy mặc định (Offline/CI không cần DB server)
  DB_BACKEND=sqlite pytest backend/tests/

  # Chạy kiểm thử nâng cao với PostgreSQL Container
  DB_BACKEND=postgres DATABASE_URL=postgresql://user:pass@localhost:5432/folio_test pytest backend/tests/
  ```
- **Kiểm soát rủi ro:** Khắc phục triệt để các sai khác giữa SQLite và Postgres về:
  - Hành vi khóa đồng thời (PostgreSQL MVCC `SELECT FOR UPDATE` vs SQLite database-level lock).
  - Timezone format (ISO 8601 strings vs TIMESTAMPTZ).
  - Bắt lỗi vi phạm khóa chính và unique constraint (`IntegrityError`).

### Giai đoạn 4: Triển khai Chính thức & Kế hoạch Rollback Dự phòng (Cutover Strategy)
- **Triển khai:** Đặt `DB_BACKEND=postgres` cho buổi demo bảo vệ đồ án hoặc deployment server.
- **Kế hoạch Rollback An toàn (Fail-Safe Rollback):**
  - Nếu môi trường máy chấm thi hoặc mạng lab không khởi động được PostgreSQL service, người vận hành chỉ cần đổi biến môi trường:
    ```bash
    DB_BACKEND=sqlite
    DATA_FILE=.local/workspace.sqlite3
    ```
  - Hệ thống ngay lập tức quay trở về chạy trên file SQLite cục bộ với dữ liệu nguyên vẹn mà **hoàn toàn không cần sửa lại mã nguồn**.

---

## 6. Quy tắc Nghiêm ngặt Dành cho Thành viên khi Can thiệp Storage

1. **Tuyệt đối không bypass Thread-Safe Lock:** Mọi thao tác ghi dữ liệu bắt buộc phải được bọc trong `with self.store.lock:`.
2. **Không sửa đổi cấu trúc bảng trực tiếp:** Mọi thay đổi schema phải được phản ánh đồng thời trong DDL SQLite và Alembic migration của Postgres.
3. **Bảo toàn dữ liệu cũ:** Bất kỳ thay đổi nào đều phải tương thích ngược với file dữ liệu `.local/workspace.sqlite3` hiện có.
4. **Kiểm thử bắt buộc:**
   ```bash
   PYTHONPATH=. .venv/bin/pytest backend/tests/core/test_backend.py backend/tests/security/test_auth_storage.py backend/tests/storage/test_n5_repository.py
   ```
