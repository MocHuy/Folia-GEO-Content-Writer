# Tổng quan Kiến trúc Hệ thống Folio GEO Agent Studio

Tài liệu này cung cấp bức tranh toàn cảnh về kiến trúc hệ thống **Folio GEO Content Writer Agent** sau khi hoàn thành tích hợp các khối tính năng N1–N5, hệ thống adapter mô hình nội bộ **UIT LLM** (Gemma, Qwen) và cơ chế xử lý token / chunked section batching cho **Upstage Solar Mini 4**.

---

## 1. Mục tiêu và Bản chất Nghiệp vụ

Folio là một hệ thống **Agentic AI Content Studio** chuyên sâu cho chiến lược **Generative Engine Optimization (GEO)** — tối ưu hóa nội dung để được trích xuất và tham chiếu chính xác bởi các công cụ tìm kiếm tạo sinh (Google AI Overviews, Perplexity, SearchGPT).

Khác với các công cụ tạo nội dung thông thường (chỉ gửi một prompt dài cho LLM và nhận bài viết), Folio giải quyết các bài toán kỹ thuật phức tạp:
1. **Bảo toàn nguồn gốc và bằng chứng (Grounded Evidence & Provenance)**:
   - Mọi khẳng định định lượng (số liệu, thời gian, nhiệt độ, giá cả) bắt buộc phải trích dẫn trực tiếp từ các bằng chứng nguồn đã được lập chỉ mục và phân hạng uy tín (Trust Tiers A/B/C).
   - Nghiêm cấm mô hình tự suy diễn thông tin khi nguồn không đề cập (`numeric_evidence` guard).
2. **Quy trình gác cổng đa tầng (Multi-agent Review & Server Quality Gate)**:
   - Bài viết phải vượt qua phản biện Fact-checker (UC-04: không còn claim sai hoặc thiếu căn cứ), điểm chấm biên tập toàn diện (UC-05: EditorReview $\ge 80/100$, tuân thủ 15+ tiêu chí rubric v2.0), và dữ liệu cấu trúc chuẩn hóa (UC-06: Schema JSON-LD hợp lệ).
3. **Quyền quyết định thuộc về con người (Human-in-the-loop Governance & Role Verification)**:
   - AI chỉ giữ vai trò soạn thảo, đối soát và đề xuất sửa đổi.
   - **Duyệt bài viết local (`POST /api/articles/:id/approve`)**: Middleware `authorize()` ([`backend/auth.py:44`](../../backend/auth.py)) khóa cứng: chỉ người dùng mang vai trò `reviewer` mới có quyền thực thi. Controller gọi Server Gate `can_approve()` ([`backend/agent/content.py:162`](../../backend/agent/content.py)) kiểm tra toàn diện chất lượng và ghi nhận `approvedBy`. Vai trò `admin` hoặc `writer` đều bị từ chối với lỗi HTTP 403.
   - **Xác nhận xuất bản WordPress (`POST /api/publication-jobs/:id/confirm`)**: Được bảo vệ 2 tầng: tầng middleware `authorize()` ([`backend/auth.py:37`](../../backend/auth.py)) chỉ cho phép `reviewer`; tầng handler `decide_job()` ([`backend/n5_api.py:350`](../../backend/n5_api.py)) gọi `require(user, 'reviewer')` và thực thi nguyên tắc Two-Person Rule / Bốn mắt: người tạo job không được tự xác nhận (`job['createdBy'] != user['username']`). Vai trò `admin` không được phép xác nhận xuất bản.
4. **Bất biến và có khả năng phục hồi (Immutability & Audit Trail)**:
   - Toàn bộ snapshot nguồn web, lịch sử phiên bản bài viết, phán quyết fact-check và nhật ký phê duyệt được lưu trữ bền vững với SQLite triggers chống sửa/xóa.

---

## 2. Phân biệt Ba Chiều Kiến trúc (Architectural Viewpoints)

Để tránh nhầm lẫn giữa luồng dữ liệu lúc chạy, quan hệ import mã nguồn và giao tiếp mạng, hệ thống được biểu diễn qua ba sơ đồ phân lập:

### Sơ đồ 1: Runtime Request & Data Flow (Luồng Dữ liệu Thời gian chạy)

Biểu diễn dữ liệu di chuyển từ tương tác người dùng qua các chặng xử lý và lưu trữ:

