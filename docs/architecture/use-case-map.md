# Bản đồ Use Case → Code (Use Case Map)

Tài liệu này ánh xạ chi tiết 8 Use Case (UC) trọng tâm của dự án **GEO Content Writer Agent (Folio)** vào mã nguồn thực tế sau khi đã tích hợp đầy đủ N1–N5 và hỗ trợ UIT LLM.

---

## 1. Thành phần dùng chung (Shared Infrastructure & Domain)

Các module sau được dùng chung cho toàn bộ các Use Case; **tuyệt đối không nhân bản** vào các thư mục UC riêng rẽ:
- **`backend/storage/workspace.py` (Store)**: Kết nối SQLite, quản lý giao dịch nguyên tử (`atomic_change`), đồng bộ RAM/Disk.
- **`backend/auth.py` (Auth & RBAC)**: Quản lý 3 vai trò (`writer`, `editor/reviewer`, `admin`), hash mật khẩu, kiểm soát quyền truy cập endpoint.
- **`backend/provider.py` & `backend/llm/` (LLM Client)**: Bộ quản lý kết nối LLM (Gemma, Qwen, Upstage), retry, timeout, budget và schema validation.
- **`backend/app.py` & `backend/api/` (Dispatcher & Middlewares)**: Dispatcher tiếp nhận request, kiểm tra localhost/origin, serialize dữ liệu an toàn.

---

## 2. Bản đồ chi tiết 8 Use Case trọng tâm

```mermaid
flowchart TD
    UC01["UC-01: Brand & Prompts (N2)"] --> UC03["UC-03: GEO Outline & Writing (N4)"]
    UC02["UC-02: Source Research (N3)"] --> UC03
    UC02 --> UC04["UC-04: Fact-Checker (N3)"]
    UC03 --> UC04
    UC03 --> UC05["UC-05: Editor SEO-GEO (N4)"]
    UC04 --> UC05
    UC03 --> UC06["UC-06: Schema JSON-LD (N5)"]
    UC03 --> UC07["UC-07: AI Visibility (N2)"]
    UC04 --> UC10["UC-10: Review & Publish (N1+N5)"]
    UC05 --> UC10
    UC06 --> UC10
```

---

### UC-01: Phân tích thương hiệu và sinh tập prompt

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N2** (Các gói công việc: B01, B02, B03, B04) |
| **API Endpoints** | `PUT /api/brand`<br>`POST /api/brand-profiles/analyze`<br>`POST /api/brand-profiles/versions`<br>`POST /api/brand-profiles/activate`<br>`POST /api/b04/inputs`, `POST /api/b04/runs`, `GET /api/b04/runs/:id` |
| **Services & Agents** | `backend/brand_brief.py`: Phân tích brief, trích xuất thuộc tính<br>`backend/brief_analysis.py`: Nhận diện thông tin thiếu, sinh câu hỏi làm rõ<br>`backend/prompt_generation.py`: Sinh tập prompt theo 4 intent<br>`backend/semantic_dedup.py`: Lọc trùng ngữ nghĩa bằng embeddings |
| **Validators & Contracts** | `backend/contracts/brand_visibility.py`: `brand_profile_schema()`, `prompt_set_schema()`<br>Luật phân bố prompt: $\ge 30$ prompts, mỗi intent $\ge 15\%$, brand mention $\le 10\%$ chỉ ở navigational.<br>Ngưỡng cosine similarity: 0.90 |
| **Lưu trữ (SQLite)** | Bảng `workspace_meta` (`brand`), bảng `n5_brand_profiles`, bảng `b04_inputs`, bảng `b04_runs` |
| **Frontend UI** | `src/pages/Brand.tsx`, `src/pages/PromptDedup.tsx`, `src/features/brand-brief/`, `src/features/prompt-generation/` |
| **Automated Tests** | `test_brand_brief.py`, `test_brief_*.py`, `test_prompt_generation.py`, `test_prompt_trial.py`, `test_semantic_dedup.py`, `test_b04_workspace.py` |
| **Phụ thuộc** | Shared Store, LLM Provider (Gemma/Qwen/Upstage), Upstage Embeddings (B04) |
| **Truy vết Debug** | Tra cứu bảng `b04_runs` theo `fingerprint`; xem log thay đổi cấu hình brand trong `workspace_meta`. |

