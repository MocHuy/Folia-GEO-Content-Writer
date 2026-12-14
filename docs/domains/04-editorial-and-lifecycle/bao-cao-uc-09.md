# UC-09 · Lịch nội dung và bộ nhớ thương hiệu

## Luồng backend

1. Người lập lịch chọn một bộ prompt UC-01 đã lưu trong cùng tòa soạn và ngày bắt đầu. Backend chọn 8 bài theo cụm chủ đề, chia 2 bài mỗi tuần trong 4 tuần. Mỗi bài có từ khóa chính riêng và hai bài liên quan dự kiến.
2. Khi người dùng xác nhận chạy, worker đưa từng bài vào quy trình tạo bài hiện có, dùng kho nguồn của tòa soạn. Ngày trên lịch là mốc kế hoạch. Bài hoàn thành được đưa sang chờ duyệt, còn quyết định duyệt và xuất bản thuộc UC-10.
3. Lịch lưu ID bài, tiến độ, bước xử lý, số lượt gọi và nhật ký. Khi backend khởi động lại, worker nạp các lịch đang chạy, ghi dấu mốc **Hệ thống** vào lịch sử bài đang xử lý và tiếp tục từ bước đã lưu.
4. Chủ tòa soạn và người duyệt quản lý từng ghi nhớ. Các lượt lập dàn ý, viết và biên tập sau đó nạp ghi nhớ hiện hành. Chỉ lưu quy tắc biên tập, giới hạn 20 mục và 180 ngày kể từ lần cập nhật. Tránh lưu danh tính hoặc dữ liệu cá nhân. Backend chặn các mẫu email, URL và số điện thoại thường gặp.

## Bản đồ mã nguồn

| File | Trách nhiệm |
| --- | --- |
| [content_calendar.py](../../../backend/domains/editorial/content_calendar.py) | Tạo lịch, điều phối từng bài, checkpoint và rút gọn lịch sử tiến độ |
| [brand_memory.py](../../../backend/domains/editorial/brand_memory.py) | Lưu, sửa, xóa và hết hạn ghi nhớ của từng tòa soạn |
| [Router UC-09](../../../backend/api/routers/content_calendar.py) | API lịch và ghi nhớ, theo quyền và phạm vi tòa soạn |
| [articles.py](../../../backend/api/articles.py), [runtime.py](../../../backend/core/runtime.py), [workflow.py](../../../backend/agent/workflow.py) | Tái sử dụng quy trình tạo bài, lưu checkpoint cùng kết quả, đưa ngữ cảnh UC-09 vào lượt gọi |
| [app.py](../../../backend/app.py), [newsrooms.py](../../../backend/domains/newsroom/service.py) | Chạy worker và nạp lại lịch đang chạy khi khởi động |
| [Ca eval UC-09](../../../evals/editorial/uc-09/cases.json), [bộ chạy eval](../../../backend/domains/editorial/eval_calendar.py) | Tám ca offline dùng dữ liệu mẫu và SQLite tạm, với 0 lượt gọi provider |
| [eval_calendar_restart.py](../../../backend/domains/editorial/eval_calendar_restart.py) | Tắt một tiến trình Folia riêng trước khi worker lưu bài thứ ba, mở tiến trình mới và đối chiếu kết quả |
| [Bộ prompt mẫu](../../../evals/editorial/uc-09/prompt-set.json) | Đầu vào riêng của eval UC-09, gồm PromptSet và BrandProfile theo định dạng UC-01 |
| [Bộ chạy eval model](../../../backend/domains/editorial/calendar_model_eval.py), [ghi nhớ mẫu](../../../evals/editorial/uc-09/model-memory.json) | Dùng Bé Gạo viết, kiểm lại ghi nhớ qua ba phiên và báo vị trí có cụm từ bị cấm |
| [ContentCalendar.tsx](../../../src/features/articles/ContentCalendar.tsx) | Chọn prompt đã lưu của tòa soạn, xem lịch theo tuần, xác nhận tạo bài và theo dõi trạng thái |

UC-09 bổ sung nghiệp vụ mới. Các file dùng chung trong bảng vẫn phục vụ luồng tạo bài hiện tại.

## Rà soát file cấp backend

`backend/tools/evaluations/offline.py` gọi bộ đánh giá UC-09 từ `backend/domains/editorial/eval_calendar.py`. Đây là đường dẫn cần đưa vào commit bàn giao.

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

**8/8 ca offline đạt.** Ca sửa ghi nhớ kiểm bài tiếp theo nhận đúng nội dung A mới, giữ nguyên B và giữ nguyên ID của A.

### Tắt thật khi đang viết bài 3/8

