# Tập dùng WordPress trước khi nối Folio

Cập nhật 06/11/2026. Bạn chưa có site thử nghiệm; mục tiêu đầu tiên là tạo site và lưu một bài nháp. Phần code N5 đã có thể chạy demo offline trong lúc bạn làm quen.

## WordPress đứng ở đâu trong project?

**Folio** là nơi nhập yêu cầu, tìm nguồn, viết/kiểm tra bài và cho reviewer duyệt. **WordPress** là nơi nhận bản nháp và hiển thị bài sau khi được xác nhận xuất bản. Ví dụ: Folio chuẩn bị bài “Cách pha trà tại nhà”, WordPress lưu bài đó trong danh sách Posts rồi cung cấp trang đọc cho người xem khi publish.

Backend Folio hiện dùng kết nối **WordPress.com**. Bắt đầu thực hành trên dịch vụ này để khớp luồng tích hợp đang có.

## Buổi tập đầu tiên

1. Tạo tài khoản/site từ [WordPress.com Free](https://wordpress.com/free/). Chọn gói Free và địa chỉ dạng `ten-site.wordpress.com` cho site thử nghiệm; trang chính thức mô tả gói này có subdomain, hosting và block editor.
2. Đặt tên dễ nhận ra, ví dụ **SE373 Nhóm 19 — Thử nghiệm**, chọn một giao diện đơn giản. Tên miền thực tế phụ thuộc tên còn trống.
3. Trong dashboard, mở **Posts / Bài viết** và chọn thêm bài mới. Nhập tiêu đề **[Thử nghiệm SE373] Bài đầu tiên**; nội dung ví dụ: “Đây là bài mẫu để làm quen việc tạo, lưu và xem trước bài trên WordPress.”
4. Chọn **Save draft / Lưu bản nháp**, sau đó **Preview / Xem trước**. Bạn có thể sửa nội dung, lưu lại và làm mới preview để xem thay đổi. Các thao tác này được mô tả trong [hướng dẫn bài viết](https://wordpress.com/support/posts/) và [hướng dẫn preview](https://wordpress.com/support/preview-your-content/).
5. Quay về danh sách Posts, tìm bài vừa lưu ở trạng thái **Draft**. Mở lại để sửa một câu và lưu lần nữa. Như vậy bạn đã thực hành được phần tạo/cập nhật bản nháp mà adapter N5 sẽ tự động làm sau này.

Draft là bản chưa xuất bản; khi đã sẵn sàng đưa một bài thử ra ngoài, thao tác **Publish / Xuất bản** chuyển bài sang trạng thái công khai theo thiết lập của site. Đọc thêm [hướng dẫn bắt đầu](https://wordpress.com/support/getting-started-with-wordpress-com/) để hiểu các bước quản lý site.

## Các từ cần nhớ

| Từ | Trong project này |
| --- | --- |
| Site | Website thử nghiệm của nhóm |
| Post | Bài viết Folio gửi sang WordPress |
| Draft | Bản nháp đã lưu trên WordPress |
| Preview | Xem trước cách bài sẽ hiển thị |
| Publish | Xuất bản bài theo quyết định đã xác nhận |
| Slug | Phần tên của bài trong đường dẫn; đổi sau khi đăng cũng cần xác nhận ở Folio |
| Site ID / Post ID | Mã website/bài mà API dùng để gửi đúng đích |
| OAuth | Bạn đăng nhập WordPress và cấp quyền cho Folio kết nối site |

## Sau khi đã có site và lưu được bài nháp

Giữ URL gốc của site, ví dụ `https://ten-site.wordpress.com`. Từ đó làm theo [hướng dẫn kết nối WordPress trong bàn giao 06/11](integration-2026-11-06.md#phần-bạn-cần-làm-tay-với-wordpress): đăng ký OAuth app, điền `.env`, cấp quyền, chốt site ID/URL và thử draft trước khi publish.

Khi tới bước đó mới cần client ID/secret. Secret được điền trực tiếp vào `.env` riêng trên máy. Khả năng giữ JSON-LD trên site/tài khoản cụ thể còn phải kiểm tra trong lần nối thật; gói tập viết và demo offline chưa chứng minh việc này.

Bạn có thể chạy ngay `python -m backend.n5_integration_demo` và `python -m backend.n5_demo` trong env `se373` để hiểu phần Folio, cả hai không cần tài khoản WordPress hay API key.