---

### UC-02: Nghiên cứu nguồn và kho tri thức

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N3** (Các gói công việc: R01, R02, R03, R04) |
| **API Endpoints** | `POST /api/research/search` (tìm kiếm web qua Tavily)<br>`POST /api/research/fetch` (tải trang trực tiếp theo URL)<br>`GET /api/sources/:id` (chi tiết nguồn) |
| **Services & Agents** | `backend/research.py`: Điều phối tìm kiếm & quản lý kho nguồn<br>`backend/research_fetch.py`: Tải trang theo domain allowlist, bóc tách nội dung HTML<br>`backend/retrieval/service.py`: Dịch vụ truy hồi kết hợp BM25 & SQLite vector store |
| **Validators & Contracts** | `contracts/n3-01/SourceRecord.schema.json`, `SourceSnapshot.schema.json`<br>Phân hạng domain: Trust Tiers A, B, C.<br>Tính bất biến: Mã băm SHA-256 (`contentHash`), SQLite triggers chặn sửa/xóa snapshot |
| **Lưu trữ (SQLite)** | Bảng `sources`, bảng append-only `source_snapshots`, bảng `source_fetch_log`, sidecar file `.local/raw-snapshots/` |
| **Frontend UI** | `src/pages/Knowledge.tsx`, `src/SourceDetails.tsx`, `src/EvidenceInspector.tsx` |
| **Automated Tests** | `test_research.py`, `test_source_snapshots.py`, `test_source_audit.py`, `test_retrieval_*.py`, `test_n3_contracts.py` |
| **Phụ thuộc** | Tavily Search API (khi tìm kiếm web), SQLite Store, SQLite Vector Store (numpy) |
| **Truy vết Debug** | Tra cứu bảng `source_fetch_log` để xem HTTP status và failure stage; kiểm tra bảng `source_snapshots` để đối chiếu phiên bản `version`. |

---

### UC-03: Dàn ý và viết bài GEO

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N4** (Các gói công việc: W01, W02, W03, W04) |
| **API Endpoints** | `POST /api/articles` (tạo draft hoặc khởi chạy AI)<br>`POST /api/articles/:id/run` (tiếp tục workflow) |
| **Services & Agents** | `backend/agent/workflow.py`: Bộ điều phối vòng lặp agent đa bước<br>`backend/agent/writer.py`: Sinh OutlinePlan và Draft bài viết<br>`backend/agent/writing.py`: Cấu trúc hóa phần thân, bóc tách đoạn trích |
| **Validators & Contracts** | Dàn ý `OutlinePlan` schema, `draft_request_schema()`<br>Luật GEO: Độ dài 800–2.000 từ, cấu trúc answer-first, có FAQ, bảng so sánh dữ liệu.<br>Chống đạo văn: `backend/agent/validators.py` kiểm tra n-gram overlap với nguồn |
| **Lưu trữ (SQLite)** | Bảng `articles` (cột `data` chứa `outline`, `sections`, `targetPrompts`, `writerValidation`) |
| **Frontend UI** | `src/pages/Articles.tsx`, `src/features/articles/CreateArticlePage.tsx`, `src/features/articles/ArticleDocument.tsx`, `src/ArticleEditor.tsx` |
| **Automated Tests** | `test_n4_writer.py`, `test_n4_validation.py`, `test_writer_contract.py`, `test_backend.py` |
| **Phụ thuộc** | UC-01 (Brand context), UC-02 (Nguồn tài liệu trích dẫn), LLM Client (Gemma/Qwen) |
| **Truy vết Debug** | Xem mảng `article['trace']` (các bước `outline`, `writer`, token usage); xem `article['writerTrace']` ghi nhận prompt, input, output và attempt từng vòng. |

---

