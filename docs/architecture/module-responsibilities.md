# Trách nhiệm Module & Hướng dẫn Truy vết (Module Responsibilities & Debugging Guide)

Tài liệu này quy định chi tiết trách nhiệm đơn nhất (Single Responsibility Principle) của từng thư mục và tập tin trong hệ thống **Folio GEO Content Studio (SE373)**, làm rõ các module phục vụ đa nghiệp vụ và cung cấp cẩm nang truy vết lỗi từ giao diện đến cơ sở dữ liệu.

---

## 1. Phân loại Module theo Tầng Kiến trúc

```text
┌────────────────────────────────────────────────────────────────────────┐
│ 1. PRESENTATION LAYER (src/)                                           │
│    - Pages: src/pages/*.tsx                                            │
│    - Business Features: src/features/*/*.tsx                           │
│    - Shared UI & Shell: src/components/, src/App.tsx                   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 2. API ADAPTER LAYER (backend/api/, backend/app.py)                    │
│    - Dispatcher: backend/app.py                                        │
│    - Resource APIs: backend/api/*.py, backend/n5_api.py                │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 3. APPLICATION ORCHESTRATION (backend/agent/)                          │
│    - Multi-stage Workflow: backend/agent/workflow.py                   │
│    - Section Batching: backend/agent/writer.py                         │
│    - Live Evaluation: backend/n4_live.py                               │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 4. DOMAIN CORE LOGIC (Nghiệp vụ chuyên biệt)                           │
│    - Brand: backend/brand_brief.py, brief_analysis.py, prompt_*.py     │
│    - Research & Retrieval: backend/research.py, backend/retrieval/     │
│    - Fact-checking: backend/agent/fact_checker.py, evidence_policy.py  │
│    - SEO-GEO Editor: backend/agent/editor.py, validators.py            │
│    - Schema & Publishing: backend/n5_schema.py, backend/n5_wordpress.py│
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ 5. SHARED INFRASTRUCTURE & CONTRACTS                                   │
│    - SQLite Store: backend/storage/workspace.py                        │
│    - Auth & RBAC: backend/auth.py                                      │
│    - LLM Client & Config: backend/provider.py, backend/llm/            │
│    - Contracts: backend/contracts/, contracts/                         │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Các Module Phục vụ Đa Nghiệp vụ (Cross-Cutting & Multi-Purpose Modules)

Một số module trong hệ thống không thuộc về một Use Case duy nhất mà đóng vai trò là nền tảng dùng chung cho nhiều nghiệp vụ:

| Module | Tầng | Các Use Case phục vụ | Vai trò cụ thể |
|---|---|---|---|
| [`backend/retrieval/`](../../backend/retrieval/) | Domain Logic | **UC-02, UC-03, UC-04** | Cung cấp thuật toán tìm kiếm lai BM25 + Vector Cosine. UC-02 dùng để chỉ mục tài liệu nguồn; UC-03 dùng để trích xuất ngữ cảnh liên quan cho dàn ý; UC-04 dùng để truy hồi các đoạn trích (evidence chunks) nhằm đối soát claim. |
| [`backend/agent/content.py`](../../backend/agent/content.py) | Transitional Hotspot | **UC-03, UC-04, UC-10** | Hàm `touch()` và `content_hash()` phục vụ quản lý phiên bản bài viết (UC-03); hàm `units()` và `claim()` phục vụ bóc tách câu (UC-04); hàm `can_approve()` gác cổng duyệt bài (UC-10). *Cần tách nhỏ trong P1/P2*. |
| [`backend/storage/workspace.py`](../../backend/storage/workspace.py) | Infrastructure | **UC-01 đến UC-10** | Quản lý kết nối cơ sở dữ liệu SQLite duy nhất, lưu trữ bảng `articles`, `sources`, `workspace_meta`, thực thi khóa giao dịch nguyên tử `atomic_change()`. |
| [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py) | Contracts | **UC-01, UC-07** | Định nghĩa cấu trúc dữ liệu cho hồ sơ thương hiệu (`BrandProfile`), tập prompt mục tiêu (`PromptSet`) của UC-01 và chỉ số đo lường hiển thị (`MeasurementResult`) của UC-07. |

---

## 3. Bảng Phân Định Trách nhiệm Chi tiết Từng Module Backend

### 3.1. Tầng API Adapter (`backend/app.py`, `backend/api/`)

| File / Module | Tầng kiến trúc | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc |
|---|---|---|---|
| [`backend/app.py`](../../backend/app.py) | API Adapter / Shell | Điểm tiếp nhận HTTP requests, kiểm tra hostname/origin, giới hạn body 64 KiB, điều hướng request sang các router module. | `backend/api/*`, [`backend/auth.py`](../../backend/auth.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/api/articles.py`](../../backend/api/articles.py) | API Adapter | Xử lý CRUD cho tài nguyên bài viết (`/api/articles/*`), kích hoạt workflow, kiểm tra quyền hạn trước khi gọi Server Gate `can_approve()`. | [`backend/agent/workflow.py`](../../backend/agent/workflow.py), [`backend/agent/content.py`](../../backend/agent/content.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/api/sources.py`](../../backend/api/sources.py) | API Adapter | Xử lý API quản lý nguồn (`/api/sources/*`, `/api/research/*`), tìm kiếm Tavily và tải trang web. | [`backend/research.py`](../../backend/research.py), [`backend/research_fetch.py`](../../backend/research_fetch.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/api/workspace.py`](../../backend/api/workspace.py) | API Adapter | Cung cấp thông tin phiên làm việc, trạng thái kết nối LLM/Search, và cấu hình chung. | [`backend/storage/workspace.py`](../../backend/storage/workspace.py), [`backend/auth.py`](../../backend/auth.py) |
| [`backend/api/brand_profiles.py`](../../backend/api/brand_profiles.py) | API Adapter | Quản lý phiên bản thương hiệu (`/api/brand-profiles/*`), phân tích brief và kích hoạt cấu hình active. | [`backend/brand_brief.py`](../../backend/brand_brief.py), [`backend/brief_analysis.py`](../../backend/brief_analysis.py), [`backend/n5_repository.py`](../../backend/n5_repository.py) |
| [`backend/api/b04_prompt_dedup.py`](../../backend/api/b04_prompt_dedup.py) | API Adapter | Nhận tập prompt thô, kích hoạt tác vụ lọc trùng B04 và trả về phân cụm tương đồng. | [`backend/semantic_dedup.py`](../../backend/semantic_dedup.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/api/measurements.py`](../../backend/api/measurements.py) | API Adapter / Domain | Thực hiện tính toán chỉ số xuất hiện thương hiệu (mention rate) và lưu kết quả đo lường. | [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/n5_api.py`](../../backend/n5_api.py) | API Adapter | Điều phối các điểm cuối N5: Schema JSON-LD, Publication Jobs và Audit Logs. | [`backend/n5_schema.py`](../../backend/n5_schema.py), [`backend/n5_wordpress.py`](../../backend/n5_wordpress.py), [`backend/n5_repository.py`](../../backend/n5_repository.py) |

---

### 3.2. Tầng Điều phối Ứng dụng & Agent (`backend/agent/`)

| File / Module | Tầng kiến trúc | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc |
|---|---|---|---|
| [`backend/agent/workflow.py`](../../backend/agent/workflow.py) | Application Orchestration | Quản lý máy trạng thái đa chặng (`outline` $\rightarrow$ `writer` $\rightarrow$ `factcheck` $\rightarrow$ `editor`), ghi nhận `trace` và xử lý retry khi validation thất bại. | [`backend/agent/writer.py`](../../backend/agent/writer.py), [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py), [`backend/agent/editor.py`](../../backend/agent/editor.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/agent/writer.py`](../../backend/agent/writer.py) | Application Orchestration | Tạo dàn ý `OutlinePlan` và sinh bản thảo bài viết. **Đặc biệt**: Chịu trách nhiệm thực thi Chunked Section Batching (2 sections/batch) để tránh tràn token output và timeout. | [`backend/agent/writer_contracts.py`](../../backend/agent/writer_contracts.py), [`backend/agent/validators.py`](../../backend/agent/validators.py), [`backend/provider.py`](../../backend/provider.py) |
| [`backend/agent/context_compactor.py`](../../backend/agent/context_compactor.py) | Application Orchestration | Tóm lược và nén lịch sử các vòng gọi LLM trước đó, giữ cho prompt luôn nằm trong context window cho phép. | [`backend/provider.py`](../../backend/provider.py) |
| [`backend/n4_live.py`](../../backend/n4_live.py) | Application / CLI Runner | Kịch bản chạy live workflow N4 độc lập từ terminal, hỗ trợ cờ `--probe`, `--max-calls`, `--revisions` để kiểm định model thực tế. | [`backend/agent/workflow.py`](../../backend/agent/workflow.py), [`backend/llm/client.py`](../../backend/llm/client.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |

---

### 3.3. Tầng Logic Nghiệp vụ Cốt lõi (Domain Core Logic)

| File / Module | Tầng kiến trúc | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc |
|---|---|---|---|
| [`backend/brand_brief.py`](../../backend/brand_brief.py) | Domain: Brand | Trích xuất các thuộc tính thương hiệu (name, industry, core values, tone) từ văn bản brief. | [`backend/provider.py`](../../backend/provider.py), [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py) |
| [`backend/brief_analysis.py`](../../backend/brief_analysis.py) | Domain: Brand | Đánh giá độ hoàn thiện của brief thương hiệu và tạo danh sách câu hỏi làm rõ. | [`backend/provider.py`](../../backend/provider.py) |
| [`backend/prompt_generation.py`](../../backend/prompt_generation.py) | Domain: Brand | Sinh 30+ câu hỏi tìm kiếm người dùng phân bổ đều theo 4 intent tìm kiếm. | [`backend/provider.py`](../../backend/provider.py), [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py) |
| [`backend/semantic_dedup.py`](../../backend/semantic_dedup.py) | Domain: Brand | Tính toán ma trận cosine similarity giữa các vector embeddings để loại bỏ prompt trùng lặp ($\ge 0.90$). | [`backend/llm/client.py`](../../backend/llm/client.py) (Embeddings), `numpy` |
| [`backend/research.py`](../../backend/research.py) | Domain: Retrieval | Điều phối tìm kiếm web Tavily và quản lý thông tin metadata của kho nguồn. | [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/research_fetch.py`](../../backend/research_fetch.py) | Domain: Retrieval | Tải trang an toàn theo domain allowlist, bóc tách cấu trúc HTML và trích xuất đoạn trích. | `urllib`, `html.parser` |
| [`backend/retrieval/service.py`](../../backend/retrieval/service.py) | Domain: Retrieval | Dịch vụ truy hồi lai (Hybrid Retrieval) kết hợp điểm số BM25 và Vector Cosine bằng Reciprocal Rank Fusion (RRF). | [`backend/retrieval/bm25.py`](../../backend/retrieval/bm25.py), [`backend/retrieval/vector_store.py`](../../backend/retrieval/vector_store.py) |
| [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py) | Domain: Verification | Thẩm định các khẳng định thực tế đối chiếu với bằng chứng nguồn tin, đưa ra phán quyết `supported`/`contradicted`. | [`backend/agent/claim_extraction.py`](../../backend/agent/claim_extraction.py), [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py), [`backend/provider.py`](../../backend/provider.py) |
| [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py) | Domain: Verification | Thực thi chính sách gác cổng bằng chứng theo Trust Tier (Số liệu định lượng cần $\ge 1$ Tier A hoặc $\ge 2$ Tier B). | Không phụ thuộc module ngoài |
| [`backend/agent/editor.py`](../../backend/agent/editor.py) | Domain: Editorial | Đánh giá bản thảo theo rubric v2.0 (15+ tiêu chí SEO-GEO), sinh bảng điểm và danh sách đề xuất sửa đổi. | [`backend/agent/validators.py`](../../backend/agent/validators.py), [`backend/provider.py`](../../backend/provider.py) |
| [`backend/agent/validators.py`](../../backend/agent/validators.py) | Domain: Editorial | Bộ kiểm tra tất định: độ dài bài viết, chống đạo văn bằng thuật toán n-gram overlap, kiểm tra cấu trúc FAQ và Answer-First. | Python Standard Library |
| [`backend/n5_schema.py`](../../backend/n5_schema.py) | Domain: Publishing | Phát sinh mã Schema Markup JSON-LD chuẩn Schema.org (`Article`, `FAQPage`, `HowTo`) và xác thực cú pháp. | `json`, [`backend/storage/workspace.py`](../../backend/storage/workspace.py) |
| [`backend/n5_wordpress.py`](../../backend/n5_wordpress.py) | Domain: Publishing | Adapter kết nối WordPress.com REST API, quản lý khóa lease tránh race condition và kiểm tra allowlist site. | `urllib`, [`backend/n5_repository.py`](../../backend/n5_repository.py) |

---

### 3.4. Tầng Hạ tầng Dùng chung & Lưu trữ (Infrastructure & Storage)

| File / Module | Tầng kiến trúc | Trách nhiệm duy nhất (Single Responsibility) | Thành phần phụ thuộc |
|---|---|---|---|
| [`backend/storage/workspace.py`](../../backend/storage/workspace.py) | Shared Infrastructure | Quản lý kết nối SQLite `Store`, giao dịch nguyên tử `atomic_change()`, snapshot bộ nhớ và đồng bộ xuống đĩa. | `sqlite3`, [`backend/n5_repository.py`](../../backend/n5_repository.py), [`backend/source_repository.py`](../../backend/source_repository.py) |
| [`backend/auth.py`](../../backend/auth.py) | Shared Infrastructure | Quản lý phiên cookie HttpOnly, mã hóa mật khẩu, kiểm soát phân quyền RBAC (`writer`, `reviewer`, `admin`). | `hashlib`, `hmac`, `secrets` |
| [`backend/provider.py`](../../backend/provider.py) | Shared Infrastructure | Facade ổn định cho các agent gọi LLM; kiểm tra định dạng JSON output; bọc ngoại lệ `ProviderError`. | [`backend/llm/client.py`](../../backend/llm/client.py) |
| [`backend/llm/client.py`](../../backend/llm/client.py) | Shared Infrastructure | Client HTTP tương tác với các LLM provider (UIT Gemma/Qwen, Upstage Solar), quản lý retry, timeout và headers. | [`backend/llm/config.py`](../../backend/llm/config.py), `urllib.request` |
| [`backend/llm/config.py`](../../backend/llm/config.py) | Shared Infrastructure | Quản lý cấu hình model, giới hạn token (`max_output_tokens`), ngân sách token và ánh xạ URL endpoint. | Python Standard Library |

---

## 4. Bảng Phân Định Trách nhiệm Frontend (`src/`)

| Thư mục / File | Phân loại | Trách nhiệm hiển thị & Nghiệp vụ UI |
|---|---|---|
| [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx) | Page | Danh sách bài viết, thanh lọc trạng thái hàng đợi duyệt bài (`draft`, `review`, `published`), phím tắt chuyển bài nhanh. |
| [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx) | Page | Chi tiết toàn diện bài viết: xem bản thảo, tab đối soát Fact-check, bảng điểm Editor Review, tab Schema JSON-LD và panel xuất bản WordPress. |
| [`src/pages/Knowledge.tsx`](../../src/pages/Knowledge.tsx) | Page | Quản lý kho nguồn tin: tìm kiếm Tavily, tải URL, xem danh sách tên miền tin cậy và Trust Tier. |
| [`src/pages/Brand.tsx`](../../src/pages/Brand.tsx) | Page | Quản lý thông tin thương hiệu, xem lịch sử phiên bản hồ sơ thương hiệu và kích hoạt phiên bản. |
| [`src/pages/Visibility.tsx`](../../src/pages/Visibility.tsx) | Page | Bảng thống kê tỷ lệ hiển thị thương hiệu (AI Visibility), biểu đồ so sánh trước/sau khi tối ưu GEO. |
| [`src/pages/PromptDedup.tsx`](../../src/pages/PromptDedup.tsx) | Page | Công cụ trực quan hóa kết quả khử trùng lặp prompt (B04) và phân bổ tỷ lệ 4 search intent. |
| [`src/features/articles/ArticleDocument.tsx`](../../src/features/articles/ArticleDocument.tsx) | Feature UI | Hiển thị bài viết dạng tài liệu chuẩn GEO, highlight các nhãn trích dẫn nguồn (citations) có thể tương tác. |
| [`src/EvidenceInspector.tsx`](../../src/EvidenceInspector.tsx) | Shared UI | Bảng thanh tra bằng chứng: đối chiếu câu trong bài với đoạn trích snapshot gốc từ nguồn tin. |
| [`src/types.ts`](../../src/types.ts) | Contracts | Thống nhất toàn bộ TypeScript interfaces trao đổi giữa Frontend và Backend API. |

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
Sử dụng script Python hoặc `sqlite3` để tra cứu trực tiếp bảng `articles`:
```bash
.venv/bin/python -c "
import sqlite3, json
con = sqlite3.connect('.local/workspace.db')
cur = con.cursor()
cur.execute('SELECT data FROM articles WHERE id = ?', ('YOUR_ARTICLE_ID',))
row = cur.fetchone()
if row:
    data = json.loads(row[0])
    print('Trạng thái:', data.get('status'))
    print('Lịch sử trace:', json.dumps(data.get('trace', []), indent=2))
    print('Vết Writer:', json.dumps(data.get('writerTrace', []), indent=2))
    print('Lý do lỗi:', data.get('error'))
"
```
- **Trường `trace`**: Ghi nhận thời gian bắt đầu, kết thúc, số token tiêu thụ (`inputTokens`, `outputTokens`, `latencyMs`) của từng chặng.
- **Trường `writerTrace`**: Ghi nhận chi tiết từng lần thử (attempt), prompt gửi đi, phản hồi thô nhận về từ LLM và lý do thất bại.
- **Trường `verification`**: Xem danh sách claims và lý do `unverifiable` hoặc `contradicted`.

### Bước 4: Kiểm tra Nhật ký Nguồn và Công việc N5
- **Nếu lỗi thu thập nguồn tin (UC-02)**: Tra cứu bảng `source_fetch_log` để xem mã HTTP và bước lỗi:
  ```sql
  SELECT source_id, url, status, failure_stage, http_status, error_message FROM source_fetch_log ORDER BY created_at DESC LIMIT 5;
  ```
- **Nếu lỗi xuất bản WordPress (UC-10)**: Tra cứu bảng `n5_publication_jobs` và `n5_audit_log`:
  ```sql
  SELECT id, article_id, state, lease_token, error_detail FROM n5_publication_jobs ORDER BY created_at DESC LIMIT 5;
  ```
