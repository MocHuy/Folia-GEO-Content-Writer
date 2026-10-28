# 09 — Phân tích giao diện Folio cho ba actor

Cập nhật: 28/10/2026. **Thiết kế mở rộng; trạng thái đã triển khai được ghi riêng bên dưới.**

Hiện tại có `writer / 123`, `reviewer / 123`, `admin / 123`; tài khoản cũ `user / 123` có quyền writer. Đã có điều hướng và kiểm quyền thao tác ở server: writer tạo/sửa, reviewer duyệt/trả, admin xem tài khoản và sửa cấu hình. Reviewer mở mặc định hàng chờ duyệt. Workspace local vẫn dùng chung, chưa lọc theo tác giả hoặc hỗ trợ tài khoản nhiều vai trò. Bàn giao snapshot, gửi/rút duyệt và WordPress publishing chưa hoàn chỉnh; các màn hình tương lai chỉ là xem trước bằng dữ liệu mẫu trong development.

Tham khảo: [Phân tích actor](actors.md) · [Yêu cầu màn hình duyệt UC-10](03-UseCases/UC-10-DuyetVaXuatBanWordPress.md) · [Kiến trúc hiện hành](../architecture.md). Đặc tả màn hình chung cũ đã bị xóa; nội dung dưới đây là thiết kế đề xuất, không phải bản khôi phục tài liệu đó.

## 1. Phân chia trách nhiệm

| Actor | Mục tiêu khi vào ứng dụng | Việc phải nhìn thấy ngay |
| --- | --- | --- |
| Người viết (`writer`) | Hoàn thành bản thảo có nguồn và gửi duyệt | Bài của mình, bài được yêu cầu sửa, lỗi cần xử lý, nút tạo bài |
| Người duyệt/xuất bản (`reviewer`) | Quyết định bài nào đủ điều kiện và chịu trách nhiệm xuất bản | Hàng chờ duyệt, tác giả, phiên bản, vấn đề kiểm chứng, quyết định trước đó |
| Quản trị (`admin`) | Quản lý người dùng và điều kiện vận hành workspace | Người dùng, quyền, cấu hình thương hiệu, trạng thái tích hợp và nhật ký |

Ba actor dùng chung một ứng dụng và khung giao diện. Sidebar, dữ liệu được xem và nút thao tác thay đổi theo quyền server trả về. Không để người dùng tự chọn vai trò ở màn hình đăng nhập. Writer, Fact-checker và Editor agent là thành phần tự động trong workflow, không phải tài khoản người dùng.

Ở đây actor chỉ **vai trò**, không chỉ số người/tài khoản. Vẫn có ba vai trò khi reviewer kiêm admin và nhóm chỉ có hai người/tài khoản. Hỗ trợ cấp nhiều vai trò cho một tài khoản ngay trong thiết kế; demo một người có thể cấp rõ cả ba vai trò. Đây chưa phải quyền hiện có của tài khoản `user`.

**Không tự duyệt** là chính sách sản phẩm bổ sung cho nhóm nhiều người; yêu cầu môn học đã đối chiếu là con người duyệt trước xuất bản. Khi bật, server kiểm người duyệt khác tác giả. Khi tắt để demo, tài khoản có reviewer được tự xác nhận nhưng vẫn qua mọi gate. Admin đổi chính sách phải có nhật ký; màn duyệt hiển thị chính sách hiện hành.

## 2. Điều chỉnh từ giao diện danh sách hiện tại

| Hiện trạng quan sát được | Điều chỉnh đề xuất |
| --- | --- |
| Sidebar và đầu bảng cùng có Tất cả / Cần xử lý / Sẵn sàng duyệt | Sidebar giữ mục Bài viết; chỉ đặt bộ lọc trạng thái ở bảng |
| Số lượng bài lặp ở nhiều vị trí | Giữ số đếm ở tab lọc; dòng kết quả chỉ cần mô tả phạm vi đang hiển thị |
| “Cần xem” nêu tên bài nhưng chưa nêu lý do | Thu gọn thành lối tắt bài tiếp theo, kèm lý do và đúng phạm vi của actor |
| “Lỗi xử lý”, “Chưa kiểm đủ” chưa chỉ ra bước tiếp theo | Hiện lý do ngắn và hành động: Xem lỗi / Xem bằng chứng / Sửa bài / Chạy lại |
| Model, từ khóa, số từ cùng chiếm chỗ dưới tiêu đề | Giữ nhãn Mẫu/AI, từ khóa và số từ; chuyển tên model sang chi tiết |
| Cột cập nhật lặp chữ “Bạn” | Writer chỉ cần thời gian; reviewer cần cột Tác giả riêng; lịch sử ghi người thực hiện thật |
| Ô thương hiệu lớn và sidebar phải cuộn | Thu gọn thương hiệu, giảm khoảng cách; ưu tiên giữ tài khoản/đăng xuất dễ tiếp cận |
| Nhãn “AI sẵn sàng” chưa nói rõ căn cứ | Nếu mới có khóa: “AI đã cấu hình”; chỉ báo kết nối thành công khi có lần kiểm tra và thời điểm tương ứng |

