# Tài liệu Folio

Điểm đọc chung của Folio. Yêu cầu môn gốc ở [`doc/`](../doc/), không chỉnh sửa. README ghi cách chạy BE/FE; kiến trúc, cấu hình tích hợp và kết quả kiểm tra nằm trong `architecture.md`.

## Tài liệu hiện hành

| Muốn tìm | Đọc |
| --- | --- |
| Cài và chạy | [README dự án](../README.md) |
| N5: code, demo offline, checklist làm tay | [Bàn giao N5](N5/README.md) · [API/contract](N5/contracts.md) · [Kiểm tra](N5/validation.md) |
| N5 tích hợp Editor v2 và BrandProfile N2 | [Bàn giao 06/11 và checklist WordPress](N5/integration-2026-11-06.md) |
| N3: Nguồn, Hybrid Retrieval và Fact-check (N3.1, N3.2, N3.3) | [Chỉ mục & Hướng dẫn N3](N3/INDEX.md) · [N3.1](N3/README.md) · [N3.2](N3/N3.2-handover-report.md) · [Hợp đồng N3.3](../contracts/n3-03/README.md) |
| Runtime/API Python đang có | [Kiến trúc hiện hành](architecture.md) |
| Contract N2 B01 cho brand/prompt/phép đo | [Schema, ví dụ và bàn giao B01](n2-b01-contracts.md) — đề xuất chờ nhóm thống nhất; chưa tích hợp API |
| N2.1 B02 phân tích brief | [Service, component mẫu và kiểm chứng B02](n2-b02-brief-analysis.md) — client inject, demo fixture offline; chưa nối API/lưu hồ sơ |
| N2.2 B03 sinh và kiểm tập prompt | [Service, validator quy tắc và bảng mẫu B03](n2-b03-prompt-generation.md) — client inject, chưa đánh giá ngữ nghĩa/B04 |
| N2.2 B04 loại prompt trùng ngữ nghĩa | [Bàn giao B04 ngày 10/11/2026](n2-b04-semantic-dedup.md) — đã thử luồng thật và lưu v1/v2; eval 30 cặp nhãn tạm: precision 66.7%, recall 22.2%; chưa nghiệm thu UC-01 |
| Giao diện và quyền cho Writer, Reviewer, Admin | [Phân tích giao diện ba actor](KiemTraDeTai/09-giao-dien-ba-actor.md) — đề xuất |
| Quyết định sản phẩm và tổng quan thiết kế lại | [Phân tích đề tài và thiết kế](phan-tich-de-tai-va-thiet-ke.md) |
| Vai trò và chính sách kiêm nhiệm | [Vai trò người dùng](KiemTraDeTai/actors.md) — đề xuất |
| Chia việc nhóm 5 người và các mốc song song | [Kế hoạch phân công](KiemTraDeTai/10-ke-hoach-phan-cong-5-nguoi.md) — đề xuất |
| Đối chiếu yêu cầu môn học và UC | [Danh sách use case](KiemTraDeTai/03-DanhSachUseCase.md) |
| Lịch sử chuyển Python và chạy thử Node | [Archive](archive/README.md) |

`architecture.md` mô tả **đang có**. Hai file `actors.md` và `09-giao-dien-ba-actor.md` trong `KiemTraDeTai/` mô tả **đề xuất**. Thư mục `thiet-ke-trai-nghiem/` cũ đã bị xóa, các tài liệu 01–08 ở đó hiện không còn; bản tổng quan giữ ghi nhận lịch sử, không thay thế các file đã mất. `archive/` dùng để tra cứu lịch sử.

## Trạng thái hiện tại

- Backend đã tách API, storage/migration, demo, runtime và workflow/verification. Đã thêm Tavily và tải URL ngày 26/10/2026. Xem [kiến trúc](architecture.md) để biết kết quả kiểm thử mới nhất, phạm vi gọi thật và giới hạn.
- Kết quả QA từng được ghi trong bộ thiết kế cũ không còn đầy đủ sau khi xóa thư mục. Xem kiến trúc để biết bằng chứng còn lưu; ảnh [home](screenshots/folio-home.png) và [workspace](screenshots/folio-workspace.png) vẫn là tư liệu tham khảo.

## Lịch sử dọn tài liệu

| File cũ | Xử lý | Vì sao |
| --- | --- | --- |
| `phan-tich-de-tai-va-thiet-ke.md` dài, lẫn cập nhật nhiều thời điểm | Viết lại thành tổng quan; tách thiết kế theo chủ đề, giữ nội dung cũ ở archive | Dễ đọc/chỉnh từng phần, không dùng kiến trúc Node cũ để làm mới |
| `architecture.md` mô tả Node | Viết lại đúng Python/FastAPI | Một tài liệu kiến trúc hiện hành |
| `design-references.md` | Hợp nhất nguồn tham khảo và quy chuẩn vào tài liệu 04; bỏ file riêng | Tránh hai hướng trắng/cobalt và olive/serif mâu thuẫn |
| `ai-testing.md` | Chuyển `archive/ai-testing-node-2026-10-19.md` | Kết quả model phiên bản Node cũ, vẫn cần giữ bằng chứng |
| `python-migration.md` | Chuyển `archive/python-migration-2026-10-22.md` | Nhật ký chuyển đổi một lần; thông tin vận hành ở README/architecture |
| `screenshots/folio-desktop.png` | Giữ làm tư liệu cũ | Chưa xác minh là ảnh UI cuối; chưa quảng bá là ảnh mới |

Số file thiết kế tăng vì tách trách nhiệm theo yêu cầu, nhưng chỉ còn một bộ hướng dẫn chính. Không xóa bằng chứng hữu ích chỉ để giảm số file. Runtime data trong `.local/` và `legacy/node-backend/` được giữ riêng.

## Quy tắc duy trì

- Cài đặt/lệnh: README dự án. Kiến trúc/API: architecture. UX/backlog: bộ phân tích. Kết quả đo: báo cáo có ngày/phiên bản và giới hạn, không chép số vào nhiều nơi.
- Khi một đề xuất được triển khai, cập nhật trạng thái và liên kết bằng chứng; không giữ hai bản “hiện hành” trái nhau.
- File mới chỉ khi có mục đích riêng; nội dung trùng thì liên kết đến nguồn chính.
- Tài liệu lịch sử có thể mô tả file/code đã bỏ, không dùng làm chỉ dẫn chạy hiện tại.
