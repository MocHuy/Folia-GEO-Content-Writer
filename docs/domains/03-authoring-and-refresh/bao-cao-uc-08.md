# Báo cáo UC-08: Làm mới bài viết cũ (Content Refresh)

- **Thành viên phụ trách:** Võ Thị Xuân Quỳnh (`wuindapoet`)
- **Domain:** `03-authoring-and-refresh` (`backend/domains/authoring/`)
- **Đối chiếu cập nhật:** 16/12/2026

## 1. Mục tiêu và phạm vi

Hỗ trợ làm mới các bài viết đã xuất bản khi nguồn thông tin cũ đi, hồ sơ thương hiệu thay đổi hoặc cần bổ sung dữ liệu mới:

- Người viết (`writer`/`owner`) chọn phạm vi làm mới (**toàn bài** hoặc **các đoạn/mục cụ thể**), nhập yêu cầu và tùy chọn đính kèm nguồn đã lưu hoặc URL mới (tối đa 8 nguồn bổ sung, trong đó tối đa 5 URL mới tuân thủ policy domain/redirect/robots của Domain 2).
- Hệ thống phân tích, tạo **đề xuất làm mới (`RefreshProposal`)** kèm `findings`, bảng so sánh **diff trước/sau**, bằng chứng và phân loại hành động (`keep`, `patch`, `rewrite`).
- **Không ghi đè trực tiếp bài đang xuất bản:** Nội dung, nguồn đang gắn, hash, phiên bản và trạng thái duyệt của bài hiện tại được giữ nguyên trong suốt thời gian chờ reviewer quyết định.
- Khi reviewer chấp nhận đề xuất có thay đổi, server lưu snapshot bản cũ vào lịch sử phiên bản (`n5_revisions`), áp dụng nội dung/nguồn mới, tăng phiên bản, vô hiệu phê duyệt cũ và đưa bài về trạng thái `review` để kiểm chứng và duyệt lại.

## 2. Cơ chế kỹ thuật và quy tắc an toàn

1. **Phân tích và phân loại (`refresh_service.py`):**
   - Đối chiếu bài đã xuất bản với nguồn đã lưu và hồ sơ thương hiệu, phát hiện dấu hiệu lỗi thời và liên kết hỏng theo metadata đã lưu.
   - Phân loại `keep` / `patch` / `rewrite`: ngưỡng **30%** tính theo tỷ lệ *số đoạn thân bài thay đổi / tổng số đoạn thân bài* (không tính theo phần trăm số từ). Chế độ làm mới toàn bài có thể phân loại `rewrite` kể cả khi tỷ lệ thay đổi dưới 30%. Trường hợp `keep` xác nhận giữ nguyên không sinh phiên bản nội dung mới.
2. **Đề xuất làm mới bằng AI và quản lý nguồn riêng (`ai_refresh.py`, `refresh_sources.py`):**
   - `GET /api/articles/{id}/refresh-sources` trả danh sách nguồn hợp lệ cùng tòa soạn để chọn.
   - `POST /api/articles/{id}/refresh` với `mode=ai`, `scope=all|selected`, `locations`, `instruction`, `savedSources`, `sourceUrls` chạy model ngoài workspace lock, chốt snapshot nguồn riêng cho đề xuất mà không sửa bài gốc.
3. **Chốt chặn duyệt và khôi phục phiên bản (`articles.py`, `publication_repository.py`):**
   - Kiểm quyền phía server (`writer` tạo đề xuất, `reviewer` chấp nhận/từ chối, `owner` có cả hai quyền); chỉ áp dụng đề xuất đã lưu theo `proposalId`.
   - Kiểm tra xung đột phiên bản (`contentVersion`, `contentHash`), nguồn, membership và hồ sơ thương hiệu để chặn đề xuất lỗi thời.
   - Khi từ chối (`refresh-reject`), giữ nguyên hoàn toàn nội dung và nguồn hiện tại.
   - Cho phép xem lịch sử và khôi phục (`refresh-restore`) một phiên bản cũ kèm đúng bộ nguồn/snapshot lịch sử; khôi phục tạo phiên bản mới ở trạng thái `review`, không xóa lịch sử cũ.

## 3. Bản đồ mã nguồn chính

