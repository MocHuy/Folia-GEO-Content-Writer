# Tổng quan Kiến trúc Hệ thống Folio GEO Agent Studio

Tài liệu này cung cấp bức tranh toàn cảnh về kiến trúc hệ thống **Folio GEO Content Writer Agent** sau khi hoàn thành tích hợp các khối tính năng N1–N5, hệ thống adapter mô hình nội bộ **UIT LLM** (Gemma, Qwen), cơ chế xử lý token / chunked section batching, và lộ trình chuẩn hóa kiến trúc 6 đợt.

---

## 1. Mục tiêu và Bản chất Nghiệp vụ

Folio là một hệ thống **Agentic AI Content Studio** chuyên sâu cho chiến lược **Generative Engine Optimization (GEO)** — tối ưu hóa nội dung để được trích xuất và tham chiếu chính xác bởi các công cụ tìm kiếm tạo sinh (Google AI Overviews, Perplexity, SearchGPT).

Hệ thống giải quyết các bài toán kỹ thuật phức tạp theo chuẩn kỹ nghệ tác tử:
1. **Bảo toàn nguồn gốc và bằng chứng (Grounded Evidence & Provenance)**:
   - Mọi khẳng định định lượng (số liệu, thời gian, nhiệt độ, giá cả) bắt buộc phải trích dẫn trực tiếp từ các bằng chứng nguồn đã được lập chỉ mục và phân hạng uy tín (Trust Tiers A/B/C).
   - Nghiêm cấm mô hình tự suy diễn thông tin khi nguồn không đề cập (`numeric_evidence` guard).
2. **Quy trình gác cổng đa tầng (Multi-agent Review & Server Quality Gate)**:
   - Bài viết phải vượt qua phản biện Fact-checker (UC-04: không còn claim sai hoặc thiếu căn cứ), điểm chấm biên tập toàn diện (UC-05: EditorReview $\ge 80/100$, tuân thủ 15+ tiêu chí rubric v2.0), và dữ liệu cấu trúc chuẩn hóa (UC-06: Schema JSON-LD hợp lệ).
3. **Quyền quyết định thuộc về con người (Human-in-the-loop Governance & Role Verification)**:
   - AI chỉ giữ vai trò soạn thảo, đối soát và đề xuất sửa đổi.
   - **Duyệt bài viết local (`POST /api/articles/:id/approve`)**: Middleware `authorize()` ([`backend/auth.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/auth.py)) khóa cứng: chỉ người dùng mang vai trò `reviewer` mới có quyền thực thi. Controller gọi Server Gate `can_approve()` ([`backend/agent/content.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/agent/content.py)) kiểm tra toàn diện chất lượng và ghi nhận `approvedBy`. Vai trò `admin` hoặc `writer` đều bị từ chối với lỗi HTTP 403.
   - **Xác nhận xuất bản WordPress (`POST /api/publication-jobs/:id/confirm`)**: Được bảo vệ 2 tầng: tầng middleware `authorize()` chỉ cho phép `reviewer`; tầng handler `decide_job()` ([`backend/n5_api.py`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/backend/n5_api.py)) gọi `require(user, 'reviewer')` và thực thi nguyên tắc Two-Person Rule / Bốn mắt: người tạo job không được tự xác nhận (`job['createdBy'] != user['username']`). Vai trò `admin` không được phép xác nhận xuất bản.
4. **Bất biến và có khả năng phục hồi (Immutability & Audit Trail)**:
   - Toàn bộ snapshot nguồn web, lịch sử phiên bản bài viết, phán quyết fact-check và nhật ký phê duyệt được lưu trữ bền vững với 12 SQLite triggers chống sửa/xóa.

---

## 2. Phân Tách Ba Tuyến Công Việc (Three Independent Tracks)

Dự án phân chia ranh giới rõ ràng giữa 3 luồng công việc để tránh xung đột:

1. **Track A — Repository Architecture Refactoring (6 Đợt Kỹ thuật):**
   - Đợt 1 (Đã xong): Dọn dẹp tài liệu & tập trung hồ sơ đề tài.
   - Đợt 2: Tách module nền tảng, dọn dẹp scripts thử nghiệm & cô lập contracts LLM.
   - Đợt 3: Phân chia FastAPI Domain Routers, loại bỏ catch-all monolithic dispatcher.
   - Đợt 4: Gom cụm 5 Domain packages trong `backend/domains/` với Facade Shims.
   - Đợt 5: Trừu tượng hóa DAL, xây dựng adapter PostgreSQL + Alembic + pgvector cho Production.
   - Đợt 6: Phân chia `src/features/` trên Frontend (chỉ thực hiện sau khi Track B hoàn tất luồng chính).
2. **Track B — Core Use Case Development (Nghiệp vụ Cốt lõi):**
   - 8 Use Case chính (UC-01, 02, 03, 04, 05, 06, 07, 10) và 3 Use Case mở rộng (UC-08, 09, 11).
   - **Tech Lead trực tiếp điều phối `App.tsx`, routing, state management và các luồng kết nối chính trên Frontend.**
