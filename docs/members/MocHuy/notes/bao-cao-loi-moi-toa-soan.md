# Báo cáo luồng mời cộng tác viên tòa soạn

## Thay đổi trên giao diện

- **Hồ sơ** hiển thị tên tài khoản dạng `@user` bên dưới tên hiển thị. Tài khoản chưa có tòa soạn có thể mở Hồ sơ từ nút **Xem tên tài khoản** ở Trang chủ.
- Chủ tòa soạn bấm **Thành viên** từ danh sách tòa soạn hoặc từ thanh công cụ trong màn hình bài viết. Hộp thoại có dấu `@` trước ô **Tên tài khoản**. Có thể nhập `user` hoặc dán `@user` từ Hồ sơ. Sau khi gửi, hộp thoại báo đang chờ xác nhận. Chủ tòa soạn quản lý vai trò và quyền đăng của thành viên đã tham gia tại đây.
- Trước khi gửi lời mời, chọn **Người viết**, **Người duyệt** hoặc **Biên tập trưởng**. Người viết tạo và sửa bản thảo. Người duyệt bình luận, duyệt và đăng bài. Biên tập trưởng đảm nhận cả hai nhóm công việc biên tập. Quyền mời và thay đổi vai trò thành viên thuộc về chủ tòa soạn.
- Chuông **Thông báo** trên thanh điều hướng hiển thị số lời mời đang chờ. Mỗi lời mời có tên tòa soạn, người mời, vai trò, quyền đăng nếu có và hai nút **Chấp nhận** hoặc **Từ chối**.
- Khi chấp nhận, Folia mở danh sách bài của tòa soạn vừa tham gia. Mục **Tòa soạn** hiển thị vai trò của thành viên, với nhãn **Cộng tác viên** cho người viết.

## File đã thay đổi

| File | Phần phụ trách |
| --- | --- |
| [NewsroomMembers.tsx](../../../../src/features/newsrooms/members/NewsroomMembers.tsx) | Nút Thành viên, hộp thoại gửi lời mời và quản lý quyền thành viên. |
| [InvitationNotifications.tsx](../../../../src/features/newsrooms/members/InvitationNotifications.tsx) | Chuông, số lời mời, danh sách thông báo và thao tác phản hồi. |
| [newsroom-members.css](../../../../src/features/newsrooms/members/newsroom-members.css) | CSS của khu vực thành viên, dấu `@` trước ô nhập và thông báo. |
| [App.tsx](../../../../src/App.tsx) | Gắn chuông vào thanh đầu trang, nút Thành viên vào màn hình bài viết và điều hướng sau khi chấp nhận. |
| [Newsrooms.tsx](../../../../src/features/dashboard/Newsrooms.tsx), [Profile.tsx](../../../../src/features/dashboard/Profile.tsx), [WorkspaceHome.tsx](../../../../src/features/dashboard/WorkspaceHome.tsx) | Gắn nút trên danh sách tòa soạn, hiện vai trò Cộng tác viên và dẫn đến tên tài khoản trong Hồ sơ. |
| [dashboard.css](../../../../src/features/dashboard/dashboard.css) | Bỏ kiểu trình bày của nút sao chép tên tài khoản cũ trên Trang chủ. |
| [newsrooms.py](../../../../backend/domains/newsroom/service.py) | Tìm người nhận theo tên tài khoản, lưu lời mời và kiểm quyền trước khi tạo membership. |

## Kiểm thử với hai tài khoản

1. Tài khoản B mở **Hồ sơ** và sao chép tên tài khoản dạng `@user`.
2. Tài khoản A mở tòa soạn mình sở hữu, chọn **Thành viên**, nhập tên tài khoản B và chọn vai trò trước khi gửi.
3. Tài khoản B mở chuông **Thông báo**, xem vai trò và bấm **Chấp nhận**. Kiểm tra Folia mở đúng tòa soạn và cấp đúng quyền đã chọn.

Kịch bản Chrome kiểm tra lời mời Biên tập trưởng. Kiểm thử API đối chiếu ba vai trò, quyền viết của Biên tập trưởng, quyền bình luận của Người duyệt và giới hạn quản lý thành viên. Biên tập trưởng duyệt rồi đăng qua WordPress giả lập. Kiểm thử PostgreSQL xác nhận lời mời cũ giữ vai trò và quyền đăng sau khi cập nhật bảng lời mời.

Phần giao diện hiện dùng nút và hộp thoại có sẵn của Folia. Có thể chỉnh cách trình bày trực tiếp trong thư mục `src/features/newsrooms/members/`.
