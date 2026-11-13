# Hiên Trà trên WordPress.com Free

Website [hientrablog.wordpress.com](https://hientrablog.wordpress.com) dùng block theme **Assembler**. WordPress trả Site ID **258227573**. Các trang dưới đây đã được lưu và đọc lại ở trạng thái Draft. Đăng nhập WordPress.com để mở bản xem trước.

| Trang | Bản xem trước |
| --- | --- |
| Trang chủ Hiên Trà và bài mới | [Xem trang chủ](https://hientrablog.wordpress.com/?page_id=9&preview=true) |
| Danh mục năm sản phẩm mẫu | [Xem danh mục](https://hientrablog.wordpress.com/?page_id=10&preview=true) |
| Blog có danh sách bài động | [Xem blog](https://hientrablog.wordpress.com/?page_id=11&preview=true) |

## Prompt thiết kế

> Hoàn thiện website hiện có **hientrablog.wordpress.com** bằng block theme Assembler. Giữ tên miền, các trang nháp hiện có và đường dẫn `/gioi-thieu/`. Chỉ dùng core blocks, theme styles, patterns, navigation, templates và Query Loop. Chuẩn bị bản xem trước desktop/mobile trước khi áp dụng.
>
> Hiên Trà là thương hiệu trà thảo mộc hư cấu của nhóm SE373. Dùng tiếng Việt, xưng mình – bạn, giọng gần gũi, điềm đạm và cụ thể. Tiêu đề trang chủ là “Dịu một tách, nhẹ một ngày.” Nền kem `#F3F0E6`, nền đọc trắng ngà `#FAF8F2`, chữ và liên kết xanh trầm `#263C2F`. Dùng Inter của theme với chữ tiêu đề lớn, dòng ngắn, khoảng trắng thoáng và đường phân cách mảnh. Chiều rộng cột đọc khoảng 620 px. Ưu tiên ảnh tách trà gốm, nguyên liệu khô và ánh sáng tự nhiên nếu có ảnh phù hợp. Dùng văn bản thay thế cho ảnh có nội dung.
>
> Header gồm tên Hiên Trà và menu Trang chủ, Giới thiệu, Sản phẩm, Blog. Trang chủ có giới thiệu ngắn, liên kết Giới thiệu và Query Loop lấy ba bài mới nhất. Mỗi bài có tiêu đề liên kết, ngày và đoạn trích. Giới thiệu giải thích đây là dự án học tập về pha trà tại nhà và giới thiệu các nhóm độc giả, gồm người đi làm muốn pha nhanh và người tìm bộ trà làm quà.
>
> Danh mục có Cúc Mộc (hoa cúc sấy, 40 g, 85.000 ₫), Gừng Sả (gừng và sả sấy, 60 g, 78.000 ₫), Cam Quế (vỏ cam và quế, 50 g, 89.000 ₫), Atiso Đỏ (đài hoa atiso đỏ sấy, 50 g, 92.000 ₫) và Bộ Pha Thảnh Thơi (bình lọc thủy tinh và một túi Cam Quế, 165.000 ₫). Ghi rõ đây là thành phần, khối lượng và giá mẫu. Dùng bố cục danh mục đọc được ở một cột trên điện thoại.
>
> Blog dùng Query Loop cho bài viết, mới nhất trước, kèm phân trang. Single Posts dùng Post Title (H1), Post Date, Post Content và liên kết về Blog. Chừa chỗ để bảng và danh sách trong bài đọc được trên mobile. Footer ghi “Hiên Trà · Thương hiệu hư cấu trong đồ án SE373”. Loại bỏ chức năng giao dịch, địa chỉ cửa hàng và mọi tuyên bố điều trị hoặc công dụng sức khỏe.

## Hoàn thiện bằng Site Editor

1. Trong [Dashboard Hiên Trà](https://hientrablog.wordpress.com/wp-admin/), mở Pages và xem ba bản nháp. Khi sẵn sàng công khai, thay nội dung mẫu của trang **Giới thiệu** hiện có bằng nội dung trong prompt và xuất bản các trang đã kiểm tra.
2. Trong **Appearance → Editor**, sửa Header Navigation, Footer và template **Single Posts** theo prompt. Giữ khối **Post Content** để bài từ Folio tự hiện đúng mẫu. Kiểm tra desktop và mobile, đặc biệt menu, tiêu đề dài và bảng. Nếu WordPress AI Editor khả dụng trên tài khoản, có thể dùng prompt trên chính site. [AI Editor](https://wordpress.com/support/editors/ai-editor/)
3. Trong **Settings → Reading**, chọn trang tĩnh **Hiên Trà** làm homepage. Trang **Blog** đã có Query Loop riêng nên để trống mục Posts page. Sau khi rà soát nội dung hiện có, chọn **Public**, bật **Discourage search engines from indexing this site** theo yêu cầu đồ án và kiểm tra bằng cửa sổ ẩn danh. Tại thời điểm bàn giao, site còn **Coming Soon**. [Reading settings](https://wordpress.com/support/reading-settings/)

## Kết nối Folio

1. Tạo OAuth app tại [WordPress.com Apps](https://developer.wordpress.com/apps/) với Redirect URL chính xác `http://localhost:5173/api/wordpress/callback`. Điền `WORDPRESS_CLIENT_ID` và `WORDPRESS_CLIENT_SECRET` trực tiếp vào `.env` cục bộ. Site ID và URL đã được xác minh và điền sẵn trên máy này. Giữ `WORDPRESS_ALLOW_FIXTURE_PUBLISH=false`.
2. Chạy `docker compose up -d backend` để nạp lại biến, rồi chạy `docker compose exec -T backend python -m backend.n5_preflight`. Mở [Folio](http://localhost:5173) bằng hostname `localhost` để cookie phiên theo được callback.
3. Với quyền chủ tòa soạn, mở **Thương hiệu → Kết nối WordPress**. Cấp quyền cho Hiên Trà và kiểm tra Site ID **258227573**. `GET /api/wordpress` phải báo `connected: true` và `GET /api/wordpress/publication-config` phải báo `ready: true` trong đúng tòa soạn. Sau khi backend khởi động lại, cấp quyền lại. [WordPress.com OAuth](https://developer.wordpress.com/docs/api/oauth2/)
4. Chọn một bài có báo cáo thật, gửi duyệt nội dung, cấu hình tác giả và đơn vị xuất bản rồi sinh JSON-LD. Sau khi đồng ý thử trên site thật, tạo một job **draft** và bấm gửi. Folio đọc lại bằng Site ID và Post ID với `context=edit`, kiểm nội dung, marker và JSON-LD, rồi ghi ID, URL, trạng thái và audit nếu khớp. Nếu job là `uncertain`, dùng **Đối soát** và kiểm tra trong WordPress Posts. Chỉ khi có draft hợp lệ và muốn đăng thật, lập yêu cầu **publish** với Post ID của bản nháp, xác nhận đúng payload rồi mới gửi. [REST API tạo bài](https://developer.wordpress.com/docs/api/1.1/post/sites/$site/posts/new/)

## Nguồn thương hiệu và giới hạn Free

- Hồ sơ Hiên Trà ở `data/brand/profile.json` và bản nhập mẫu ở `data/runtime/demo-workspace.json`. Dùng thông tin đó khi tạo tòa soạn. B01 nhận brief văn bản và lưu `website_domains` trong BrandProfile. Đưa dòng “Tên miền: hientrablog.wordpress.com” cùng phần văn bản trang thương hiệu vào brief nếu dùng API phân tích. B01 không tải HTML khi nhận tên miền.
- Kho nguồn hỗ trợ **Nhập đường dẫn** qua `/api/research/fetch`. Host Hiên Trà đã nằm trong allowlist và mặc định ở tier C. Website là nguồn bên thứ nhất về thương hiệu, sản phẩm và nội dung của nhóm. Các số liệu khoa học hoặc công dụng sức khỏe cần nguồn độc lập. Folio tôn trọng `robots.txt`; site hiện chặn bot. Nếu tùy chọn Discourage tiếp tục chặn sau khi launch, dán đoạn trích kèm URL vào brief.
- WordPress.com liệt kê `script` trong nhóm thẻ dành cho gói hỗ trợ plugin đã kích hoạt hosting. Điều này ảnh hưởng đến `<script type="application/ld+json">` trong nội dung N5. Việc giữ marker comment và JSON-LD trên site Hiên Trà vẫn cần kiểm bằng một draft được cho phép. Nếu WordPress lọc một trong hai, Folio giữ `uncertain` và khóa chống tạo trùng. [Giới hạn HTML của WordPress.com](https://wordpress.com/support/code/)
- Phương án ít thay đổi nhất với gói Free là dùng Hiên Trà để trình bày giao diện và kiểm kết nối, giữ JSON-LD trong bản xem trước Folio và ghi phần xuất bản nguyên payload là chưa đạt UC-10. Nếu môn học bắt buộc JSON-LD đúng payload trên bài công khai, cần môi trường WordPress hỗ trợ thẻ này và kiểm lại dữ liệu lưu lẫn HTML hiển thị.
