# Trace mẫu UC-07

Ca 1 và ca 2 trích từ lượt nghiệm thu UC-07 lúc 21:51 ngày 12/12/2026, câu trả lời do model thật viết trên kho mini-web. Ca 3 chạy lúc 19:43 ngày 22/12/2026: câu trả lời là dữ liệu mô phỏng soạn sẵn, còn báo cáo do model thật đọc số và viết. Cả ba dùng model `solar-pro4`, không phải kết quả từ ChatGPT hay Google. Thương hiệu Hiên Trà, Mộc Trà và các đối thủ đều hư cấu.

| Thư mục | Ca | Kết quả |
| --- | --- | --- |
| [mot-cau-hoi/](mot-cau-hoi/ket-qua.json) | Một câu hỏi, hỏi 3 lần, mỗi câu trả lời được một agent phân tích. 6 lần gọi model, 17.920 token. | Đạt 3/3 kiểm tra |
| [do-truoc-sau/](do-truoc-sau/ket-qua.json) | Đo trước và sau khi có bài: 2 câu hỏi, 3 lần, 2 kho. Chương trình bị tắt giữa chừng rồi chạy tiếp. 12 lần gọi model, 48.910 token. | Đạt 4/4 kiểm tra |
| [viet-bao-cao/](viet-bao-cao/ket-qua.json) | Agent tự đọc số đo rồi viết báo cáo cho tình huống được nhắc nhiều hơn nhưng có thêm lời chê. 7 lần gọi model, 40.832 token. | Hoàn thành sau 1 lượt tự sửa, bộ kiểm không còn cảnh báo |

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

## Ca 3: viết báo cáo

| Lần gọi | Bước |
| --- | --- |
| 001 đến 005 | Agent chọn công cụ để đọc số đo, câu trả lời và bài viết (`visibility_report_read`). |
| 006 | Bản nháp đầu (`visibility_report`), bộ kiểm trả về 1 lỗi: phần nguyên nhân nói AI không nêu tên thương hiệu, trong khi mọi câu trả lời chê đều nêu tên. |
| 007 | Sửa lần 1, câu sai được thay bằng nhận xét có trong câu trả lời đã dẫn. Bộ kiểm không còn cảnh báo. |

Các bước đọc nằm ở `report.agent.steps` của `ket-qua.json`, lỗi của từng bản nháp ở `report.issues`. Ba chỗ nên xem:

- **Agent tự chọn việc:** 12 bước trong 5 lượt đọc, không gọi lại việc nào đã làm. Lý do chọn ở từng lượt nằm ở `report.agent.reasons`.
- **Nén ngữ cảnh:** ở lượt đọc 2, ngữ cảnh giảm từ 9.217 xuống 2.582 token (ước tính), kiểm sau khi nén không có lỗi, ghi ở `report.agent.compactions`. Lần gọi 003 cho thấy trạng thái năm phần sau khi nén.
- **Đọc đúng tình huống:** lượt chê tăng từ 2 lên 3 nhưng tỷ lệ giảm từ 22,22% xuống 11,11%.

Các con số trong báo cáo khớp dữ liệu đo. Phần diễn giải vẫn còn yếu: mục đọc tín hiệu gọi sắc thái là "chỉ số đi ngược", dù sắc thái chỉ đổi trong độ dao động. Bộ kiểm không bắt được lỗi diễn giải kiểu này.

## Cách đối chiếu

Áp dụng cho ca 1 và ca 2.

1. **File gọi và lần đo:** lần gọi 030 ứng với `attempt_log[0]`, 031 với `attempt_log[1]`, tiếp tục đến 041. `input_tokens` và `output_tokens` của hai bên bằng nhau.
2. **Không gọi lại phần đã xong:** 6 mã trong `midpoint.attempt_ids` trùng đúng 6 mã đầu của `attempt_log`, và 12 mã không lặp.
3. **Câu trả lời không bị sửa:** SHA-256 của `response.text` bằng `response.sha256`.
4. **Từ câu trả lời về nguồn:** lấy `id` trong `citations`, ví dụ `s1`, tìm nguồn cùng `id` trong `user` của lần gọi; `quote` và `chunk_id` ở hai bên giống nhau.
5. **Trước và sau chỉ khác bài viết:** `config.corpora.before.article_revisions` rỗng, `after` có một bài; phần còn lại của cấu hình dùng chung.

Đã bỏ phần danh mục toàn kho và các câu hỏi không dùng trong ca 2 cho gọn. Không có khóa API, tài khoản hay dữ liệu người dùng trong các file.
