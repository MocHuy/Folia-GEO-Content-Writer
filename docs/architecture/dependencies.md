# Mạng lưới Phụ thuộc Kiến trúc (Architectural Dependencies & Rules)

Tài liệu này chuẩn hóa mạng lưới phụ thuộc giữa các thành phần kiến trúc, luồng dữ liệu Use Case và quy tắc nhập khẩu (import rules) trong hệ thống **Folio GEO Content Studio (SE373)**.

---

## 1. Ba Chiều Phân tích Phụ thuộc (Three Dependency Dimensions)

Để đảm bảo tính chính xác kỹ thuật, quan hệ giữa các thành phần được phân tích qua 3 chiều độc lập:

### 1.1. Luồng Dữ liệu Nghiệp vụ Thời gian chạy (Runtime Data Flow)

Dữ liệu di chuyển có kiểm soát qua các chặng thẩm định chất lượng, tuân thủ nguyên tắc một chiều:

```mermaid
flowchart TD
    subgraph Discovery_Planning["1. Khám phá & Lập kế hoạch"]
        UC01["UC-01: Phân tích thương hiệu và sinh tập prompt (N2)<br/>(B01-B04: Profile, Clarify, Prompts, Dedup)"]
        UC09["UC-09: Lịch nội dung và bộ nhớ dài hạn (N4/N5)<br/>(Hàng đợi bài viết & Nén ngữ cảnh)"]
    end

    subgraph Research_Corpus["2. Nghiên cứu & Dữ liệu nguồn"]
        UC02["UC-02: Nghiên cứu nguồn và kho tri thức (N3)<br/>(R01-R04: Tavily, Allowlist Fetch, Snapshots, BM25+Vector)"]
    end

    subgraph Generation_Writing["3. Khởi tạo dàn ý & Viết bài GEO"]
        UC03["UC-03: Dàn ý và viết bài GEO (N4)<br/>(W01-W04: OutlinePlan, Batching, Answer-first, Anti-plagiarism)"]
    end

    subgraph Verification_Quality["4. Thẩm định & Kiểm soát chất lượng"]
        UC04["UC-04: Fact-checker (N3)<br/>(R05-R07: Claim extraction, Trust Tiers A/B, Evidence Policy)"]
        UC05["UC-05: Editor SEO-GEO (N4)<br/>(W05-W07: Checklist 15+ tiêu chí, Score >= 80, Compliance)"]
    end

    subgraph Packaging_Distribution["5. Đóng gói & Xuất bản"]
        UC06["UC-06: Schema markup JSON-LD (N5)<br/>(P01-P03: JSON-LD Article, FAQPage, HowTo)"]
        UC10["UC-10: Duyệt và xuất bản WordPress (N1+N5)<br/>(Server Gate, OAuth2, Lease Lock, Remote Sync)"]
    end

    subgraph Measurement_Maintenance["6. Đo lường & Vòng đời"]
        UC07["UC-07: Đo AI visibility (N2)<br/>(B05-B07: Brand mention rate, Trích dẫn trước/sau)"]
        UC08["UC-08: Làm mới bài cũ (N4/N5)<br/>(Optimistic locking contentVersion, Recheck audit)"]
        UC11["UC-11: MCP server (Kế hoạch tương lai)<br/>(Giao thức JSON-RPC chuẩn bị cho tích hợp mở rộng)"]
    end

    %% Dependencies
    UC01 -->|Brand Context & Prompts| UC03
    UC01 -->|Target Prompts| UC07
    UC09 -.->|Queue Scheduling| UC03
    UC02 -->|Evidence Chunks & Snapshots| UC03
    UC02 -->|Immutable Snapshots| UC04
    UC03 -->|Draft Sections & Citations| UC04
    UC03 -->|Structured Article| UC05
    UC04 -->|Claim Verification Report| UC05
    UC03 -->|Headline & FAQ Content| UC06
    UC01 -->|Publisher & Author Meta| UC06
    UC03 -->|Content for Measurement| UC07
    UC03 -->|Version Snapshots| UC08
    UC04 -->|Recheck Pipeline| UC08
    UC03 -->|Draft Content| UC10
    UC04 -->|Verification Gate: 0 unverified claims| UC10
    UC05 -->|Editor Gate: Score >= 80 & Compliance| UC10
    UC06 -->|Schema Profile| UC10
```

---

### 1.2. Mạng lưới Import Mã nguồn Python Thực tế (Python Module Import Dependencies)

Khác với luồng dữ liệu nghiệp vụ, chiều import trong mã nguồn thể hiện mức độ kết dính (coupling) giữa các module:

