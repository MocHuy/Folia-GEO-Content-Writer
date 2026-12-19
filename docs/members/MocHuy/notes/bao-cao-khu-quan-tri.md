# Báo cáo khu quản trị Folia · 18/11/2026

Tài khoản admin mở thẳng khu quản trị. Phần giao diện dùng [AdminWorkspace](../../../../src/features/admin/AdminWorkspace.tsx). Quyền trên các API được kiểm tra theo vai trò tài khoản ở [máy chủ](../../../../backend/security/auth.py).

| Mục | Phần đã làm | Cách kiểm lại |
| --- | --- | --- |
| Người dùng | Xem danh sách, tìm theo tên và kết thúc các phiên của tài khoản thường. Người dùng có thể đăng nhập lại. | Đăng nhập hai tài khoản trong hai phiên trình duyệt. Dùng admin kết thúc phiên của tài khoản thường rồi thử tải lại trang bằng tài khoản đó. |
| Quản lý agent | Xem năm agent, nhiệm vụ, model mặc định và trạng thái cấu hình tìm nguồn web. Số bài đang chạy lấy tại thời điểm tải. Số lỗi lấy từ các lỗi xử lý bài trong nhật ký gần đây. | Mở **Quản lý agent** và bấm liên kết UC-05 ở dòng Bé Cám để mở chi tiết đánh giá. Dùng **Tải lại** để cập nhật số liệu. [Giao diện](../../../../src/features/admin/Agents.tsx) · [API](../../../../backend/api/routers/admin.py) |
| Nhật ký lỗi | Hiển thị tối đa 200 lỗi API từ HTTP 500 trở lên và lỗi xử lý bài kể từ lúc backend khởi động. Mỗi dòng có thời gian, bước xử lý và mã lỗi. | Dùng ca lỗi trong [test backend](../../../../backend/tests/security/test_auth_storage.py) để kiểm báo cáo eval sai định dạng trả 503 và xuất hiện trong nhật ký. |
| Đánh giá UC | Liệt kê 11 UC theo [ma trận đồ án](../../../README.md#tra-nhanh-11-use-case-uc-01--uc-11). Chọn một dòng để xem kết quả hoặc mở UC tương ứng từ trang Quản lý agent. UC-05 có bộ 10 bài thử và nút đánh giá bằng model. | Chạy `npm run eval` để kiểm offline. Xem [báo cáo UC-05](../../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) để chạy Bé Cám trên bộ mẫu. |

Khu quản trị tích hợp giao diện và vận hành chung. Phần chấm bài của Bé Cám thuộc UC-05. Cấu hình model và tìm nguồn web được quản lý ở backend. Trang Quản lý agent đọc trạng thái cấu hình và số liệu, giữ nguyên quyền truy cập giữa các tòa soạn.

Danh sách UC và các loại kiểm thử được khai báo trong [giao diện Đánh giá UC](../../../../src/features/admin/AdminReports.tsx) theo [ma trận đồ án](../../../README.md#tra-nhanh-11-use-case-uc-01--uc-11). [Bộ chạy offline](../../../../backend/tools/evaluations/offline.py) đọc `evals/gold.json`, `evals/n4.json` và `evals/editorial/uc-05/cases.json` rồi ghi kết quả vào `.local/eval-report.json`. Trang ghép kết quả vào các UC tương ứng.

## Kiểm tra

- Backend có 994 test đạt và 1 test bỏ qua. Frontend build thành công.
- Bốn test trình duyệt trong `publishing.spec.ts` đạt, gồm luồng **Quản lý agent** mở thẳng UC-05, giao diện trên điện thoại và kiểm tra quyền admin.
- Eval offline có 6/6 ca tìm nguồn, 10/10 ca quy tắc bản thảo và 12/12 ca kiểm chứng đạt, với 0 lần gọi model.
