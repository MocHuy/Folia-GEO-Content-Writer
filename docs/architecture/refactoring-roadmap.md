# Lộ trình Tái cấu trúc Toàn diện Codebase & Kế hoạch Chuyển đổi PostgreSQL (Roadmap 6 Đợt Thống Nhất)

Tài liệu này xác định lộ trình tái cấu trúc toàn diện kiến trúc phần mềm của dự án **Folio GEO Content Studio (SE373)**. Mục tiêu cốt lõi là thiết lập một codebase có tính module hóa cao, ranh giới trách nhiệm rõ ràng, dễ bảo trì, sẵn sàng cho môi trường Production, và đặc biệt là **hỗ trợ 5 thành viên phát triển các Use Case nghiệp vụ song song mà hạn chế tối đa xung đột mã nguồn (Git conflicts)**.

---

## 1. Phân Tách Rạch Ròi Ba Tuyến Công Việc (Three Independent Tracks)

Để tránh nhầm lẫn giữa việc cải tiến kiến trúc mã nguồn với việc hoàn thiện tính năng và chuẩn bị bảo vệ đề tài, dự án phân định rạch ròi 3 tuyến công việc độc lập:

```mermaid
flowchart TD
    subgraph TrackA["Track A: Repository Architecture Refactoring (6 Đợt Kỹ thuật)"]
        D1["Đợt 1: Docs & Cleanup (Xong)"] --> D2["Đợt 2: Backend Foundation & Shared"]
        D2 --> D3["Đợt 3: API Routing & Composition"]
        D3 --> D4["Đợt 4: Domain Modularization"]
        D4 --> D5["Đợt 5: Storage & PostgreSQL"]
        D5 --> D6["Đợt 6: Frontend Modularization (Sau Track B)"]
    end

    subgraph TrackB["Track B: Core Use Case Development (Nghiệp vụ Tác tử)"]
        UC_Core["8 Use Case Cốt lõi (01, 02, 03, 04, 05, 06, 07, 10)"]
        UC_Ext["3 Use Case Mở rộng (08, 09, 11)"]
        FE_Orch["Tech Lead trực tiếp điều phối App.tsx, Routing & State"]
        UC_Core --> FE_Orch
        UC_Ext --> FE_Orch
    end

    subgraph TrackC["Track C: Evaluation & Defense (Thực nghiệm & Bảo vệ)"]
        Eval_Sets["Bộ dữ liệu Eval: 40 Prompts, 40 Claims, 20 RAG, 10 Editor"]
        Eval_Bench["Đo lường AI Visibility & Recall/Precision Fact-check"]
        Demo_Prep["5 Kịch bản Demo Cá nhân & Slide Báo cáo Cuối kỳ"]
        Eval_Sets --> Eval_Bench --> Demo_Prep
    end

    TrackA -.->|Cung cấp nền tảng kiến trúc sạch| TrackB
    TrackB -.->|Sinh dữ liệu và log thực nghiệm| TrackC
```

1. **Track A — Repository Architecture Refactoring:** Gồm 6 đợt tái cấu trúc nền tảng kỹ thuật.
2. **Track B — Core Use Case Development:** Phát triển, kết nối và tinh chỉnh logic nghiệp vụ của 8 UC cốt lõi và 3 UC mở rộng. **Tech Lead tiếp tục trực tiếp phụ trách và điều phối các luồng nghiệp vụ chính trên Frontend (`App.tsx`, state, routing).**
3. **Track C — Evaluation & Defense:** Xây dựng các bộ dataset đánh giá, chạy benchmark định lượng (Accuracy, Precision, Recall, Visibility score), soạn kịch bản demo cho 5 thành viên và chuẩn bị báo cáo bảo vệ đồ án SE373.

---

## 2. Kết Quả Kiểm Toán Thực Tế Codebase (Baseline Audit)