Giữ nền trắng/xám nhẹ, lavender nhạt, font Be Vietnam Pro và màu tím cho hành động. Dùng xanh/amber/đỏ cho trạng thái có ý nghĩa; lỗi xử lý cần phân biệt với bài chỉ thiếu bằng chứng. Không thêm thẻ thống kê hoặc biểu đồ vào đầu danh sách chỉ để lấp khoảng trống.

## 3. Khung điều hướng và đăng nhập

| Thành phần | Writer | Reviewer | Admin |
| --- | --- | --- | --- |
| Bài viết | Bài của tôi | Bài trong workspace, mặc định lọc Chờ duyệt | Tổng quan bài trong workspace, chỉ đọc |
| Nguồn tài liệu | Tìm, nhập, xem nguồn | Đọc nguồn và bằng chứng phục vụ duyệt | Quản lý kho nguồn và cấu hình truy cập |
| Thương hiệu | Đọc hướng dẫn viết | Đọc để đối chiếu | Chỉnh sửa hồ sơ và cấu hình |
| Nhật ký | Hoạt động liên quan bài của mình | Hoạt động viết/duyệt/xuất bản | Hoạt động và thay đổi quyền trong workspace |
| Người dùng | Không hiển thị | Không hiển thị | Quản lý tài khoản và vai trò |
| Tích hợp | Chỉ hiện trạng thái cần cho công việc | Xem website đích và lỗi ảnh hưởng xuất bản | Cấu hình AI, tìm kiếm và kết nối WordPress |

- Sau đăng nhập mở danh sách bài theo quyền. Admin có lối vào quản trị ở sidebar; không cần một dashboard riêng ở giai đoạn đầu.
- Tài khoản ở cuối sidebar hiển thị tên, vai trò và Đăng xuất. Giao diện hẹp đưa các mục này vào menu điều hướng.
- Breadcrumb thể hiện vị trí hiện tại. Không lặp tiêu đề trang và mô tả chung phía dưới; giữ heading truy cập ở dạng ẩn thị giác. Tiêu đề bài thật vẫn hiển thị đầy đủ.
- Hết phiên hoặc bị thu hồi quyền: dừng thao tác ghi, báo cần đăng nhập lại; không tiếp tục hiển thị dữ liệu của tài khoản trước khi chuyển phiên.
- “Thử nghiệm từ khóa” nằm trong nhóm công cụ phụ, có nhãn **So khớp từ khóa · Không đo AI visibility**. Công cụ có thể chạy trên bài người dùng tạo thật; phép so khớp vẫn tất định. Chỉ gắn nhãn dữ liệu mẫu cho đầu vào thực sự là fixture.

## 4. Giao diện người viết bài

### 4.1. Danh sách bài của tôi

Các tab chính: **Tất cả · Cần sửa · Đang xử lý · Chờ duyệt**. Trạng thái nháp, lỗi, đã duyệt, đã đăng, lưu trữ nằm trong bộ lọc nâng cao. Số đếm chỉ tính những bài người viết có quyền xem.

Cột đề xuất: **Bài viết | Trạng thái / Việc cần làm | Cập nhật | Thao tác**. Ô tìm kiếm và nút **Tạo bài viết** đặt cạnh bộ lọc. Không cần cột tác giả khi danh sách chỉ có bài của chính mình.

Mỗi hàng có một thao tác ưu tiên theo tình trạng:

| Tình trạng | Nội dung cần hiển thị | Thao tác chính |
| --- | --- | --- |
| Nháp | Chưa bắt đầu hoặc đang viết dở | Tiếp tục viết |
| Đang chạy | Đang nghiên cứu / viết / kiểm chứng | Xem tiến trình |
| Thiếu bằng chứng | Số vấn đề và loại vấn đề | Xem vấn đề |
| Được trả bài | Lý do trả bài, người duyệt, thời điểm | Sửa theo góp ý |
| Lỗi chạy | Bước thất bại và thông báo an toàn | Xem lỗi; cho chạy lại nếu có thể |
| Chờ duyệt | Bản đã gửi và thời điểm gửi | Xem bản đã gửi |

Menu `⋯` có đổi tên, nhân bản, lưu trữ nháp khi backend hỗ trợ. Ưu tiên lưu trữ có thể khôi phục; chưa cần xóa vĩnh viễn hoặc thao tác hàng loạt ở bản đầu.

### 4.2. Tạo và sửa bài

Một trang gồm chủ đề, mục đích, từ khóa, hướng dẫn thương hiệu và cách tạo: **Dữ liệu mẫu / AI**. Cấu hình model nằm trong tùy chọn nâng cao và chỉ cho chọn những model admin cho phép.

Trang chi tiết dùng các tab **Nội dung · Kiểm tra · Lịch sử**. Bằng chứng mở khi chọn citation hoặc vấn đề. Thanh hành động ưu tiên **Lưu nháp**, **Kiểm tra lại**, **Gửi duyệt** theo trạng thái.

“Gửi duyệt” là bàn giao một phiên bản cho reviewer, chưa phải phê duyệt. Đề xuất cho gửi khi có bản thảo đã lưu và không có lượt chạy đang sửa bài; nếu báo cáo còn vấn đề, phải hiển thị rõ để reviewer có thể trả bài. Gate phê duyệt vẫn chặn khi chưa đủ điều kiện.

Khi bài đang chờ duyệt, khóa chỉnh sửa bản đã gửi. Writer có thể **Rút về sửa** nếu chưa có quyết định; thao tác này phải được server kiểm tra và ghi lịch sử. Sau khi đã duyệt, mọi sửa đổi tạo bản mới và yêu cầu duyệt lại.

## 5. Giao diện người duyệt/xuất bản

### 5.1. Hàng chờ duyệt

Mở mục Bài viết với tab **Chờ duyệt** được chọn. Các tab còn lại: **Đã trả sửa · Đã duyệt · Đã đăng**. Lọc theo tác giả, thời điểm gửi và mức độ vấn đề; mặc định ưu tiên bài gửi trước để tránh bỏ sót.

Cột đề xuất: **Bài viết | Tác giả | Kiểm chứng | Gửi duyệt | Người đang duyệt**. Nút chính ở mỗi hàng là **Mở để duyệt**. Không hiển thị Tạo bài mới cho tài khoản chỉ có quyền reviewer.

### 5.2. Màn hình duyệt bài

Vùng chính là bản thảo chỉ đọc. Phần đầu cho biết tác giả, phiên bản được gửi và trạng thái báo cáo. Panel bằng chứng đóng mặc định; người duyệt mở từ câu, citation hoặc danh sách vấn đề.

| Thành phần | Cần hiển thị |
| --- | --- |
| Kiểm chứng | Đã kiểm bao nhiêu nội dung, còn vấn đề gì; phân biệt fixture với báo cáo AI |
| Điểm/báo cáo Editor | Điểm, thang điểm, kết luận, phát hiện và kết quả tuân thủ; nguồn báo cáo và phiên bản được đánh giá |
| JSON-LD | Mở mã đánh dấu, loại schema, lỗi kiểm tra và phiên bản nội dung tương ứng |
| Đích WordPress | Website, URL đích hoặc URL dự kiến khi chưa có bài, remote post ID nếu có, hành động tạo nháp/đăng/cập nhật/xóa/đổi slug và giá trị thay đổi |
| Checklist biên tập | Giọng thương hiệu, cấu trúc, nguồn, nhãn AI; chỉ hiện kết quả có căn cứ, không tự gán Đạt |
| Lịch sử | Các lần gửi, lý do trả bài, thay đổi phiên bản và người quyết định |
| Trả bài | Bắt buộc lý do cụ thể; có thể gắn góp ý với đoạn/bằng chứng |
| Duyệt | Nêu phiên bản đang duyệt; khi bị chặn phải hiển thị từng lý do từ server |
| Xuất bản | Chỉ xuất hiện khi tích hợp thực sự hỗ trợ; kiểm phiên bản đã duyệt, website đích và quyền trước khi gửi |