3. **Track C — Evaluation & Defense (Thực nghiệm & Bảo vệ):**
   - Bộ dataset kiểm thử: 40 prompts gán nhãn, 40 claims có bẫy số liệu, 20 câu hỏi RAG, 10 bài viết mẫu chấm tay.
   - Đo lường AI Visibility định lượng, kịch bản demo 5 vai trò cá nhân và slide báo cáo cuối kỳ.

---

## 3. Kiến Trúc Mục Tiêu Bốn Tầng (Target 4-Layer Architecture)

```mermaid
flowchart TD
    subgraph Layer1["1. TẦNG API ADAPTERS (FastAPI Domain Routers)"]
        R_Articles["api/articles.py (/api/articles/*)"]
        R_Sources["api/sources.py (/api/sources/*, /api/research/*)"]
        R_Brand["api/brand.py (/api/brand/*, /api/brand-profiles/*)"]
        R_Prompts["api/prompts.py (/api/b04/*)"]
        R_Pub["api/publications.py (/api/n5/publications/*, WordPress)"]
        R_Vis["api/visibility.py (/api/visibility/*)"]
    end

    subgraph Layer2["2. TẦNG ORCHESTRATION & STATE MACHINE"]
        Orch_Workflow["orchestration/workflow.py (Outline -> Writer -> Factcheck -> Editor)"]
        Orch_Runner["orchestration/runner.py (CLI live runner & eval harness)"]
    end

    subgraph Layer3["3. TẦNG DOMAIN CORE LOGIC (5 Nghiệp Vụ Chuyên Biệt)"]
        Dom_Brand["domains/brand/ (BrandProfile, PromptGen, Dedup)"]
        Dom_Retr["domains/retrieval/ (BM25, Dense Vector, Snapshot Crawl)"]
        Dom_Writing["domains/writing/ (Writer, Section Batching, Plagiarism)"]
        Dom_Edit["domains/editorial/ (Editor v2 Rubric 15+ Checklist)"]
        Dom_Pub["domains/publishing/ (Approval Gate, Schema JSON-LD, WordPress)"]
    end

    subgraph Layer4["4. TẦNG PLATFORM & DATA ACCESS LAYER (DAL)"]
        DAL_Interface["storage/interfaces/ (Repository Protocols)"]
        Adapter_SQLite["storage/sqlite/ (Adapter Mặc định: Local SQLite Kép)"]
        Adapter_PG["storage/postgres/ (Adapter Production: PostgreSQL 16 + pgvector)"]
        Plat_LLM["llm/ (OpenAI-compatible Gateway: UIT Gemma/Qwen & Solar)"]
        Plat_Auth["auth.py (RBAC: Admin, Reviewer, Editor, Writer)"]
        Plat_Contracts["contracts/ (Shared JSON Schemas & TypedDicts)"]
    end

    Layer1 --> Layer2
    Layer2 --> Layer3
    Layer3 --> DAL_Interface
    DAL_Interface --> Adapter_SQLite
    DAL_Interface --> Adapter_PG
    Layer3 --> Plat_LLM
    Layer1 --> Plat_Auth
    Layer3 --> Plat_Contracts
```

---

## 4. Hiện Trạng Cơ Sở Dữ Liệu & Chiến Lược Chuyển Đổi PostgreSQL

Hệ thống tuân thủ nguyên tắc **Dual Database Strategy**:
- **Môi trường Phát triển & Kiểm thử Cục bộ (Hiện tại):** Vận hành trên **Mô hình SQLite Cục bộ Kép** hoàn toàn độc lập, không phụ thuộc service ngoài:
  - `.local/workspace.sqlite3`: Chứa **16 bảng người dùng** + **1 bảng hệ thống `sqlite_sequence`** (tổng 17 bảng vật lý) và **12 Triggers bất biến** cấm sửa/xóa trên 6 bảng lịch sử (`n5_audit`, `n5_brand_profiles`, `n5_records`, `n5_revisions`, `source_fetch_log`, `source_snapshots`).
  - `.local/retrieval_vectors.sqlite3`: Chứa **1 bảng người dùng (`chunk_embeddings`)** lưu trữ dense vector embeddings.
- **Môi trường Triển khai Production / Demo Hội đồng (Mục tiêu Đợt 5):**
  - Chuyển dịch lên **PostgreSQL 16+** kết hợp `SQLAlchemy 2.x`, `psycopg 3`, `Alembic` và `pgvector`.
  - **Hiện trạng thực tế:** PostgreSQL hiện tại là **0% trong mã nguồn** (chưa cài đặt, chưa có model hay migration file).
  - Quá trình chuyển dịch sẽ được thực hiện tại **Đợt 5** thông qua lớp trừu tượng DAL (Repository Protocols) và script ETL tự động `scripts/migrate_sqlite_to_pg.py`, đảm bảo SQLite tiếp tục hoạt động làm phương án dự phòng (fail-safe rollback).

