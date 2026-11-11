# Bản đồ Toàn diện Use Case → Code (Use Case Map UC-01 đến UC-11)

Tài liệu này ánh xạ chi tiết toàn bộ **11 Use Case (UC)** của dự án **Folio GEO Content Studio (SE373)** từ giao diện người dùng, điểm cuối API, tầng điều phối Agent, logic nghiệp vụ chuyên biệt đến mô hình lưu trữ SQLite.

Tên và phạm vi từng Use Case được đối chiếu trực tiếp với tài liệu đề tài gốc tại [`docs/TongQuanDoAn/KiemTraDeTai/03-DanhSachUseCase.md`](../../docs/TongQuanDoAn/KiemTraDeTai/03-DanhSachUseCase.md).

---

## 1. Bảng Tổng hợp Trạng thái Triển khai 11 Use Case

> [!IMPORTANT]
> **Chuẩn hóa phân loại Use Case**:
> Toàn bộ **11 Use Case (UC-01 đến UC-11)** đều là **Use Case chính thức** của đề tài theo đề cương môn học SE373 ([`docs/TongQuanDoAn/KiemTraDeTai/03-DanhSachUseCase.md`](../../docs/TongQuanDoAn/KiemTraDeTai/03-DanhSachUseCase.md)). Mức độ hoàn thiện ("Hoàn thành & Đạt chuẩn", "Triển khai một phần", "Chưa triển khai") là **thuộc tính trạng thái độc lập**, không làm thay đổi bản chất Use Case chính thức.

| Mã UC | Tên Use Case chính thức | Phân nhóm | Trạng thái triển khai | Bằng chứng kiểm thử & Code |
|---|---|---|---|---|
| **UC-01** | Phân tích thương hiệu và sinh tập prompt | N2 | **Hoàn thành & Đạt chuẩn** | [`backend/brand_brief.py`](../../backend/brand_brief.py), [`backend/prompt_generation.py`](../../backend/prompt_generation.py), [`backend/semantic_dedup.py`](../../backend/semantic_dedup.py); 12+ tests pass |
| **UC-02** | Nghiên cứu nguồn và kho tri thức | N3 | **Hoàn thành & Đạt chuẩn** | [`backend/research.py`](../../backend/research.py), [`backend/retrieval/service.py`](../../backend/retrieval/service.py), SQLite snapshot triggers; 18+ tests pass |
| **UC-03** | Dàn ý và viết bài GEO | N4 | **Hoàn thành & Đạt chuẩn** | [`backend/agent/workflow.py`](../../backend/agent/workflow.py), [`backend/agent/writer.py`](../../backend/agent/writer.py), batching 2 sections/lần; 57+ tests pass |
| **UC-04** | Fact-checker | N3 | **Hoàn thành & Đạt chuẩn** | [`backend/agent/claim_extraction.py`](../../backend/agent/claim_extraction.py), [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py), [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py); 15+ tests pass |
| **UC-05** | Editor SEO-GEO | N4 | **Hoàn thành & Đạt chuẩn** | [`backend/agent/editor.py`](../../backend/agent/editor.py), [`backend/agent/validators.py`](../../backend/agent/validators.py), Server Gate score $\ge 80$; 14+ tests pass |
| **UC-06** | Schema markup JSON-LD | N5 | **Hoàn thành & Đạt chuẩn** | [`backend/n5_schema.py`](../../backend/n5_schema.py), Schema.org Article, FAQPage, HowTo; 11+ tests pass |
| **UC-07** | Đo AI visibility | N2 | **Triển khai một phần** | [`backend/api/measurements.py`](../../backend/api/measurements.py), [`src/pages/Visibility.tsx`](../../src/pages/Visibility.tsx); đo lường mention rate nội bộ (chưa kết nối live search bot ngoài) |
| **UC-08** | Làm mới bài cũ | N4/N5 | **Triển khai một phần** | Optimistic lock `contentVersion`, `POST /recheck`, bảng `n5_revisions`; chưa có giao diện visual side-by-side diff |
| **UC-09** | Lịch nội dung và bộ nhớ dài hạn | N4/N5 | **Triển khai một phần** | Quản lý hàng đợi bài viết `queueTotals`, nén ngữ cảnh [`backend/agent/context_compactor.py`](../../backend/agent/context_compactor.py); chưa có giao diện lịch 4 tuần trực quan |
| **UC-10** | Duyệt và xuất bản WordPress | N1+N5 | **Hoàn thành & Đạt chuẩn** | [`backend/agent/content.py:can_approve()`](../../backend/agent/content.py), [`backend/n5_wordpress.py`](../../backend/n5_wordpress.py), khóa lease CMS; 24+ tests pass |
| **UC-11** | MCP server | N/A | **Chưa triển khai** | Chưa có server JSON-RPC chuẩn MCP; hiện tại giao tiếp toàn bộ qua HTTP REST API nội bộ |

