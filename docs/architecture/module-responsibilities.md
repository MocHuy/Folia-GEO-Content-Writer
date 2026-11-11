# Trách nhiệm Module & Hướng dẫn Truy vết (Module Responsibilities & Debugging Guide)

Tài liệu này quy định chi tiết trách nhiệm đơn nhất (Single Responsibility Principle) của từng thư mục và tập tin trong hệ thống **Folio GEO Content Studio (SE373)**, gán rõ quyền sở hữu kỹ thuật (Ownership) cho 5 thành viên, làm rõ các module phục vụ đa nghiệp vụ và cung cấp cẩm nang truy vết lỗi từ giao diện đến cơ sở dữ liệu.

---

## 1. Phân loại Module theo Tầng Kiến trúc & Phân quyền Sở hữu

```text
┌────────────────────────────────────────────────────────────────────────┐
│ 1. PRESENTATION LAYER (src/)                                           │
│    - Shell, Routing & Orchestration: src/App.tsx [Tech Lead - MocHuy]  │
│    - Business Pages: src/pages/*.tsx [Gán theo Domain Owner]           │
│    - Business Features: src/features/*/*.tsx [Gán theo Domain Owner]   │
│    - Visual Styles & QA: src/styles-*.css [Đông - donguit2006]         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 2. API ADAPTER LAYER (backend/api/, backend/app.py)                    │
│    - Composition Root: backend/app.py [Tech Lead - MocHuy]             │
│    - Domain Routers: backend/api/*.py [Gán theo Domain Owner]          │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 3. APPLICATION ORCHESTRATION (backend/agent/)                          │
│    - Multi-stage Workflow: backend/agent/workflow.py [Quỳnh]           │
│    - Section Batching: backend/agent/writer.py [Quỳnh]                 │
│    - Live Evaluation: backend/n4_live.py [Quỳnh]                       │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 4. DOMAIN CORE LOGIC (5 Nghiệp Vụ Chuyên Biệt)                         │
│    - Domain 01 Brand: backend/brand_brief.py, prompt_*.py [Nghĩa]      │
│    - Domain 02 Knowledge: backend/research.py, retrieval/ [Dương]     │
│    - Domain 03 Writing: backend/agent/writer.py, writing.py [Quỳnh]   │
│    - Domain 04 Editorial: backend/agent/editor.py, validators.py [Đông]│
│    - Domain 05 Publishing: backend/n5_schema.py, n5_wordpress.py [Huy] │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 5. SHARED INFRASTRUCTURE & CONTRACTS                                   │
│    - SQLite Store & Postgres DAL: backend/storage/ [Huy]               │
│    - Auth & RBAC: backend/auth.py [Huy]                                │
│    - LLM Client & Config: backend/provider.py, backend/llm/ [Nghĩa]    │
│    - Shared Contracts: backend/contracts/, contracts/ [Hội đồng duyệt] │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Các Module Phục vụ Đa Nghiệp vụ (Cross-Cutting & Multi-Purpose Modules)

Một số module trong hệ thống không thuộc về một Use Case duy nhất mà đóng vai trò là nền tảng dùng chung cho nhiều nghiệp vụ:

| Module | Tầng | Các Use Case phục vụ | Vai trò cụ thể | Owner kỹ thuật |
|---|---|---|---|---|
| [`backend/retrieval/`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/retrieval/) | Domain Logic | **UC-02, UC-03, UC-04** | Cung cấp thuật toán tìm kiếm lai BM25 + Dense Vector Cosine. UC-02 dùng để chỉ mục tài liệu nguồn; UC-03 dùng để trích xuất ngữ cảnh liên quan cho dàn ý; UC-04 dùng để truy hồi các đoạn trích (evidence chunks) nhằm đối soát claim. | Trần Ánh Dương (`elaine-tran-24`) |
| [`backend/agent/content.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/content.py) | Transitional Hotspot | **UC-03, UC-04, UC-10** | Hàm `touch()` và `content_hash()` phục vụ quản lý phiên bản bài viết (UC-03); hàm `can_approve()` gác cổng duyệt bài (UC-10). *Đang được tách sang `crypto_utils.py` (Đợt 2) và `approval_gate.py` (Đợt 4)*. | Lai Mộc Huy (`MocHuy`) |
| [`backend/storage/workspace.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/storage/workspace.py) | Infrastructure | **UC-01 đến UC-10** | Quản lý kết nối cơ sở dữ liệu SQLite duy nhất, lưu trữ bảng `articles`, `sources`, `workspace_meta`, thực thi khóa giao dịch nguyên tử `atomic_change()`. | Lai Mộc Huy (`MocHuy`) |
| [`backend/llm/`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/llm/) | Infrastructure | **UC-01, 03, 04, 05, 06** | Gateway thống nhất giao tiếp OpenAI-compatible với cụm mô hình nội bộ UIT (Gemma 26B, Qwen 27B) và Upstage Solar, xử lý token budgeting và tắt thinking mode. | Nguyễn Hữu Nghĩa (`huunghiac`) |
| [`backend/contracts/brand_visibility.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/contracts/brand_visibility.py) | Contracts | **UC-01, UC-07** | Định nghĩa cấu trúc dữ liệu cho hồ sơ thương hiệu (`BrandProfile`), tập prompt mục tiêu (`PromptSet`) của UC-01 và chỉ số đo lường hiển thị (`MeasurementResult`) của UC-07. | Nguyễn Hữu Nghĩa (`huunghiac`) |

