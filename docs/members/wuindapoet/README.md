# Hồ sơ bàn giao: Võ Thị Xuân Quỳnh (`wuindapoet`)

- **Phụ trách chính:** Domain 3 — Soạn thảo và Làm mới Nội dung (`UC-03`, `UC-08`)
- **Hạ tầng dùng chung:** Điều phối trạng thái tác tử (`backend/agent/workflow.py`)
- **Giao diện phụ trách:** Màn hình bên trong tòa soạn và chi tiết/soạn thảo bài viết (`src/features/articles/`)

---

## 1. Báo cáo UC và kết quả kiểm thử

| Use case | Phạm vi đã triển khai | Kết quả kiểm thử | Báo cáo chuẩn |
| --- | --- | --- | --- |
| **UC-03** | Rà soát và hoàn thiện luồng lập dàn ý (`Bé Mè`) → viết theo batch (`Bé Gạo`), ràng buộc JSON Schema/citation, hỗ trợ chạy bằng kho nguồn đã lưu và cổng kiểm tra 30 câu hỏi trước khi tạo bài | **77 test writer** đạt (`test_n4_writer.py`, `test_writer_contract.py`); **6 ca E2E** giao diện composer đạt; **10/10 ca** luật bản thảo offline (`npm run eval`) | [Báo cáo UC-03](../../domains/03-authoring-and-refresh/bao-cao-uc-03.md) |
| **UC-08** | Triển khai trọn luồng làm mới bài đã đăng (`keep`/`patch`/`rewrite` ngưỡng 30% số đoạn), đề xuất AI toàn bài/một phần, nguồn bổ sung riêng cho đề xuất, bảng diff duyệt bởi reviewer và khôi phục revision kèm nguồn cũ | **54 ca** UC-08/revision + **53 ca** hồi quy nguồn/xuất bản đạt; **5 ca E2E** Chrome đạt; **13 ca eval UC-08 offline** tích hợp vào `npm run eval` | [Báo cáo UC-08](../../domains/03-authoring-and-refresh/bao-cao-uc-08.md) |

## 2. Đóng góp chính theo hạng mục

| Hạng mục | Mô tả phần việc | Mã nguồn chính |
| --- | --- | --- |
| **Lập dàn ý & Viết bài GEO (UC-03)** | Sinh `OutlinePlan`, viết theo batch 2 mục, giữ cấu trúc Answer-First/FAQ, kiểm hợp đồng JSON và xử lý lỗi cắt token | [`backend/agent/writer.py`](../../../backend/agent/writer.py), [`writer_contracts.py`](../../../backend/agent/writer_contracts.py), [`workflow.py`](../../../backend/agent/workflow.py), [`backend/tools/trials/n4_live.py`](../../../backend/tools/trials/n4_live.py) |
| **Làm mới bài viết cũ (UC-08)** | Phân tích độ cũ, sinh bản sửa AI theo phạm vi, quản lý nguồn/snapshot riêng cho đề xuất, áp dụng/từ chối và khôi phục lịch sử | [`backend/domains/authoring/refresh_service.py`](../../../backend/domains/authoring/refresh_service.py), [`ai_refresh.py`](../../../backend/domains/authoring/ai_refresh.py), [`refresh_sources.py`](../../../backend/domains/authoring/refresh_sources.py) |
| **Giao diện soạn thảo & Làm mới** | Form tạo bài hỗ trợ kho nguồn đã lưu, trình soạn thảo, biểu mẫu làm mới AI, bảng xem diff và lịch sử phiên bản | [`src/features/articles/ArticleComposer.tsx`](../../../src/features/articles/ArticleComposer.tsx), [`ArticleEditor.tsx`](../../../src/features/articles/ArticleEditor.tsx), [`AIRefreshForm.tsx`](../../../src/features/articles/AIRefreshForm.tsx), [`RefreshProposalPanel.tsx`](../../../src/features/articles/RefreshProposalPanel.tsx), [`ArticleRevisions.tsx`](../../../src/features/articles/ArticleRevisions.tsx) |
| **Kiểm thử & Đánh giá** | Bộ test nghiệp vụ/AI/nguồn UC-08, E2E giao diện và bộ eval UC-08 offline/online | [`backend/tests/authoring/`](../../../backend/tests/authoring/), [`backend/tools/evaluations/eval_authoring.py`](../../../backend/tools/evaluations/eval_authoring.py), [`evals/authoring/README.md`](../../../evals/authoring/README.md) |

## 3. Mục lục tài liệu và ghi chú cá nhân

- **Tài liệu domain:** [Tổng quan Domain 3](../../domains/03-authoring-and-refresh/README.md) · [Báo cáo UC-03](../../domains/03-authoring-and-refresh/bao-cao-uc-03.md) · [Báo cáo UC-08](../../domains/03-authoring-and-refresh/bao-cao-uc-08.md) · [Đánh giá online UC-08](../../domains/03-authoring-and-refresh/ONLINE-EVALUATION.md)
- **Ghi chú cá nhân (`notes/`):**
  - [Phạm vi phụ trách chi tiết UC-03 và UC-08](notes/pham-vi-uc-03-uc-08.md)
  - [Nhật ký cập nhật các đợt triển khai](notes/nhat-ky-cap-nhat.md)

## 4. Trọng tâm trình bày bảo vệ

- Vì sao Writer viết theo từng batch (tránh cắt cụt token và giữ đúng schema citation), cùng ý nghĩa của cấu trúc **Answer-First** cho GEO.
- Nguyên tắc an toàn của **UC-08**: bài đang xuất bản và nguồn đang gắn được giữ nguyên khi chờ duyệt; chấp nhận đề xuất tạo phiên bản mới ở trạng thái `review` (không tự xuất bản lại) và có thể khôi phục phiên bản cũ kèm snapshot nguồn lịch sử.
