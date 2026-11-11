# Lộ trình Tái cấu trúc Kiến trúc (Refactoring Roadmap P0 – P3)

Tài liệu này xác định cấu trúc repository mục tiêu của **Folio GEO Content Studio (SE373)** và lập kế hoạch tái cấu trúc từng bước theo mức độ ưu tiên từ **P0** đến **P3**.

Mỗi bước đều có phân tích rủi ro, kế hoạch kiểm thử và phương án chuyển tiếp an toàn (backward compatibility shims) nhằm đảm bảo không làm gián đoạn 896 tests đang hoạt động và không phá vỡ hợp đồng API giữa N1–N5.

---

## 1. Cấu trúc Thư mục Hiện tại vs. Cấu trúc Mục tiêu

### 1.1. Những vấn đề lớn của cấu trúc hiện tại
1. **Gốc `backend/` quá phẳng**: Các script thử nghiệm cũ (`brief_trial.py`, `prompt_trial.py`, `semantic_dedup_trial.py`) và các module domain N5 (`n5_schema.py`, `n5_wordpress.py`) nằm lẫn với các file khởi động chính (`app.py`, `provider.py`).
2. **Module đa trách nhiệm ([`backend/agent/content.py`](../../backend/agent/content.py))**: File này vừa chứa tiện ích chuỗi (`clean_text`), hàm băm mật mã (`content_hash`), vừa chứa quy tắc Server Approval Gate (`can_approve()`), dẫn đến việc cả tầng API, Workflow và Storage đều phụ thuộc vào một file.
3. **Phân tán logic Domain**: Logic Nguồn tin vừa nằm ở [`backend/research.py`](../../backend/research.py), vừa ở [`backend/retrieval/`](../../backend/retrieval/). Logic Thương hiệu vừa ở [`backend/brand_brief.py`](../../backend/brand_brief.py), vừa ở [`backend/prompt_generation.py`](../../backend/prompt_generation.py).
4. **Nguy cơ phụ thuộc vòng**: [`backend/storage/workspace.py`](../../backend/storage/workspace.py) khởi tạo `N5Repository` và `SourceRepository`, trong khi các repository này lại nhận `Store`.

### 1.2. Sơ đồ Cấu trúc Thư mục Mục tiêu (Target Architecture)