```mermaid
flowchart LR
    User([Người dùng / Biên tập viên]) -->|Thao tác UI| FE[Frontend React 19]
    FE -->|HTTP REST / Cookies| API[FastAPI Dispatcher]
    API -->|Kích hoạt Workflow| Orch[Application Orchestrator]

    Orch -->|1. Lập dàn ý & Batching| Writer[Writer Agent]
    Orch -->|2. Truy hồi bằng chứng| Retr[Hybrid Retrieval BM25 + Vector]
    Orch -->|3. Thẩm định Claims| Fact[Fact-Checker Agent]
    Orch -->|4. Chấm điểm SEO-GEO| Editor[Editor Agent]

    Writer & Retr & Fact & Editor -->|Gọi LLM / Search API| Providers[UIT LLM / Upstage / Tavily]
    Orch -->|Ghi nhận State / Audit Log| DB[(SQLite .local/workspace.db)]

    API -->|Kiểm tra Server Gate| Gate{can_approve?}
    Gate -->|Đạt chuẩn| CMS[WordPress REST API]
    Gate -->|Chưa đạt| Reject[Trả lỗi / Báo vi phạm]
```

---

### Sơ đồ 2: Python Code Import Dependencies (Thực tế Hiện hành vs Mục tiêu)

Sơ đồ này phản ánh quan hệ `import` trực tiếp trong mã nguồn Python hiện tại, chỉ rõ các điểm đang trong giai đoạn chuyển tiếp:

```mermaid
flowchart TD
    subgraph API_Layer["Tầng API Adapter"]
        App["backend/app.py"]
        ArticleAPI["backend/api/articles.py"]
        SourcesAPI["backend/api/sources.py"]
        N5API["backend/n5_api.py"]
    end

    subgraph Orchestration_Layer["Tầng Điều phối (Application)"]
        Workflow["backend/agent/workflow.py"]
        WriterOrch["backend/agent/writer.py"]
        LiveRunner["backend/n4_live.py"]
    end

    subgraph Domain_Layer["Tầng Domain Core Logic"]
        FactCheck["backend/agent/fact_checker.py"]
        EditorReview["backend/agent/editor.py"]
        N5Schema["backend/n5_schema.py"]
        N5WP["backend/n5_wordpress.py"]
        BrandLogic["backend/brand_brief.py & prompt_*.py"]
    end

    subgraph Shared_Hotspot["Điểm nóng Đa trách nhiệm"]
        ContentPy["backend/agent/content.py<br/>(clean, content_hash, can_approve)"]
    end

    subgraph Infrastructure_Layer["Tầng Hạ tầng (Storage & LLM)"]
        Store["backend/storage/workspace.py"]
        N5Repo["backend/n5_repository.py"]
        SourceRepo["backend/source_repository.py"]
        LLMClient["backend/llm/client.py"]
        Provider["backend/provider.py"]
        Auth["backend/auth.py"]
    end

    App --> ArticleAPI & SourcesAPI & N5API & Auth
    ArticleAPI --> Workflow & ContentPy & Store
    Workflow --> WriterOrch & FactCheck & EditorReview
    N5API --> N5Schema & N5WP & N5Repo

    %% Transitional couplings
    ContentPy -.->|Trộn Gate & Utils| Store
    Store -.->|Direct Import Sub-repo| N5Repo & SourceRepo
    N5Repo & SourceRepo -.->|Nhận Store instance| Store
    LLMClient -.->|Lazy Import validator| Provider
    Provider -.->|Calls client| LLMClient
```

> [!NOTE]
> **Hiện trạng kiến trúc**: Hệ thống hiện áp dụng **Kiến trúc phân tầng chuyển tiếp (Transitional Layered Architecture)**. Các tầng đã có ranh giới logic rõ rệt, nhưng chưa đạt mức Clean Architecture thuần túy do:
> 1. `backend/agent/content.py` trộn lẫn tiện ích chuỗi, hashing và Server Approval Gate.
> 2. `backend/storage/workspace.py` phụ thuộc trực tiếp vào các sub-repositories (`N5Repository`, `SourceRepository`) thay vì phụ thuộc interface trừu tượng.
> 3. `backend/provider.py` và `backend/llm/client.py` có quan hệ import chéo phải giải quyết bằng lazy import.

---

### Sơ đồ 3: Frontend HTTP & Session Communication Flow

Biểu diễn phương thức giao tiếp mạng giữa Single Page Application (SPA) và Backend:

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant UI as React 19 Frontend (src/)
    participant Mid as Security & Auth Middleware (backend/app.py)
    participant Auth as Auth Service (backend/auth.py)
    participant API as Resource Controller (backend/api/)
    participant DB as SQLite Storage

    User->>UI: Thao tác (Duyệt bài / Viết bài)
    UI->>Mid: HTTP POST /api/articles/123/approve (Cookie: folio_session)
    Mid->>Mid: Kiểm tra Host header & Origin whitelist
    Mid->>Auth: Xác thực session token từ cookie HttpOnly
    Auth->>DB: Tra cứu session & role (writer, reviewer, admin)
    DB-->>Auth: role = 'reviewer'
    Auth-->>Mid: Authenticated (User context)

    Mid->>API: Điều hướng đến ArticleAPI.approve()
    API->>API: Kiểm tra can_approve() [Server Approval Gate]
    API->>DB: atomic_change() cập nhật trạng thái
    DB-->>API: Success
    API-->>UI: HTTP 200 JSON { status: 'published', approvedAt: '...' }
    UI-->>User: Cập nhật giao diện & hiển thị thông báo thành công
