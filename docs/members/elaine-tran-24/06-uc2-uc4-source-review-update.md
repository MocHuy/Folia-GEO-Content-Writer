# 06. Nghiên cứu nguồn, chấm uy tín và chính sách thương hiệu

Ngày 13/12/2026. File này ghi phần nguồn và cách tính điểm cho UC2/UC4. Không có file bị xóa.

## Công việc đã chỉnh

- Chỉnh lại cơ chế tính điểm nguồn.
- Thêm điểm E-E-A-T cho Bé Bắp.
- Dùng điểm đó để rerank nguồn, thay vì loại nguồn chỉ bằng một ngưỡng điểm.
- Đặt giới hạn min/max cho số domain, URL và lượt tìm.
- Chỉnh UI phần nguồn cho gọn, hiện rõ lý do chọn hoặc bỏ nguồn.
- Hiện Bé Tiêu trong luồng tìm nguồn.
- Đổi domain của brand sang Tier A khi đúng domain đã khai báo và cho phép.

Phần kiểm chứng, sửa bài và popup hỏi ý kiến người dùng nằm trong file 07. Phần eval UC2/UC4 nằm trong file 08.

## Danh sách file của commit

| Trạng thái | File | Mục đích |
|---|---|---|
| Sửa | `backend/domains/knowledge/brand_knowledge.py` | Đổi hồ sơ thương hiệu sang Tier A và nêu rõ phạm vi bằng chứng bên thứ nhất. |
| Sửa | `backend/domains/knowledge/discovery.py` | Điều chỉnh khám phá domain/URL, mục tiêu thu thập và sự kiện policy theo tier hiệu lực. |
| Sửa | `backend/domains/knowledge/domain_policy.py` | Tính Tier A theo đúng host thương hiệu đã được cho phép. |
| Sửa | `backend/domains/knowledge/hybrid.py` | Dùng vector index tạm khi thiếu pgvector, giữ dense retrieval đang có. |
| Sửa | `backend/domains/knowledge/research.py` | Nối đánh giá uy tín, rerank, giới hạn thu thập, đa dạng domain và policy URL đích. |
| Sửa | `backend/domains/knowledge/research_answers.py` | Sửa tổng hợp đa nguồn, citation và phòng chỉ dẫn độc hại trong input. |
| Thêm | `backend/domains/knowledge/research_diagnostics.py` | Thêm bản chiếu diagnostics truy xuất/chọn bằng chứng. |
| Sửa | `backend/domains/knowledge/research_events.py` | Bổ sung sự kiện đánh giá uy tín và lựa chọn nguồn. |
| Thêm | `backend/domains/knowledge/source_credibility.py` | Thêm rubric E-E-A-T nội bộ, kiểm quote, cache và rerank 80/20. |
| Sửa | `backend/domains/knowledge/source_management.py` | Trả tier hiệu lực cho domain và URL trong quản lý nguồn. |
| Sửa | `backend/domains/knowledge/source_retrieval.py` | Giữ metadata organization/sourceType khi chiếu dữ liệu nguồn cho đánh giá. |
| Sửa | `backend/domains/editorial/brand_memory.py` | Đọc timestamp có hậu tố Z của bộ nhớ thương hiệu. |
| Sửa | `backend/core/operations.py` | Ghi diagnostics và đánh giá nguồn có giới hạn vào dữ liệu vận hành. |
| Sửa | `config/allowlist.json` | Bổ sung policy domain nguồn được phép nghiên cứu. |
| Sửa | `src/features/research/AttachSource.tsx` | Làm gọn chọn/gắn nguồn và hiển thị thông tin liên quan. |
| Sửa | `src/features/research/SourceManager.tsx` | Làm gọn quản lý nguồn và giữ thao tác gỡ nguồn từ main. |
| Sửa | `src/features/research/source-manager.css` | Định kiểu bố cục và trạng thái quản lý nguồn. |
| Sửa | `src/features/articles/ResearchDisclosure.tsx` | Hiển thị tiến trình, kết quả chọn nguồn và lý do theo từng URL. |
| Sửa | `src/features/articles/editorial-desk.css` | Điều chỉnh bố cục chat, giữ nền ấm cho discovery của Bé Tiêu. |
| Sửa | `src/types.ts` | Bổ sung kiểu uy tín, diagnostics, effectiveTrustTier và payload kiểm chứng/sửa bài dùng chung. |
| Sửa | `backend/tests/knowledge/test_brand_knowledge.py` | Đồng bộ Tier A của hồ sơ thương hiệu dùng làm nguồn UC2/UC4. |
| Sửa | `backend/tests/knowledge/test_research_auto_discovery.py` | Đồng bộ mục tiêu khám phá và phân biệt quyền truy cập với chọn bằng chứng. |
| Sửa | `backend/tests/knowledge/test_research_disclosure.py` | Đồng bộ ngân sách, mục tiêu thu thập và disclosure nguồn UC2. |
| Sửa | `backend/tests/knowledge/test_research_discovery_repairs.py` | Đồng bộ giới hạn 20 URL và mục tiêu 5 trang đọc thành công. |
| Sửa | `backend/tests/knowledge/test_research_followups.py` | Đồng bộ điều kiện dừng tìm nguồn theo mục tiêu và ngân sách. |
| Sửa | `backend/tests/knowledge/test_search_brand_context.py` | Kiểm Tier A đúng host, allowlist và policy URL đích. |
| Sửa | `backend/tests/knowledge/test_source_relation.py` | Dùng stub uy tín và bỏ kỳ vọng bù quota nguồn thương hiệu/đối thủ. |
| Sửa | `backend/tests/knowledge/test_uc2_pipeline.py` | Bổ sung stub source_credibility và đồng bộ hợp đồng nghiên cứu UC2. |
| Thêm | `docs/members/elaine-tran-24/06-uc2-uc4-source-review-update.md` | Ghi công việc, file thêm/sửa/xóa, mục đích và phạm vi của chính commit này. |

File xóa: không có.
