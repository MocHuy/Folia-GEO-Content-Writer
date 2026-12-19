# N6.4 · Cải thiện eval UC-05 và UC-09

| UC | Thay đổi | Kiểm chứng |
| --- | --- | --- |
| UC-09 | Bổ sung ca tắt tiến trình khi đang viết bài 3/8 và dấu mốc khởi động lại trong lịch sử bài. Eval ghi nhớ với Bé Gạo kiểm qua ba phiên sau khi lưu, sửa và xóa. | 8/8 ca offline. Ca tắt tiến trình giữ nguyên lịch sử, checkpoint và hai bài đã hoàn tất. Lượt model trên bộ ghi nhớ đạt 3/3 phiên trong 3 lượt gọi. |
| UC-05 | Thêm bài bảo quản cà phê để đủ 10 bài cài lỗi và một bài đối chứng. Báo riêng lỗi bỏ sót, sai vị trí và đúng vị trí cho cả phép chấm bằng luật và model. | 11/11 ca offline khớp luật. Pro đồng thuận 56/66 với nhãn dự kiến và chỉ đúng vị trí 5/8 lỗi cần đọc hiểu. |

Dữ liệu mẫu nằm trong [evals/editorial](../../../../evals/editorial/README.md). Bộ chấm nằm trong [backend/domains/editorial](../../../../backend/domains/editorial/), còn panel kết quả thuộc [giao diện quản trị](../../../../src/features/admin/). Chi tiết cách chạy, kết quả model và các tiêu chí còn thiếu nằm trong [báo cáo UC-05](../../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) và [báo cáo UC-09](../../../domains/04-editorial-and-lifecycle/bao-cao-uc-09.md).

Kiểm thử toàn backend có 1.031 test đạt và một test bỏ qua. Build frontend và ca Playwright cho trang Đánh giá UC đều đạt.

Màn đọc UC-05 mở đầy đủ bài mẫu, liên kết nhận xét với vị trí được tô và có nút chấm riêng từng bài bằng model. Giao diện hiển thị vị trí phát hiện và vị trí theo nhãn mẫu bằng dấu khác nhau. Xem [cách sử dụng](../../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md#đọc-bài-và-kiểm-tra-vị-trí).
