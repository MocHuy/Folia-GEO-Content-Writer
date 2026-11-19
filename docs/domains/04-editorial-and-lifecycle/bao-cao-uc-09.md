# UC-09 · Lịch nội dung và bộ nhớ thương hiệu

## Luồng backend

1. Người lập lịch chọn một bộ prompt UC-01 đã lưu trong cùng tòa soạn và ngày bắt đầu. Backend chọn 8 bài theo cụm chủ đề, chia 2 bài mỗi tuần trong 4 tuần. Mỗi bài có từ khóa chính riêng và hai bài liên quan dự kiến.
2. Khi người dùng xác nhận chạy, worker đưa từng bài vào quy trình tạo bài hiện có, dùng kho nguồn của tòa soạn. Ngày trên lịch là mốc kế hoạch. Bài hoàn thành được đưa sang chờ duyệt, còn quyết định duyệt và xuất bản thuộc UC-10.
3. Lịch lưu ID bài, tiến độ, bước xử lý, số lượt gọi và nhật ký. Khi backend khởi động lại, worker nạp các lịch đang chạy và tiếp tục từ bước đã lưu gần nhất.
4. Chủ tòa soạn và người duyệt quản lý từng ghi nhớ. Các lượt lập dàn ý, viết và biên tập sau đó nạp ghi nhớ hiện hành. Chỉ lưu quy tắc biên tập, giới hạn 20 mục và 180 ngày kể từ lần cập nhật. Tránh lưu danh tính hoặc dữ liệu cá nhân. Backend chặn các mẫu email, URL và số điện thoại thường gặp.

## Bản đồ mã nguồn

| File | Trách nhiệm |
| --- | --- |
| [content_calendar.py](../../../backend/domains/editorial/content_calendar.py) | Tạo lịch, điều phối từng bài, checkpoint và rút gọn lịch sử tiến độ |
| [brand_memory.py](../../../backend/domains/editorial/brand_memory.py) | Lưu, sửa, xóa và hết hạn ghi nhớ của từng tòa soạn |
| [Router UC-09](../../../backend/api/routers/content_calendar.py) | API lịch và ghi nhớ, theo quyền và phạm vi tòa soạn |
| [articles.py](../../../backend/api/articles.py), [runtime.py](../../../backend/runtime.py), [workflow.py](../../../backend/agent/workflow.py) | Tái sử dụng quy trình tạo bài, lưu checkpoint cùng kết quả, đưa ngữ cảnh UC-09 vào lượt gọi |
| [app.py](../../../backend/app.py), [newsrooms.py](../../../backend/newsrooms.py) | Chạy worker và nạp lại lịch đang chạy khi khởi động |
| [Ca eval UC-09](../../../evals/editorial/uc-09/cases.json), [bộ chạy eval](../../../backend/domains/editorial/eval_calendar.py) | Sáu ca offline dùng dữ liệu mẫu và SQLite tạm, với 0 lượt gọi provider |
| [Bộ prompt mẫu](../../../evals/editorial/uc-09/prompt-set.json) | Đầu vào riêng của eval UC-09, gồm PromptSet và BrandProfile theo định dạng UC-01 |
| [ContentCalendar.tsx](../../../src/features/articles/ContentCalendar.tsx) | Chọn prompt đã lưu của tòa soạn, xem lịch theo tuần, xác nhận tạo bài và theo dõi trạng thái |

UC-09 bổ sung nghiệp vụ mới. Các file dùng chung trong bảng vẫn phục vụ luồng tạo bài hiện tại.

## Rà soát file cấp backend

`backend/eval.py` gọi bộ đánh giá UC-09 từ `backend/domains/editorial/eval_calendar.py`. Đây là đường dẫn cần đưa vào commit bàn giao.

