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

    %% Gates to Publishing
    UC03 -->|Draft Content| UC10
    UC04 -->|Verification Gate: 0 unverified claims| UC10
    UC05 -->|Editor Gate: Score >= 80 & Compliance| UC10
    UC06 -->|Schema Profile| UC10

    classDef implemented fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px;
    classDef partial fill:#fff9c4,stroke:#f57f17,stroke-width:2px;
    classDef unimpl fill:#ffebee,stroke:#c62828,stroke-width:2px;

    class UC01,UC02,UC03,UC04,UC05,UC06,UC10 implemented;
    class UC07,UC08,UC09 partial;
    class UC11 unimpl;
```

> [!IMPORTANT]
> **Chuẩn hóa phân loại 11 Use Case & Tính độc lập của UC-07 và UC-10**:
> - **Phân loại Use Case**: Toàn bộ **11 Use Case (UC-01 đến UC-11)** đều là **Use Case chính thức** của đề tài theo đề cương môn học SE373 ([`docs/KiemTraDeTai/03-DanhSachUseCase.md`](../../docs/KiemTraDeTai/03-DanhSachUseCase.md)). Mức độ hoàn thiện là thuộc tính trạng thái riêng biệt: 7 UC đạt "Hoàn thành & Đạt chuẩn" (UC-01 đến UC-06, UC-10), 3 UC "Triển khai một phần" (UC-07, UC-08, UC-09), và 1 UC "Chưa triển khai" (UC-11).
> - **Tính độc lập của UC-07**: Phép đo AI Visibility (`UC-07`) là quy trình phân tích độc lập nhằm so sánh tỷ lệ trích dẫn thương hiệu trước và sau khi tối ưu. Kết quả của UC-07 **không phải là điều kiện gác cổng (non-blocking)** trong Server Approval Gate của `UC-10`.
> - **Xác minh quyền Reviewer tại Server Gate (`UC-10`)**:
>   1. **Duyệt bài local (`POST /api/articles/:id/approve`)**: Middleware `authorize()` ([`backend/auth.py:44`](../../backend/auth.py)) kiểm tra `role == 'reviewer'`. Controller gọi Server Gate `can_approve()` ([`backend/agent/content.py:162`](../../backend/agent/content.py)) kiểm tra: trạng thái `review`, có `aiDisclosure`, 0 claim số liệu chưa giải quyết, fact-checking pass và điểm Editor $\ge 80$. Quyền `admin` không được phép duyệt bài.
>   2. **Xác nhận xuất bản WordPress (`POST /api/publication-jobs/:id/confirm`)**: Middleware `authorize()` ([`backend/auth.py:37`](../../backend/auth.py)) chỉ cho phép `role == 'reviewer'`. Tại handler `decide_job()` ([`backend/n5_api.py:350`](../../backend/n5_api.py)), hàm `require(user, 'reviewer')` tái xác thực và chặn người tạo job tự xác nhận (`job['createdBy'] != user['username']` - Two-Person Rule). Quyền `admin` không được phép xác nhận job.

---

### 1.2. Mạng lưới Import Mã nguồn Python (Python Module Import Dependencies)

Khác với luồng dữ liệu nghiệp vụ, chiều import trong mã nguồn thể hiện mức độ kết dính (coupling) giữa các module.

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
        N5API["backend/n5_api.py"]
    end

    subgraph Application_Orch["Orchestration Layer"]
        Workflow["backend/agent/workflow.py"]
        Writer["backend/agent/writer.py"]
        Live["backend/n4_live.py"]
    end

    subgraph Domain_Core["Domain Logic Layer"]
        RetrievalService["backend/retrieval/service.py"]
        FactChecker["backend/agent/fact_checker.py"]
        Editor["backend/agent/editor.py"]
        N5Schema["backend/n5_schema.py"]
        N5WP["backend/n5_wordpress.py"]
        BrandLogic["backend/brand_brief.py & prompt_*.py"]
    end

    subgraph Shared_Hotspots["Coupling Hotspots"]
        ContentPy["backend/agent/content.py<br/>(clean, content_hash, can_approve)"]
    end

    subgraph Infra_Storage["Infrastructure Layer"]
        Store["backend/storage/workspace.py"]
        N5Repo["backend/n5_repository.py"]
        SourceRepo["backend/source_repository.py"]
        LLMClient["backend/llm/client.py"]
        Provider["backend/provider.py"]
        Auth["backend/auth.py"]
    end

    subgraph Shared_Contracts["Contracts Layer"]
        RootContracts["contracts/*.schema.json"]
        PyContracts["backend/contracts/*.py"]
    end

    %% Frontend calls Backend
    Pages & Features -->|Import Types| TypesTS
    Pages & Features -.->|HTTP Fetch (No Python Import)| AppPy

    %% API Imports
    AppPy --> ArticleAPI & SourcesAPI & N5API & Auth & Store
    ArticleAPI --> Workflow & ContentPy & Store
    SourcesAPI --> RetrievalService & Store
    N5API --> N5Schema & N5WP & N5Repo

    %% Orchestration Imports
    Workflow --> Writer & FactChecker & Editor & ContentPy & Store
    Writer --> Provider & PyContracts

    %% Domain Imports
    FactChecker --> RetrievalService & Provider & PyContracts
    Editor --> Provider & PyContracts
    N5Schema --> Store & PyContracts
    N5WP --> N5Repo

    %% Infra Cross-couplings
    ContentPy -.->|Imported by API, Workflow, Store| Store
    Store --> N5Repo & SourceRepo
    N5Repo & SourceRepo -.->|Takes Store in __init__| Store
    Provider --> LLMClient
    LLMClient -.->|Lazy import validator| Provider
    PyContracts --> RootContracts
```

