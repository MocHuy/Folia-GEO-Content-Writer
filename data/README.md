# Dữ liệu mẫu của dự án

Thư mục này được quản lý phiên bản để clone repo có đủ fixture, schema đầu ra và snapshot cho demo/kiểm thử offline.

| Thư mục | Vai trò |
| --- | --- |
| `runtime/` | Fixture khởi tạo workspace, brief/prompt mẫu và schema đầu ra. Tên thư mục không có nghĩa đây là dữ liệu người dùng sinh ra khi chạy. |
| `mini-web-seed/` | Snapshot web đã đóng băng và nhãn evaluator phục vụ kiểm thử; phần này chiếm phần lớn dung lượng. Nhãn chỉ dùng cho evaluator. |
| `mini-web-uc07/`, `brand/` | Dữ liệu mẫu cho các tình huống đánh giá thương hiệu. |

Dữ liệu chạy, kết quả crawl mới, cache model, báo cáo và log phải ghi vào `.local/` đã được `.gitignore` bỏ qua. `scripts/build_mini_web.py` mặc định xuất vào `.local/mini-web`; mini-web sao chép seed vào vùng chạy riêng.

Không ignore toàn bộ `data/`, không ghi đè snapshot mẫu mỗi lần chạy và không đặt secret tại đây. Muốn cập nhật bộ mẫu cần thực hiện có chủ đích cùng các kiểm tra liên quan.