---

## 2. Bản đồ Chi tiết Từng Use Case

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
    UC03 --> UC08["UC-08: Làm mới bài cũ (N4/N5)"]
    UC09["UC-09: Lịch nội dung và bộ nhớ dài hạn (N4/N5)"] -.-> UC03
    UC04 --> UC10["UC-10: Duyệt và xuất bản WordPress (N1+N5)"]
    UC05 --> UC10
    UC06 --> UC10
```

---

### UC-01: Phân tích thương hiệu và sinh tập prompt
* **Định danh nghiệp vụ**: Use Case chính thức (UC-01, Phân nhóm N2).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Tiếp nhận tài liệu thương hiệu (brand brief), phân tích cá tính/giọng văn, sinh câu hỏi làm rõ các điểm khuyết thiếu, phát sinh tập 30+ prompt theo 4 nhóm intent tìm kiếm và lọc trùng lặp ngữ nghĩa bằng cosine similarity embeddings.
* **Frontend UI**:
  - [`src/pages/Brand.tsx`](../../src/pages/Brand.tsx): Quản lý Brand Profile và chỉnh sửa phiên bản.
  - [`src/pages/PromptDedup.tsx`](../../src/pages/PromptDedup.tsx): Giao diện lọc trùng prompt và hiển thị ma trận phân bổ intent.
  - [`src/features/brand-brief/`](../../src/features/brand-brief/): Form tải tài liệu và panel câu hỏi làm rõ.
  - [`src/features/prompt-generation/`](../../src/features/prompt-generation/): Danh sách prompt đã sinh và bộ lọc độ tương đồng.
* **API Endpoints**:
  - `PUT /api/brand` (Quyền: `admin`): Cập nhật cấu hình thương hiệu active.
  - `POST /api/brand-profiles/analyze` (Quyền: `admin`): Phân tích brand brief.
  - `POST /api/brand-profiles/versions` (Quyền: `admin`): Tạo phiên bản cấu hình thương hiệu mới.
  - `POST /api/brand-profiles/activate` (Quyền: `admin`): Kích hoạt phiên bản thương hiệu.
  - `POST /api/b04/inputs` (Quyền: `writer`, `admin`): Tiếp nhận danh sách prompt thô.
  - `POST /api/b04/runs` (Quyền: `writer`, `admin`): Khởi chạy pipeline lọc trùng ngữ nghĩa B04.
  - `GET /api/b04/runs/:id`: Lấy chi tiết kết quả lọc trùng và phân cụm prompt.
* **Services & Core Logic**:
  - [`backend/brand_brief.py`](../../backend/brand_brief.py): Trích xuất thuộc tính định vị và brand voice.
  - [`backend/brief_analysis.py`](../../backend/brief_analysis.py): Kiểm tra tiêu chí hoàn chỉnh của brief, sinh danh sách câu hỏi làm rõ.
  - [`backend/prompt_generation.py`](../../backend/prompt_generation.py): Sinh tối thiểu 30 prompt bao phủ 4 intent (`informational`, `navigational`, `commercial`, `transactional`).
  - [`backend/semantic_dedup.py`](../../backend/semantic_dedup.py): Khử trùng lặp ngữ nghĩa với ngưỡng tương đồng $\ge 0.90$.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `workspace_meta` (key: `brand`).
  - Bảng `n5_brand_profiles` (id, version, name, data, is_active, created_at).
  - Bảng `b04_inputs`, bảng `b04_runs` (lưu trữ vector embeddings và kết quả deduplication theo fingerprint).
* **Automated Tests**:
  - `backend/tests/test_brand_brief.py`, `test_brief_analysis.py`, `test_prompt_generation.py`, `test_semantic_dedup.py`, `test_b04_workspace.py`.

---

### UC-02: Nghiên cứu nguồn và kho tri thức
* **Định danh nghiệp vụ**: Use Case chính thức (UC-02, Phân nhóm N3).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Tìm kiếm nguồn tin qua Tavily API, tải trang theo danh sách tên miền tin cậy (allowlist), bóc tách nội dung HTML thành các đoạn trích (chunks), lưu trữ snapshot bất biến với chữ ký SHA-256 và phân loại Trust Tier (A/B/C), cung cấp dịch vụ truy hồi lai BM25 + Vector Search.
* **Frontend UI**:
  - [`src/pages/Knowledge.tsx`](../../src/pages/Knowledge.tsx): Quản trị kho nguồn, tra cứu trạng thái thu thập.
  - [`src/SourceDetails.tsx`](../../src/SourceDetails.tsx): Xem chi tiết các snapshot và nội dung raw đã lưu.
  - [`src/EvidenceInspector.tsx`](../../src/EvidenceInspector.tsx): Thanh tra trích dẫn và đối chiếu văn bản gốc.
* **API Endpoints**:
  - `POST /api/research/search` (Quyền: `writer`, `admin`): Tìm kiếm web thời gian thực qua Tavily.
  - `POST /api/research/fetch` (Quyền: `writer`, `admin`): Tải trực tiếp tài liệu từ URL theo domain allowlist.
  - `GET /api/sources`: Danh sách toàn bộ nguồn tin trong kho tri thức.
  - `GET /api/sources/:id`: Chi tiết bản ghi nguồn, lịch sử cập nhật và snapshot.
* **Services & Core Logic**:
  - [`backend/research.py`](../../backend/research.py): Quản lý kho nguồn và điều phối truy vấn tìm kiếm.
  - [`backend/research_fetch.py`](../../backend/research_fetch.py): Tải trang HTML an toàn, bóc tách text và lọc mã độc.
  - [`backend/retrieval/service.py`](../../backend/retrieval/service.py): Dịch vụ truy hồi lai (Hybrid Retrieval Service).
  - [`backend/retrieval/bm25.py`](../../backend/retrieval/bm25.py): Thuật toán tìm kiếm từ khóa BM25 OKAPI.
  - [`backend/retrieval/vector_store.py`](../../backend/retrieval/vector_store.py): Lưu trữ và tìm kiếm vector tương đồng trên SQLite (`numpy`).
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `sources`: Định danh nguồn, URL, domain, trust tier, snapshot hiện hành.
  - Bảng `source_snapshots`: Bảng append-only lưu trữ `contentHash` SHA-256, dung lượng, version. Có SQLite Triggers (`prevent_snapshot_modification`, `prevent_snapshot_deletion`) bảo vệ tính bất biến.
  - Bảng `source_fetch_log`: Nhật ký tải trang phục vụ debug lỗi mạng.
* **Automated Tests**:
  - `backend/tests/test_research.py`, `test_source_snapshots.py`, `test_source_audit.py`, `test_retrieval_service.py`, `test_retrieval_bm25.py`, `test_retrieval_vector.py`, `test_n3_contracts.py`.

---

### UC-03: Dàn ý và viết bài GEO (Kèm Chunked Section Batching)
* **Định danh nghiệp vụ**: Use Case chính thức (UC-03, Phân nhóm N4).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Nhận từ khóa/brief, sinh dàn ý có cấu trúc (`OutlinePlan`), viết bản thảo bài viết theo phong cách Answer-First, chèn bảng dữ liệu trực quan và FAQ có định dạng Schema, kiểm tra chống đạo văn bằng thuật toán so khớp n-gram.
* **Cơ chế Chunked Batching**: Khi dàn ý có nhiều section, module `Writer` tự động chia thành các batch nhỏ (`batch_size=2` sections/lần) để đảm bảo không vượt quá giới hạn token output (`finish_reason=length`) và tránh HTTP Timeout của các model như UIT Qwen/Gemma hay Upstage `solar-mini4`.
* **Frontend UI**:
  - [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx): Danh sách bài viết và tiến trình xử lý.
  - [`src/features/articles/CreateArticlePage.tsx`](../../src/features/articles/CreateArticlePage.tsx): Wizard tạo bài viết mới.
  - [`src/features/articles/ArticleDocument.tsx`](../../src/features/articles/ArticleDocument.tsx): Trình đọc bài viết hỗ trợ highlight citation.
  - [`src/ArticleEditor.tsx`](../../src/ArticleEditor.tsx): Trình biên tập nội dung bài viết.
* **API Endpoints**:
  - `POST /api/articles` (Quyền: `writer`): Tạo bản nháp hoặc kích hoạt toàn bộ workflow AI.
  - `POST /api/articles/:id/run` (Quyền: `writer`): Tiếp tục chạy các stage còn dang dở của bài viết.
  - `GET /api/articles/:id`: Lấy chi tiết toàn bộ trạng thái bài viết và vết thực thi (`trace`).
* **Services & Core Logic**:
  - [`backend/agent/workflow.py`](../../backend/agent/workflow.py): Vòng lặp điều phối trạng thái đa bước (`outline` $\rightarrow$ `writer` $\rightarrow$ `factcheck` $\rightarrow$ `editor`).
  - [`backend/agent/writer.py`](../../backend/agent/writer.py): Sinh dàn ý `OutlinePlan`, sinh section theo batch, hợp nhất bản thảo và FAQ.
  - [`backend/agent/writer_contracts.py`](../../backend/agent/writer_contracts.py): Contract cấu trúc dữ liệu cho Outline và Section.
  - [`backend/agent/writing.py`](../../backend/agent/writing.py): Bóc tách tiêu đề, định dạng khối FAQ và Answer-First.
  - [`backend/agent/validators.py`](../../backend/agent/validators.py): Kiểm tra đạo văn n-gram với tài liệu nguồn.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles`: Trường `data` lưu trữ JSON chứa `outline`, `sections`, `targetPrompts`, `writerValidation`, `writerTrace`.