---

### 1.3. Giao tiếp Mạng & Quản lý Phiên (Frontend HTTP Communication)

Single Page Application (React) giao tiếp với FastAPI Backend thông qua các điểm cuối REST API chuẩn:

| Endpoint Path | HTTP Method | Vai trò được phép ([`backend/auth.py`](../../backend/auth.py)) | Trách nhiệm |
|---|---|---|---|
| `/api/articles` | `GET` | Mọi vai trò (`writer`, `reviewer`, `admin`) | Lấy danh sách bài viết theo bộ lọc |
| `/api/articles` | `POST` | `writer` | Tạo bài viết mới |
| `/api/articles/:id/run` | `POST` | `writer` | Kích hoạt hoặc tiếp tục workflow AI |
| `/api/articles/:id/approve` | `POST` | `reviewer` ([`backend/auth.py:44`](../../backend/auth.py)) | Duyệt bài viết (Kích hoạt Server Gate `can_approve()`) |
| `/api/articles/:id/reject` | `POST` | `reviewer` ([`backend/auth.py:44`](../../backend/auth.py)) | Từ chối bài viết và trả về trạng thái nháp |
| `/api/publication-jobs/:id/confirm` | `POST` | `reviewer` ([`backend/auth.py:37`](../../backend/auth.py), [`backend/n5_api.py:350`](../../backend/n5_api.py)) | Xác nhận xuất bản lên WordPress remote site (yêu cầu `job['createdBy'] != user['username']`) |
| `/api/brand` | `PUT` | `admin` | Cập nhật cấu hình thương hiệu |
| `/api/brand-profiles/*` | `POST` | `admin` | Phân tích và tạo phiên bản Brand Profile mới |
| `/api/wordpress/connect` | `POST` | `admin` | Bắt đầu luồng OAuth2 kết nối WordPress |
| `/api/research/search` | `POST` | `writer`, `admin` | Tìm kiếm tài liệu nguồn qua Tavily |

---

## 2. Quy tắc Phân tầng Kiến trúc (Layered Architecture Rules)

Dự án đang trong quá trình chuyển tiếp sang mô hình 5 tầng phân lập rõ ràng (Separation of Concerns). Chiều phụ thuộc bắt buộc đi từ **ngoài vào trong (Top-Down)**:

```text
┌────────────────────────────────────────────────────────┐
│  Tầng 1: Presentation (src/)                           │
│  - React 19 UI, Pages, Feature Components, State Hooks │
└───────────────────────────┬────────────────────────────┘
                            │ HTTP JSON Requests (Cookie HttpOnly)
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 2: API Adapter & Dispatcher (backend/api/, app)  │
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
│  Tầng 4: Domain Core Logic                             │
│  - Retrieval, Fact-checking, Plagiarism, Schema, CMS   │
└───────────────────────────┬────────────────────────────┘
                            │ Storage Interfaces / Client calls
                            ▼
┌────────────────────────────────────────────────────────┐
│  Tầng 5: Shared Infrastructure (backend/storage, llm)  │
│  - SQLite Store, SQLite Vector Store, UIT/Upstage LLM  │
└────────────────────────────────────────────────────────┘
```

### Chi tiết các tầng và ranh giới import:

| Tầng kiến trúc | Thư mục / File chính | Trách nhiệm chính | Được phép import | CẤM import |
|---|---|---|---|---|
| **1. Presentation** | `src/pages/`, `src/features/`, `src/App.tsx` | Hiển thị giao diện người dùng, xử lý tương tác UX, quản lý state client | `src/types.ts`, CSS modules, React runtime | Bất kỳ file Python backend nào |
| **2. API Adapter** | `backend/app.py`, `backend/api/*.py`, `backend/n5_api.py` | Tiếp nhận request HTTP, kiểm tra Content-Length, bảo vệ CSRF/Host, xác thực RBAC | `backend/storage/`, `backend/agent/`, `backend/contracts/`, `backend/auth.py` | Trực tiếp logic rendering của client |
| **3. Application Orchestration** | `backend/agent/workflow.py`, `backend/n4_live.py`, `backend/agent/writer.py` | Điều phối luồng làm việc đa bước (outline $\rightarrow$ writer $\rightarrow$ factcheck $\rightarrow$ editor $\rightarrow$ schema), xử lý timeout và chunked batching | `backend/contracts/`, `backend/agent/*`, `backend/llm/`, `backend/provider.py` | HTTP Request/Response objects (`fastapi.Request`) |
| **4. Domain Core Logic** | `backend/retrieval/`, `backend/agent/fact_checker.py`, `backend/agent/validators.py`, `backend/n5_schema.py`, `backend/n5_wordpress.py` | Triển khai thuần túy quy tắc nghiệp vụ: BM25/Vector search, claim verification, 15+ tiêu chí SEO-GEO, phát sinh JSON-LD, mã hóa WordPress payload | `backend/contracts/`, Python Standard Library, `numpy`, `sqlite3` | Tầng API HTTP Adapter, Router |
| **5. Infrastructure & Storage** | `backend/storage/`, `backend/llm/`, `backend/auth.py` | Giao tiếp SQLite DB, hash mật khẩu Argon2/pbkdf2, kết nối HTTP client đến UIT LLM và Upstage API | Python Standard Library, `sqlite3`, `httpx`, `urllib` | Domain logic cấp cao (`workflow.py`, `editor.py`) |

---

## 3. Phân tích Các điểm Nguy cơ Phụ thuộc Vòng (Circular Dependency Hotspots)

Trong quá trình audit source code, đã ghi nhận 3 vùng nhạy cảm cần duy trì biện pháp cô lập:

### Hotspot 1: `Store` ([`backend/storage/workspace.py`](../../backend/storage/workspace.py)) và các Sub-Repositories
- **Hiện trạng**: `backend/storage/workspace.py` khởi tạo `N5Repository` ([`backend/n5_repository.py`](../../backend/n5_repository.py)) và `SourceRepository` ([`backend/source_repository.py`](../../backend/source_repository.py)) trong hàm `__init__`. Ngược lại, các repositories này nhận instance `Store` để thực thi truy vấn SQLite chung qua `atomic_change()`.
- **Rủi ro**: Nếu `n5_repository.py` import `Store` ở cấp module (module-level import) để làm type hint thay vì `from typing import TYPE_CHECKING`, sẽ lập tức kích hoạt vòng lặp import (`ImportError: cannot import name 'Store'`).
- **Giải pháp hiện hành**: Sử dụng import lazy hoặc type hinting thông qua chuỗi `'Store'` / `TYPE_CHECKING`.
- **Đề xuất tái cấu trúc P3**: Chuyển giao thức Database Connection sang interface trừu tượng `DatabaseConnection` protocol.

### Hotspot 2: [`backend/provider.py`](../../backend/provider.py) $\longleftrightarrow$ [`backend/llm/client.py`](../../backend/llm/client.py)
- **Hiện trạng**: `backend/provider.py` hoạt động như Facade cho toàn bộ ứng dụng. `backend/llm/client.py` cài đặt bộ kết nối LLM thực tế và thực hiện lazy import hằng số chính sách từ `backend.agent.retrieval` và validator từ `backend.provider`.
- **Rủi ro**: Import chéo ở cấp module khi khởi chạy ứng dụng hoặc chạy unit test cô lập.
- **Giải pháp hiện hành**: `backend/llm/client.py` đặt import `from backend.provider import ProviderError, validate_generation_output` bên trong phương thức thực thi `generate()`.
- **Đề xuất tái cấu trúc P1**: Tách riêng module `backend/contracts/llm_contracts.py` chứa exception và schema validation để cả `provider.py` và `client.py` cùng phụ thuộc vào contract mà không phụ thuộc lẫn nhau.