```text
nhom-19/
├── backend/
│   ├── api/                    # TẦNG API ADAPTER (Chỉ chứa HTTP Handlers & Routers)
│   │   ├── app.py              # Dispatcher chính, Origin/Host check, error handling
│   │   ├── articles.py         # Endpoints /api/articles/*
│   │   ├── sources.py          # Endpoints /api/sources/* & /api/research/*
│   │   ├── brand.py            # Endpoints /api/brand/* & /api/brand-profiles/*
│   │   ├── prompts.py          # Endpoints /api/b04/* & prompt dedup
│   │   ├── publications.py     # Endpoints /api/n5/publications/* & WordPress
│   │   └── visibility.py       # Endpoints /api/visibility/*
│   │
│   ├── orchestration/          # TẦNG ĐIỀU PHỐI WORKFLOW & AGENT RUNNER
│   │   ├── workflow.py         # Multi-step state machine (Outline -> Writer -> Factcheck -> Editor)
│   │   ├── runner.py           # CLI n4_live runner & eval runner
│   │   └── context.py          # Context compactor & memory management
│   │
│   ├── domains/                # TẦNG LOGIC NGHIỆP VỤ CỐT LÕI (Domain Core Logic)
│   │   ├── brand/              # Domain Thương hiệu & Prompt Generation (UC-01, UC-07)
│   │   │   ├── brief_service.py
│   │   │   ├── clarification.py
│   │   │   ├── prompt_generator.py
│   │   │   └── dedup_service.py
│   │   ├── retrieval/          # Domain Kho tri thức & Nghiên cứu nguồn (UC-02)
│   │   │   ├── service.py
│   │   │   ├── bm25.py
│   │   │   ├── vector_store.py
│   │   │   ├── fetcher.py
│   │   │   └── source_repository.py
│   │   ├── writing/            # Domain Viết bài & Dàn ý GEO (UC-03)
│   │   │   ├── writer.py       # Chunked Section Batching
│   │   │   ├── writing_utils.py
│   │   │   └── plagiarism.py   # N-gram overlap checker
│   │   ├── verification/       # Domain Thẩm định & Fact-checking (UC-04)
│   │   │   ├── claim_extractor.py
│   │   │   ├── fact_checker.py
│   │   │   └── evidence_policy.py
│   │   ├── editorial/          # Domain Biên tập SEO-GEO (UC-05)
│   │   │   ├── editor.py
│   │   │   └── rubric_evaluator.py
│   │   └── publishing/         # Domain Đóng gói & Xuất bản (UC-06, UC-08, UC-10)
│   │       ├── approval_gate.py    # Server Gate (tách từ content.py)
│   │       ├── schema_generator.py # JSON-LD Schema.org
│   │       ├── wordpress_client.py # OAuth2 & REST client
│   │       └── n5_repository.py
│   │
│   ├── infrastructure/         # TẦNG HẠ TẦNG DÙNG CHUNG (Shared Infrastructure)
│   │   ├── storage/            # SQLite Store & Atomic Transactions
│   │   │   ├── db.py
│   │   │   └── workspace_store.py
│   │   ├── auth/               # RBAC & HttpOnly Session Management
│   │   │   └── auth_service.py
│   │   └── llm/                # LLM Client Facade (UIT LLM, Upstage, Budgets)
│   │       ├── client.py
│   │       ├── config.py
│   │       └── contracts.py
│   │
│   ├── shared/                 # TIỆN ÍCH DÙNG CHUNG KHÔNG CHỨA LOGIC NGHIỆP VỤ
│   │   ├── crypto.py           # SHA-256 Hashing (tách từ content.py)
│   │   └── string_utils.py     # Clean text, slugify
│   │
│   ├── contracts/              # Shared TypedDicts & JSON Schema contracts
│   └── tests/                  # Automated Tests (giữ nguyên cấu trúc song song)
│
├── src/                        # TẦNG PRESENTATION (FRONTEND REACT + TS)
│   ├── features/               # Theo tính năng nghiệp vụ rõ ràng
│   │   ├── articles/           # UC-03, UC-05, UC-10: Article Editor, Viewer, Queue
│   │   ├── knowledge/          # UC-02, UC-04: Source Management & Evidence Inspector
│   │   ├── brand/              # UC-01: Brand Brief & Profile Management
│   │   ├── prompts/            # UC-01: Prompt Generation & Dedup Matrix
│   │   └── visibility/         # UC-07: Visibility Measurement Graphs
│   ├── shared/                 # UI components dùng chung (Modal, Toast, Layout)
│   └── types.ts                # TypeScript interfaces thống nhất
```

---

## 2. Lộ trình Triển khai Chi tiết P0 – P3

### Giai đoạn P0: Tài liệu hóa & Thiết lập Ranh giới (Không di chuyển file)
* **Mục tiêu**: Chuẩn hóa toàn bộ tài liệu kiến trúc, làm rõ ranh giới các tầng, không làm thay đổi bất kỳ file source code nào để đảm bảo an toàn tuyệt đối cho nhánh làm việc hiện tại.
* **Thời gian**: **Đã hoàn thành ngay trong đợt làm việc này**.
* **Kết quả**:
  - `docs/architecture/overview.md`: Cập nhật 3 sơ đồ phân lập (Runtime Flow, Import Dependencies, Frontend HTTP), bảng trạng thái 11 Use Case.
  - `docs/architecture/dependencies.md`: Quy định import rules, phân tích 3 điểm nghẽn circular dependency, phân tầng kiến trúc, quản lý contracts.
  - `docs/architecture/use-case-map.md`: Ánh xạ toàn diện 11 Use Case từ UI đến DB với đường dẫn tương đối chuẩn GitHub.
  - `docs/architecture/module-responsibilities.md`: Quy định trách nhiệm từng file, module đa nghiệp vụ và cẩm nang debug lỗi.
  - `docs/architecture/refactoring-roadmap.md`: Bản kế hoạch hành động P0–P3.
* **Xác minh**: Chạy `git diff --check`, `pytest` (896 passed), `npm run eval` (100%), `npm run build`.

---

### Giai đoạn P1: Tách các Module Độc lập & Giảm Coupling (Low Risk PR)
* **Mục tiêu**: Tách các tiện ích cơ bản, cô lập contracts của LLM, dọn dẹp các script thử nghiệm cũ (`trial`) ra khỏi gốc `backend/`.
* **Kế hoạch PR chi tiết**:

| STT | File hiện tại | Vị trí đề xuất | Lý do kiến trúc | Dependencies | Rủi ro | Ưu tiên | Chiến lược di chuyển an toàn |
|---|---|---|---|---|---|---|---|
| **P1-1** | `backend/brief_trial.py`<br>`backend/prompt_trial.py`<br>`backend/semantic_dedup_trial.py` | `legacy/trials/` hoặc `backend/tests/fixtures/trials/` | Đây là các script thử nghiệm N2 cũ, không tham gia vào luồng runtime chính nhưng đang làm bẩn gốc `backend/`. | Chỉ phục vụ chạy CLI độc lập hoặc test cũ. | Thấp: Một số test cũ (`test_*_trial.py`) có thể import trực tiếp. | Medium | 1. Tạo file shim tại vị trí cũ chứa cảnh báo Deprecation.<br>2. Cập nhật import trong `test_*_trial.py`. |
| **P1-2** | Tách hàm băm mật mã và chuỗi từ `backend/agent/content.py` | `backend/shared/crypto_utils.py` (`content_hash`, `evidence_hash`) | Phá vỡ việc tầng Infrastructure (`storage`) và tầng Domain đều phải import `backend/agent/content.py`. | Python `hashlib`. | Rất thấp. | High | 1. Tạo `backend/shared/crypto_utils.py`.<br>2. Trong `backend/agent/content.py`, re-export lại: `from backend.shared.crypto_utils import content_hash, evidence_hash`. Giữ nguyên compatibility. |
| **P1-3** | Tách exceptions và schemas từ `backend/provider.py` | `backend/contracts/llm_contracts.py` (`ProviderError`, validation rules) | Giải quyết dứt điểm circular dependency hotspot giữa `backend/provider.py` và `backend/llm/client.py`. | `backend/contracts/` | Thấp. | High | 1. Tạo `llm_contracts.py`.<br>2. `provider.py` và `client.py` import từ `llm_contracts.py`.<br>3. `provider.py` re-export `ProviderError`. |

---

### Giai đoạn P2: Gom cụm Domain Modules có Kiểm soát (Controlled Domain Refactoring)
* **Mục tiêu**: Đưa các file nghiệp vụ rời rạc ở gốc `backend/` vào đúng thư mục domain của chúng trong `backend/domains/`, sử dụng facade shim tại vị trí cũ để không làm gãy các import hiện có.
* **Kế hoạch PR chi tiết**:

| STT | File hiện tại | Vị trí đề xuất | Lý do kiến trúc | Dependencies | Rủi ro | Ưu tiên | Chiến lược di chuyển an toàn |
|---|---|---|---|---|---|---|---|
| **P2-1** | `backend/brand_brief.py`<br>`backend/brief_analysis.py`<br>`backend/prompt_generation.py`<br>`backend/semantic_dedup.py` | `backend/domains/brand/` | Gom nhóm toàn bộ nghiệp vụ Thương hiệu & Prompt Generation (UC-01) vào một domain duy nhất. | `provider.py`, `contracts/` | Medium: Nhiều file test trong `backend/tests/` import trực tiếp. | Medium | 1. Di chuyển code sang `backend/domains/brand/`.<br>2. Để lại file gốc làm shim re-export: `from backend.domains.brand.brand_brief import *`.<br>3. Chạy `pytest` xác minh 100% test pass. |
| **P2-2** | `backend/research.py`<br>`backend/research_fetch.py`<br>`backend/source_repository.py` | `backend/domains/retrieval/` | Hợp nhất logic tìm kiếm Tavily, tải trang và truy hồi lai (UC-02) vào chung thư mục `retrieval/`. | `storage/workspace.py` | Medium: `backend/api/sources.py` import trực tiếp. | Medium | 1. Di chuyển vào `backend/retrieval/`.<br>2. Tạo shim tại vị trí cũ.<br>3. Cập nhật import trong `backend/api/sources.py`. |
| **P2-3** | `backend/n5_schema.py`<br>`backend/n5_wordpress.py`<br>`backend/n5_repository.py` | `backend/domains/publishing/` | Đưa logic Schema JSON-LD (UC-06) và WordPress adapter (UC-10) vào domain Publishing. | `storage/workspace.py` | Medium: `backend/n5_api.py` import trực tiếp. | Medium | 1. Di chuyển vào `backend/domains/publishing/`.<br>2. Tạo shim tại `backend/n5_*.py`.<br>3. Cập nhật `n5_api.py`. |
| **P2-4** | Hàm `can_approve()` trong `backend/agent/content.py` | `backend/domains/publishing/approval_gate.py` | Đưa Server Approval Gate (UC-10) về đúng domain Publishing thay vì nằm lẫn trong text utilities. | `contracts/` | High: `backend/api/articles.py` và các test duyệt bài phụ thuộc trực tiếp. | High | 1. Tạo `approval_gate.py`.<br>2. Trong `content.py`: `from backend.domains.publishing.approval_gate import can_approve`.<br>3. Xác minh test `test_n5_publication.py` và `test_backend.py`. |