```

---

## 3. Phân tầng Trách nhiệm (Separation of Concerns)

Hệ thống phân định 5 tầng trách nhiệm:

| Tầng kiến trúc | Thư mục / File chính | Trách nhiệm cốt lõi | Quy tắc phụ thuộc |
|---|---|---|---|
| **1. Presentation** | `src/pages/`, `src/features/`, `src/` | Hiển thị giao diện người dùng, bản thảo, hàng đợi duyệt, thanh tra bằng chứng, gửi HTTP requests. | Chỉ phụ thuộc vào API contracts qua `src/types.ts`. Không chứa logic nghiệp vụ nặng. |
| **2. API Adapter** | `backend/app.py`, `backend/api/`, `backend/n5_api.py` | Định tuyến route, xác thực cookie phiên HttpOnly, kiểm tra RBAC (vai trò `writer`, `reviewer`, `admin`), giới hạn body 64 KiB, serialize JSON an toàn. | Tiếp nhận HTTP, gọi xuống Application hoặc Domain services. Không trực tiếp thực thi thuật toán nghiệp vụ. |
| **3. Application Orchestration** | `backend/agent/workflow.py`, `backend/n4_live.py`, `backend/agent/writer.py` | Điều phối vòng đời bài viết qua các stage (Outline $\rightarrow$ Writer $\rightarrow$ Factcheck $\rightarrow$ Editor), quản lý ngân sách lời gọi LLM, xử lý retry và chunked section batching. | Điều phối các domain modules và storage. Không phụ thuộc vào request/response HTTP. |
| **4. Domain Core Logic** | `backend/retrieval/`, `backend/agent/fact_checker.py`, `backend/agent/editor.py`, `backend/n5_schema.py`, `backend/n5_wordpress.py`, `backend/brand_brief.py` | Nắm giữ logic nghiệp vụ cốt lõi: BM25/Vector search, đối soát bằng chứng Trust Tiers, rubric biên tập 15+ tiêu chí, sinh mã Schema.org JSON-LD, mã hóa payload WordPress. | Độc lập tối đa với framework HTTP (FastAPI) và cơ sở hạ tầng mạng. Trả về dữ liệu thuần (dict/dataclass). |
| **5. Shared Infrastructure** | `backend/storage/`, `backend/llm/`, `backend/auth.py`, `backend/provider.py` | Hiện thực hóa giao tiếp ngoại vi: gọi mô hình UIT LLM / Upstage, tìm kiếm Tavily, tính toán vector embedding, truy vấn SQLite Store và mã hóa mật khẩu. | Cung cấp interface cho Domain và Application sử dụng. Không chứa luật nghiệp vụ biên tập bài viết. |

---

## 4. Tóm tắt Hiện trạng Triển khai 11 Use Case (Đối chiếu Đề cương Môn học)

> [!IMPORTANT]
> **Chuẩn hóa phân loại Use Case**:
> Toàn bộ **11 Use Case (UC-01 đến UC-11)** đều là **Use Case chính thức** của đề tài theo đề cương môn học SE373 ([`docs/KiemTraDeTai/03-DanhSachUseCase.md`](../../docs/KiemTraDeTai/03-DanhSachUseCase.md)). Mức độ hoàn thiện ("Hoàn thành & Đạt chuẩn", "Triển khai một phần", "Chưa triển khai") là **thuộc tính trạng thái độc lập**, không làm thay đổi bản chất Use Case chính thức.

| Mã UC | Tên Use Case chính thức | Phân nhóm | Trạng thái triển khai | Bằng chứng mã nguồn & kiểm thử |
|---|---|---|---|---|
| **UC-01** | Phân tích thương hiệu và sinh tập prompt | N2 | **Hoàn thành & Đạt chuẩn** | `backend/brand_brief.py`, `prompt_generation.py`, `semantic_dedup.py`; tests trong `test_brand_brief.py`, `test_prompt_*.py`, `test_b04_workspace.py`. |
| **UC-02** | Nghiên cứu nguồn và kho tri thức | N3 | **Hoàn thành & Đạt chuẩn** | `backend/research.py`, `research_fetch.py`, `backend/retrieval/` (BM25 + Vector Store); tests trong `test_research.py`, `test_source_snapshots.py`, `test_retrieval_*.py`. |
| **UC-03** | Dàn ý và viết bài GEO | N4 | **Hoàn thành & Đạt chuẩn** | `backend/agent/writer.py`, `writer_contracts.py` (chunked section batching 2 sections/batch); tests trong `test_n4_writer.py`, `test_n4_validation.py`, `test_n4_live.py`. |
| **UC-04** | Fact-checker | N3 | **Hoàn thành & Đạt chuẩn** | `backend/agent/claim_extraction.py`, `fact_checker.py`, `evidence_policy.py`; tests trong `test_factcheck_m1.py`, `test_factcheck_m2.py`, `test_verification_contract.py`. |
| **UC-05** | Editor SEO-GEO | N4 | **Hoàn thành & Đạt chuẩn** | `backend/agent/editor.py` (rubric v2.0 checklist 15+ tiêu chí, gác cổng điểm $\ge 80$); tests trong `test_editor_v2.py`, `test_n4_writer.py`. |
| **UC-06** | Schema markup JSON-LD | N5 | **Hoàn thành & Đạt chuẩn** | `backend/n5_schema.py` (`Article`, `NewsArticle`, `FAQPage`, `HowTo` validation); tests trong `test_n5_schema.py`, `test_n5_preflight.py`. |
| **UC-07** | Đo AI visibility | N2 | **Triển khai một phần** | Giao diện `Visibility.tsx` và API `POST /api/visibility` đã có, tính toán keyword mention rate trên store nội bộ; chưa có live search bot kết nối dịch vụ ngoài (Perplexity / Gemini). |
| **UC-08** | Làm mới bài cũ | N4/N5 | **Triển khai một phần** | Đã có versioning snapshot, optimistic locking `contentVersion`, recheck workflow trong SQLite (`n5_revisions`); chưa có giao diện visual side-by-side diff. |
| **UC-09** | Lịch nội dung và bộ nhớ dài hạn | N4/N5 | **Triển khai một phần** | Đã có hàng đợi quản lý bài viết theo trạng thái (`queueTotals`), context compaction trong prompt Writer; chưa có UI Calendar hiển thị lịch 4 tuần $\ge 8$ bài. |
| **UC-10** | Duyệt và xuất bản WordPress | N1+N5 | **Hoàn thành & Đạt chuẩn** | Gác cổng duyệt local `can_approve` (chỉ role `reviewer`) + WordPress OAuth, lease lock, idempotency check trong `n5_api.py`, `n5_wordpress.py`; tests trong `test_n5_publication.py`, `test_wordpress.py`. |
| **UC-11** | MCP server | N/A | **Chưa triển khai** | Chưa có module server MCP theo giao thức JSON-RPC; hệ thống hiện tại đang sử dụng chuẩn REST API nội bộ. |

---

## 5. Điểm mạnh và Nút thắt Kiến trúc Hiện tại

### Điểm mạnh đã được kiểm chứng
1. **Kiểm soát tính tất định cao**: Hầu hết các luật biên tập, kiểm tra số liệu, n-gram đạo văn và gác cổng xuất bản được thực thi bằng mã Python tất định (deterministic code), không phụ thuộc thuần túy vào sự thất thường của LLM.
2. **Khả năng chịu tải và cách ly token**: Package `backend/llm/` hỗ trợ cả cụm mô hình nội bộ trường (UIT LLM: Gemma/Qwen) và mô hình thương mại (Upstage Solar Mini 4), có cơ chế phân lập credential, ước lượng ngữ cảnh và chia batch nhóm section tự động.
3. **Audit trail hoàn chỉnh**: SQLite lưu trữ toàn bộ trạng thái bài viết, snapshot nguồn tin và lịch sử phê duyệt, cho phép tái hiện hoặc debug bất kỳ lỗi nào.

### Nút thắt kiến trúc cần cải tiến (Xem chi tiết tại `refactoring-roadmap.md`)
1. **Thư mục gốc `backend/` còn phẳng**: Một số module domain của N2 (`brand_brief.py`, `prompt_generation.py`) và N5 (`n5_schema.py`, `n5_wordpress.py`) nằm lẫn ở thư mục gốc, gây khó khăn khi onboarding thành viên mới.
2. **Module đa trách nhiệm**: `backend/agent/content.py` vừa làm nhiệm vụ clean văn bản vừa gác cổng duyệt bài local; `backend/agent/workflow.py` vừa điều phối state machine vừa bóc tách query nghiên cứu.
3. **Trùng lặp logic nhỏ**: Logic tính toán khoảng cách cosine nằm ở cả `backend/retrieval/vector_store.py` và `backend/semantic_dedup.py`.