Mở ca **Tắt tiến trình khi đang viết bài 3/8** trong panel UC-09. Bảng **Trước khi tắt / Sau khi mở lại** cho thấy hai tiến trình khác nhau, cùng ID bài và cùng checkpoint. Khi tắt, đoạn mở đã được tạo trong worker nhưng chưa được ghi vào kho dữ liệu. Khi mở lại, hệ thống giữ lịch sử đã lưu, viết lại bài từ đúng bước và hoàn tất đủ 8 bài. Hai bài đã hoàn tất trước đó giữ nguyên.

Ở trang bài viết, mở **Quá trình → Trao đổi của các bé** để thấy dòng **Hệ thống** khi backend khôi phục bài thuộc lịch đang chạy. Dòng này mô tả bước tiếp theo theo trạng thái đã lưu, ví dụ viết từ dàn ý hoặc kiểm chứng bản thảo. Ca offline tắt tiến trình Folia riêng dùng SQLite tạm và nội dung mẫu. Khi kiểm bằng model thật, bước viết chạy lại có thể tạo đoạn mở khác phần xem trước đã mất.

- Checkpoint lưu theo bước của worker. Nếu tiến trình mất giữa lúc provider trả kết quả và lúc ghi checkpoint, bước đang dở có thể gọi lại provider.
- Rút gọn áp dụng cho lịch sử tiến độ khi vượt 4.000 ký tự. Bản rút gọn giữ mục tiêu, ràng buộc, phần đã xong, trạng thái và rủi ro kèm bước tiếp theo.
- Liên kết nội bộ hiện được lưu theo ID bài trong lịch. Chèn liên kết vào bản thảo là phần còn lại.

### Đánh giá ghi nhớ bằng model

Trong **Quản trị → Đánh giá UC → UC-09**, chọn **Mở trang đối chiếu ghi nhớ** rồi bấm **Chạy đánh giá với model** ở cột phải. Bộ chọn và hai mũi tên chuyển giữa các phiên. Bấm câu được tô trong đoạn mở để xem kỳ vọng và kết quả thực tế bên cạnh. Các ca offline vẫn ở trang tổng quan.

Bộ đánh giá dùng cùng dàn ý và nguồn mẫu cho ba bản thảo mới trong SQLite tạm, mở lại dữ liệu trước từng phiên viết. Mỗi phiên tối đa ba lượt gọi, gồm lần viết đầu và hai lần sửa đầu ra nếu sai cấu trúc. Trang đối chiếu đọc đoạn mở đã lưu trong báo cáo.

- Sau khi lưu A và B, đoạn mở phải bắt đầu theo A và kết thúc theo B.
- Sau khi sửa A, ngữ cảnh phải có A mới và B. Bản thảo phải mở theo A mới và bỏ câu mở cũ.
- Sau khi xóa A, ngữ cảnh phải chỉ còn B. Cả ba phiên kiểm câu kết theo B và tìm cụm từ bị B cấm trong tiêu đề, mô tả, đoạn mở, đề mục, thân bài và FAQ.
- Bộ chấm bỏ ký hiệu trích dẫn số như `[1]` ở cuối đoạn khi đối chiếu câu kết. Báo cáo giữ đoạn gốc, kỳ vọng và kết quả từng phép kiểm. Lượt gần nhất lưu tại `.local/calendar-model-eval.json`.
- Eval model đo chặng viết từ dàn ý có sẵn. Ca tiếp tục lịch nhiều bài và kiểm checkpoint vẫn chạy bằng eval offline.

Ở lượt `solar-pro4` đầu tiên ngày 23/11/2026, phiên lưu và sửa qua toàn bộ kiểm tra. Phiên xóa dừng vì đầu ra sai cấu trúc sau hai lượt gọi. Sau lượt này, giới hạn được tăng lên ba để dùng đủ số lần sửa sẵn có của luồng Bé Gạo. Lượt tiếp theo chỉ rõ bản thảo dùng chữ số khi nguồn chưa có số liệu. Bộ mẫu bổ sung ghi chú dung tích ấm của một buổi thử giả lập để kiểm ghi nhớ với nguồn có dữ liệu cụ thể. Validator Writer vẫn chạy trên bản thảo.

Lượt cuối ngày 23/11/2026 đạt **3/3 phiên với 3 lượt gọi `solar-pro4`**. Phiên lưu nhận A và B, phiên sửa chỉ nhận A mới và B, phiên xóa chỉ nhận B. Ba bản thảo đều đáp ứng các phép kiểm nội dung; không phát hiện cụm từ bị B cấm. Đây là kết quả của kịch bản ghi nhớ trên bộ mẫu Hiên Trà.