```mermaid
flowchart TD
    subgraph Presentation_FE["Frontend (React 19)"]
        Pages["src/pages/"]
        Features["src/features/"]
        TypesTS["src/types.ts"]
    end

    subgraph API_Adapters["API Controllers & Shell"]
        AppPy["backend/app.py"]
        ArticleAPI["backend/api/articles.py"]
        SourcesAPI["backend/api/sources.py"]
        N5API["backend/api/publishing.py"]
    end

    subgraph Application_Orch["Orchestration Layer"]
        Workflow["backend/agent/workflow.py"]
        Writer["backend/agent/writer.py"]
        Live["backend/tools/trials/n4_live.py"]
    end

    subgraph Domain_Core["Domain Logic Layer"]
        RetrievalService["backend/domains/knowledge/retrieval/service.py"]
        FactChecker["backend/agent/fact_checker.py"]
        Editor["backend/domains/editorial/editor.py"]
        N5Schema["backend/domains/publishing/schema.py"]
        N5WP["backend/integrations/wordpress/posts.py"]
        BrandLogic["backend/domains/brand/brand_brief.py & prompt_*.py"]
    end

    subgraph Shared_Hotspots["Coupling Hotspots"]
        ContentPy["backend/agent/content.py (clean, content_hash, can_approve) - 28 Importers"]
    end

    subgraph Infra_Storage["Infrastructure Layer"]
        Store["backend/storage/workspace.py"]
        N5Repo["backend/storage/publication_repository.py"]
        SourceRepo["backend/domains/knowledge/source_repository.py"]
        LLMClient["backend/llm/client.py"]
        Provider["backend/llm/provider.py"]
        Auth["backend/security/auth.py"]
    end

    subgraph Shared_Contracts["Contracts Layer"]
        RootContracts["backend/assets/contracts/*.schema.json"]
        PyContracts["backend/contracts/*.py"]
    end

    Pages & Features -->|Import Types| TypesTS
    Pages & Features -.->|HTTP Fetch| AppPy

    AppPy --> ArticleAPI & SourcesAPI & N5API & Auth & Store
    ArticleAPI --> Workflow & ContentPy & Store
    SourcesAPI --> RetrievalService & Store
    N5API --> N5Schema & N5WP & N5Repo

    Workflow --> Writer & FactChecker & Editor & ContentPy & Store
    Writer --> Provider & PyContracts

    FactChecker --> RetrievalService & Provider & PyContracts
    Editor --> Provider & PyContracts
    N5Schema --> Store & PyContracts
    N5WP --> N5Repo

    ContentPy -.->|Imported by API, Workflow, Store| Store
    Store --> N5Repo & SourceRepo
    N5Repo & SourceRepo -.->|Takes Store in __init__| Store
    Provider --> LLMClient
    LLMClient -.->|Lazy import validator| Provider
    PyContracts --> RootContracts
```

---

## 2. Kết Quả Kiểm Toán Thực Tế Điểm Nóng Kết Dính (Coupling Hotspots)

Số liệu dưới đây là ảnh chụp lần kiểm toán 87 module trước khi sắp xếp lại backend; tên module được cập nhật theo vị trí mới, số importer chưa được đo lại.

### 2.1. Top 5 Module Có Số Lượng Importer Lớn Nhất
1. **`backend.agent.content` (28 importers):** Là điểm nghẽn nghiêm trọng nhất. File này vừa chứa tiện ích chuỗi (`clean_text`), hàm băm mật mã (`content_hash`, `evidence_hash`), vừa chứa quy tắc **Server Approval Gate (`can_approve()`)**. Cả tầng API, Workflow và Storage đều phải import file này.
2. **`backend.agent.retrieval` (27 importers):** Chứa các hằng số chính sách (`POLICY`), digest nguồn tin và trích xuất chunk.
3. **`backend.llm.provider` (trước đây 25 importers):** Hiện chỉ lắp ghép client theo cấu hình. Nơi sử dụng import lỗi và validation trực tiếp từ `backend.contracts.llm_contracts`, import client từ `backend.llm.client`.
4. **`backend.api.errors` (15 importers):** Lớp lỗi `ApiError` dùng chung cho toàn bộ API và Repository.
5. **`backend.contracts.brand_visibility` (10 importers):** Hợp đồng dữ liệu hồ sơ thương hiệu.

### 2.2. Chu Trình Import Đã Xử Lý

Lỗi và validation của LLM nằm trong `backend/contracts/llm_contracts.py`. `backend/llm/client.py` sử dụng contract này; `backend/llm/provider.py` chỉ tạo client và cấu hình fallback. Các nơi gọi không đi qua provider để lấy các tên được export gián tiếp.

`backend/storage/__init__.py` và `backend/domains/publishing/__init__.py` không nạp sẵn các service. Import adapter hoặc service từ module định nghĩa để tránh vòng khởi tạo giữa fixture, workflow, hợp đồng xuất bản và storage.

---

## 3. Quy Tắc Phân Tầng Kiến Trúc (Layered Architecture Rules)

