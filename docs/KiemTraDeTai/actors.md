# Vai trò người dùng của Folio

Xem [giao diện cho ba vai trò](09-giao-dien-ba-actor.md) để biết màn hình, quyền và luồng bàn giao đề xuất. Tham khảo [kiến trúc hiện hành](../architecture.md) và [yêu cầu UC-10](03-UseCases/UC-10-DuyetVaXuatBanWordPress.md).

## Hiện tại: ba vai trò trong workspace local

Ngày 28/10/2026: có tài khoản `writer / 123`, `reviewer / 123`, `admin / 123`; giữ `user / 123` với vai trò writer. Server kiểm quyền thao tác: writer tạo/sửa/chạy bài, reviewer duyệt/trả bài, admin chỉnh thương hiệu/tích hợp và đọc danh sách tài khoản. Approval mới ghi username reviewer thật; mọi gate chất lượng vẫn được giữ. `published` chỉ mở preview local, chưa đăng WordPress.

Đây là phân quyền vai trò cơ bản trên workspace local dùng chung, chưa lọc bài theo tác giả, chưa có tài khoản nhiều vai trò, quản lý vòng đời tài khoản hoặc snapshot gửi/rút duyệt đầy đủ. Các mục tiếp theo là thiết kế mở rộng; chính sách tự duyệt có cấu hình chưa được triển khai. Các màn hình minh họa tương lai nằm trong mục Xem trước giao diện ở development, dùng dữ liệu mẫu riêng.

## Đề xuất: ba vai trò, số người tùy cách vận hành

| Actor | Công việc chính | Quyền nên có |
| --- | --- | --- |
| Người viết bài (`writer`) | Nghiên cứu, tạo, sửa, gửi bài chờ duyệt | Làm việc trên bài của mình; riêng quyền writer không có quyền duyệt |
| Người duyệt/xuất bản (`reviewer`) | Xem bằng chứng, trả bài, duyệt phiên bản hiện hành và quyết định gửi WordPress | Không sửa nội dung trong lúc duyệt; mọi quyết định lưu người thực hiện và thời gian |
| Quản trị workspace (`admin`) | Quản lý tài khoản, cấu hình thương hiệu/provider, kết nối WordPress và quyền truy cập | Riêng admin không có quyền duyệt/xuất bản; không vượt gate |

**Luôn có ba vai trò trong ma trận quyền.** Nhóm có thể dùng ba người/tài khoản riêng, hoặc hai người/tài khoản khi reviewer kiêm admin. Thiết kế hỗ trợ tài khoản có nhiều vai trò ngay từ đầu; quyền phải được cấp rõ ràng và kiểm tra tại server.

Thiết kế mở rộng cho demo một người có thể dùng một tài khoản được cấp rõ `writer`, `reviewer`, `admin`. Hiện tại dùng các tài khoản riêng và đăng xuất để chuyển vai trò; chưa có cấp nhiều vai trò trên một tài khoản. Vẫn cần con người xác nhận và mọi gate chất lượng.

## Chính sách tự duyệt

Yêu cầu môn học đã đối chiếu trong UC-10 là **con người duyệt trước xuất bản**; chưa thấy yêu cầu người duyệt phải khác người viết. “Không tự duyệt” là chính sách sản phẩm bổ sung cho vận hành nhóm, không phải điều kiện môn học.

- Khi bật: server từ chối duyệt bài do chính người đó viết, kể cả tài khoản có cả writer và reviewer.
- Khi tắt để demo một người: tài khoản có quyền reviewer được tự xác nhận; vẫn kiểm đủ báo cáo, phiên bản và điều kiện xuất bản, ghi đúng người quyết định.
- Admin đổi chính sách phải có nhật ký. Thay đổi này không tự tạo hoặc khôi phục quyết định duyệt.

## Ưu tiên triển khai

Kiểm quyền từng API, lưu `created_by`/`approved_by` thật, snapshot gửi duyệt bất biến, nhật ký và cập nhật có kiểm tra xung đột. Duyệt gắn phiên bản nội dung; quyết định xuất bản gắn thêm website, URL/đối tượng và hành động đích. Giao diện ẩn nút chỉ là phần hiển thị.

Ưu tiên bàn giao đúng phiên bản và hoàn thiện các UC agent trước phần quản trị đầy đủ. Thêm ba vai trò không tự chứng minh agent hoàn thiện hơn.

Writer, Fact-checker và Editor **agent** là các thành phần tự động, khác với vai trò người dùng đăng nhập. WordPress là hệ thống bên ngoài; có thể là actor hệ thống trong sơ đồ use case, không tính vào ba vai trò người dùng ở đây.