Reviewer đề xuất sửa thông qua góp ý, không sửa trực tiếp bản đang được đánh giá. **Duyệt bài** và **Xuất bản** là hai quyết định riêng. Có duyệt không đồng nghĩa tự động gọi WordPress.

Đầu ra UC-10 chưa được tạo hoặc chưa triển khai phải hiện **Chưa có**; báo cáo lệch phiên bản hiện **Cần chạy lại**. Không suy ra điểm Editor từ fact-check, tự đánh dấu JSON-LD hợp lệ hoặc dùng URL preview local thay URL WordPress. Server nêu rõ đầu ra thiếu theo hành động được yêu cầu, không coi thiếu là đạt. **Sửa rồi duyệt** đưa bài qua sửa, tạo phiên bản mới và kiểm tra lại trước khi người dùng xác nhận duyệt bản mới.

Trong giai đoạn chỉ có preview local, dùng nhãn **Xem bản duyệt local** và không hiển thị nút khiến người dùng tưởng đã đăng WordPress. Khi xuất bản thật được triển khai, màn xác nhận phải nêu website, bản nội dung và kết quả kiểm tra cuối; lỗi gửi không được làm bài chuyển sang Đã đăng.

## 6. Giao diện quản trị workspace

Admin có các trang quản lý bằng bảng và biểu mẫu gọn, không cần biểu đồ tổng hợp ở giai đoạn đầu.

| Màn hình | Nội dung | Thao tác chính |
| --- | --- | --- |
| Người dùng | Tài khoản, tên hiển thị, vai trò, hoạt động/khóa | Tạo tài khoản, đổi vai trò, khóa/mở khóa |
| Thương hiệu | Hồ sơ, đối tượng đọc, giọng văn, điều cấm, thời điểm sửa | Lưu cấu hình và xem ảnh hưởng lên báo cáo/duyệt cũ |
| Tích hợp | AI, tìm kiếm, website WordPress, lần kiểm tra gần nhất | Cấu hình, kiểm tra kết nối chủ động, kết nối/ngắt WordPress |
| Kho nguồn | Người nhập, URL, snapshot, tình trạng nguồn | Lưu trữ nguồn; không âm thầm thay snapshot đã dùng làm bằng chứng |
| Nhật ký quản trị | Ai đổi quyền/cấu hình, hành động nào, thời gian và kết quả | Tìm/lọc theo người và loại hoạt động |

Không đưa mật khẩu hoặc khóa API đang lưu vào bảng/dữ liệu trả về frontend. Khóa tài khoản hoặc đổi quyền phải có hiệu lực với phiên đang mở. Chặn thao tác khiến workspace không còn quản trị viên hoạt động.

Admin không mặc nhiên có quyền duyệt hoặc xuất bản. Tài khoản kiêm reviewer/admin được cấp rõ cả hai vai trò ngay trong thiết kế. Tài khoản kiêm writer/reviewer còn chịu chính sách tự duyệt ở mục 1.

## 7. Ma trận quyền đề xuất

| Hành động | Writer | Reviewer | Admin |
| --- | --- | --- | --- |
| Đọc bài | Bài của mình | Bài trong workspace | Bài trong workspace, chỉ đọc |
| Tạo/sửa nội dung | Bài của mình còn được phép sửa | Không | Không |
| Gửi duyệt / rút về sửa | Bài của mình, đúng trạng thái | Không | Không |
| Góp ý / trả sửa | Không | Có | Không |
| Phê duyệt / quyết định xuất bản | Không | Có, đúng gate và website cho phép | Không |
| Xem bằng chứng | Theo quyền đọc bài | Theo quyền đọc bài | Theo quyền đọc bài |
| Tìm/nhập nguồn | Có, trong phạm vi được cấu hình | Chỉ đọc ở bản đầu | Có, quản lý kho |
| Chỉnh thương hiệu / tích hợp | Không | Không | Có |
| Quản lý tài khoản / vai trò | Không | Không | Có |

Ẩn nút chỉ giúp giao diện rõ hơn. Mỗi API vẫn phải kiểm người dùng, vai trò, workspace, quyền sở hữu bài và trạng thái hiện tại. Truy cập trực tiếp URL hoặc tự gửi request không được vượt quyền.

