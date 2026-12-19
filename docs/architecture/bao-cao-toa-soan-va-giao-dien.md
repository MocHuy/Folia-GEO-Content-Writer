# Báo cáo tòa soạn và giao diện Folio

## Mục tiêu và cách sử dụng

Mỗi tài khoản có thể tạo tòa soạn hoặc tham gia bằng cách chấp nhận lời mời. Chủ tòa soạn chọn vai trò **Người viết**, **Người duyệt** hoặc **Biên tập trưởng** khi gửi lời mời. Người viết tạo và sửa bản thảo. Người duyệt duyệt, bình luận và đăng bài. Biên tập trưởng có quyền của cả hai trong luồng bài viết.

Khách mở Folio ở trang giới thiệu. Đăng nhập từ đó sẽ vào Trang chủ nội bộ. Tài khoản mới chưa có tòa soạn thấy **Tạo tòa soạn đầu tiên**, **Xem bài mẫu** và **Xem tên tài khoản**. Nút tạo mở thẳng form. Liên kết dẫn thẳng tới bài hoặc tòa soạn tiếp tục mở đúng đích sau khi đăng nhập.

- **Mở tòa soạn** dẫn đến danh sách tòa soạn. Bấm **Tạo tòa soạn** để mở form với tên tòa soạn, tên thương hiệu, giới thiệu, độc giả mục tiêu và giọng văn. Thông điệp thương hiệu và các từ hoặc khẳng định cần tránh là thông tin bổ sung. Máy chủ kiểm tra hồ sơ trước khi tạo tòa soạn. Folio lưu hồ sơ và mở ngay danh sách bài.
- **Cộng tác:** xem các bài chưa xuất bản theo từng tòa soạn có nhiều thành viên mà tài khoản tham gia. Chọn bài để mở đúng tòa soạn và đúng bài. Quyền tạo, sửa, duyệt hoặc xuất bản vẫn phụ thuộc vai trò trong tòa soạn.

Chủ tòa soạn có thể mở **Thành viên** ở danh sách tòa soạn hoặc cạnh **Cài đặt tòa soạn** trong màn hình bài viết. Nhấn biểu tượng Folia để quay lại Trang chủ.

Mỗi tòa soạn có địa chỉ riêng dạng `#newsrooms/<id>`. Mở lại địa chỉ hoặc dùng nút Quay lại của trình duyệt sẽ vào đúng tòa soạn. Server kiểm tra membership trên mỗi request và giao diện cập nhật vai trò, quyền đăng khi tải dữ liệu.

Tòa soạn trống hiện nút **Tạo bài viết** cho chủ tòa soạn và người viết. Khi có bài đã lưu, bảng và các bộ lọc **Tất cả**, **Cần xử lý**, **Sẵn sàng duyệt**, **Đang xử lý** lấy số đếm từ các bài trong tòa soạn. Mở một bài và chọn **Lịch sử → Phiên bản đã lưu** để xem lại nội dung từng bản ở chế độ chỉ đọc.

Danh sách bài có hai nút **Nguồn tài liệu** và **Hồ sơ tòa soạn**. Nguồn tài liệu mở kho nguồn của tòa soạn đang làm. Hồ sơ tòa soạn cho xem thông tin đã khai báo khi tạo. Chủ tòa soạn có thể sửa hồ sơ và mở mục **Kết nối WordPress** tại đây.

Trang chủ hiện tối đa năm cập nhật gần đây sau khi đăng nhập, lấy sự kiện mới nhất của từng bài trong các tòa soạn tài khoản tham gia. Nhấn một cập nhật để mở bài. Lịch sử đầy đủ nằm trong từng bài.

Thanh điều hướng sau đăng nhập có **Trang chủ**, **Tòa soạn**, **Cộng tác** và **Hồ sơ**. Khi mở tòa soạn, thanh có thêm **Bài viết** và **Thêm**. Biểu tượng mục đang chọn nổi lên và vòng tròn trượt theo khi đổi mục. Danh sách bài có lối tắt đến bài tiếp theo. Bộ lọc và số lượng nằm cùng nhau.

