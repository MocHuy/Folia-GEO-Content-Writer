# Trace mẫu UC-01

Một lượt chạy thật ca "brief đầy đủ" ngày 12/12/2026, model `solar-pro4`. Thương hiệu Nếp Giấy và các đối thủ đều hư cấu.

**Kết quả:** đạt cả 8 kiểm tra. Bộ 30 câu gồm 12 Tìm hiểu, 6 Điều hướng, 6 Cân nhắc mua, 6 Giao dịch; 3 câu nhắc tên thương hiệu; cặp câu gần nhau nhất có cosine 0,841. Cả ca dùng 80.538 token, 17 lần gọi model và 1 lần tính embedding.

| File | Nội dung |
| --- | --- |
| [brief-day-du/ket-qua.json](brief-day-du/ket-qua.json) | Brief đầu vào, hồ sơ thương hiệu, bộ câu hỏi, kết quả lọc trùng và từng kiểm tra. |
| [brief-day-du/calls/](brief-day-du/calls/) | Mỗi lần gọi model một file: lời dặn, dữ liệu gửi, schema, câu trả lời, token, giờ bắt đầu và kết thúc. |

| Lần gọi | Bước |
| --- | --- |
| 001, 002 | B02: phân loại từng đoạn brief, rồi trích hồ sơ. |
| 003, 004 | B03: lập kế hoạch 30 vị trí, sửa kế hoạch một lần. |
| 005 | B03: rà ý định của kế hoạch. |
| 006 | B03: viết 30 câu. |
| 007, 008 | B03: rà ý định và chất lượng. |
| 009 đến 014 | B03: hai lượt sửa, mỗi lượt rà lại ý định và chất lượng. |
| 015 | B03: đọc ý định lần hai. |
| 016 | B04: tính embedding. Không gọi model ngôn ngữ nên không có file. |
| 017 | B04: rà các cặp câu gần nghĩa. |
| 018 | Đọc ý định lần cuối trên bộ hoàn tất. |