Ma trận mô tả quyền của **từng vai trò riêng lẻ**. Tài khoản nhiều vai trò nhận hợp các quyền được cấp, sau đó vẫn chịu điều kiện trạng thái, phiên bản, website và chính sách tự duyệt. Chỉ có writer thì không được duyệt; chỉ có admin thì không được xuất bản.

## 8. Luồng bàn giao và trạng thái

### 8.1. Dữ liệu và điều kiện quyết định

Đây là hợp đồng backend đề xuất, chưa phải cơ chế đã triển khai. Mỗi lần lưu nội dung tạo revision có ID/hash; bản gửi duyệt là snapshot bất biến. Lưu riêng trạng thái biên tập của revision, tiến trình agent, kết quả kiểm tra và job xuất bản. Một bài có thể có bản cũ đã đăng và bản mới đang chờ duyệt.

Quyết định duyệt lưu article ID, revision ID/hash, báo cáo/bằng chứng và phiên bản chính sách liên quan, người quyết định, thời điểm, kết quả và lý do. Quyết định xuất bản lưu thêm approval ID, site ID/origin được cho phép, hành động, remote post ID hoặc định danh tạo mới, URL/slug và hash payload. Đổi site, hành động hoặc dữ liệu đích phải xác nhận mới cho đích đó. Approval nội dung chỉ còn dùng được nếu nội dung và mọi gate vẫn hợp lệ.

Mọi chuyển trạng thái gửi kèm phiên bản bản ghi kỳ vọng và ID yêu cầu. Server đọc lại quyền, trạng thái, điều kiện trong cùng giao dịch rồi cập nhật có điều kiện và ghi audit. Chỉ một yêu cầu thắng khi cùng đóng một lần gửi duyệt. Yêu cầu lặp đúng ID trả kết quả đã lưu; yêu cầu xung đột bị từ chối và yêu cầu tải lại. SQLite phải cập nhật/giao dịch tại DB; state dùng chung trong bộ nhớ không đủ bảo đảm này.

### 8.2. Bảng chuyển trạng thái biên tập

| Từ → đến | Người / thao tác | Điều kiện phía server và phiên bản |
| --- | --- | --- |
| Chưa có → Nháp | Writer / tạo bài | Gán tác giả, workspace và revision đầu |
| Nháp hoặc Cần sửa → revision Nháp mới | Writer sở hữu / lưu; agent hoàn tất theo yêu cầu writer | Đúng phiên bản kỳ vọng; không ghi vào snapshot đã gửi; kết quả agent về muộn không ghi đè bản mới |
| Nháp → Chờ duyệt | Writer sở hữu / gửi | Nội dung đã lưu, không có lượt chạy sửa revision đó; đóng băng revision, lưu lần gửi; báo cáo thiếu phải hiện rõ, chưa có nghĩa đủ điều kiện duyệt |
| Chờ duyệt → Nháp | Writer sở hữu / rút | Lần gửi còn mở, chưa có quyết định; loại lần gửi cũ khỏi hàng chờ; sửa tiếp tạo revision mới |
| Chờ duyệt → Cần sửa | Reviewer / trả bài | Đúng revision và lần gửi còn mở; bắt buộc lý do; lưu quyết định và đóng lần gửi |
| Chờ duyệt → Đã duyệt | Reviewer / duyệt | Đúng revision/lần gửi, báo cáo còn hiệu lực, mọi gate đạt và chính sách tự duyệt cho phép; lưu approval, đóng lần gửi |
| Đã duyệt hoặc revision đã đăng → Nháp mới | Writer sở hữu / sửa tiếp | Tạo revision mới; giữ snapshot và lịch sử cũ; bản mới kiểm tra/duyệt lại, không kế thừa approval |
| Đã duyệt → Cần kiểm lại | Server / căn cứ duyệt mất hiệu lực | Ghi lý do nguồn/báo cáo/thương hiệu/chính sách thay đổi; chặn tác vụ mới, không tự sửa snapshot hoặc bài đã đăng |
| Cần kiểm lại → Chờ duyệt | Writer sở hữu / kiểm tra lại rồi gửi | Tạo lần gửi mới với báo cáo hiện hành cho đúng snapshot; nếu sửa nội dung phải tạo revision nháp mới trước; approval cũ vẫn vô hiệu |

“Sửa rồi duyệt” gồm trả về sửa hoặc rút bản, tạo revision mới, kiểm tra và duyệt lại; không sửa snapshot rồi giữ nguyên approval. Người kiêm vai trò thực hiện từng bước bằng quyền tương ứng.