---

## 5. Chiến Lược Phát Triển Giao Diện (Frontend Strategy)

1. **Tech Lead (`MocHuy`) làm chủ trung tâm điều phối:**
   - File [`src/App.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/App.tsx), routing, quản lý session đăng nhập, state machine điều phối luồng viết bài, gác cổng xuất bản và modal xác nhận được quản lý trực tiếp bởi Tech Lead.
   - Tạm thời không giao thành viên khác tự ý chỉnh sửa file điều phối chính nhằm tránh phá vỡ các luồng người dùng đang hoạt động.
2. **Không refactor hay đổi phong cách giao diện lúc này:**
   - Bảo toàn phong cách utility visual đã được phê duyệt: nền trắng/xám nhạt kết hợp tím nhạt, font chữ Be Vietnam Pro, viền mỏng và nút bấm gọn gàng.
3. **Phân rã Component ở Đợt 6 (Frontend Modularization):**
   - Chỉ sau khi hoàn thành kết nối 8 Use Case cốt lõi, mới tiến hành module hóa các component vào `src/features/` theo từng domain để từng thành viên tự quản lý component riêng của mình.

---

## 6. Bảng Đối Chiếu Trạng Thái 11 Use Case Hệ Thống

| Mã UC | Tên Use Case chính thức | Domain phụ trách | Trạng thái triển khai | Bằng chứng mã nguồn & kiểm thử |
|---|---|---|---|---|
| **UC-01** | Phân tích thương hiệu và sinh tập prompt | Domain 01 (Nghĩa) | **Hoàn thành & Đạt chuẩn** | `backend/brand_brief.py`, `prompt_generation.py`, `semantic_dedup.py`; tests trong `test_brand_brief.py`, `test_prompt_*.py`, `test_b04_workspace.py`. |
| **UC-02** | Nghiên cứu nguồn và kho tri thức | Domain 02 (Dương) | **Hoàn thành & Đạt chuẩn** | `backend/research.py`, `research_fetch.py`, `backend/retrieval/` (BM25 + Vector Store); tests trong `test_research.py`, `test_source_snapshots.py`, `test_retrieval_*.py`. |
| **UC-03** | Dàn ý và viết bài GEO | Domain 03 (Quỳnh) | **Hoàn thành & Đạt chuẩn** | `backend/agent/writer.py`, `writer_contracts.py` (hỗ trợ chunked section batching); tests trong `test_n4_writer.py`, `test_n4_validation.py`, `test_n4_live.py`. |
| **UC-04** | Fact-checker | Domain 02 (Dương) | **Hoàn thành & Đạt chuẩn** | `backend/agent/claim_extraction.py`, `fact_checker.py`, `evidence_policy.py`; tests trong `test_factcheck_m1.py`, `test_factcheck_m2.py`, `test_verification_contract.py`. |
| **UC-05** | Editor SEO-GEO | Domain 04 (Đông) | **Hoàn thành & Đạt chuẩn** | `backend/agent/editor.py` (rubric v2.0 checklist 15+ tiêu chí, gác cổng điểm $\ge 80$); tests trong `test_editor_v2.py`, `test_n4_writer.py`. |
| **UC-06** | Schema markup JSON-LD | Domain 05 (Huy) | **Hoàn thành & Đạt chuẩn** | `backend/n5_schema.py` (`Article`, `NewsArticle`, `FAQPage`, `HowTo` validation); tests trong `test_n5_schema.py`, `test_n5_preflight.py`. |
| **UC-07** | Đo AI visibility | Domain 01 (Nghĩa) | **Triển khai một phần** | Giao diện `Visibility.tsx` và API `POST /api/visibility` đã có; đang chuẩn bị bộ dataset 50 response và 6 scenarios thực nghiệm. |
| **UC-08** | Làm mới bài cũ | Domain 03 (Quỳnh) | **Triển khai một phần** | Đã có versioning snapshot, optimistic locking `contentVersion`, recheck workflow trong SQLite (`n5_revisions`); cần bổ sung giao diện visual side-by-side diff. |
| **UC-09** | Lịch nội dung và bộ nhớ dài hạn | Domain 04 (Đông) | **Triển khai một phần** | Đã có hàng đợi quản lý bài viết theo trạng thái (`queueTotals`), context compaction trong prompt Writer; cần bổ sung UI Calendar hiển thị lịch 4 tuần. |
| **UC-10** | Duyệt và xuất bản WordPress | Domain 05 (Huy) | **Hoàn thành & Đạt chuẩn** | Gác cổng duyệt local `can_approve` (chỉ role `reviewer`) + WordPress OAuth, lease lock, idempotency check trong `n5_api.py`, `n5_wordpress.py`; tests trong `test_n5_publication.py`, `test_wordpress.py`. |
| **UC-11** | MCP server | Domain 05 (Huy) | **Chưa triển khai** | Chưa có module server MCP theo giao thức JSON-RPC; hệ thống hiện tại đang sử dụng chuẩn REST API nội bộ. |