Bảng màu kem, xám xanh và xanh rêu tham chiếu ảnh `docs/archive/screenshots/folio-desktop.png`. Bảng màu được dùng ở trang giới thiệu, đăng nhập và các màn làm việc.

Menu Thêm dành cho các công cụ đang sử dụng. Hồ sơ được mở bằng nút tài khoản ở góc trên. Trang xem trước giao diện dành cho phát triển tiếp tục truy cập được bằng đường dẫn `#preview` trong môi trường phát triển.

Để quay phần cộng tác, chuẩn bị hai tài khoản. Tài khoản thứ hai mở **Hồ sơ** và sao chép tên tài khoản dạng `@user`. Chủ tòa soạn mở **Thành viên**, nhập tên tài khoản rồi gửi lời mời. Tài khoản thứ hai mở chuông **Thông báo**, bấm **Chấp nhận** để vào tòa soạn. Danh sách **Tòa soạn** hiển thị vai trò **Cộng tác viên**. Từ đây người đó có thể tạo bài và theo dõi bài chung. Chuyển sang tài khoản chủ tòa soạn khi quay phần duyệt và xuất bản.

## Xóa tòa soạn

Chỉ chủ tòa soạn được vào **Cài đặt tòa soạn > Vùng nguy hiểm > Xóa tòa soạn**. Folia yêu cầu ba bước:

1. Xem tên tòa soạn, số bài viết, nguồn tài liệu, lịch, lần đo độ hiện diện, thành viên và lời mời sắp mất.
2. Xác nhận đã hiểu thao tác không thể hoàn tác. Bài đã đăng trên WordPress không bị xóa.
3. Nhập đúng tên tòa soạn và mật khẩu Folia. Sau khi xóa, ứng dụng về Trang chủ và tải lại danh sách tòa soạn.

Server kiểm tra tên, mật khẩu và quyền chủ trên cả hồ sơ tòa soạn lẫn membership. Người ngoài nhận `404`, thành viên không phải chủ nhận `403`. Nhập sai mật khẩu không làm mất phiên đăng nhập. Khi tòa soạn còn tác vụ đang chạy hoặc đang chờ xử lý, server trả `409` thay vì hủy tác vụ.

Folia xóa metadata, membership, lời mời và nhật ký vận hành theo tòa soạn, rồi dọn tệp SQLite và HTML gốc hoặc schema PostgreSQL riêng. Nếu dọn storage chưa xong, tòa soạn vẫn không truy cập được; server giữ hàng chờ dọn lại khi khởi động. Tài khoản, dữ liệu tòa soạn khác, bài trên WordPress và nhật ký tổng hợp `llm_calls` không bị xóa. `llm_calls` không có ID tòa soạn.

## Tổ chức mã nguồn

- `backend/security/auth.py` quản lý đăng ký và phiên đăng nhập. Tài khoản mới có vai trò hệ thống `member`; quyền làm việc được xác định từ membership của tòa soạn.
- `backend/domains/newsroom/service.py` lưu tòa soạn, membership và khởi tạo các service hiện có cho từng tòa soạn. Request gửi `X-Folio-Newsroom`, middleware xác minh membership rồi cung cấp service riêng cho router. Người dùng không có membership không truy cập được workspace theo ID tòa soạn.
- Lời mời được lưu trong `newsroom_invitations` cùng vai trò đã chọn và quyền đăng tương ứng. Khi người nhận chấp nhận, hệ thống cấp quyền trong tòa soạn. Chủ tòa soạn quản lý vai trò trong mục **Thành viên**.
- PostgreSQL dùng schema `folio_newsroom_<id>` riêng cho dữ liệu mỗi tòa soạn. Tài khoản kết nối database cần quyền tạo schema. Các service bài viết, nguồn, kiểm chứng và xuất bản tiếp tục sử dụng các module hiện có. Với SQLite dùng cho kiểm thử, mỗi tòa soạn có file riêng trong thư mục `newsrooms/` cạnh database chính.
- `src/features/dashboard/Newsrooms.tsx` cung cấp màn tạo và chọn tòa soạn. `src/features/newsrooms/members/NewsroomMembers.tsx` quản lý thành viên. `src/pages/Collaboration.tsx` hiển thị danh sách bài từ `GET /api/newsrooms/collaboration`, giới hạn theo membership ở server. `src/api.ts` gửi ID tòa soạn đang chọn. `src/WorkspaceNavigation.tsx` giữ điểm tích hợp thanh điều hướng.
- Điều kiện duyệt và xuất bản được kiểm tra ở server. Owner được tự duyệt bài của mình. Quyền xác nhận và thực thi job WordPress của thành viên khác được kiểm tra theo membership tại mỗi request.