---

### Giai đoạn P3: Chuẩn hóa Dependency Inversion & Frontend Restructuring (Major PR)
* **Mục tiêu**: Áp dụng Dependency Inversion Principle (DIP) cho tầng lưu trữ, xóa bỏ hoàn toàn circular import tiềm ẩn giữa `Store` và các sub-repositories; chuẩn hóa toàn bộ thư mục `src/features/` trên frontend.
* **Kế hoạch PR chi tiết**:

| STT | Hạng mục thay đổi | Lý do kiến trúc | Rủi ro | Kế hoạch kiểm thử & Triển khai |
|---|---|---|---|---|
| **P3-1** | Trừu tượng hóa `Store` connection | Hiện tại `N5Repository` và `SourceRepository` nhận `Store` cụ thể. Cần định nghĩa `DatabaseConnection` protocol/interface để các repository chỉ phụ thuộc interface. | High: Liên quan trực tiếp tới giao dịch SQLite `atomic_change()` và tính toàn vẹn dữ liệu. | 1. Định nghĩa `RepositoryConnection` Protocol.<br>2. Cập nhật constructor của `N5Repository`.<br>3. Viết unit test riêng cho SQLite transaction rollback. |
| **P3-2** | Chuẩn hóa Frontend Shared Components | Đưa `src/EvidenceInspector.tsx`, `src/SourceDetails.tsx`, `src/ArticleEditor.tsx` vào `src/features/` hoặc `src/components/shared/` theo đúng chức năng nghiệp vụ. | Low-Medium: Chủ yếu là thay đổi đường dẫn import trên React. | 1. Di chuyển file component.<br>2. Cập nhật import trong `src/pages/*.tsx`.<br>3. Chạy `npm run build` và kiểm tra giao diện thủ công. |
| **P3-3** | Xóa bỏ hoàn toàn các file Re-export Shims | Sau khi toàn bộ codebase đã chuyển sang import theo đường dẫn mới (`backend/domains/*`), tiến hành xóa các file shim tương thích ngược cũ. | Medium: Có thể sót import trong các script ngoài hoặc tool test. | Dùng `git grep` quét toàn bộ codebase để đảm bảo không còn dòng code nào import đường dẫn cũ trước khi xóa. |

---

## 3. Các Rủi ro Tuyệt đối Cần tránh khi Thực thi Refactor

> [!CAUTION]
> Trong suốt quá trình thực hiện tái cấu trúc, các thành viên trong nhóm bắt buộc tuân thủ 5 điều cấm sau:
> 1. **KHÔNG đổi tên hoặc thay đổi định dạng API endpoints**: Tất cả các URL `/api/*` phải giữ nguyên 100% contract, method và cấu trúc JSON trả về để không làm gãy Frontend React.
> 2. **KHÔNG thay đổi SQLite Schema hoặc vị trí lưu trữ**: File cơ sở dữ liệu tiếp tục nằm tại `.local/workspace.db`; các trigger bảo vệ snapshot bất biến (`prevent_snapshot_modification`, `prevent_snapshot_deletion`) không được phép vô hiệu hóa.
> 3. **KHÔNG đưa điều kiện UC-07 vào Server Gate UC-10**: Giữ đúng kiến trúc độc lập giữa đo lường AI Visibility và gác cổng xuất bản CMS.
> 4. **KHÔNG bypass Server Approval Gate**: Hàm `can_approve()` bắt buộc phải được gọi tại máy chủ khi thực hiện duyệt hoặc xuất bản; chỉ cho phép người dùng có vai trò `reviewer` (theo [`backend/auth.py`](../../backend/auth.py)).
> 5. **KHÔNG phá vỡ cơ chế Chunked Section Batching**: Module `Writer` ([`backend/agent/writer.py`](../../backend/agent/writer.py)) bắt buộc duy trì việc chia batch khi sinh sections để không làm tràn token output của các LLM như Upstage Solar hay UIT LLM.