Dự án áp dụng mô hình 5 tầng phân lập rõ ràng (Separation of Concerns). Chiều phụ thuộc bắt buộc đi từ **ngoài vào trong (Top-Down)**:

```text
┌────────────────────────────────────────────────────────┐
│  Tầng 1: Presentation (src/)                           │
│  - React 19 UI, Pages, Feature Components, State Hooks │
└───────────────────────────┬────────────────────────────┘
                            │ HTTP JSON Requests (Cookie HttpOnly)
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 2: API Adapter & Routers (backend/api/)          │
│  - Request parsing, Origin Whitelist, Cookie RBAC auth │
└───────────────────────────┬────────────────────────────┘
                            │ Domain DTOs / Method Calls
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 3: Application Orchestration (backend/agent/)    │
│  - Workflow loop, Multi-step retry, Chunked Batching   │
└───────────────────────────┬────────────────────────────┘
                            │ In-memory Business Objects
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 4: Domain Core Logic (backend/domains/)          │
│  - Retrieval, Fact-checking, Plagiarism, Schema, CMS   │
└───────────────────────────┬────────────────────────────┘
                            │ DAL Protocol Calls
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 5: Data Access & Infrastructure (storage, llm)   │
│  - SQLite Store, PostgreSQL Adapter, UIT/Upstage LLM   │
└────────────────────────────────────────────────────────┘
```

### Chi tiết các tầng và ranh giới import:

| Tầng kiến trúc | Thư mục / File chính | Trách nhiệm chính | Được phép import | CẤM import |
|---|---|---|---|---|
| **1. Presentation** | `src/pages/`, `src/features/`, `src/App.tsx` | Hiển thị giao diện người dùng, xử lý tương tác UX, quản lý state client | `src/types.ts`, CSS modules, React runtime | Bất kỳ file Python backend nào |
| **2. API Adapter** | `backend/api/*.py`, `backend/app.py` | Tiếp nhận request HTTP, kiểm tra Content-Length, bảo vệ CSRF/Host, xác thực RBAC | `backend/storage/`, `backend/agent/`, `backend/contracts/`, `backend/security/auth.py` | Trực tiếp logic rendering của client |
| **3. Application Orchestration** | `backend/agent/workflow.py`, `backend/tools/trials/n4_live.py`, `backend/agent/writer.py` | Điều phối luồng làm việc đa bước (outline $\rightarrow$ writer $\rightarrow$ factcheck $\rightarrow$ editor $\rightarrow$ schema), xử lý timeout và chunked batching | `backend/contracts/`, `backend/agent/*`, `backend/llm/`, `backend/llm/provider.py` | HTTP Request/Response objects (`fastapi.Request`) |
| **4. Domain Core Logic** | `backend/domains/*/` | Triển khai thuần túy quy tắc nghiệp vụ: BM25/Vector search, claim verification, 15+ tiêu chí SEO-GEO, phát sinh JSON-LD, mã hóa WordPress payload | `backend/contracts/`, Python Standard Library, `numpy`, `storage/interfaces/` | Tầng API HTTP Adapter, Router |
| **5. Infrastructure & Storage** | `backend/storage/`, `backend/llm/`, `backend/security/auth.py` | Giao tiếp SQLite DB / PostgreSQL, hash mật khẩu Argon2/pbkdf2, kết nối HTTP client đến UIT LLM và Upstage API | Python Standard Library, `sqlite3`, `httpx`, `urllib` | Domain logic cấp cao (`workflow.py`, `editor.py`) |

---

## 4. Kế Hoạch Hóa Giải Các Điểm Nóng Trong Lộ Trình 6 Đợt

| Điểm nóng kiến trúc | Biểu hiện hiện tại | Đợt giải quyết | Phương án kỹ thuật & Đảm bảo an toàn |
|---|---|---|---|
| **Chu trình `provider` $\leftrightarrow$ `client`** | Lazy import trong `client.py` | **Đợt 2** | Tạo `backend/contracts/llm_contracts.py` chứa exceptions và schemas. Cả 2 cùng import từ đây. |
| **`content.py` đa trách nhiệm** | 28 importers, trộn băm và duyệt bài | **Đợt 2 & Đợt 4** | **Đợt 2:** Tách `content_hash` sang `shared/crypto_utils.py`.<br>**Đợt 4:** Tách `can_approve` sang `domains/publishing/approval_gate.py`. |
| **Catch-all monolithic dispatcher** | `@app.api_route("/api/{path:path}")` gom toàn bộ routing vào string parsing | **Đợt 3** | Tách thành các FastAPI `APIRouter` chuyên biệt theo 5 domain, giữ nguyên 100% path và contract JSON. |
| **Coupling giữa `Store` và Sub-repos** | `Store` khởi tạo `N5Repository` và `SourceRepository`, nhận `self` | **Đợt 5** | Định nghĩa `Repository Protocols` trừu tượng; các repository chỉ phụ thuộc vào interface kết nối. |