Không gian mẫu Hiên Trà được nạp từ `data/runtime/demo-workspace.json`, trong đó có bài `a5` “Hoa cúc, gừng sả hay cam quế?”. Tòa soạn mới bắt đầu với danh sách bài và kho nguồn trống.

## Kiểm tra

- `npm test`, `npm run build` và `npm run eval` là các kiểm tra chính. Eval sử dụng fixture offline, không đo chất lượng model.
- `E2E_PYTHON="$PWD/.venv/bin/python" E2E_BROWSER_CHANNEL=chrome npm run test:e2e` chạy các kịch bản trình duyệt với SQLite và WordPress giả lập.
- Cấu hình Playwright đặt `FOLIO_OFFLINE_TEST=1` để Vite không đọc file `.env` trong các lượt kiểm thử này.
- `FOLIO_TEST_POSTGRES_URL=<địa chỉ database thử nghiệm> .venv/bin/python -m pytest backend/tests/newsroom/test_newsrooms.py -q` kiểm tra tòa soạn trên PostgreSQL. Test tạo và xóa schema thử nghiệm riêng, cần database dành cho kiểm thử.

Luồng trình duyệt kiểm tra Trang chủ, tạo tòa soạn có thương hiệu, lưu bài đầu tiên, đổi giữa hai tòa soạn, gửi lời mời theo tên tài khoản, chấp nhận từ chuông thông báo, hiển thị vai trò Cộng tác viên và mở đúng bài từ Cộng tác. Kiểm thử PostgreSQL dùng database riêng và kiểm tra dữ liệu sau khi khởi động lại ứng dụng.

Các kiểm thử dùng provider stub và WordPress giả lập. Để quay phần AI và đăng WordPress thật, nhóm cần cấu hình provider và website của mình, sau đó kiểm tra nguồn, báo cáo, revision và quyền trước thao tác đăng. Dữ liệu mẫu được ghi nhãn và không mặc định được phép xuất bản thật.

Bộ kiểm thử API dùng dữ liệu mẫu để kiểm tra Owner tự duyệt, Writer gửi bài cho Owner duyệt và xác nhận gửi WordPress giả lập. Bộ kiểm thử trình duyệt cũng kiểm tra Owner duyệt và gửi bài mẫu qua CMS giả lập. Dữ liệu và CMS của kịch bản này được chuẩn bị trong máy chủ kiểm thử, nên kết quả không xác nhận chất lượng model hay kết nối WordPress thật.

Một tòa soạn mới có kho nguồn trống. Nút Tạo bài mẫu trong ứng dụng thông thường tạo nội dung minh họa và có thể chưa có đủ bằng chứng hoặc báo cáo Editor để qua cổng duyệt. Kịch bản giả lập trong test được chuẩn bị riêng và hiện chưa có nút tương ứng trong giao diện thông thường.

Kết quả kiểm tra trong lần thay đổi này gồm `npm test` với 965 test đạt và một test PostgreSQL tùy chọn được bỏ qua, `npm run build` thành công, `npm run eval` thành công với 0 lần gọi provider, và 6 test trình duyệt đạt. Test PostgreSQL tùy chọn được chạy riêng trên container thử nghiệm.

PostgreSQL đã được kiểm tra với container thử nghiệm chạy bằng Podman. Phiên làm việc hiện tại không có quyền truy cập Docker daemon, vì vậy chưa xác nhận được lệnh `docker compose up` trên máy này.
