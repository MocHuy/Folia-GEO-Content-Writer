# UC-10: Chất lượng xuất bản WordPress

## Luồng xuất bản

1. Trong Folia, mở bài và chọn **Mở bước duyệt nội dung**. Kiểm tra bản xem trước, tóm tắt và heading mở đầu. Nếu Folia báo gần trùng, sửa bản thảo trước khi duyệt. Cảnh báo không sửa văn bản, không hạ điểm Editor và không thay đổi điều kiện duyệt.
2. Sau khi duyệt đúng bản và kiểm tra JSON-LD, mở **Ảnh, chuyên mục, thẻ và liên kết (tùy chọn)**. Nhập ID ảnh đã có trong Media Library của site đang kết nối. Chọn ảnh HTTPS có alt text mô tả đúng ảnh. Nếu thiếu alt text, bổ sung trong WordPress hoặc bỏ qua ảnh. Chọn chuyên mục/thẻ có sẵn và liên kết liên quan nếu phù hợp. Bỏ trống không gửi yêu cầu ghi đè ảnh hay taxonomy trên bài có sẵn.
3. Chọn **Xem lại trước khi đăng**. Kiểm tra đích, ảnh, alt text, chuyên mục/thẻ và mục Đọc thêm trong hộp xác nhận. Người có quyền xác nhận payload; thao tác gửi là bước riêng. Bản nháp gửi cùng quyết định duyệt giữ hành vi cũ, không dùng tùy chọn này.
4. Nếu Folia báo **Chưa rõ kết quả**, dùng **Đối soát kết quả (chỉ đọc)**. Không tạo yêu cầu mới để thử lại. WordPress có thể đã nhận lần gửi đầu.

## Hợp đồng

- Theme quản lý H1, header, breadcrumb, footer, CTA và giao diện danh sách. Renderer không gắn màu/font. Table dùng `wp-block-table`; mục lục xuất hiện từ 600 từ và ba H2. Anchor ASCII có tiền tố `folio-`, xử lý dấu tiếng Việt và trùng tên. FAQ luôn có dạng heading và đoạn văn, không phụ thuộc `details`. Giữ đoạn văn được duyệt, bỏ bản sao tóm tắt trong body nếu gần trùng đoạn mở đầu và không có citation trong tóm tắt. `excerpt` vẫn là trường riêng.
- Citation có liên kết khi số, vị trí và cặp source/chunk khớp nguồn của bài. Nguồn thiếu URL hợp lệ vẫn có tên nếu đã có binding; marker cũ không có binding giữ nguyên dạng chữ. Mục Đọc thêm chỉ lấy URL HTTPS có đường dẫn thật từ nguồn bài, trên host thương hiệu cấu hình, và khớp chủ đề hoặc đã được trích dẫn. Không tự chèn link hay suy diễn slug sản phẩm.
- WordPress.com REST v1.1 nhận `featured_image` là ID dạng chuỗi, category/tag dưới dạng danh sách ID; đối soát dựa vào `post_thumbnail.ID` và term ID. REST v2 self-hosted nhận `featured_media` dạng số, `categories` và `tags` dạng mảng số. Folia chỉ gọi GET đối với media/taxonomy, không upload, không sửa alt text, không tạo term hay tải ảnh từ URL do người dùng nhập. WordPress.com không được yêu cầu tự chia sẻ bài sang mạng xã hội.
- `folio-…` vẫn là slug tạo mới ổn định. Không đổi slug trong publish/update thông thường. Giữ nguyên thủ tục đổi slug thủ công có xác nhận riêng đã có. Job cũ giữ payload cũ. Việc đối soát dùng nội dung edit/raw; chỉ chuẩn hóa biểu diễn entity, khoảng trắng cấu trúc bảng và CSS cũ. Mất marker, anchor, href, nội dung hoặc JSON-LD đã yêu cầu gửi không được tính thành công.

## Giới hạn và kiểm thử

- UI hiển thị tối đa 100 term đầu mỗi taxonomy; API đọc hỗ trợ trang. Tuỳ chọn ảnh hiện dùng ID của Media Library, chưa có picker ảnh, upload tài sản, ảnh AI hay nhập URL sản phẩm mới.
- Phản hồi REST và quyền đã kiểm thử bằng stub cho hai loại WordPress, không xác nhận trực tiếp Assembler, thiết bị thật hoặc sanitize thực tế của WordPress.com miễn phí. Khả năng cuộn bảng phụ thuộc CSS block của theme. Khi target lọc script, `WORDPRESS_EMBED_JSONLD=false` giữ bước kiểm tra JSON-LD, nhưng không nhúng vào bài; cài đặt này không làm sạch kết quả của job đã gửi. Không dùng dữ liệu mẫu làm kết quả GEO thực tế.
- Chạy từ root workspace: `npm test`, `npm run eval`, `npm run build`, `npm run lint:ui`. Chạy riêng `python -m pytest backend/tests/publishing backend/tests/integrations -q` bằng Python của `.venv`. Ca Playwright: `npx playwright test --config tests/e2e/playwright.config.ts newsrooms.spec.ts --grep "newsroom owner reviews and publishes"`. Chỉ chạy live sau khi có quyền và đồng ý rõ ràng; ưu tiên site thử riêng.
