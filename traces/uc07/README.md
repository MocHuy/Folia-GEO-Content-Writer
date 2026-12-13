# Trace mẫu UC-07

Hai ca trích từ lượt nghiệm thu UC-07 lúc 21:51 ngày 12/12/2026, model `solar-pro4`. Câu trả lời do model thật viết trên kho mini-web, không phải kết quả từ ChatGPT hay Google. Thương hiệu Hiên Trà, Mộc Trà và các đối thủ đều hư cấu.

| Thư mục | Ca | Kết quả |
| --- | --- | --- |
| [mot-cau-hoi/](mot-cau-hoi/ket-qua.json) | Một câu hỏi, hỏi 3 lần, mỗi câu trả lời được một agent phân tích. 6 lần gọi model, 17.920 token. | Đạt 3/3 kiểm tra |
| [do-truoc-sau/](do-truoc-sau/ket-qua.json) | Đo trước và sau khi có bài: 2 câu hỏi, 3 lần, 2 kho. Chương trình bị tắt giữa chừng rồi chạy tiếp. 12 lần gọi model, 48.910 token. | Đạt 4/4 kiểm tra |

Mỗi file trong `calls/` là một lần gọi model: lời dặn, dữ liệu gửi kèm các đoạn nguồn đã tìm được, schema, câu trả lời, token, giờ bắt đầu và kết thúc.

## Ca 1: một câu hỏi

| Lần gọi | Bước |
| --- | --- |
| 001, 003, 005 | Viết câu trả lời từ các đoạn nguồn (`visibility_answer`). |
| 002, 004, 006 | Đọc câu trả lời ngay trước đó, ghi thương hiệu được nhắc, sắc thái và nguồn (`visibility_analysis`). |

Kết quả từng lần nằm ở `responses[]` của `ket-qua.json`: `answer.response` là câu trả lời, `answer.analysis` là lượt nhắc và nguồn trích.

## Ca 2: đo trước và sau

| Lần gọi | Bước |
| --- | --- |
| 030 đến 035 | 6 lần đo đầu, sau đó chương trình bị tắt (`midpoint`). |
| 036 đến 041 | 6 lần đo còn lại sau khi chạy tiếp (`after_resume`). |

Số trung bình và độ lệch chuẩn qua 3 lần hỏi, đọc ở `after_resume.repeat_metrics`:

| Chỉ số | Trước | Sau |
| --- | --- | --- |
| Lượt nhắc thương hiệu | 0 | 0,33 (lệch 0,29) |
| Độ nổi bật | 0 | 0,33 (lệch 0,29) |
| Thị phần nhắc tên | Chưa có | 100%, chỉ có ở 2/3 lần |
| Sắc thái | Chưa có | 0, chỉ có ở 2/3 lần |
| Trích dẫn website | Chưa có | Chưa có, hồ sơ của ca này không khai báo website |

Mẫu chỉ có 2 câu hỏi nên dùng để xem luồng chạy và khả năng chạy tiếp, không dùng để kết luận bài viết có hiệu quả. Ca này đếm lượt nhắc bằng code, không gọi agent phân tích.

## Cách đối chiếu

1. **File gọi và lần đo:** lần gọi 030 ứng với `attempt_log[0]`, 031 với `attempt_log[1]`, tiếp tục đến 041. `input_tokens` và `output_tokens` của hai bên bằng nhau.
2. **Không gọi lại phần đã xong:** 6 mã trong `midpoint.attempt_ids` trùng đúng 6 mã đầu của `attempt_log`, và 12 mã không lặp.
3. **Câu trả lời không bị sửa:** SHA-256 của `response.text` bằng `response.sha256`.
4. **Từ câu trả lời về nguồn:** lấy `id` trong `citations`, ví dụ `s1`, tìm nguồn cùng `id` trong `user` của lần gọi; `quote` và `chunk_id` ở hai bên giống nhau.
5. **Trước và sau chỉ khác bài viết:** `config.corpora.before.article_revisions` rỗng, `after` có một bài; phần còn lại của cấu hình dùng chung.

Đã bỏ phần danh mục toàn kho và các câu hỏi không dùng trong ca 2 cho gọn. Không có khóa API, tài khoản hay dữ liệu người dùng trong các file.