| Thành phần | Vị trí file | Vai trò |
| --- | --- | --- |
| Nghiệp vụ làm mới & phân loại | [`backend/domains/authoring/refresh_service.py`](../../../backend/domains/authoring/refresh_service.py) | Phân tích, tính diff, phân loại `keep`/`patch`/`rewrite`, áp dụng/từ chối và khôi phục |
| Đề xuất AI theo phạm vi | [`backend/domains/authoring/ai_refresh.py`](../../../backend/domains/authoring/ai_refresh.py) | Gọi model tạo bản sửa theo vị trí chọn, kiểm schema và gắn trích dẫn |
| Nguồn riêng cho đề xuất | [`backend/domains/authoring/refresh_sources.py`](../../../backend/domains/authoring/refresh_sources.py) | Chọn snapshot cùng tòa soạn, tải URL theo policy knowledge và gắn nguồn khi duyệt |
| API & lưu trữ revision | [`backend/api/articles.py`](../../../backend/api/articles.py), [`backend/api/routers/articles.py`](../../../backend/api/routers/articles.py), [`backend/storage/publication_repository.py`](../../../backend/storage/publication_repository.py) | Endpoints `refresh`, `refresh-sources`, `refresh-approve`, `refresh-reject`, `refresh-restore` và lưu snapshot nguồn cùng revision |
| Giao diện người dùng | [`src/features/articles/AIRefreshForm.tsx`](../../../src/features/articles/AIRefreshForm.tsx), [`RefreshProposalPanel.tsx`](../../../src/features/articles/RefreshProposalPanel.tsx), [`ArticleRevisions.tsx`](../../../src/features/articles/ArticleRevisions.tsx), [`ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx) | Biểu mẫu chọn phạm vi/nguồn, bảng xem diff và duyệt/từ chối, lịch sử khôi phục phiên bản |
| Kiểm thử & eval | [`backend/tests/authoring/test_authoring_refresh.py`](../../../backend/tests/authoring/test_authoring_refresh.py), [`test_ai_refresh.py`](../../../backend/tests/authoring/test_ai_refresh.py), [`test_refresh_sources.py`](../../../backend/tests/authoring/test_refresh_sources.py), [`test_refresh_evaluation.py`](../../../backend/tests/authoring/test_refresh_evaluation.py), [`backend/tools/evaluations/eval_authoring.py`](../../../backend/tools/evaluations/eval_authoring.py), [`tests/e2e/authoring-refresh.spec.ts`](../../../tests/e2e/authoring-refresh.spec.ts) | Unit/API test, E2E trình duyệt và bộ eval UC-08 offline tích hợp vào `npm run eval` |

## 4. Kết quả kiểm thử và đánh giá

- **Backend unit/integration tests (offline, đợt 12/12/2026):**
  - **54 ca** UC-08/revision đạt (`test_authoring_refresh.py`, `test_ai_refresh.py`, `test_refresh_sources.py`, `test_refresh_evaluation.py`).
  - **53 ca** hồi quy nguồn và xuất bản đạt.
- **Eval nghiệp vụ offline (`npm run eval` → mục `authoring` / trang Quản trị → Đánh giá UC → UC-08):**
  - Bộ **13 ca offline** tại [`evals/authoring/README.md`](../../../evals/authoring/README.md) kiểm diff toàn bài/một phần, giữ nguyên bài khi chờ duyệt, quyền writer/reviewer, từ chối, xung đột, đầu ra giả lập lỗi, thiếu bằng chứng, nguồn bổ sung và khôi phục lịch sử.
- **Kiểm thử giao diện E2E (`tests/e2e/authoring-refresh.spec.ts`):**
  - **5 ca giao diện Chrome đạt** (chọn nguồn/URL, chờ reviewer, từ chối, sửa nhiều trường và xem báo cáo eval).
- **Đánh giá online bằng bộ ca cố định:** xem hướng dẫn và quy trình chạy riêng tại [ONLINE-EVALUATION.md](ONLINE-EVALUATION.md).
- **Giới hạn ghi nhận:**
  - Phát hiện liên kết lỗi trong bước phân tích dựa trên metadata đã lưu, không quét trực tiếp toàn bộ URL ngoài Internet.
  - Kết quả từ stub và bộ eval offline chỉ xác minh tính đúng đắn của quy tắc nghiệp vụ/cổng kiểm soát, không thay thế cho đánh giá chất lượng sinh văn bản của model thật.

---

Xem thêm: [Báo cáo UC-03](bao-cao-uc-03.md) · [Đánh giá online UC-08](ONLINE-EVALUATION.md) · [Tổng quan Domain 3](README.md) · [Hồ sơ cá nhân `wuindapoet`](../../members/wuindapoet/README.md)