### 8.3. Trạng thái tác vụ WordPress

| Từ → đến | Người / thao tác | Điều kiện và kết quả |
| --- | --- | --- |
| Chưa có → Chờ gửi | Reviewer / xác nhận hành động đích | Publish/update/delete/đổi slug bài đã đăng cần quyết định con người đúng revision và đích; gate, site allowlist, quyền hợp lệ; lưu job bền vững và khóa chống lặp |
| Chưa có → Chờ gửi nháp | Writer hoặc agent trong tích hợp được yêu cầu / tạo-cập nhật draft | Chỉ `status=draft`, site và hành động cho phép; không sửa bài đã đăng qua đường này; vẫn ghi audit |
| Chờ gửi hoặc Chờ gửi nháp → Đang gửi | Worker server | Nhận job một lần, kiểm lại quyền/gate/đích tương ứng trước gọi; gửi payload bất biến đã xác nhận, không lấy nháp mới nhất |
| Chờ gửi hoặc Chờ gửi nháp → Bị chặn | Server / kiểm lại không đạt | Lưu lý do; xử lý và xác nhận lại khi quyết định cũ không còn hợp lệ |
| Đang gửi → Thành công | Worker / đích xác nhận | Ghi remote ID, URL, trạng thái và revision đã gửi; chỉ gọi Đã đăng khi đích xác nhận publish |
| Đang gửi → Thất bại xác định | Worker / đích xác nhận thất bại | Lưu lỗi an toàn, không báo Đã đăng |
| Đang gửi → Chưa rõ kết quả | Worker / timeout hoặc mất kết nối sau gửi | Tra cứu đích bằng ID/định danh đã lưu trước khi thử lại, không tạo bài mới ngay |
| Thất bại xác định hoặc Chưa rõ kết quả → Chờ gửi / Chờ gửi nháp / Thành công | Reviewer yêu cầu thử lại hành động cần duyệt; writer/agent được phép thử lại draft; worker đối soát | Cùng định danh chống lặp và payload; kiểm lại quyết định/gate/quyền tương ứng trước gửi lại; nếu đích đã thành công chỉ ghi nhận kết quả |

Tạo nháp tự động là khả năng UC-10 đề xuất sau khi tích hợp được yêu cầu, chưa phải hành vi đang có. Mỗi hành động cập nhật/xóa/đổi slug bài đã đăng có quyết định riêng cho đúng đích. Preview local giữ nhãn riêng, không tạo kết quả WordPress giả.

Job có quyền xử lý tạm thời (lease) và thời hạn. Sau crash/restart, job Đang gửi hết hạn phải chuyển sang đối soát/Chưa rõ kết quả trước khi cân nhắc gửi lại. Không coi “worker nhận một lần” là bảo đảm không lặp tác động ngoài hệ thống.

### 8.4. Thao tác đồng thời và bản cũ đang xuất bản

- **Hai reviewer quyết định cùng lúc:** một giao dịch đóng lần gửi thành công. Người còn lại thấy quyết định đã có và tải lại. “Người đang duyệt” chỉ hỗ trợ phối hợp, không thay kiểm xung đột server.
- **Writer rút đúng lúc reviewer duyệt/trả:** cả hai so cùng phiên bản bản ghi/lần gửi. Nếu rút thắng thì quyết định bị từ chối; nếu quyết định thắng thì rút bị từ chối. Không vừa có lần gửi đã rút vừa có approval hợp lệ cho lần gửi đó.
- **Sửa khi bản cũ đang xuất bản:** tạo revision mới; job giữ snapshot cũ. UI hiện “Đang đăng bản vN · Bản vN+1 đang soạn”. Kết quả chỉ cập nhật revision đã đăng, không đổi nháp mới thành Đã đăng. Bản mới cần duyệt và quyết định cập nhật WordPress riêng.
- **Hai job cùng sửa một bài WordPress:** tuần tự hóa theo site/remote post ID và kiểm trạng thái đích để job cũ không ghi đè bản mới. Chỉ chắc chắn hủy khi chưa gửi; sau gửi phải đối soát, không hứa thu hồi tác động đang chạy.
- **Đổi căn cứ sau duyệt:** chặn job chưa gửi nếu approval mất hiệu lực. Nếu yêu cầu đã rời hệ thống, lưu/đối soát kết quả và báo cần xử lý; không giả định thu hồi được giao dịch WordPress.

