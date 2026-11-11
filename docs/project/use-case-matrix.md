# Ma trận 11 Use Case → Code, Test & Trạng thái Triển khai

Bảng ma trận này ánh xạ chi tiết 11 Use Case chính thức của đề tài SE373 vào vị trí mã nguồn, điểm cuối API, bài kiểm thử tương ứng và trạng thái nghiệm thu thực tế trong kho mã nguồn.

---

| Mã UC | Tên Use Case | Phân hệ (Domain) | Thành viên Phụ trách | Frontend Component | API Endpoint | Backend Production Modules | Test Suite (Pytest) | Trạng thái Hiện tại |
|---|---|---|---|---|---|---|---|---|
| **UC-01** | Phân tích thương hiệu & sinh tập prompt | Brand & Visibility | Nguyễn Hữu Nghĩa (`huunghiac`) | `src/pages/PromptDedup.tsx`<br>`src/pages/Brand.tsx` | `POST /api/brand-profiles/analyze`<br>`POST /api/b04/prompts/generate`<br>`POST /api/b04/prompts/dedup` | `backend/brand_brief.py`<br>`backend/prompt_generation.py`<br>`backend/semantic_dedup.py` | `test_brand_brief.py`<br>`test_prompt_generation.py`<br>`test_semantic_dedup.py` | **Đã có code & test end-to-end** |
| **UC-02** | Nghiên cứu nguồn & kho tri thức | Knowledge & Verification | Trần Ánh Dương (`elaine-tran-24`) | `src/pages/Knowledge.tsx`<br>`src/SourceDetails.tsx` | `POST /api/research/search`<br>`POST /api/research/fetch`<br>`GET /api/workspace` | `backend/research.py`<br>`backend/source_repository.py`<br>`backend/retrieval/service.py` | `test_research.py`<br>`test_source_snapshots.py`<br>`test_retrieval_fusion.py` | **Đã có code & test end-to-end** |
| **UC-03** | Dàn ý & viết bài chuẩn GEO | Authoring & Refresh | Võ Thị Xuân Quỳnh (`wuindapoet`) | `src/ArticleEditor.tsx`<br>`src/pages/ArticleDetail.tsx` | `POST /api/articles/{id}/run`<br>`POST /api/articles/{id}/edit` | `backend/agent/writer.py`<br>`backend/agent/workflow.py`<br>`backend/agent/writer_contracts.py` | `test_n4_writer.py`<br>`test_writer_contract.py`<br>`test_n4_live.py` | **Đã có code & test end-to-end** |
| **UC-04** | Fact-checker (Kiểm chứng sự thật) | Knowledge & Verification | Trần Ánh Dương (`elaine-tran-24`) | `src/EvidenceInspector.tsx` | `POST /api/articles/{id}/validate` | `backend/agent/fact_checker.py`<br>`backend/agent/claim_extraction.py`<br>`backend/agent/evidence_policy.py` | `test_factcheck_m1.py`<br>`test_factcheck_m2.py`<br>`test_verification_contract.py` | **Đã có code & test end-to-end** |
| **UC-05** | Editor SEO-GEO độc lập | Editorial & Lifecycle | Đặng Bá Đông (`donguit2006`) | `src/pages/ArticleDetail.tsx` (Editor Tab) | `POST /api/articles/{id}/editor` | `backend/agent/editor.py`<br>`backend/agent/validators.py` | `test_editor_v2.py`<br>`test_n4_validation.py` | **Đã có code & test end-to-end** |
| **UC-06** | Schema markup JSON-LD | Publishing & Governance | Lai Mộc Huy (`MocHuy`) | `src/pages/ArticleDetail.tsx` (Schema Tab) | `POST /api/articles/{id}/schema`<br>`GET /api/articles/{id}/schema` | `backend/n5_schema.py`<br>`backend/n5_contracts.py` | `test_n5_schema.py`<br>`test_n5_preflight.py` | **Đã có code & test end-to-end** |
| **UC-07** | Đo AI Visibility | Brand & Visibility | Nguyễn Hữu Nghĩa (`huunghiac`) | `src/pages/Visibility.tsx` | `POST /api/visibility` | `backend/api/measurements.py`<br>`backend/contracts/brand_visibility.py` | `test_brand_visibility_contract.py` | **Triển khai một phần (Partial)** |
| **UC-08** | Làm mới bài cũ (Refresh) | Authoring & Refresh | Võ Thị Xuân Quỳnh (`wuindapoet`) | `src/pages/Articles.tsx`<br>`src/pages/ArticleDetail.tsx` | `POST /api/articles/{id}/recheck`<br>`GET /api/articles/{id}/revisions` | `backend/n5_repository.py`<br>`backend/agent/workflow.py` | `test_n5_repository.py` | **Triển khai một phần (Partial)** |
| **UC-09** | Lịch nội dung & bộ nhớ dài hạn | Editorial & Lifecycle | Đặng Bá Đông (`donguit2006`) | `src/pages/Articles.tsx` (Queue state) | `GET /api/workspace` | `backend/agent/content.py`<br>`backend/storage/workspace.py` | `test_backend.py` | **Triển khai một phần (Partial)** |
| **UC-10** | Duyệt & xuất bản WordPress | Publishing & Governance | Lai Mộc Huy (`MocHuy`) | `src/pages/ArticleDetail.tsx` (Publishing) | `POST /api/articles/{id}/submit`<br>`POST /api/articles/{id}/decide`<br>`POST /api/articles/{id}/publication`<br>`POST /api/publication-jobs/{id}/confirm` | `backend/n5_api.py`<br>`backend/n5_wordpress.py`<br>`backend/agent/content.py:can_approve()` | `test_n5_publication.py`<br>`test_wordpress.py` | **Đã có code & test end-to-end** |
| **UC-11** | Model Context Protocol (MCP) | Publishing & Governance | Lai Mộc Huy (`MocHuy`) | N/A (Headless Interface) | N/A | Khung tool adapters trong `backend/agent/retrieval.py` | N/A | **Khung kiến trúc sơ khai (Tùy chọn)** |

---

## Tiêu chí Phân định Trạng thái
1. **Đã có code & test end-to-end:** Đã có đầy đủ backend logic, UI kết nối qua API, có unit test và integration test pass 100%, thực hiện được luồng nghiệp vụ.
2. **Triển khai một phần (Partial):** Đã có model/contracts hoặc logic backend sơ khai, có test contract nhưng chưa hoàn thiện giao diện người dùng trực quan hoặc mô phỏng Answer Engine ngoài.
3. **Khung kiến trúc sơ khai:** Đã có thiết kế kiến trúc và adapter cơ bản nhưng chưa dựng server độc lập.