| File giữ ở cấp backend | Lý do thay đổi và vai trò hiện tại |
| --- | --- |
| `n4_demo.py`, `n4_live.py` | Đổi import sang Editor và bộ kiểm luật trong domain. Cả hai vẫn chạy luồng từ dàn ý, viết bài đến biên tập. |
| `eval.py` | Gọi bộ eval UC-05 và UC-09, đồng thời tổng hợp các ca tìm nguồn, kiểm chứng và kiểm luật bản thảo cho `npm run eval`. |
| `newsrooms.py` | Nạp lại tòa soạn có lịch đang chạy khi backend khởi động. File vẫn quản lý tòa soạn, thành viên và dữ liệu từng tòa soạn. |
| `paths.py` | Khai báo đường dẫn bộ ca UC-05 và báo cáo offline chung cho bộ eval và API quản trị. |
| `runtime.py` | Nạp ghi nhớ và lưu checkpoint cho bài trong lịch, đồng thời tiếp tục chạy và lưu mọi bài viết. |

## API

Các endpoint dùng phiên đăng nhập và header `X-Folio-Newsroom`.

| Thao tác | Endpoint |
| --- | --- |
| Lưu lịch ở trạng thái `planned` | `POST /api/content-calendars` với `promptSetKey`, `startDate` theo định dạng `YYYY-MM-DD`, và `engine` nếu cần chạy mẫu |
| Xem lịch và từng checkpoint | `GET /api/content-calendars` hoặc `GET /api/content-calendars/{id}` |
| Xác nhận chạy | `POST /api/content-calendars/{id}/start` |
| Xem, thêm, sửa và xóa ghi nhớ | `GET/POST /api/brand-memory`, `PUT/DELETE /api/brand-memory/{id}` |

## Kiểm chứng

Để thử giao diện, mở **Tòa soạn → Lập lịch nội dung**. Nếu tòa soạn chưa có bộ prompt, mở **Lọc trùng prompt** để nhập một bộ. Chọn **Dữ liệu mẫu**, lưu lịch, xem đủ 8 bài trong 4 tuần rồi bấm **Bắt đầu tạo 8 bài** để thử luồng offline.

`npm run eval` ghi kết quả UC-09 vào mục `calendar` trong `.local/eval-report.json`. Mở **Quản trị → Đánh giá UC → UC-09** và bấm từng ca để xem kịch bản, kỳ vọng, giá trị đo được và điều kiện đạt hoặc trượt. Mở ca chỉ đọc báo cáo đã lưu. Khi chạy backend bằng Docker, chép báo cáo bằng `docker compose cp .local/eval-report.json backend:/app/.local/eval-report.json` rồi bấm **Tải lại**. Bộ ca hiện tại chạy bằng dữ liệu mẫu với 0 lượt gọi model.

- Checkpoint lưu theo bước của worker. Nếu tiến trình mất giữa lúc provider trả kết quả và lúc ghi checkpoint, bước đang dở có thể gọi lại provider.
- Rút gọn áp dụng cho lịch sử tiến độ khi vượt 4.000 ký tự. Bản rút gọn giữ mục tiêu, ràng buộc, phần đã xong, trạng thái và rủi ro kèm bước tiếp theo.
- Liên kết nội bộ hiện được lưu theo ID bài trong lịch. Chèn liên kết vào bản thảo là phần còn lại.

### Đánh giá ghi nhớ bằng model

Trong **Quản trị → Đánh giá UC → UC-09**, bấm **Chạy đánh giá với model**. Bộ đánh giá dùng dàn ý và nguồn mẫu có sẵn, chạy chặng viết của Bé Gạo trên hai bản thảo độc lập trong SQLite tạm. Báo cáo hiện ghi nhớ đã gửi, đoạn mở bài thực tế và kết quả đối chiếu, tối đa hai lượt gọi mỗi ca.

- Phiên đầu đọc lại ghi nhớ A và B. Đoạn mở bài phải bắt đầu theo A và kết thúc theo B.
- Phiên sau xóa A, mở lại dữ liệu và viết bản thảo mới. Câu mở cũ phải vắng mặt và câu kết theo B phải còn.
- Quy tắc mẫu nằm trong [model-memory.json](../../../evals/editorial/uc-09/model-memory.json). Lần chạy gần nhất được lưu ở `.local/calendar-model-eval.json`. Kết quả lượt model chỉ đo việc áp dụng ghi nhớ vào đoạn mở bài.
