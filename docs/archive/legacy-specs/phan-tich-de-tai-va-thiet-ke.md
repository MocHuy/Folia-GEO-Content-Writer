# Folio — Phân tích sản phẩm và thiết kế lại trải nghiệm

Cập nhật: **24/10/2026**. Đây là tổng quan sản phẩm và đề xuất thiết kế; trạng thái runtime hiện hành ở [architecture](architecture.md), checklist giao diện chưa được nghiệm thu.

## Định hướng

Folio giúp người làm nội dung đi từ chủ đề đến bài có nguồn, được kiểm tra và được con người duyệt. Giao diện xoay quanh **bài viết và việc cần làm tiếp theo**, đồng thời giữ đủ nghiên cứu nguồn, kiểm chứng, biên tập, lịch sử, đo lường và cấu hình.

**Dễ dùng không có nghĩa là cắt tính năng.** Tác vụ chính nhìn thấy ngay; chức năng chuyên sâu có tên rõ, đường vào ổn định và liên kết từ đúng ngữ cảnh. Không bỏ bằng chứng, nhật ký hoặc UC để giao diện trông sạch.

Trang chủ giới thiệu mở qua liên kết riêng; workspace mặc định vào danh sách bài. Bản local một người dùng đã có đăng nhập tài khoản writer; workspace dùng chung qua mạng vẫn cần tài khoản riêng và phân quyền theo từng API.

Giữ bề mặt trắng/xám dịu, Be Vietnam Pro và chữ tối; dùng tím lavender nhẹ theo yêu cầu mới nhất thay cho cobalt ban đầu. Cải thiện bố cục, cỡ chữ và tính nhất quán; không chuyển sang olive, serif, gradient hoặc dashboard nhiều thẻ số trang trí. Desktop là mục tiêu chính; chiều sâu 3D tiết chế chỉ áp dụng cho preview trang chủ.

## Bộ tài liệu

Cập nhật đường dẫn 27/10/2026: bộ 01–08 dưới đây đã bị xóa cùng thư mục cũ; giữ bảng để tra cứu lịch sử. Thiết kế tiếp theo xem [giao diện ba vai trò](KiemTraDeTai/09-giao-dien-ba-actor.md) và [vai trò người dùng](KiemTraDeTai/actors.md).

| Tài liệu | Nội dung |
| --- | --- |
| 01 — Hiện trạng và yêu cầu (file cũ đã bị xóa) | Những gì đã có, điểm khó dùng, ràng buộc môn học, kiến trúc hiện hành |
| 02 — Luồng sử dụng và điều hướng (file cũ đã bị xóa) | Trang chủ, sitemap, lần đầu/quay lại, đăng nhập và trạng thái |
| 03 — Đặc tả màn hình (file cũ đã bị xóa) | Bố cục phác thảo, nội dung, nút chính, hành vi và lỗi |
| 04 — Giao diện và ngôn ngữ (file cũ đã bị xóa) | Màu, chữ, khoảng cách, responsive, bàn phím, câu chữ |
| 05 — Mở rộng và chiến lược điểm (file cũ đã bị xóa) | Ưu tiên UC, phủ K1–K8, công sức/rủi ro và bằng chứng |
| 06 — Lộ trình và nghiệm thu (file cũ đã bị xóa) | Chia đợt triển khai, phụ thuộc backend và kịch bản kiểm tra |
| 07 — Dọn cấu trúc sau chuyển Python (file cũ đã bị xóa) | Phân loại file, tách trách nhiệm, thứ tự refactor và kiểm tra hồi quy |
| 08 — Kế hoạch README chuyên nghiệp (file cũ đã bị xóa) | Bố cục, ảnh, quick start, minh chứng và tiêu chí kiểm tra |

## Trạng thái tài liệu và code

