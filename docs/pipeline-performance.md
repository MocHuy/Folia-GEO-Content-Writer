# Tối ưu thời gian tạo bài

Mục tiêu vận hành là khoảng dưới 20 phút/bài, không phải kết quả benchmark AI đã đạt. Không tự duyệt bài để đáp ứng thời gian.

## Lưu dữ liệu

- Workspace giữ fingerprint của các hàng đã commit. Mỗi lần lưu chỉ upsert bài, nguồn và metadata thay đổi; xóa đúng hàng bị bỏ, giữ thứ tự theo position.
- Fingerprint chỉ cập nhật sau commit. Rollback và kiểm tra generation giữa các tiến trình được giữ nguyên.
- Capture N5 chỉ áp dụng cho bài thay đổi; thay đổi brand vẫn capture các bài để cập nhật hồ sơ liên quan.
- Trong một lần serialize/unpack, snapshot và lựa chọn nguồn trùng nhau được kiểm một lần. Memo kết thúc cùng thao tác, không bỏ kiểm tra blob/sidecar ở lần đọc sau.
- Không đổi cấu trúc schema SQL, không di chuyển hoặc xóa dữ liệu cũ.

## Chỉ kiểm lại phần thay đổi

`verificationCache` là dữ liệu nội bộ, không trả về article API. Cache chỉ dùng nếu unit giữ nguyên đường dẫn, text, context, đề mục, tiêu đề bài, model, policy, brand, câu hỏi mục tiêu, writer contract, citation tại vị trí đó và toàn bộ evidence hash.

Mỗi vị trí xuất hiện vẫn có unit riêng. Đổi citation hoặc ngữ cảnh phải kiểm lại; đổi tập nguồn sẽ vô hiệu hóa toàn bộ cache một cách bảo thủ, vì nguồn mới có thể bác bỏ câu cũ. Cache chứa cả kết quả tách claim dở dang, nên tiếp tục kiểm được claim chưa kiểm, không phải gọi lại bước tách.

Report cuối luôn được dựng theo toàn bộ bản cuối. Cache không tự đặt `complete=true`; kiểm tra coverage, snapshot và approval trên server vẫn áp dụng. History chỉ ghi report hoàn tất sau khi đã đánh dấu complete.

Vòng sửa tự động có finding ở vị trí cụ thể chỉ viết lại các section liên quan. Finding toàn bài, thay đổi dàn ý hoặc chỉ dẫn biên tập mới vẫn dùng toàn bài. Payload batch chỉ kèm bản thảo, location map và claim feedback của các mục được giao.

## Chạy cuốn chiếu

- Gạo chốt nhóm mục đã qua schema/citation validation, chuyển bản sao cho Đậu rồi viết nhóm kế tiếp. Snapshot đã gửi không bị Gạo sửa trực tiếp.
- Một worker kiểm chứng, tối đa một prefix mới nhất chờ chạy. Prefix chưa chạy bị thay thế sẽ không gọi model. Kết quả chỉ quay về dưới dạng cache có khóa ngữ cảnh; không gắn report của prefix vào bản cuối.
- Tiêu tìm truy vấn tiếp theo trong lúc Bắp kiểm domain của nhóm URL hiện tại. Chỉ luồng điều phối cập nhật checkpoint tìm kiếm và quyết định domain theo cơ chế transaction sẵn có.
- Tải trang dùng tối đa ba worker, thu kết quả theo thứ tự đầu vào. HTTPS, domain policy, DNS/robots/Safe Browsing và kiểm snapshot vẫn chạy qua `fetch()`.
- Mỗi bài có tối đa hai lượt AI cùng lúc. ContextVar tách ngân sách của từng luồng; lock giữ reservation trước từng request thực, kể cả retry/fallback. Cache hit không tăng lượt gọi.
- Dừng hoặc lỗi vẫn chờ giải phóng worker đang chạy; request đã gửi có thể cần chờ timeout provider. Không bỏ qua kết quả thiếu hoặc duyệt tự động.

## Giới hạn thời gian và vòng sửa

Nghiên cứu ban đầu đặt mục tiêu 240 giây cho cả khám phá domain lẫn tìm trong allowlist, không đặt lại đồng hồ sau discovery. Tìm bổ sung dùng 90 giây/đợt như trước nhưng cũng tính discovery. Khi hết thời gian, nguồn chưa đủ vẫn được báo là thiếu; request đã gửi và bước tổng hợp có thể kết thúc sau mốc này.

Luồng tự động có tối đa hai lượt xét bản thảo: kiểm bản đầu, sửa một lần rồi kiểm bản sửa. Batch, retry và kiểm prefix không tính thành vòng sửa bài. Hai đợt tìm nguồn bổ sung và trần 60 request kiểm chứng vẫn giữ nguyên. Thao tác sửa tiếp của người biên tập là yêu cầu riêng.

`pipelineMetrics` ghi `targetSeconds=1200`, thời gian xử lý chủ động `activeMs` qua các tick và số batch/thời gian theo node. Thời gian node có thể chồng nhau, không cộng chúng để kết luận wall time. Đồng hồ hoạt động trong giao diện là số đo cần dùng khi nghiệm thu dưới 20 phút.

## Kiểm chứng ngày 10/12/2026

Probe đọc dữ liệu thật của newsroom Sony: 106 nguồn, 5 bài. Dùng connection PostgreSQL read-only; các lệnh ghi trong probe chỉ được ghi nhận, không thực thi.

| Phép đo | Trước | Sau |
| --- | --- | --- |
| Load/unpack workspace | 13,568 đến 17,191 giây | 5,254 giây |
| Chuẩn bị lưu | Pack cả workspace: 11,683 đến 13,485 giây | Lưu giả lập chỉ một bài đổi progress: 0,836 giây |

Hai phép đo ở hàng lưu khác phạm vi công việc, nên không diễn giải là benchmark tốc độ commit SQL. Probe sau chỉ chuẩn bị ghi một bài, một revision N5 và generation; không ghi lại 106 nguồn. Đây là bằng chứng giảm công việc nội bộ, chưa chứng minh thời gian tạo bài với model thật.

Kiểm thử offline gồm lưu hàng thay đổi, rollback, xóa/thứ tự, memo theo thao tác, cache khi đổi câu/nguồn/model/citation/context, snapshot bất biến, bỏ prefix chờ cũ, tìm kiếm đồng thời kiểm domain và tải trang đồng thời theo thứ tự. Stub không đo chất lượng model và không gọi provider.

Kết quả: 14 kiểm thử mới đạt; nhóm Writer và tìm bổ sung đạt 115 kiểm thử, còn ba lỗi outline có sẵn. Suite chung đạt 1.869 kiểm thử, còn đúng 41 lỗi trùng baseline, không có lỗi mới. Build và lint UI đạt. Offline eval vẫn còn ca MCP search 3/4 như baseline, `providerCalls=0`. Backend đã khởi động lại và healthcheck healthy. Chưa thực hiện benchmark tạo một bài mới bằng provider thật.