* **Automated Tests**:
  - `backend/tests/test_n4_writer.py`, `test_n4_validation.py`, `test_writer_contract.py`, `test_backend.py`.

---

### UC-04: Fact-checker
* **Định danh nghiệp vụ**: Use Case chính thức (UC-04, Phân nhóm N3).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Trích xuất các khẳng định nguyên tử (atomic claims) từ bài viết kèm tọa độ đoạn/câu, đối soát khẳng định với các đoạn trích từ snapshot nguồn tin, áp dụng chính sách Trust Tier (Số liệu định lượng bắt buộc có $\ge 1$ nguồn Tier A hoặc $\ge 2$ nguồn Tier B độc lập), phát sinh báo cáo phán quyết (`supported`, `contradicted`, `unverifiable`).
* **Frontend UI**:
  - [`src/EvidenceInspector.tsx`](../../src/EvidenceInspector.tsx): Thanh tra bằng chứng trực quan, phân tích câu và liên kết nguồn.
  - [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx): Tab đối soát Fact-check và danh sách claim vi phạm.
* **API Endpoints**:
  - Kích hoạt tự động trong vòng lặp workflow (`POST /api/articles/:id/run`).
  - `POST /api/articles/:id/recheck` (Quyền: `writer`): Chạy lại toàn bộ quy trình kiểm chứng độc lập.
