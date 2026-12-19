# Nhật ký cập nhật UC-03 và UC-08 (`wuindapoet`)

Tách từ báo cáo cá nhân để giữ `README.md` gọn gàng, lưu giữ đầy đủ lịch sử các đợt hoàn thiện của Domain 3.

## Đợt 12/12/2026 — UC-08: Nguồn riêng cho đề xuất làm mới

- Writer mở bài đã đăng, chọn toàn bài/phần cần sửa, nhập yêu cầu và chọn tài liệu đã lưu hoặc URL mới (tối đa 8 nguồn bổ sung, gồm tối đa 5 URL tuân thủ policy domain, redirect và robots của Domain 2).
- Máy chủ chốt snapshot nguồn riêng cho đề xuất; nội dung, nguồn đang gắn, hash, phiên bản và phê duyệt của bài giữ nguyên trong lúc chờ.
- Reviewer xem diff, đoạn bằng chứng và danh sách nguồn bổ sung. Duyệt mới áp dụng nội dung/nguồn, lưu bản cũ, tăng phiên bản và đưa bài về `review`. Từ chối giữ nguyên bài đã đăng.
- File chính: `backend/domains/authoring/refresh_sources.py`, `backend/api/articles.py`, `backend/storage/publication_repository.py`, `src/features/articles/AIRefreshForm.tsx`, `src/features/articles/RefreshProposalPanel.tsx`.
- Kiểm thử: **54 ca** UC-08/revision đạt; **53 ca** hồi quy nguồn & xuất bản đạt; **5 ca** E2E Chrome đạt; bộ eval UC-08 đạt **13 ca offline**.

## Đợt 11/12/2026 — UC-03: Chạy với kho nguồn đã lưu & báo cáo eval UC-08

- Form tạo bài bổ sung lựa chọn tìm thêm trên web hoặc dùng kho nguồn đã lưu (không bắt buộc cấu hình tìm kiếm web).
- Tạo bài trực tiếp dùng các nguồn thương hiệu dùng chung trong workspace; muốn gắn nguồn riêng thì lưu bản nháp, gắn tài liệu rồi chạy bài.
- Giữ điều kiện tối thiểu 30 câu hỏi khách hàng và nguyên cụm từ khóa chính trong tiêu đề, mô tả SEO và H2 đầu.
- Bổ sung `backend/tools/evaluations/eval_authoring.py` và nối vào `npm run eval` (hiển thị trên trang Quản trị → Đánh giá UC → UC-08).
- Kiểm thử: **77 test writer** đạt; **6 ca E2E composer** bằng Chrome đạt.

## Đợt 23/11/2026 — Bàn giao N6.3 ban đầu

- Rà soát trọn luồng UC-03 (tạo bài → workflow → outline → Writer) và xác nhận giữ `backend/tools/trials/n4_live.py` phục vụ chạy thử tích hợp.
- Triển khai lõi UC-08 (`backend/domains/authoring/refresh_service.py`) với phân loại `keep`/`patch`/`rewrite` (ngưỡng 30% số đoạn thân bài), duyệt/từ chối và khôi phục revision.