### UC-04: Fact-checker

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N3** (Các gói công việc: R01, R05, R06, R07) |
| **API Endpoints** | Tự động thực thi trong workflow hoặc qua `POST /api/articles/:id/recheck` |
| **Services & Agents** | `backend/agent/claim_extraction.py`: Tách khẳng định nguyên tử và định vị toạ độ câu<br>`backend/agent/fact_checker.py`: Đối soát khẳng định với bằng chứng nguồn tin<br>`backend/agent/evidence_policy.py`: Chính sách xác thực bằng chứng theo Trust Tier |
| **Validators & Contracts** | `contracts/n3-03/ClaimReport.schema.json`<br>Phán quyết: `supported`, `contradicted`, `unverifiable`.<br>Chính sách số liệu: Số liệu định lượng bắt buộc có $\ge 1$ nguồn Tier A hoặc $\ge 2$ nguồn Tier B độc lập |
| **Lưu trữ (SQLite)** | Bảng `articles` (cột `verification`, `claims`, `verificationHistory`) |
| **Frontend UI** | `src/EvidenceInspector.tsx`, `src/pages/ArticleDetail.tsx` (ngăn đối soát bằng chứng) |
| **Automated Tests** | `test_factcheck_m1.py`, `test_factcheck_m2.py`, `test_verification_contract.py` |
| **Phụ thuộc** | UC-02 (Snapshot chunks và kho nguồn), UC-03 (Bản thảo bài viết), LLM Provider |
| **Truy vết Debug** | Xem object `article['verification']`: kiểm tra `phase`, `claims`, lý do `uncheckedReason` hoặc `abstainReason`. |

---

### UC-05: Editor SEO-GEO

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N4** (Các gói công việc: W05, W06, W07) |
| **API Endpoints** | Tự động kích hoạt ở Stage 2 của workflow bài viết, hoặc qua `POST /api/articles/:id/editor` |
| **Services & Agents** | `backend/agent/editor.py`: Biên tập toàn bài độc lập<br>`backend/agent/validators.py`: Bộ kiểm tra luật định lượng |
| **Validators & Contracts** | `EditorReview` contract (rubric v2.0, checklist $\ge 15$ tiêu chí)<br>Nhóm luật: `seo`, `geo`, `brand`, `compliance`. Kết hợp phương thức `rule` (tất định) và `llm` (ngữ nghĩa).<br>Server gate: Điểm số $\ge 80/100$ và `compliance == True` |
| **Lưu trữ (SQLite)** | Bảng `articles` (`editorReview`, `validationIssues`) |
| **Frontend UI** | `src/pages/ArticleDetail.tsx` (Bảng điểm Editor, danh sách góp ý sửa đổi theo vị trí) |
| **Automated Tests** | `test_editor_v2.py`, `test_n4_writer.py` |
| **Phụ thuộc** | UC-01 (Giọng văn thương hiệu), UC-03 (Bản thảo bài viết), UC-04 (Báo cáo Fact-check) |
| **Truy vết Debug** | Đọc mảng `article['editorReview']['items']` để xác định chính xác rule nào vi phạm và xem gợi ý sửa đổi. |

---

### UC-06: Schema markup JSON-LD

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N5** (Các gói công việc: P01, P02, P03) |
| **API Endpoints** | `GET /api/n5/revisions/:id/schema`<br>`POST /api/n5/revisions/:id/schema/generate`<br>`POST /api/n5/revisions/:id/schema/validate` |
| **Services & Agents** | `backend/n5_schema.py`: Sinh và kiểm tra cấu trúc dữ liệu schema.org |
| **Validators & Contracts** | JSON Schema cho các kiểu dữ liệu `Article`, `NewsArticle`, `FAQPage`.<br>Đối soát tính đồng nhất: `@context`, tiêu đề, thông tin tác giả, nhà xuất bản và ngày tạo |
| **Lưu trữ (SQLite)** | Bảng `n5_schema_profiles` (lưu snapshot schema gắn liền với revision bài viết) |
| **Frontend UI** | `src/pages/ArticleDetail.tsx` (Tab xem trước JSON-LD và trạng thái hợp lệ) |
| **Automated Tests** | `test_n5_schema.py` |
| **Phụ thuộc** | UC-03 (Nội dung bài viết để trích xuất FAQ/Headline), UC-01 (Brand context) |
| **Truy vết Debug** | Tra cứu bảng `n5_schema_profiles` theo `revision_id`, xem các cảnh báo trong trường `errors`. |