UI phân biệt trạng thái biên tập, agent, kiểm chứng và xuất bản. “Chưa có báo cáo” không tự có nghĩa chạy lỗi. Khi xung đột, báo “Bản này đã có thay đổi hoặc quyết định mới, hãy tải lại” và giữ phần nhập góp ý để người dùng có thể sao chép.

## 9. Phạm vi triển khai và nghiệm thu

### Ưu tiên 1 — Quyền và dữ liệu

- Bổ sung ba vai trò, tài khoản kiêm vai trò và chính sách tự duyệt có cấu hình; lưu tác giả/người quyết định thật, phiên bản gửi duyệt, lý do trả bài và nhật ký. Không bắt buộc ba người/tài khoản.
- Chuyển từ một state dùng chung trong bộ nhớ sang cơ chế lưu/cập nhật có kiểm tra xung đột phù hợp nhiều người. SQLite hiện có chưa tự giải quyết quyền sở hữu hoặc ghi đè khi chạy nhiều tiến trình.
- Giữ dữ liệu cũ khi migration. Với bài thiếu tác giả, phải có quy tắc gán hoặc đánh dấu “Dữ liệu chuyển đổi”; không tự tạo lịch sử người duyệt giả.

### Ưu tiên 2 — Giao diện công việc

- Dùng chung khung sidebar, bỏ bộ lọc lặp; tạo danh sách riêng theo phạm vi quyền.
- Hoàn thành gửi/rút bài, trả sửa, xem góp ý và duyệt đúng phiên bản.
- Bổ sung đủ đầu ra UC-10: preview, fact-check, điểm/báo cáo Editor, JSON-LD và URL đích; hiển thị đúng trạng thái thiếu/cũ. Quản trị tối thiểu đủ cấp quyền và cấu hình các UC này.

### Ưu tiên 3 — Xuất bản và tiện ích

- Triển khai WordPress draft/publish/update sau khi quyền và gate đã ổn định.
- Hoàn thiện các UC agent và bằng chứng nghiệm thu trước phần quản trị đầy đủ. Số vai trò không là thước đo độ hoàn thiện agent.
- Bổ sung thông báo trong ứng dụng cho bài vừa gửi/trả/duyệt; chưa cần email, lịch tự đăng hoặc hệ thống chat.
- Để thao tác hàng loạt, biểu đồ quản trị và nhiều workspace cho giai đoạn có nhu cầu thực tế.

### Tiêu chí nghiệm thu

- Mỗi vai trò đăng nhập vào đúng danh sách, thấy đúng thao tác; số đếm không lộ bài ngoài quyền.
- Tài khoản chỉ có writer không thể đọc/sửa bài của người khác hoặc duyệt qua API. Writer/reviewer chỉ tự duyệt khi chính sách cho phép; demo một người vẫn cần con người xác nhận và đủ gate.
- Reviewer có thể trả bài có lý do; writer nhìn thấy và gửi lại bản mới.
- Admin quản lý quyền nhưng không vượt gate hoặc tự xuất bản với vai trò admin.
- Phiên bị khóa/thu hồi, yêu cầu có trạng thái kỳ vọng lỗi thời và approval mất hiệu lực đều bị từ chối. Revision cũ còn approval hợp lệ vẫn được thực hiện theo quyết định xuất bản đã xác nhận khi revision mới đang soạn.
- Hai reviewer hoặc thao tác rút/duyệt đồng thời chỉ có một chuyển trạng thái thành công, không ghi đè quyết định.
- Sửa khi job cũ đang gửi tạo revision mới; kết quả chỉ ghi lên revision đã gửi. Timeout được đối soát, thử lại không tạo bài WordPress trùng.
- Duyệt đúng revision; xuất bản đúng site, URL/đối tượng và hành động đã xác nhận. Đổi đích phải xác nhận mới; đầu ra UC-10 thiếu không tự được đánh dấu đạt.
- Có đủ trạng thái rỗng, đang tải, mất kết nối, lỗi, không có quyền và thay đổi chưa lưu; không biến lỗi tải thành danh sách rỗng.
- Có nhãn trường, điều hướng bàn phím, focus rõ và thông báo không chỉ dựa vào màu; evidence panel dùng được ở màn hình hẹp.
- Mọi thử nghiệm demo/fixture và preview local được ghi đúng bản chất; chỉ báo xuất bản thành công khi có xác nhận thật từ hệ thống đích.