### Hotspot 3: [`backend/agent/content.py`](../../backend/agent/content.py) trộn lẫn nhiều trách nhiệm
- **Hiện trạng**: File `backend/agent/content.py` hiện chứa:
  1. Hàm xử lý chuỗi: `clean_text()`, `slugify()`.
  2. Hàm băm mật mã: `content_hash()`, `evidence_hash()`.
  3. Gác cổng phê duyệt bài viết: `can_approve()`, `approval_current()`.
- **Rủi ro**: Module `content.py` vừa thuộc về Tầng tiện ích cơ sở (Hashing, text manipulation), vừa chứa quy tắc nghiệp vụ cốt lõi của Tầng Domain (Server Gate). Điều này khiến cả tầng API (`backend/api/articles.py`), tầng Workflow (`backend/agent/workflow.py`) và tầng Infrastructure (`backend/storage/workspace.py`) đều phụ thuộc vào một file duy nhất.
- **Đề xuất tái cấu trúc P1 & P2**: Phân tách thành 2 module chuyên trách:
  - `backend/shared/crypto_utils.py`: Hashing và text sanitation (P1).
  - `backend/domains/publishing/approval_gate.py`: Kiểm tra điều kiện xuất bản `can_approve()` (P2).

---

## 4. Quản lý Hợp đồng Dữ liệu Dùng chung (Shared Contracts Architecture)

Hệ thống quản lý hợp đồng dữ liệu theo mô hình 3 lớp:

1. **Gốc Hợp đồng Độc lập Ngôn ngữ (`contracts/`)**:
   - Chứa các JSON Schema chuẩn (Draft 2020-12):
     - `contracts/n2-b01/`: `BrandProfile.schema.json`, `PromptSet.schema.json`, `MeasurementConfig.schema.json`.
     - `contracts/n3-01/`: `SourceRecord.schema.json`, `SourceSnapshot.schema.json`, `EvidenceChunk.schema.json`.
     - `contracts/n3-03/`: `ClaimReport.schema.json`.
     - `contracts/n4/`: `ArticleDraft.schema.json`, `OutlinePlan.schema.json`, `EditorReview.schema.json`.
     - `contracts/n5-editor-v2/`: `EditorReview.schema.json`.
2. **Wrapper và Validator phía Backend (`backend/contracts/`)**:
   - Chứa mã Python nạp JSON Schema từ thư mục `contracts/` và cung cấp hàm kiểm tra hợp lệ:
     - [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py): Hàm `brand_profile_schema()`, `prompt_set_schema()`.
     - [`backend/contracts/claim_report.py`](../../backend/contracts/claim_report.py): Hàm `validate_claim_report()`.
     - [`backend/agent/schemas.py`](../../backend/agent/schemas.py): Chứa schema cho trích xuất claim và thẩm định của LLM.
3. **Đặc tả Type phía Frontend (`src/types.ts`)**:
   - Chứa định nghĩa TypeScript interface đồng bộ với backend DTO:
     - `Article`, `Source`, `Brand`, `Verification`, `EditorReview`, `PublicationJob`.
   - *Lưu ý*: Hiện tại chưa có pipeline tự động chuyển đổi JSON Schema sang TypeScript (json-schema-to-typescript); việc đồng bộ được duy trì qua kiểm thử hợp đồng tự động.

---

## 5. Quy tắc Kiểm tra và Bảo vệ Ranh giới Kiến trúc

1. **Không truy cập trực tiếp Database ngoài Store**: Mọi thao tác đọc ghi cơ sở dữ liệu bắt buộc đi qua `store` instance hoặc các repository được ủy quyền (`n5_repository`, `source_repository`).
2. **Không bypass Server Approval Gate**: Bất kể client gửi gì, lệnh duyệt xuất bản `POST /api/articles/:id/approve` và `POST /api/n5/publications/:id/confirm` bắt buộc thực thi hàm kiểm tra tập trung `can_approve()` trên server; người thực hiện bắt buộc có vai trò `reviewer`.
3. **Môi trường Test cô lập**: Mọi unit test trong `backend/tests/` bắt buộc không được phụ thuộc vào mạng ngoài (`offline-first`), sử dụng `MockTransport` hoặc `mock_provider` để mô phỏng LLM và Search API.
4. **Không đưa fixture oracle vào runtime**: Dữ liệu kiểm thử đánh giá trong `evals/` không được phép import vào code runtime của `backend/agent/` hay `backend/retrieval/`.