---

## 3. Bảng Phân Định Trách nhiệm Chi tiết Từng Module Backend

### 3.1. Tầng API Adapter (`backend/api/`, `backend/app.py`)

| File / Module | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc | Owner |
|---|---|---|---|
| [`backend/app.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/app.py) | Application Composition Root: khởi tạo Store, Auth, Middleware bảo vệ và include các router. | `backend/api/*`, `auth.py`, `storage/` | Lai Mộc Huy |
| [`backend/api/articles.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/api/articles.py) | Xử lý CRUD tài nguyên bài viết (`/api/articles/*`), kích hoạt workflow, kiểm tra Server Gate `can_approve()`. | `agent/workflow.py`, `agent/content.py`, `storage/` | Lai Mộc Huy |
| [`backend/api/sources.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/api/sources.py) | Xử lý API quản lý nguồn (`/api/sources/*`, `/api/research/*`), tìm kiếm Tavily và tải trang web. | `research.py`, `research_fetch.py`, `storage/` | Trần Ánh Dương |
| [`backend/api/prompt_dedup.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/api/prompt_dedup.py) | Nhận tập prompt B03, kích hoạt tác vụ lọc trùng B04 và trả về phân cụm tương đồng Cosine. | `semantic_dedup.py`, `storage/` | Nguyễn Hữu Nghĩa |
| [`backend/brand_profiles.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/brand_profiles.py) | Quản lý phiên bản thương hiệu (`/api/brand-profiles/*`), phân tích brief và kích hoạt cấu hình active. | `brand_brief.py`, `brief_analysis.py`, `n5_repository.py` | Nguyễn Hữu Nghĩa |
| [`backend/n5_api.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/n5_api.py) | Điều phối các điểm cuối N5: Schema JSON-LD, Publication Jobs và Audit Logs. | `n5_schema.py`, `n5_wordpress.py`, `n5_repository.py` | Lai Mộc Huy |

---

### 3.2. Tầng Điều phối Ứng dụng & Agent (`backend/agent/`)

| File / Module | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc | Owner |
|---|---|---|---|
| [`backend/agent/workflow.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/workflow.py) | Quản lý máy trạng thái đa chặng (`outline` $\rightarrow$ `writer` $\rightarrow$ `factcheck` $\rightarrow$ `editor`), ghi nhận `trace` và xử lý retry. | `writer.py`, `fact_checker.py`, `editor.py`, `storage/` | Võ Thị Xuân Quỳnh |
| [`backend/agent/writer.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/writer.py) | Tạo dàn ý `OutlinePlan` và sinh bản thảo bài viết theo cơ chế **Chunked Section Batching** (2 sections/batch). | `writer_contracts.py`, `validators.py`, `provider.py` | Võ Thị Xuân Quỳnh |
| [`backend/agent/fact_checker.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/fact_checker.py) | Bóc tách claim nguyên tử và đối soát bằng chứng từ kho snapshot nguồn theo phân hạng Trust Tier. | `claim_extraction.py`, `evidence_policy.py`, `retrieval/` | Trần Ánh Dương |
| [`backend/agent/editor.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/editor.py) | Đánh giá bài viết theo Rubric v2.0 checklist 15+ tiêu chí, gác cổng điểm số $\ge 80/100$ và phát hiện từ cấm. | `validators.py`, `similarity.py`, `provider.py` | Đặng Bá Đông |
| [`backend/n4_live.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/n4_live.py) | CLI live runner cho Writer Agent, phục vụ smoke test chủ động với UIT LLM và Upstage. | `agent/writer.py`, `provider.py` | Võ Thị Xuân Quỳnh |

---

### 3.3. Tầng Hạ tầng & Lưu trữ (`backend/storage/`, `backend/llm/`)

| File / Module | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc | Owner |
|---|---|---|---|
| [`backend/storage/workspace.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/storage/workspace.py) | Quản lý kết nối SQLite `workspace.sqlite3`, giao dịch nguyên tử `atomic_change()`, 12 Triggers và 7 Indexes. | `sqlite3`, `n5_repository.py`, `source_repository.py` | Lai Mộc Huy |
| [`backend/retrieval/vector_store.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/retrieval/vector_store.py) | Quản lý kết nối SQLite `retrieval_vectors.sqlite3`, bảng `chunk_embeddings` và tìm kiếm tương đồng Cosine. | `sqlite3`, `numpy` | Trần Ánh Dương |
| [`backend/llm/client.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/llm/client.py) | HTTP client giao tiếp OpenAI-compatible endpoint (UIT Gemma/Qwen, Upstage Solar), quản lý timeout/retry. | `llm/config.py`, `httpx` | Nguyễn Hữu Nghĩa |
| [`backend/llm/config.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/llm/config.py) | Phân giải cấu hình provider, registry mô hình, giới hạn max output tokens và mapping `os.environ`. | Python Standard Library | Nguyễn Hữu Nghĩa |
| [`backend/auth.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/auth.py) | Quản lý cookie phiên làm việc, hash mật khẩu Argon2/pbkdf2, kiểm soát phân quyền RBAC. | `hashlib`, `secrets` | Lai Mộc Huy |

---

## 4. Bảng Phân Định Trách nhiệm Frontend (`src/`)

> [!IMPORTANT]
> **Chiến lược Điều phối Frontend**: Tech Lead (`MocHuy`) trực tiếp làm chủ file điều phối [`src/App.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/App.tsx), routing, session và state machine luồng viết bài. Các thành viên phụ trách phát triển component mẫu theo từng domain; việc tích hợp vào luồng chính do Tech Lead đảm nhiệm.

| Thư mục / File | Phân loại | Trách nhiệm hiển thị & Nghiệp vụ UI | Owner |
|---|---|---|---|
| [`src/App.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/App.tsx) | Shell / Orchestrator | Điều phối toàn bộ routing, session đăng nhập, active article và modal xác nhận. | Lai Mộc Huy |
| [`src/pages/Articles.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/Articles.tsx) | Page | Danh sách bài viết, thanh lọc trạng thái hàng đợi duyệt bài (`draft`, `review`, `published`). | Lai Mộc Huy |
| [`src/pages/ArticleDetail.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/ArticleDetail.tsx) | Page | Chi tiết toàn diện bài viết: xem bản thảo, tab Fact-check, bảng điểm Editor Review, Schema JSON-LD và xuất bản CMS. | Lai Mộc Huy & Đông |
| [`src/pages/Knowledge.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/Knowledge.tsx) | Page | Quản lý kho nguồn tin: tìm kiếm Tavily, tải URL, xem danh sách tên miền tin cậy và Trust Tier. | Trần Ánh Dương |
| [`src/pages/Brand.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/Brand.tsx) | Page | Quản lý thông tin thương hiệu, xem lịch sử phiên bản hồ sơ thương hiệu và kích hoạt phiên bản. | Nguyễn Hữu Nghĩa |
| [`src/pages/PromptDedup.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/PromptDedup.tsx) | Page | Trực quan hóa kết quả khử trùng lặp prompt (B04), phân bổ tỷ lệ 4 search intent và lịch sử chạy. | Nguyễn Hữu Nghĩa |
| [`src/pages/Visibility.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/pages/Visibility.tsx) | Page | Thống kê tỷ lệ hiển thị thương hiệu (AI Visibility), biểu đồ so sánh trước/sau khi tối ưu GEO. | Nguyễn Hữu Nghĩa |
| [`src/styles-*.css`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/styles-workspace.css) | Styling | Duy trì hệ thống visual utility Folio: nền xám nhạt, pale lavender, font Be Vietnam Pro, thin rules. | Đặng Bá Đông |

---

## 5. Cẩm nang Truy vết Lỗi Toàn trình (End-to-End Tracing Guide)

Khi xảy ra lỗi trong quá trình sử dụng hệ thống, hãy thực hiện quy trình truy vết 4 bước sau:

```text
[1. Frontend Toast/Banner] ──▶ [2. Network Tab & Payload] ──▶ [3. Backend Trace in SQLite] ──▶ [4. Source/Snapshot Log]
```

### Bước 1: Nhận diện Triệu chứng trên Giao diện (Frontend)
- **Thông báo Toast đỏ**: Lỗi do API trả về mã HTTP $4xx$ hoặc $5xx$.
- **Trạng thái bài viết chuyển `failed`**: Workflow gặp sự cố ở một trong các stage (`outline`, `writer`, `factcheck`, `editor`).
- **Nút Duyệt (Approve) bị vô hiệu hóa**: Server Approval Gate chưa thỏa mãn (do điểm Editor $< 80$, còn claim số liệu chưa xác minh, hoặc tài khoản đăng nhập không có vai trò `reviewer`).

### Bước 2: Kiểm tra Network Inspector trên Trình duyệt
- Mở F12 $\rightarrow$ Tab **Network**.
- Tìm request màu đỏ (ví dụ: `POST /api/articles/:id/run` hoặc `POST /api/articles/:id/approve`).
- Xem tab **Response**:
  - `{"error": "forbidden", "message": "Chỉ reviewer mới có quyền duyệt bài."}` $\rightarrow$ Kiểm tra vai trò cookie phiên làm việc (`GET /api/me`).
  - `{"error": "approval_gate_failed", "reasons": [...]}` $\rightarrow$ Đọc danh sách `reasons` để biết điều kiện gác cổng nào chưa đạt.
  - `{"error": "token_limit", "message": "AI đã hết giới hạn token..."}` $\rightarrow$ Model LLM bị ngắt do `finish_reason=length`.

### Bước 3: Tra cứu Vết thực thi trong Cơ sở dữ liệu SQLite
- Mở file `.local/workspace.sqlite3`:
  ```bash
  sqlite3 .local/workspace.sqlite3
  ```
- Xem trường `data` trong bảng `articles`:
  ```sql
  SELECT json_extract(data, '$.status'), json_extract(data, '$.trace') 
  FROM articles WHERE id = 'YOUR_ARTICLE_ID';
  ```
- Kiểm tra bảng `n5_audit` xem ai đã thực hiện thao tác nhạy cảm:
  ```sql
  SELECT seq, at, json_extract(data, '$.actor'), json_extract(data, '$.action') 
  FROM n5_audit ORDER BY seq DESC LIMIT 10;
  ```

### Bước 4: Kiểm tra Snapshot Nguồn Cào
- Nếu Fact-checker báo không tìm thấy bằng chứng hoặc trích dẫn bị lỗi, kiểm tra bảng `source_snapshots`:
  ```sql
  SELECT id, source_id, version, content_hash 
  FROM source_snapshots WHERE source_id = 'YOUR_SOURCE_ID';
  ```
- Kiểm tra bảng `source_fetch_log` để xem lỗi kết nối mạng ngoại vi (Tavily/Allowlist fetch):
  ```sql
  SELECT id, domain, outcome, at FROM source_fetch_log ORDER BY id DESC LIMIT 10;
  ```