* **Services & Core Logic**:
  - [`backend/agent/claim_extraction.py`](../../backend/agent/claim_extraction.py): Tách câu chứa dữ liệu/thông tin thực tế.
  - [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py): Đối chiếu claim với vector chunks nguồn.
  - [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py): Thực thi quy tắc phân hạng nguồn tin Tier A/B/C.
  - `contracts/n3-03/ClaimReport.schema.json`: Schema chuẩn xác nhận claim.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles`: Trường `verification` (báo cáo fact-check hiện tại), `claims`, `verificationHistory`.
* **Automated Tests**:
  - `backend/tests/test_factcheck_m1.py`, `test_factcheck_m2.py`, `test_verification_contract.py`.

---

### UC-05: Editor SEO-GEO
* **Định danh nghiệp vụ**: Use Case chính thức (UC-05, Phân nhóm N4).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Đánh giá toàn diện bản thảo theo 15+ tiêu chí thuộc 4 nhóm (`seo`, `geo`, `brand`, `compliance`), kết hợp bộ luật tất định (rule-based) và chấm điểm ngữ nghĩa qua LLM (semantic scoring), yêu cầu điểm số $\ge 80/100$ và `compliance == True` để bài viết đạt điều kiện xét duyệt xuất bản.
* **Frontend UI**:
  - [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx): Bảng điểm Editor review, radar/checklist chi tiết từng tiêu chí, danh sách cảnh báo sửa đổi.
* **API Endpoints**:
  - Kích hoạt tự động tại Stage 2 của workflow.
  - `POST /api/articles/:id/editor` (Quyền: `writer`): Chạy lại đánh giá biên tập độc lập.
* **Services & Core Logic**:
  - [`backend/agent/editor.py`](../../backend/agent/editor.py): Điều phối chấm điểm và tạo báo cáo `EditorReview`.
  - [`backend/agent/validators.py`](../../backend/agent/validators.py): Thực thi các quy tắc kiểm tra độ dài (800-2000 từ), mật độ từ khóa, cấu trúc FAQ, cấu trúc answer-first.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles`: Cột `data` chứa `editorReview` (điểm số, chi tiết từng rule, góp ý cải thiện) và `validationIssues`.
