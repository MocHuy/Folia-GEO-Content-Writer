# Soạn thảo và làm mới bài viết

N6.3 phụ trách UC-03 và UC-08. Đặt bộ ca mới theo từng UC tại đây.

[Bộ ca quy tắc bản thảo](../n4.json) đang được dùng bởi `npm run eval`. Mỗi ca thay đổi một bài mẫu rồi kiểm luật offline.

## UC08: Làm mới bài

Chạy `npm run eval`, mở **Quản trị → Đánh giá UC → Soạn thảo và làm mới bài → UC-08**, rồi chọn **Tải lại**.
Kết quả từng ca được sinh từ `backend/tools/evaluations/eval_authoring.py`, lưu trong mục `refresh` của `.local/eval-report.json`.
Giao diện đọc báo cáo này, không tự chạy model hoặc ghi vào bài đang sử dụng.

13 ca kiểm: số liệu cũ, metadata liên kết lỗi, giữ nguyên bài, diff phần được chọn, diff toàn bài,
writer không tự duyệt, reviewer duyệt và lưu phiên bản, từ chối, xung đột nội dung,
đầu ra giả lập sai cấu trúc, thiếu bằng chứng và hai ca duyệt/từ chối snapshot nguồn mới.
Ca không đạt làm lệnh eval trả mã lỗi.

Đây là bộ kiểm nghiệp vụ offline với đầu ra giả lập, không đọc `.env`, không gọi model hoặc tìm kiếm.
Không dùng kết quả này làm thước đo chất lượng AI, kết quả kiểm liên kết thật hoặc nghiệm thu toàn UC08.
Các ca API bổ sung nguồn đã lưu/URL nằm tại `backend/tests/authoring/test_refresh_sources.py`.
Kiểm thử URL dùng nguồn và client giả lập, không xác nhận đã tải trang thật hoặc đo chất lượng AI.
