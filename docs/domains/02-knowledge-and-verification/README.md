# Domain 2: Kho tri thức và Kiểm chứng (Knowledge & Verification)

**Thành viên phụ trách chính:** Trần Ánh Dương (`elaine-tran-24`)  
**Các Use Case quản lý:**
- **UC-02:** Nghiên cứu nguồn và dựng kho tri thức có trích dẫn (RAG)
- **UC-04:** Fact-checker kiểm chứng từng khẳng định và vòng sửa bài

**Tài liệu báo cáo chuẩn:**
- [Báo cáo UC-02: Nghiên cứu nguồn và xây dựng kho tri thức](bao-cao-uc-02.md)
- [Báo cáo UC-04: Kiểm chứng từng khẳng định và vòng sửa bài](bao-cao-uc-04.md)
- [Cập nhật quản lý nguồn và thống kê (04/12/2026)](source-management-update-2026-12-04.md)
- [Hồ sơ bàn giao cá nhân `elaine-tran-24`](../../members/elaine-tran-24/README.md)

---

## 1. Tổng quan hiện trạng cuối kỳ

Cả hai luồng **UC-02** và **UC-04** đã được tích hợp đầy đủ vào pipeline tạo bài 6 tác tử của Folia:

| Use case | Vai trò tác tử | Tóm tắt triển khai | Báo cáo & minh chứng |
| --- | --- | --- | --- |
| **UC-02** | **Bé Tiêu** (tìm nguồn) & **Bé Bắp** (kiểm duyệt, lọc và chọn bằng chứng) | Khám phá web hai giai đoạn (khám phá tự do qua DNS/Safe Browsing/robots + nghiên cứu trong allowlist); lưu snapshot bất biến; truy xuất lai BM25 + vector RRF; quản lý nguồn, thống kê trích dẫn và nghiên cứu bổ sung khi thiếu bằng chứng. | [Báo cáo UC-02](bao-cao-uc-02.md) · [Quản lý nguồn](source-management-update-2026-12-04.md) |
| **UC-04** | **Bé Đậu** (kiểm chứng khẳng định) | Tách khẳng định nguyên tử theo lô; đối chiếu với đoạn nguồn gắn với bài; kiểm tra chính sách độ tin cậy (Tier A hoặc ≥ 2 nguồn Tier B độc lập cho số liệu), năm/đơn vị/phủ định; đề xuất `keep`/`rewrite`/`remove`, tìm bằng chứng bổ sung và kích hoạt vòng sửa bài tự động có giới hạn. | [Báo cáo UC-04](bao-cao-uc-04.md) |

## 2. Bản đồ mã nguồn chính

| Nhóm chức năng | Vị trí file | Trách nhiệm |
| --- | --- | --- |
| Khám phá & tải nguồn | [`backend/domains/knowledge/discovery.py`](../../../backend/domains/knowledge/discovery.py), [`research.py`](../../../backend/domains/knowledge/research.py), [`research_fetch.py`](../../../backend/domains/knowledge/research_fetch.py), [`research_answers.py`](../../../backend/domains/knowledge/research_answers.py) | Tìm kiếm web (Tavily), kiểm tra DNS/Safe Browsing/robots, tải trang có timeout/retry và sinh truy vấn bổ sung |
| Kho snapshot & chính sách | [`backend/domains/knowledge/source_repository.py`](../../../backend/domains/knowledge/source_repository.py), [`source_management.py`](../../../backend/domains/knowledge/source_management.py), [`source_credibility.py`](../../../backend/domains/knowledge/source_credibility.py), [`domain_policy.py`](../../../backend/domains/knowledge/domain_policy.py), [`source_relation.py`](../../../backend/domains/knowledge/source_relation.py) | Lưu snapshot nguyên bản bất biến, chấm uy tín nguồn, quản lý danh sách nguồn tin cậy/không uy tín và thống kê theo tòa soạn |
| Truy xuất lai (Hybrid RAG) | [`backend/domains/knowledge/retrieval/`](../../../backend/domains/knowledge/retrieval/), [`hybrid.py`](../../../backend/domains/knowledge/hybrid.py), [`relevance.py`](../../../backend/domains/knowledge/relevance.py) | Kết hợp BM25 + vector embedding (RRF), lọc injection và chọn bằng chứng |
| Kiểm chứng & sửa khẳng định | [`backend/agent/verification.py`](../../../backend/agent/verification.py), [`backend/agent/evidence_policy.py`](../../../backend/agent/evidence_policy.py), [`backend/agent/retrieval.py`](../../../backend/agent/retrieval.py), [`backend/agent/supplemental_research.py`](../../../backend/agent/supplemental_research.py) | Tách khẳng định, đối chiếu bằng chứng, chính sách Tier A/B/C và nghiên cứu bổ sung khi thiếu căn cứ |
| Giao diện | [`src/pages/Knowledge.tsx`](../../../src/pages/Knowledge.tsx), [`src/SourceDetails.tsx`](../../../src/SourceDetails.tsx), [`src/EvidenceInspector.tsx`](../../../src/EvidenceInspector.tsx), [`src/features/research/`](../../../src/features/research/) | Kho tri thức, quản lý domain/URL, thống kê nguồn và panel soi chiếu bằng chứng từng khẳng định |
| Kiểm thử & eval | [`backend/tests/knowledge/`](../../../backend/tests/knowledge/), [`evals/knowledge/`](../../../evals/knowledge/), [`tests/e2e/source-management.spec.ts`](../../../tests/e2e/source-management.spec.ts) | Bộ test offline UC-02/UC-04, mini-web audit và kiểm thử giao diện quản lý nguồn |

## 3. Lưu ý kiểm thử và giới hạn

- Mọi số liệu đánh giá, phạm vi thử nghiệm và phần còn lại được trình bày chi tiết kèm điều kiện chạy lại trong [Báo cáo UC-02](bao-cao-uc-02.md) và [Báo cáo UC-04](bao-cao-uc-04.md).
- Bộ test offline chạy độc lập không đọc `.env` hay gọi provider thật; xem thêm hướng dẫn môi trường Docker/GPU và nhật ký triển khai từng đợt trong [hồ sơ `elaine-tran-24`](../../members/elaine-tran-24/README.md).