* **Automated Tests**:
  - `backend/tests/test_editor_v2.py`, `test_n4_writer.py`.

---

### UC-06: Schema markup JSON-LD
* **Định danh nghiệp vụ**: Use Case chính thức (UC-06, Phân nhóm N5).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Trích xuất dữ liệu bài viết và thông tin thương hiệu để sinh dữ liệu có cấu trúc Schema.org theo định dạng JSON-LD (`Article`, `NewsArticle`, `FAQPage`, `HowTo`), kiểm tra tính hợp lệ của schema trước khi xuất bản.
* **Frontend UI**:
  - [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx): Tab xem trước Schema JSON-LD và công cụ kiểm tra hợp lệ.
* **API Endpoints**:
  - `GET /api/n5/revisions/:id/schema`: Lấy schema markup gắn với revision.
  - `POST /api/n5/revisions/:id/schema/generate` (Quyền: `writer`): Phát sinh mã schema JSON-LD.
  - `POST /api/n5/revisions/:id/schema/validate`: Xác thực tính hợp lệ của schema.
* **Services & Core Logic**:
  - [`backend/n5_schema.py`](../../backend/n5_schema.py): Trình phát sinh và kiểm tra cấu trúc dữ liệu JSON-LD tuân thủ đặc tả Schema.org.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `n5_schema_profiles`: Lưu trữ schema JSON-LD gắn với `revision_id` và trạng thái `valid`.
* **Automated Tests**:
  - `backend/tests/test_n5_schema.py`.

---

### UC-07: Đo AI visibility
* **Định danh nghiệp vụ**: Use Case chính thức (UC-07, Phân nhóm N2).
* **Trạng thái triển khai**: Triển khai một phần (Partially implemented).
* **Trách nhiệm nghiệp vụ**: Đo lường tỷ lệ xuất hiện thương hiệu (mention rate) và thứ hạng trích dẫn nguồn trên các câu hỏi tìm kiếm AI mục tiêu trước và sau khi bài viết được tối ưu.
* **Hiện trạng & Giới hạn**: Đã có module tính toán công thức và UI hiển thị kết quả đo lường nội bộ; chưa tích hợp bot cào dữ liệu tìm kiếm thực tế bên ngoài (Perplexity / Gemini Search bot live querying).
* **Frontend UI**:
  - [`src/pages/Visibility.tsx`](../../src/pages/Visibility.tsx): Bảng so sánh tỷ lệ hiển thị theo từng prompt và biểu đồ trực quan.
* **API Endpoints**:
  - `POST /api/visibility` (Quyền: `writer`, `reviewer`): Kích hoạt phép đo visibility.
  - `GET /api/visibility/:id`: Lấy chi tiết lịch sử đo lường.
* **Services & Core Logic**:
  - [`backend/api/measurements.py`](../../backend/api/measurements.py): Bộ tính toán tỷ lệ nhắc tên và tần suất trích dẫn.
  - [`backend/contracts/brand_visibility.py`](../../backend/contracts/brand_visibility.py): Định nghĩa schema cho chỉ số đo lường.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `workspace_meta`: Key `measurements`.
* **Automated Tests**:
  - `backend/tests/test_brand_visibility_contract.py`.

---

