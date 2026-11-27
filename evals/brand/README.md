# Thương hiệu và AI Visibility

N6.1 phụ trách UC-01 và UC-07. Đặt bộ ca hồ sơ thương hiệu, prompt và AI Visibility tại đây.

Bộ hiện có gồm [phân tích brief](../brief-analysis/README.md), [cặp câu thử embedding](../b04-embedding-pairs.json) và [bộ rà lọc trùng ngữ nghĩa](../b04-semantic-review.json).

## UC-01 · Sinh tập câu hỏi B03

[Ca Mộc Trà](uc-01-b03.json) ghi số liệu mong đợi và tiêu chí chấm thủ công.
Đầu vào và đầu ra viết sẵn dùng chung [fixture B03](../../data/runtime/prompt-generation-demo.json), tại các trường
`brand_profile`, `topics` và `result.prompt_set`. Khi chạy eval, stub `DemoPromptClient` trả bộ câu viết sẵn để service
`generate_prompts` kiểm lại hợp đồng. Bộ tiêu chí và số liệu mong đợi được đọc trong trình eval, tách khỏi ngữ cảnh sinh câu hỏi.

Chạy `npm run eval` rồi vào **Admin → Đánh giá UC → UC-01 → Mộc Trà · Pha trà tại nhà**.
Mở đầu vào, bảng luật và danh sách 30 câu. Người chấm ghi ID của câu có vấn đề và lý do theo tiêu chí trên trang.
Kết quả tự động chỉ áp dụng cho fixture và hợp đồng B03. Chấm ngữ nghĩa, bộ 40 câu gán nhãn và B04 là các phép kiểm riêng.

### Bến Gốm Studio · Kết quả UIT đã ghi nhận

[Bảng Bến Gốm Studio](uc-01-b03-ben-gom-uit.json) lưu 30 câu từ một lần chạy UIT do người dùng cung cấp.
Lần chạy đạt quy tắc tự động ngay lượt đầu, 0 lần sửa. Phân bổ theo nhãn khai báo là
10 informational, 6 navigational, 7 commercial, 7 transactional. Có 3 câu nhắc thương hiệu (p07–p09).
Bảng cung cấp chủ đề và persona, chưa kèm BrandProfile đầy đủ, tên model hoặc trace gốc.

Chấm tay riêng cho thấy p10–p12 chưa có đích điều hướng cụ thể. Khi bỏ ba câu này khỏi nhóm điều hướng
và giữ mẫu số 30, còn 3/30 (10%), dưới mức 15%. Nhóm có thể đối chiếu với p16–p18 của ca Mộc Trà,
vốn nêu đích cụ thể trong một tài liệu hư cấu. Ca Mộc Trà dùng để kiểm luật offline,
còn ca Bến Gốm minh họa khoảng cách giữa nhãn khai báo và intent người đọc xác nhận.

Admin → Đánh giá UC → UC-01 hiển thị hai mục riêng. Eval offline chỉ đọc lại bảng UIT đã lưu,
và chỉ tính điểm kiểm hợp đồng tự động cho fixture Mộc Trà.

Trong ứng dụng, chủ tòa soạn mở **Thương hiệu → Tạo câu hỏi** sau khi Folia lưu hồ sơ đủ điều kiện.
UI gửi 1–3 chủ đề đến `POST /api/brand-profiles/{id}/versions/{version}/prompts`.
API lấy đúng phiên bản hồ sơ của tòa soạn và kiểm tên, persona cùng các lỗi còn tồn tại trước khi gọi client.
Sau khi đạt kiểm luật B03, dùng **Chuyển sang lọc trùng** để lưu và chuyển tập hiện tại sang B04.
Xem [báo cáo UC01](../../docs/domains/01-brand-and-visibility/bao-cao-uc-01.md) để theo dõi tiến độ và phần còn lại.
