# Domain 3: Soạn thảo và Làm mới Nội dung (Authoring & Refresh)

**Thành viên phụ trách chính:** Võ Thị Xuân Quỳnh (`wuindapoet`)  
**Các Use Case quản lý:**
- **UC-03:** Dàn ý và viết bài chuẩn GEO (Outline & Writing)
- **UC-08:** Làm mới bài viết cũ (Content Refresh & Revision)

**Tài liệu báo cáo chuẩn:**
- [Báo cáo UC-03: Lập dàn ý và viết bài chuẩn GEO](bao-cao-uc-03.md)
- [Báo cáo UC-08: Làm mới bài viết cũ](bao-cao-uc-08.md)
- [Hướng dẫn đánh giá online UC-08](ONLINE-EVALUATION.md)
- [Hồ sơ bàn giao cá nhân `wuindapoet`](../../members/wuindapoet/README.md)

---

## 1. Tổng quan nghiệp vụ

Domain 3 biến hồ sơ thương hiệu (Domain 1) và bằng chứng đã chọn (Domain 2) thành bản thảo chuẩn GEO, đồng thời quản lý quy trình làm mới bài đã xuất bản có diff và phê duyệt hai bước:

| Use case | Tác tử / Module | Tóm tắt triển khai |
| --- | --- | --- |
| **UC-03** | **Bé Mè** (dàn ý) & **Bé Gạo** (viết bản thảo) | Sinh `OutlinePlan`, viết theo từng batch mục (2 mục/batch), áp dụng cấu trúc Answer-First, FAQ, bảng/danh sách, trích dẫn `(sourceId, chunkId)` bắt buộc và hỗ trợ chạy bằng kho nguồn đã lưu. |
| **UC-08** | `backend/domains/authoring/` | Phân tích bài đã đăng, tạo đề xuất làm mới AI theo toàn bài hoặc từng phần chọn, hỗ trợ nguồn bổ sung riêng cho đề xuất, hiển thị diff cho reviewer duyệt/từ chối và khôi phục lịch sử phiên bản kèm nguồn cũ. |

## 2. Bản đồ mã nguồn và đối chiếu file cũ/mới

| File cũ / dùng chung | Nghiệp vụ | File mới / chức năng hiện tại | Ghi chú bàn giao |
| --- | --- | --- | --- |
| `backend/tools/trials/n4_live.py` | Runner chạy thử Writer trên dữ liệu mẫu | [`backend/agent/writer.py`](../../../backend/agent/writer.py) & [`workflow.py`](../../../backend/agent/workflow.py) vận hành luồng viết chính | Giữ runner phục vụ chạy thử tích hợp và lưu trace |
| `backend/api/articles.py` | Sửa và kiểm lại bản thảo | [`backend/domains/authoring/refresh_service.py`](../../../backend/domains/authoring/refresh_service.py), [`ai_refresh.py`](../../../backend/domains/authoring/ai_refresh.py), [`refresh_sources.py`](../../../backend/domains/authoring/refresh_sources.py) xử lý trọn luồng UC-08 | Giữ `edit`/`recheck` cho bản thảo và API adapter cho bài published |

| Thành phần | Vị trí file | Chức năng kỹ thuật |
| --- | --- | --- |
| **Frontend** | [`src/features/articles/ArticleComposer.tsx`](../../../src/features/articles/ArticleComposer.tsx), [`ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx), [`ArticleEditor.tsx`](../../../src/features/articles/ArticleEditor.tsx), [`AIRefreshForm.tsx`](../../../src/features/articles/AIRefreshForm.tsx), [`RefreshProposalPanel.tsx`](../../../src/features/articles/RefreshProposalPanel.tsx), [`ArticleRevisions.tsx`](../../../src/features/articles/ArticleRevisions.tsx) | Tạo bài, chọn nguồn, soạn thảo, gửi đề xuất làm mới, xem diff và khôi phục phiên bản |
| **API Endpoints** | [`backend/api/articles.py`](../../../backend/api/articles.py), [`backend/api/routers/articles.py`](../../../backend/api/routers/articles.py) | `POST /api/articles/{id}/run`, `/edit`, `/recheck`, `/revise`, `/refresh`, `/refresh-approve`, `/refresh-reject`, `/refresh-restore`, `GET /api/articles/{id}/refresh-sources` |
| **Core Logic** | [`backend/agent/writer.py`](../../../backend/agent/writer.py), [`writer_contracts.py`](../../../backend/agent/writer_contracts.py), [`workflow.py`](../../../backend/agent/workflow.py), [`backend/domains/authoring/`](../../../backend/domains/authoring/) | Pipeline lập dàn ý, batching viết bài, kiểm hợp đồng JSON và nghiệp vụ làm mới bài đã đăng |
| **Kiểm thử & Eval** | [`backend/tests/agent/test_n4_writer.py`](../../../backend/tests/agent/test_n4_writer.py), [`backend/tests/authoring/`](../../../backend/tests/authoring/), [`evals/authoring/README.md`](../../../evals/authoring/README.md), [`tests/e2e/article-composer.spec.ts`](../../../tests/e2e/article-composer.spec.ts), [`tests/e2e/authoring-refresh.spec.ts`](../../../tests/e2e/authoring-refresh.spec.ts) | Unit/API test, E2E giao diện và bộ 13 ca eval UC-08 offline |

---

Xem chi tiết kiểm thử và giới hạn tại [Báo cáo UC-03](bao-cao-uc-03.md) và [Báo cáo UC-08](bao-cao-uc-08.md).