### UC-08: Làm mới bài cũ
* **Định danh nghiệp vụ**: Use Case chính thức (UC-08, Phân nhóm N4/N5).
* **Trạng thái triển khai**: Triển khai một phần (Partially implemented).
* **Trách nhiệm nghiệp vụ**: Quản lý lịch sử chỉnh sửa bài viết qua các snapshot revision, hỗ trợ khóa lạc quan (`optimistic concurrency locking` qua trường `contentVersion`), cơ chế recheck để kiểm định lại bài viết khi kho nguồn tin cập nhật.
* **Hiện trạng & Giới hạn**: Tầng backend đã cài đặt đầy đủ bảng `n5_revisions`, cơ chế tăng `contentVersion` chống ghi đè dữ liệu đồng thời và API `POST /recheck`; giao diện visual diff so sánh khác biệt 2 phiên bản trực quan chưa hoàn thiện.
* **Frontend UI**:
  - [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx): Hiển thị số phiên bản và lịch sử sửa đổi cơ bản.
* **API Endpoints**:
  - `POST /api/articles/:id/recheck` (Quyền: `writer`): Kích hoạt kiểm tra lại toàn diện nội dung.
  - `GET /api/n5/revisions`: Lấy danh sách lịch sử snapshot bài viết.
* **Services & Core Logic**:
  - [`backend/storage/workspace.py`](../../backend/storage/workspace.py): Kiểm tra `contentVersion` trong `update_article()`.
  - [`backend/n5_repository.py`](../../backend/n5_repository.py): Quản lý lưu trữ revision và audit log.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles` (cột `contentVersion`).
  - Bảng `n5_revisions` (lưu trữ snapshot toàn bộ nội dung từng phiên bản).
* **Automated Tests**:
  - `backend/tests/test_n5_repository.py`.

---

### UC-09: Lịch nội dung và bộ nhớ dài hạn
* **Định danh nghiệp vụ**: Use Case chính thức (UC-09, Phân nhóm N4/N5).
* **Trạng thái triển khai**: Triển khai một phần (Partially implemented).
* **Trách nhiệm nghiệp vụ**: Sắp xếp hàng đợi sản xuất bài viết, lập kế hoạch nội dung định kỳ và nén ngữ cảnh dài hạn (context compaction) để agent không bị tràn token khi xử lý chuỗi nhiều bài viết liên tiếp.
* **Hiện trạng & Giới hạn**: Đã có module nén ngữ cảnh ([`backend/agent/context_compactor.py`](../../backend/agent/context_compactor.py)) và logic quản lý hàng đợi `queueTotals`; giao diện Lịch 4 tuần (4-week visual calendar grid $\ge 8$ bài) chưa được dựng trên frontend.
* **Frontend UI**:
  - [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx): Thanh lọc hàng đợi (`queueTotals`) và phím tắt chuyển nhanh bài viết kế tiếp.
* **API Endpoints**:
  - `GET /api/articles`: Hỗ trợ filter theo trạng thái hàng đợi (`draft`, `review`, `published`).
* **Services & Core Logic**:
  - [`backend/agent/context_compactor.py`](../../backend/agent/context_compactor.py): Tóm tắt và nén lịch sử thực thi agent để giữ token trong ngưỡng an toàn.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles` (trạng thái `status`, thứ tự ưu tiên).
* **Automated Tests**:
  - `backend/tests/test_n4_live.py`.

---

### UC-10: Duyệt và xuất bản WordPress
* **Định danh nghiệp vụ**: Use Case chính thức (UC-10, Phân nhóm N1+N5).
* **Trạng thái triển khai**: Hoàn thành & Đạt chuẩn (Implemented and thoroughly tested).
* **Trách nhiệm nghiệp vụ**: Gác cổng phê duyệt bài viết nghiêm ngặt trên máy chủ (Server Approval Gate), ngăn chặn tuyệt đối việc tự động xuất bản mà không có con người xác nhận, đồng bộ bài viết và Schema JSON-LD sang WordPress.com qua OAuth2 REST API kèm cơ chế khóa lease chống race-condition.
* **Frontend UI**:
  - [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx): Giao diện hàng đợi duyệt bài (Approval queue).
  - [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx): Modal duyệt bài, từ chối bài kèm lý do, panel kết nối và kích hoạt job xuất bản WordPress.
