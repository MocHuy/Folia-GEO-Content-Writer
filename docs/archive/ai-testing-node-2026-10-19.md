# Lịch sử kiểm tra Upstage — 19/10/2026

> Các kết quả bên dưới là ghi nhận thủ công trên mẫu cà phê của phiên bản trước đợt đổi brand và hardening. Chúng không đo code hiện tại, không phải kết quả eval hiện hành, và không đại diện hiệu năng tổng quát. Giữ lại để tra cứu lịch sử; xem `npm run eval` để chạy bộ đo offline hiện tại (không gọi provider).

API chính thức: [Upstage Chat Completions](https://console.upstage.ai/api/chat). Hai alias đã thử là `solar-mini4` và `solar-pro4`, dùng structured JSON và tắt reasoning. Không lưu API key trong kết quả hoặc trace.

## Bài kiểm tra ngắn có đáp án

Cùng 6 khẳng định về một danh mục cà phê hư cấu: nhãn supported/contradicted/unverifiable, yêu cầu quote nguyên văn từ nguồn. Một lượt cho mỗi model.

| Model trả về       | Phân loại đúng | Quote hợp lệ | Tổng token | Thời gian API |
| ------------------ | -------------- | ------------ | ---------- | ------------- |
| solar-mini4-260922 | 6/6            | 5/6          | 526        | 3,788 giây    |
| solar-pro4-260806  | 6/6            | 6/6          | 526        | 3,777 giây    |

Mini bỏ quote ở một kết luận contradicted; Pro cung cấp bằng chứng. Đây là mẫu rất nhỏ, không phải benchmark tổng quát và không chứng minh Pro luôn tốt hơn. Thời gian này không đại diện độ trễ điển hình.

## Chạy thử pipeline đầu tiên

- Mini viết bài 1.060 từ, qua 5 lời gọi gồm một vòng sửa, tổng 25.821 token. Tuy nhiên thiếu trích dẫn và 23 claim không qua kiểm tra bằng chứng; bài bị chặn duyệt.
- Pro trả dàn ý, nhưng lời gọi viết bài dài lỗi kết nối/timeout. Chưa có kết quả bài hoàn chỉnh từ lượt đó; không thể so sánh chất lượng bài của hai model từ lần chạy này.
- Sau quan sát này, đầu ra Writer đã được đổi sang `paragraphs: [{text, sourceIds}]`; số citation được backend gắn từ nguồn tồn tại thay vì phụ thuộc vào model tự gõ. Các số liệu pipeline đầu tiên ở trên thuộc phiên bản prompt trước thay đổi này.

Kết quả gốc trên máy: `.local/ai-comparison.json`, `.local/ai-checker-comparison.json`. Đây là các lần gọi provider có chủ đích từ phiên bản cũ; không chạy trong test tự động. Kết quả có thể thay đổi giữa các lần gọi API.

## Sau khi cải tiến harness

Pro tạo được bài 811 từ. Fact-checker chuyển sang chọn evidenceId, backend lấy quote nguyên văn. Lần kiểm tra lại có 20 claim: 17 được hỗ trợ, 3 chưa đủ căn cứ; bài tiếp tục bị khóa duyệt. Đây không phải tuyên bố bài đã đạt chất lượng để đăng.

Workspace lịch sử dùng Pro mặc định; đây không phải cam kết model mặc định ở phiên bản hiện tại. Trình biên tập cho sửa nội dung và kiểm lại, giữ phiên bản cũ khi lưu.