### 2.1. Kiểm toán Database: Giải quyết Dứt điểm Điểm Bất nhất
- **Hiện trạng thực tế:**
  - **Workspace Database (`.local/workspace.sqlite3`):** Chứa chính xác **16 bảng người dùng** + **1 bảng hệ thống `sqlite_sequence`** (tổng 17 bảng vật lý), **12 Triggers bất biến** (2 triggers cấm sửa/xóa trên mỗi bảng trong 6 bảng audit/snapshot/revision) và **7 explicit indexes**.
  - **Vector Database (`.local/retrieval_vectors.sqlite3`):** Chứa chính xác **1 bảng người dùng (`chunk_embeddings`)**, **0 Triggers** và **1 explicit index**.
  - **Tổng cộng:** **17 bảng người dùng thực tế** trên 2 tập tin SQLite riêng biệt.
- **Hiện trạng PostgreSQL:**
  - Thư viện `SQLAlchemy 2.x`, `psycopg 3`, `Alembic`, `pgvector`: **0% trong mã nguồn (Chưa cài đặt, chưa có model hay migration nào)**.
  - Hệ thống hiện tại đang chạy 100% trên SQLite cục bộ.

### 2.2. Kiểm toán Backend & Điểm nghẽn Kiến trúc
- **Gốc `backend/` quá phẳng và lộn xộn:** Hơn 16 file script thử nghiệm, debug và demo cũ (`brief_trial.py`, `prompt_trial.py`, `semantic_dedup_trial.py`, `provider_http_debug.py`,...) đang nằm trực tiếp ở gốc `backend/` làm phân tán sự chú ý.
- **Điểm nóng phụ thuộc vòng (Circular Dependency Hotspot):**
  - Đã phát hiện chu trình import: `backend.provider` $\leftrightarrow$ `backend.llm.client`. File `backend/llm/client.py` hiện phải dùng cơ chế lazy import trong phương thức để né crash.
- **Module đa trách nhiệm (`backend/agent/content.py`):**
  - Có tới **28 importers** trong toàn hệ thống. File này vừa chứa tiện ích xử lý chuỗi (`clean_text`), hàm băm mật mã (`content_hash`, `evidence_hash`), vừa chứa quy tắc **Server Approval Gate (`can_approve`)**, khiến tầng API, Storage và Workflow bị dính chặt vào nhau.