* **API Endpoints & Phân quyền Chi tiết**:
  - `POST /api/articles/:id/approve` (Quyền bắt buộc: `reviewer` theo [`backend/auth.py:44`](../../backend/auth.py)): Duyệt bài viết local (yêu cầu quyền `reviewer` và thỏa mãn toàn bộ điều kiện gác cổng `can_approve()`; vai trò `admin` hoặc `writer` đều bị từ chối 403).
  - `POST /api/articles/:id/reject` (Quyền bắt buộc: `reviewer` theo [`backend/auth.py:44`](../../backend/auth.py)): Từ chối bài viết và trả về trạng thái `draft`.
  - `POST /api/publication-jobs` (Quyền: `writer`, `reviewer` theo [`backend/auth.py:37`](../../backend/auth.py)): Tạo publication job mới ở trạng thái `awaiting_approval`.
  - `POST /api/publication-jobs/:id/confirm` (Quyền bắt buộc: `reviewer` theo [`backend/auth.py:37`](../../backend/auth.py) và [`backend/n5_api.py:350`](../../backend/n5_api.py)): Xác nhận phát hành bài viết lên remote WordPress site. Thực thi nguyên tắc Two-Person Rule / Bốn mắt: người tạo job không được tự xác nhận (`job['createdBy'] != user['username']`). Vai trò `admin` bị từ chối 403.
  - `GET /api/wordpress`: Kiểm tra trạng thái kết nối WordPress.
  - `POST /api/wordpress/connect` (Quyền: `admin`): Bắt đầu luồng OAuth2.
  - `GET /api/wordpress/callback` (Quyền: `admin`): Xử lý OAuth2 callback từ WordPress.
* **Services & Core Logic**:
  - [`backend/agent/content.py:can_approve()`](../../backend/agent/content.py): Server Approval Gate kiểm tra:
    1. Trạng thái `status == 'review'`.
    2. Có công bố nguồn gốc AI `aiDisclosure == True`.
    3. Không còn claim số liệu chưa giải quyết `unresolvedNumericalClaims == 0`.
    4. Thẩm định Fact-checking đạt chuẩn `passVerificationGate == True`.
    5. Điểm Editor SEO-GEO $\ge 80$ và `compliance == True`.
  - [`backend/n5_api.py`](../../backend/n5_api.py): Quản lý vòng đời job xuất bản (state machine: `pending_confirmation` $\rightarrow$ `executing` $\rightarrow$ `completed`/`failed`).
  - [`backend/n5_wordpress.py`](../../backend/n5_wordpress.py): Adapter kết nối WordPress.com REST API với cơ chế khóa lease và kiểm tra site allowlist.
* **Mô hình Dữ liệu (SQLite)**:
  - Bảng `articles`: Các trường `approvedAt`, `approvedBy`, `approvalReasons`.
  - Bảng `n5_publication_jobs`: Lưu trữ trạng thái job, target site ID, remote post ID, lease token và thời hạn hết hạn.
  - Bảng `n5_audit_log`: Nhật ký ghi lại toàn bộ hành động duyệt/xuất bản của người dùng.
* **Automated Tests**:
  - `backend/tests/test_n5_publication.py`, `test_wordpress.py`, `test_n5_preflight.py`.

---

### UC-11: MCP server (Model Context Protocol)
* **Định danh nghiệp vụ**: Use Case chính thức (UC-11).
* **Trạng thái triển khai**: Chưa triển khai (Not implemented / Kế hoạch tương lai).
* **Trách nhiệm nghiệp vụ**: Cung cấp giao diện chuẩn Model Context Protocol (MCP) qua giao thức JSON-RPC để các AI agent bên ngoài (Claude Desktop, Cursor, Custom Agents) có thể truy vấn kho tri thức và kích hoạt quy trình tạo bài viết của Folio như một bộ công cụ tiêu chuẩn.
* **Hiện trạng**: Toàn bộ hệ thống hiện đang sử dụng giao thức HTTP REST API nội bộ (`/api/*`). MCP Server chưa được lập trình.
* **Hướng phát triển tương lai**:
  - Xây dựng module `backend/mcp_server.py` triển khai đặc tả MCP SDK với 2 nhóm capability:
    1. **Resources**: `sources://{id}`, `articles://{id}` để agent ngoài đọc kho tri thức.
    2. **Tools**: `research_source(url)`, `verify_claim(text, context)`, `run_seo_editor(article_id)`.