| Mục | Trạng thái 24/10/2026 |
| --- | --- |
| README và kiến trúc backend | Đã cập nhật theo runtime Python; tests/build/eval và Chrome QA có kết quả trong README, architecture và tài liệu 06 |
| 01 — Hiện trạng | Căn cứ từ code và browser QA; chưa có nghiên cứu người dùng hoặc accessibility audit |
| 02–04 — Luồng, màn hình, UI | Một phần đã triển khai; chi tiết còn lại là đề xuất, chưa phải nghiệm thu UC |
| 05 — Ưu tiên UC | Đề xuất lựa chọn; không phải đăng ký UC hoặc điểm đạt |
| 06 — Lộ trình | Ghi QA đã chạy và giữ backlog riêng cho phần chưa làm |
| 07 — Cấu trúc Python | Đợt tách app/API/storage/demo/workflow đã được triển khai; xem kiến trúc và README |
| 08 — README | README mới đã viết, có link ảnh home/workspace và kết quả QA; không có live model/user study |

Đọc nhanh: bảng quyết định bên dưới → 02 → 03 → 05. Khi triển khai dùng thêm 04 và 06.

## Các quyết định đề xuất

| Vấn đề | Đề xuất |
| --- | --- |
| Người mới chưa hiểu sản phẩm | Trang giới thiệu ngắn, xem bài mẫu, Bắt đầu |
| Nhiều lựa chọn ngang nhau | Điều hướng theo công việc; công cụ chuyên sâu vẫn có lối vào |
| Form tạo bài hẹp | Trang Tạo bài có phần cơ bản và tùy chọn mở rộng |
| Không rõ bước tiếp theo | Một hành động chính theo trạng thái bài |
| Kiểm chứng tách khỏi sửa | Bài và câu cần xử lý cạnh nhau; bằng chứng mở theo yêu cầu |
| Sửa bài dài trong modal | Biên tập tại trang bài, báo thay đổi chưa lưu |
| Có cần đăng nhập? | Chưa bắt buộc với demo local; thêm trước khi vận hành workspace dùng chung |
| Mở rộng lấy điểm | Làm sâu UC-02/03/04, bổ sung UC-07/10; UC-05 là mở rộng dự phòng có giá trị |
| Mở rộng tương đối gọn | Xem xét UC-06 sau khi nội dung/phiên bản ổn định; không thay thế K4 |

Đây là lựa chọn đề xuất, chưa phải đăng ký UC hoặc cam kết điểm của nhóm. Có phương án năm UC, sáu UC và lựa chọn thay UC-07 trong tài liệu 05.

## Căn cứ và giới hạn

- Đã đọc [đề tài](../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf), [rubric PDF](../doc/2026-10-06_rubric_danh_gia_do_an_cuoi_ky.md.pdf) và [slide](../doc/2026-10-07_SE373_DoAn_GioiThieu.pdf). Đề tài và rubric tự ghi bản nháp; nếu yêu cầu chính thức khác, cập nhật theo giảng viên.
- Đã đối chiếu mã giao diện, API và tài liệu chuyển backend. Runtime hiện là **React/TypeScript + Python/FastAPI**, không phải Node backend.
- Đã chạy Chrome QA cho chức năng và responsive; chi tiết, giới hạn phạm vi tại tài liệu 06 (file cũ đã bị xóa). **Chưa thử với người dùng mới và chưa có accessibility audit đầy đủ**; các nhận định UX vẫn là giả thuyết thiết kế.
- Không chạy model, không đọc `.env`, không gọi dịch vụ ngoài. Không chạy lại test/build/eval vì chỉ thay Markdown; không dùng số đo cũ làm kết quả mới.
- Giữ nguyên `doc/`. [Nội dung bản ngày 22/10 được lưu lại](archive/phan-tich-de-tai-va-thiet-ke-2026-10-22.md) để tra cứu; đã chỉnh đường link tương đối, nhưng mô tả Node/olive/Desk trong bản lưu là lịch sử, không còn hiện hành. Bộ tài liệu mới là điểm đọc chính cho thiết kế tiếp theo.

## Dọn tài liệu và kế hoạch tiếp theo

Đã hợp nhất tài liệu thiết kế trùng, cập nhật kiến trúc Python và chuyển ghi nhận cũ vào archive; xem [mục lục và bảng xử lý docs](README.md). Backend hiện đã tách trách nhiệm theo đợt 07. README sản phẩm đã cập nhật theo kế hoạch 08; browser QA và ảnh giao diện mới được ghi ở README và tài liệu 06.