- **Monolithic Catch-all Dispatcher trong `backend/app.py`:**
  - Endpoint `@app.api_route("/api/{path:path}")` bắt toàn bộ request và dispatch thủ công bằng chuỗi trong `WorkspaceAPI.dispatch` ([`backend/api/workspace.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/api/workspace.py)), gây xung đột Git nghiêm trọng khi nhiều thành viên cùng bổ sung API.

### 2.3. Kiểm toán Frontend & Chiến lược Điều phối
- `src/App.tsx` (600+ dòng) đóng vai trò trung tâm điều phối trạng thái, routing và modal.
- `src/ArticleEditor.tsx`, `src/EvidenceInspector.tsx`, `src/SourceDetails.tsx` nằm rải rác ở gốc `src/`.
- **Nguyên tắc bất biến:** Tech Lead trực tiếp làm chủ Frontend luồng chính; **tuyệt đối không refactor giao diện lúc này** để không làm gián đoạn việc ghép nối 8 Use Case.

---

## 3. Lộ Trình Chi Tiết 6 Đợt Tái Cấu Trúc (Track A)

### Đợt 1 — Documentation & Repository Cleanup
* **Trạng thái:** ✅ **ĐÃ HOÀN THÀNH 100% (Commit `eca9433`)**.
* **Nội dung thực hiện:**
  - Xóa bỏ an toàn toàn bộ thư mục `legacy/node-backend/` (24 files không dùng).
  - Di chuyển và bảo toàn nguyên vẹn 3 file đề tài gốc sang `docs/TongQuanDoAn/`, xóa bỏ thư mục trùng lặp `doc/`.
  - Khởi tạo cấu trúc tài liệu chuẩn hóa 7 nhóm: `docs/project/`, `docs/platform/`, `docs/domains/`, `docs/phases/`, `docs/members/`, `docs/templates/`, `docs/README.md`.
  - Ban hành 4 tài liệu kiến trúc kỹ thuật ban đầu.

---

### Đợt 2 — Backend Foundation & Shared Modules (Low Risk)
* **Trạng thái:** ⏳ **Sẵn sàng triển khai**.
* **Mục tiêu:** Dọn sạch các file thử nghiệm ở gốc `backend/`, cô lập các module dùng chung và triệt tiêu chu trình import vòng.
* **Nhiệm vụ cụ thể:**
  1. **Dọn dẹp scripts thử nghiệm:** Di chuyển các file `brief_trial.py`, `prompt_trial.py`, `semantic_dedup_trial.py`, `trial_support.py`, `provider_http_debug.py`,... vào thư mục `backend/scripts/`. Tạo các facade shim tương thích ngược tại vị trí cũ để không làm gãy test.
  2. **Tách tiện ích băm và chuỗi:** Trích xuất `content_hash()`, `evidence_hash()` từ `backend/agent/content.py` sang `backend/shared/crypto_utils.py`. Trong `content.py`, re-export lại hàm cũ.
  3. **Cô lập Contracts của LLM:** Trích xuất `ProviderError`, `provider_request_schema` sang `backend/contracts/llm_contracts.py`. Triệt tiêu hoàn toàn chu trình phụ thuộc vòng giữa `backend/provider.py` và `backend/llm/client.py`, loại bỏ các lazy import.
* **Tiêu chuẩn nghiệm thu:**
  - Toàn bộ 896 tests giữ trạng thái xanh 100%.
  - `python scripts/python.mjs test` và `npm run eval` pass 100%.
  - Đóng gói đúng **1 commit duy nhất**: `refactor(backend): extract shared foundation modules and isolate contracts`.

---

### Đợt 3 — API Routing & Application Composition (Medium Risk)
* **Trạng thái:** ⏳ **Chờ Đợt 2 hoàn tất**.
* **Mục tiêu:** Loại bỏ hoàn toàn monolithic catch-all dispatcher `@app.api_route("/api/{path:path}")` trong `backend/app.py`, phân chia các endpoint thành các FastAPI `APIRouter` chuyên biệt theo từng Domain.
* **Nhiệm vụ cụ thể:**
  1. Xây dựng các router chuẩn FastAPI:
     - `backend/api/articles.py`: Các routes `/api/articles/*` (UC-03, UC-05, UC-10).
     - `backend/api/sources.py`: Các routes `/api/sources/*`, `/api/research/*` (UC-02, UC-04).
     - `backend/api/brand.py`: Các routes `/api/brand/*`, `/api/brand-profiles/*` (UC-01).
     - `backend/api/prompts.py`: Các routes `/api/b04/*` (UC-01, B04 Dedup).
     - `backend/api/publications.py`: Các routes `/api/n5/publications/*`, WordPress jobs (UC-06, UC-10).
     - `backend/api/visibility.py`: Các routes `/api/visibility/*` (UC-07).
  2. Thu gọn `backend/app.py` thành **Application Composition Root**: Chỉ làm nhiệm vụ khởi tạo Store, Auth, nạp Middleware bảo vệ, và gọi `app.include_router()`.
* **Ràng buộc nghiêm ngặt:**
  - **Giữ nguyên 100% URL path, HTTP method và định dạng JSON request/response.**
  - Tuyệt đối không làm gãy giao diện Frontend hay các contract test hiện hành.
* **Tiêu chuẩn nghiệm thu:**
  - 896 backend tests pass.
  - Frontend gọi API bình thường, không xuất hiện lỗi 404 hay 500.
  - Đóng gói đúng **1 commit duy nhất**: `refactor(api): modularize fastapi domain routers and remove monolithic dispatcher`.

---

### Đợt 4 — Domain Modularization & Dependency Boundaries (Medium-High Risk)
* **Trạng thái:** ⏳ **Chờ Đợt 3 hoàn tất**.
* **Mục tiêu:** Gom cụm mã nguồn nghiệp vụ vào đúng 5 Domain packages trong `backend/domains/`, thiết lập ranh giới trách nhiệm rõ ràng giữa Router, Business Service, Domain Logic và Contracts.
* **Nhiệm vụ cụ thể:**
  1. **Domain 01 (`backend/domains/brand/`):** Gom `brand_brief.py`, `brief_analysis.py`, `prompt_generation.py`, `prompt_refill.py`, `prompt_review.py`, `semantic_dedup.py`.
  2. **Domain 02 (`backend/domains/retrieval/`):** Gom `research.py`, `research_fetch.py`, `source_repository.py`, hợp nhất với thư mục `backend/retrieval/`.
  3. **Domain 03 (`backend/domains/writing/`):** Gom `agent/writer.py`, `agent/writer_contracts.py`, `agent/writing.py`.
  4. **Domain 04 (`backend/domains/editorial/`):** Gom `agent/editor.py`, `agent/validators.py`.
  5. **Domain 05 (`backend/domains/publishing/`):** Gom `n5_schema.py`, `n5_wordpress.py`, `n5_repository.py`.
  6. **Tách Server Approval Gate:** Di chuyển hàm `can_approve()` ra khỏi `backend/agent/content.py` để đưa về `backend/domains/publishing/approval_gate.py`.
  7. **Tạo Compatibility Facade Shims:** Tại các vị trí file cũ, tạo file shim re-export lại toàn bộ symbols để các caller chưa kịp cập nhật đường dẫn vẫn hoạt động trơn tru.
* **Tiêu chuẩn nghiệm thu:**
  - Quét `git grep` xác minh không có circular dependency giữa các domain.
  - 896 tests pass 100%.
  - Đóng gói đúng **1 commit duy nhất**: `refactor(architecture): structure core backend domains with facade shims`.

---

### Đợt 5 — Storage Architecture & PostgreSQL Migration (High Risk)
* **Trạng thái:** ⏳ **Chờ Đợt 4 hoàn tất**.
* **Mục tiêu:** Trừu tượng hóa Data Access Layer (DAL) và xây dựng bộ adapter song song hỗ trợ chuyển dịch lên PostgreSQL + SQLAlchemy 2.x + Alembic + pgvector cho môi trường Production.
* **Nhiệm vụ cụ thể (Theo 4 giai đoạn an toàn):**
  1. **Giai đoạn 1 (DAL Interface):** Định nghĩa `Repository Protocols` trong `backend/storage/interfaces/`. Đóng gói các hàm SQL thô trong `Store`, `SourceRepository`, `N5Repository`, `PromptDedupAPI`. Mặc định chạy SQLite adapter.
  2. **Giai đoạn 2 (Postgres Adapter & Alembic):**
     - Tạo `backend/storage/postgres/` chứa SQLAlchemy 2.x Models cho toàn bộ 17 bảng.
     - Cấu hình Alembic migrations.
     - Viết PL/pgSQL triggers thay thế 12 SQLite triggers bảo đảm tính bất biến.
     - Viết script ETL `scripts/migrate_sqlite_to_pg.py` chuyển đổi dữ liệu từ SQLite sang PostgreSQL (JSON string $\rightarrow$ JSONB, BLOB $\rightarrow$ pgvector).
  3. **Giai đoạn 3 (Dual-Run Matrix Test):** Cung cấp biến môi trường `DB_BACKEND=sqlite` hoặc `DB_BACKEND=postgres`. Chạy song song test suite xác minh tính tương thích 100%.
  4. **Giai đoạn 4 (Cutover Strategy):** Thiết lập PostgreSQL làm mặc định khi deploy production, duy trì SQLite làm phương án fail-safe rollback trong buổi demo.
* **Tiêu chuẩn nghiệm thu:**
  - Script ETL migrate thành công dữ liệu `.local/workspace.sqlite3` sang Postgres mà không mất mát bản ghi nào.
  - Test suite chạy pass trên cả 2 backend database.
  - Đóng gói commit: `feat(storage): implement postgresql adapter, alembic migrations and etl pipeline`.

---

### Đợt 6 — Frontend Modularization & System Stabilization (Medium Risk)
* **Trạng thái:** ⏳ **Chỉ triển khai sau khi Tech Lead hoàn thành các luồng nghiệp vụ Frontend cốt lõi của Track B**.
* **Mục tiêu:** Module hóa giao diện người dùng theo 5 Domain, chia nhỏ các Page khổng lồ, chuẩn hóa component dùng chung mà không làm thay đổi phong cách UI.
* **Nhiệm vụ cụ thể:**
  1. Tổ chức thư mục `src/features/` đồng bộ với 5 Domain backend:
     - `src/features/brand/`: Brief analysis, prompt generation, prompt dedup panel.
     - `src/features/knowledge/`: Research panel, evidence inspector, source details.
     - `src/features/writing/`: Article document, outline panel, citation fields.
     - `src/features/editorial/`: Editor review panel, quality rubric scorecards.
     - `src/features/publishing/`: WordPress connection modal, approval gate bar, schema validator.
  2. Đưa `src/ArticleEditor.tsx`, `src/EvidenceInspector.tsx`, `src/SourceDetails.tsx` vào đúng feature folders.
  3. Giữ nguyên toàn bộ visual design utility (Be Vietnam Pro, pale lavender, thin rules, compact controls).
* **Tiêu chuẩn nghiệm thu:**
  - `npm run build` hoàn thành với 0 lỗi TypeScript.
  - Giao diện người dùng responsive mượt mà, không gãy luồng tương tác nào.
  - Đóng gói đúng **1 commit duy nhất**: `refactor(frontend): modularize domain features and decouple workspace components`.

---

## 4. Ma Trận Phân Công 5 Thành Viên & Quy Tắc Quản Trị Module Dùng Chung

### 4.1. Ma trận Trách nhiệm Chính

| Thành viên | Domain phụ trách chính | Use Cases cốt lõi | Vai trò chuyên môn | Thư mục & Modules làm chủ (Ownership) |
|---|---|---|---|---|
| **Lai Mộc Huy** (`MocHuy`) | **Domain 05:** Publishing & Governance | **UC-06, UC-10, UC-11** | Technical Lead, Backend Architect & Frontend Orchestrator | `backend/domains/publishing/`, `backend/storage/`, `src/App.tsx`, `src/pages/Articles.tsx`, Frontend routing/state |
| **Nguyễn Hữu Nghĩa** (`huunghiac`) | **Domain 01:** Brand & Visibility | **UC-01, UC-07** | LLM Gateway Owner & Brand Strategist | `backend/domains/brand/`, `backend/llm/`, `src/pages/Brand.tsx`, `src/pages/PromptDedup.tsx`, `src/pages/Visibility.tsx` |
| **Trần Ánh Dương** (`elaine-tran-24`) | **Domain 02:** Knowledge & Verification | **UC-02, UC-04** | Hybrid Retrieval & Fact-Checker Owner | `backend/domains/retrieval/`, `backend/agent/fact_checker.py`, `backend/agent/claim_extraction.py`, `src/pages/Knowledge.tsx` |
| **Võ Thị Xuân Quỳnh** (`wuindapoet`) | **Domain 03:** Authoring & Refresh | **UC-03, UC-08** | Content Writer Agent Owner | `backend/domains/writing/`, `backend/agent/workflow.py`, `src/features/articles/` |
| **Đặng Bá Đông** (`donguit2006`) | **Domain 04:** Editorial & Lifecycle | **UC-05, UC-09** | Senior Editor Agent & UI Visual QA Coordinator | `backend/domains/editorial/`, `backend/agent/editor.py`, `src/styles-*.css`, `src/NotchedBottomBar.tsx` |

### 4.2. Quản trị Module Dùng Chung & Quy tắc Phối hợp Tránh Conflict

1. **Ranh giới Bất biến của Hợp đồng (Contract Boundary):**
   - Hợp đồng Frontend - Backend: `contracts/domain.ts` và `contracts/wordpress.ts`.
   - Hợp đồng Backend Agents: `backend/contracts/`.
   - **Quy tắc Two-Person Approval:** Bất kỳ thay đổi nào đối với schemas, kiểu dữ liệu hay API contracts dùng chung bắt buộc phải được ít nhất **2 thành viên** (trong đó có Owner của module phụ thuộc) thảo luận và chấp thuận.
2. **Quy định về Nhánh và Cam kết (Git Discipline):**
   - Tuyệt đối không commit trực tiếp vào `main`.
   - Tên nhánh: `feat/<domain>-<feature-name>` hoặc `fix/<domain>-<bug-name>`.
   - Mỗi đợt refactor kỹ thuật chỉ được thực hiện trên nhánh riêng và đóng gói thành 1 commit có kiểm thử toàn diện trước khi mở PR.
3. **Quy định về Frontend Luồng Chính:**
   - Trong quá trình phát triển Track B, các thành viên phát triển component mẫu bên trong thư mục domain của mình (ví dụ `src/features/brand-brief/demo.tsx`).
   - Tech Lead (`MocHuy`) chịu trách nhiệm tích hợp các component này vào luồng người dùng chính trong `App.tsx` để bảo đảm tính đồng nhất và kiểm soát toàn diện state machine.

---

## 5. Quy Trình Thực Thi Chuẩn Cho Từng Đợt Refactor (Standard Execution Protocol)

Để bảo đảm an toàn tuyệt đối cho hệ thống, mỗi đợt trong 6 đợt refactor tương lai bắt buộc tuân thủ quy trình 10 bước:

```text
[BƯỚC 1: Kiểm tra Git status sạch] 
       │
[BƯỚC 2: Khoanh vùng chính xác danh sách file được sửa]
       │
[BƯỚC 3: Kiểm tra phụ thuộc trước khi di chuyển module]
       │
[BƯỚC 4: Tạo Compatibility Shims tại vị trí cũ]
       │
[BƯỚC 5: Thực hiện refactor trong phạm vi đã duyệt]
       │
[BƯỚC 6: Chạy kiểm thử đơn vị của module]
       │
[BƯỚC 7: Chạy toàn bộ pytest (896 tests pass)]
       │
[BƯỚC 8: Chạy build Frontend (tsc -b && vite build)]
       │
[BƯỚC 9: Rà soát git diff, xác nhận không đổi business logic]
       │
[BƯỚC 10: Commit duy nhất theo format chuẩn và lập báo cáo]
```

> [!CAUTION]
> **5 Điều Cấm Kỵ Tuyệt Đối Trong Quá Trình Refactor:**
> 1. **KHÔNG đổi tên hoặc thay đổi định dạng API endpoints hiện có.**
> 2. **KHÔNG tự ý sửa đổi SQLite Schema khi chưa có kịch bản di chuyển tương ứng.**
> 3. **KHÔNG bypass Server Approval Gate (`can_approve`) trong bất kỳ tình huống nào.**
> 4. **KHÔNG phá vỡ cơ chế Chunked Section Batching của Writer Agent.**
> 5. **KHÔNG xóa các test case cũ để "làm xanh" pipeline.**
