# Quan hệ Phụ thuộc giữa các Module và Use Case

Tài liệu này phân tích mạng lưới phụ thuộc giữa các thành phần kiến trúc và dữ liệu trong dự án **Folio GEO Agent**, đảm bảo tính toàn vẹn của hệ thống và tránh phụ thuộc vòng (circular dependencies).

---

## 1. Biểu đồ phụ thuộc giữa các Use Case

Dữ liệu di chuyển tuần tự qua các chặng có kiểm soát chất lượng nghiêm ngặt:

```text
               ┌──────────────────────────────┐
               │  UC-01: Brand & Prompts (N2) │
               └──────────────┬───────────────┘
                              │ Brand Context & Prompts
                              ▼
┌─────────────────────────────┴────────────────────────────┐
│              UC-02: Source Research (N3)                 │
│         (Snapshot bất biến, Trust Tiers A/B/C)           │
└─────────────────────────────┬────────────────────────────┘
                              │ Evidence & Citations
                              ▼
┌─────────────────────────────┴────────────────────────────┐
│             UC-03: Outline & Writing (N4)                │
│     (OutlinePlan, Answer-first, Chống đạo văn n-gram)     │
└─────────────────────────────┬────────────────────────────┘
                              │ Draft Article
                              ▼
┌─────────────────────────────┴────────────────────────────┐
│                 UC-04: Fact-Checker (N3)                 │
│          (Báo cáo Claim, Gate số liệu bắt buộc)          │
└─────────────────────────────┬────────────────────────────┘
                              │ Verified Claims
                              ▼
┌─────────────────────────────┴────────────────────────────┐
│               UC-05: Editor SEO-GEO (N4)                 │
│         (Checklist 15 mục, Score >= 80, Compliance)      │
└─────────────────────────────┬────────────────────────────┘
                              │ Reviewed Article
               ┌──────────────┴──────────────┐
               │                             │
               ▼                             ▼
┌──────────────────────────────┐  ┌──────────────────────────────┐
│  UC-06: Schema Markup (N5)   │  │   UC-07: Visibility (N2)     │
│   (Article & FAQ JSON-LD)    │  │ (Đo lường trước/sau tối ưu)  │
└──────────────┬───────────────┘  └──────────────────────────────┘
               │ Schema Profile
               ▼
┌──────────────────────────────────────────────────────────┐
│          UC-10: Duyệt & Xuất bản WordPress (N1 + N5)     │
│     (Server Approval Gate, Con người xác nhận, CMS Sync) │
└──────────────────────────────────────────────────────────┘
```

> [!NOTE]
> **Quan hệ giữa UC-07 và UC-10**: UC-07 (Đo lường AI Visibility) là nhánh phân tích đánh giá độc lập, phục vụ so sánh tỷ lệ trích dẫn trước và sau khi tối ưu nội dung. Kết quả của UC-07 **không phải là điều kiện gác cổng (non-blocking)** trong Server Approval Gate của UC-10. Luồng duyệt xuất bản UC-10 tập trung kiểm soát chất lượng qua UC-04 (Fact-check không còn claim sai), UC-05 (Điểm Editor $\ge 80$), UC-06 (Schema JSON-LD) và xác nhận chủ động từ biên tập viên con người.

---

## 2. Phân tầng Kiến trúc (Layered Architecture)

Hệ thống được tổ chức theo 4 tầng phân lập rõ ràng:

### Tầng 1: Presentation & User Experience (`src/`)
- **Pages**: `Articles.tsx`, `ArticleDetail.tsx`, `Knowledge.tsx`, `Brand.tsx`, `Visibility.tsx`, `Profile.tsx`, `PromptDedup.tsx`.
- **Business Features**: `features/articles/`, `features/brand-brief/`, `features/prompt-generation/`.
- **Shared Components & Shell**: `App.tsx`, `NotchedBottomBar.tsx`, `EvidenceInspector.tsx`, `SourceDetails.tsx`.
- **Type Definitions**: `src/types.ts` thống nhất toàn bộ cấu trúc dữ liệu giao tiếp với backend.

### Tầng 2: API & Dispatcher (`backend/app.py`, `backend/api/`)
- Tiếp nhận HTTP requests, kiểm tra bảo mật (Host/Origin whitelist, body limit 64 KiB).
- Kiểm soát phân quyền (RBAC) qua cookie phiên bảo mật HttpOnly (`backend/auth.py`).
- Điều hướng theo module: `ArticleAPI`, `WorkspaceAPI`, `N5API`, `BrandProfilesAPI`, `PromptDedupAPI`.

### Tầng 3: Domain & Application Services (`backend/agent/`, `backend/retrieval/`, `backend/n5_*`)
- **Writing Domain**: `agent/workflow.py`, `agent/writer.py`, `agent/writing.py`, `agent/validators.py`.
- **Fact-checking Domain**: `agent/claim_extraction.py`, `agent/fact_checker.py`, `agent/evidence_policy.py`, `agent/verification.py`.
- **Retrieval Domain**: `retrieval/service.py`, `retrieval/bm25.py`, `retrieval/vector_store.py`, `retrieval/fusion.py`.
- **Publishing & Schema Domain**: `n5_schema.py`, `n5_wordpress.py`, `wordpress.py`.

### Tầng 4: Infrastructure & Storage (`backend/storage/`, `backend/llm/`)
- **Persistence**: SQLite qua `Store` (`backend/storage/workspace.py`), `n5_repository.py`, `source_repository.py`.
- **External AI Provider**: `backend/llm/client.py`, `backend/llm/config.py` (UIT LLM Gemma/Qwen, Upstage).
- **Search Provider**: Tavily Search qua `backend/research.py`.

---

## 3. Quản lý Phụ thuộc và Tránh Circular Imports

Để ngăn chặn lỗi import vòng, các quy tắc sau được thực thi nghiêm ngặt:
1. `backend/provider.py` đóng vai trò là facade ổn định cho các agent; các module cấp cao (`backend/agent/workflow.py`, `backend/agent/writer.py`) chỉ import validator và `ProviderError` từ provider.
2. `backend/llm/client.py` thực hiện lazy import đối với các hằng số chính sách từ `backend.agent.retrieval` và validator từ `backend.provider`.
3. `backend/storage/workspace.py` không import logic nghiệp vụ agent; nó chỉ phối hợp với `N5Repository` và `SourceRepository` trong ngữ cảnh giao dịch SQLite (`atomic_change`).
4. Module `backend/__main__.py` là điểm duy nhất được phép nạp biến môi trường từ `.env` khi khởi động server trực tiếp.
