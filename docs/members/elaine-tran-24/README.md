# Hồ sơ bàn giao: Trần Ánh Dương (`elaine-tran-24`)

- **Phụ trách chính:** Domain 2 — Kho tri thức và Kiểm chứng (`UC-02`, `UC-04`)
- **Hạ tầng dùng chung:** Hybrid Retrieval Engine (`backend/domains/knowledge/retrieval/`), quản lý snapshot/chính sách nguồn và cơ chế model fallback
- **Giao diện phụ trách:** Kho tri thức & quản lý nguồn (`src/pages/Knowledge.tsx`, `src/features/research/`), panel kiểm chứng bằng chứng (`src/EvidenceInspector.tsx`), trang giới thiệu & đăng nhập (`src/features/public/`)

---

## 1. Báo cáo UC và kết quả kiểm thử

| Use case | Phạm vi đã triển khai | Kết quả kiểm thử (chi tiết trong báo cáo UC) | Báo cáo chuẩn |
| --- | --- | --- | --- |
| **UC-02** | Tìm kiếm web 2 giai đoạn (khám phá tự do qua DNS/Safe Browsing/robots + nghiên cứu allowlist), lưu snapshot bất biến, truy xuất lai BM25 + vector RRF, chấm uy tín nguồn (`Bé Tiêu` & `Bé Bắp`), quản lý nguồn & thống kê trích dẫn | Bộ test tập trung UC-02 đạt **149+ test offline**; bộ quản lý nguồn đạt **74 test backend** + **2 ca E2E**; xây dựng tập mini-web thật (73 trang thật + 10 trang bẫy) phục vụ đo chéo UC-02/UC-07 | [Báo cáo UC-02](../../domains/02-knowledge-and-verification/bao-cao-uc-02.md) |
| **UC-04** | Tách khẳng định nguyên tử theo lô, đối chiếu bằng chứng (`Bé Đậu`), chính sách nguồn Tier A / ≥ 2 Tier B độc lập cho số liệu, phát hiện mâu thuẫn phạm vi, tìm bằng chứng bổ sung và vòng sửa bài có giới hạn | Bộ test & eval UC-04 offline kiểm chứng extraction, entailment, chống prompt-injection, kiểm tra tính độc lập nguồn và vòng sửa claim (chi tiết từng chỉ số trong báo cáo UC-04) | [Báo cáo UC-04](../../domains/02-knowledge-and-verification/bao-cao-uc-04.md) |

## 2. Đóng góp chính theo hạng mục

| Hạng mục | Mô tả phần việc | Mã nguồn chính |
| --- | --- | --- |
| **Khám phá & thu thập web (UC-02)** | Khám phá tự do, kiểm tra Safe Browsing/DNS/robots, tải trang có timeout/retry, sinh truy vấn và nghiên cứu bổ sung | [`backend/domains/knowledge/discovery.py`](../../../backend/domains/knowledge/discovery.py), [`research.py`](../../../backend/domains/knowledge/research.py), [`research_fetch.py`](../../../backend/domains/knowledge/research_fetch.py), [`backend/agent/supplemental_research.py`](../../../backend/agent/supplemental_research.py) |
| **Kho snapshot, uy tín & quản lý nguồn** | Lưu snapshot bất biến, chấm uy tín URL có trích dẫn, phân loại nguồn tin cậy/không uy tín và thống kê trích dẫn theo bài/tòa soạn | [`backend/domains/knowledge/source_repository.py`](../../../backend/domains/knowledge/source_repository.py), [`source_management.py`](../../../backend/domains/knowledge/source_management.py), [`source_credibility.py`](../../../backend/domains/knowledge/source_credibility.py), [`src/features/research/`](../../../src/features/research/) |
| **Hybrid Retrieval (BM25 + Vector RRF)** | Lập chỉ mục kép, truy xuất lai RRF, lọc đoạn nghi vấn prompt-injection và chọn đoạn bằng chứng liên quan | [`backend/domains/knowledge/retrieval/`](../../../backend/domains/knowledge/retrieval/), [`hybrid.py`](../../../backend/domains/knowledge/hybrid.py), [`relevance.py`](../../../backend/domains/knowledge/relevance.py) |
| **Kiểm chứng khẳng định (UC-04) & Fallback** | Tách khẳng định, đối chiếu bằng chứng, chính sách Tier A/B/C, vòng sửa bài, giới hạn ngân sách theo giai đoạn và chuyển provider dự phòng | [`backend/agent/verification.py`](../../../backend/agent/verification.py), [`evidence_policy.py`](../../../backend/agent/evidence_policy.py), [`run_budget.py`](../../../backend/agent/run_budget.py), [`src/EvidenceInspector.tsx`](../../../src/EvidenceInspector.tsx) |

## 3. Mục lục tài liệu và ghi chú cá nhân

- **Tài liệu domain:** [Tổng quan Domain 2](../../domains/02-knowledge-and-verification/README.md) · [Báo cáo UC-02](../../domains/02-knowledge-and-verification/bao-cao-uc-02.md) · [Báo cáo UC-04](../../domains/02-knowledge-and-verification/bao-cao-uc-04.md) · [Cập nhật quản lý nguồn 04/12](../../domains/02-knowledge-and-verification/source-management-update-2026-12-04.md)
- **Nhật ký triển khai theo đợt (`notes/`):**
  - [01 — Tìm kiếm tự do trước allowlist](notes/01-search-tu-do.md)
  - [02 — Phạm vi kho tri thức theo tòa soạn và bài viết](notes/02-pham-vi-kho-tri-thuc.md)
  - [03 — Quản lý nguồn và thống kê](notes/03-quan-ly-nguon-thong-ke.md)
  - [04 — Nối luồng nghiên cứu vào workflow](notes/04-research-integration.md)
  - [05 — Cơ chế fallback model khi dịch vụ AI chính lỗi](notes/05-model-fallback.md)
  - [06a — Hướng dẫn mini-web](notes/06-mini-web.md)
  - [06b — Nghiên cứu nguồn, chấm uy tín và chính sách thương hiệu](notes/06b-uc2-uc4-source-review-update.md)
  - [07 — Kiểm chứng, sửa câu và quyền chủ động của người dùng](notes/07-uc4-claim-review-and-user-control.md)
  - [08 — Khôi phục eval UC-02/UC-04 và mini-web](notes/08-uc2-uc4-miniweb-eval-and-commit-scope.md)
  - [09 — Đồng bộ main và hoàn thiện UC-02/UC-04](notes/09-sync-main-and-uc2-uc4-refinements.md)
  - [Ghi chú Docker, GPU và ngân sách AI](notes/huong-dan-docker-va-ngan-sach.md)

## 4. Trọng tâm trình bày bảo vệ

- Cơ chế bảo vệ hai lớp khi thu thập web (DNS công khai, Safe Browsing, kiểm tra truy cập sau redirect, snapshot bất biến, bộ lọc prompt-injection) và cách ly kho nguồn theo tòa soạn/bài viết.
- Vai trò độc lập của **Bé Tiêu** (tìm), **Bé Bắp** (kiểm duyệt & lọc), **Bé Đậu** (kiểm chứng từng khẳng định); vì sao điểm uy tín nguồn cao không thay thế bằng chứng trực tiếp cho từng phát biểu số liệu.