---

### UC-07: Đo AI visibility

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N2** (Các gói công việc: B01, B05, B06, B07) |
| **API Endpoints** | `POST /api/visibility` (thực hiện phép đo)<br>`GET /api/visibility/:id` (chi tiết kết quả) |
| **Services & Agents** | `backend/api/measurements.py`: Bộ tính toán chỉ số xuất hiện thương hiệu<br>`backend/contracts/brand_visibility.py`: Contract cấu trúc phép đo |
| **Validators & Contracts** | Đo lường tỷ lệ nhắc tên (mention rate), số lần trích dẫn nguồn trước và sau khi tối ưu nội dung |
| **Lưu trữ (SQLite)** | Bảng `workspace_meta` (key `measurements`) |
| **Frontend UI** | `src/pages/Visibility.tsx` (Bảng thống kê tỷ lệ hiển thị theo prompt và biểu đồ) |
| **Automated Tests** | `test_brand_visibility_contract.py` |
| **Phụ thuộc** | UC-01 (Bộ prompt mục tiêu), UC-03 (Bài viết phục vụ đo lường). Lưu ý: UC-07 là quy trình đo lường độc lập, không nằm trên đường gác cổng chặn (non-blocking) luồng duyệt và xuất bản UC-10. |
| **Truy vết Debug** | Đọc trường `measurements` trong `workspace_meta`, đối chiếu các cột `before` và `after` của từng prompt. |

---

### UC-10: Duyệt và xuất bản WordPress

| Tiêu chí | Chi tiết triển khai |
|---|---|
| **Chủ trì** | **N1 + N5** (N1 phụ trách UI/UX luồng duyệt; N5 phụ trách Backend CMS adapter) |
| **API Endpoints** | `POST /api/articles/:id/approve` (Duyệt local với server gate khắt khe)<br>`POST /api/articles/:id/reject` (Từ chối bài và trả về bản nháp)<br>`POST /api/n5/publications` (Khởi tạo publication job)<br>`POST /api/n5/publications/:id/confirm` (Con người xác nhận đăng/cập nhật remote)<br>`GET /api/wordpress`, `POST /api/wordpress/connect`, `GET /api/wordpress/callback` |
| **Services & Agents** | `backend/agent/content.py` (`can_approve()`): Server gate kiểm tra toàn diện<br>`backend/n5_api.py`: Quản lý vòng đời job xuất bản<br>`backend/n5_wordpress.py`: Adapter tương tác với WordPress.com REST API |
| **Validators & Contracts** | **Server Gate**: Bắt buộc `status == 'review'`, `aiDisclosure == True`, `unresolvedNumericalClaims == 0`, `passVerificationGate == True`, `editorReview.score >= 80`, `editorReview.compliance == True`.<br>**CMS Idempotency**: Kiểm tra site ID allowlist, khóa lease chống race-condition. |
| **Lưu trữ (SQLite)** | Bảng `articles` (`approvedAt`, `approvedBy`, `approvalReasons`), bảng `n5_publication_jobs`, bảng `n5_audit_log` |
| **Frontend UI** | `src/pages/Articles.tsx` (hàng đợi duyệt), `src/pages/ArticleDetail.tsx` (nút duyệt/trả bài, panel xuất bản WordPress) |
| **Automated Tests** | `test_n5_publication.py`, `test_wordpress.py`, `test_n5_preflight.py` |
| **Phụ thuộc** | Kết quả thẩm định từ UC-03 (nội dung), UC-04 (Fact-checking gate), UC-05 (Editor review gate), UC-06 (Schema markup), và OAuth token WordPress (khi đồng bộ CMS). Hoàn toàn độc lập với phép đo UC-07. |
| **Truy vết Debug** | Kiểm tra bảng `n5_publication_jobs` (trạng thái `pending_confirmation`, `executing`, `completed`); đọc `n5_audit_log` để xem lịch sử duyệt của người dùng. |
