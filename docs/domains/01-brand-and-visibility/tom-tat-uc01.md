# Tóm tắt UC-01 (13/12/2026)

**UC-01 làm gì:** nhận brief của một thương hiệu và 1 đến 3 chủ đề, trả về hồ sơ thương hiệu (mỗi thông tin có trích dẫn từ brief) và 30 câu hỏi mà khách hàng thật có thể hỏi trợ lý AI. Bộ câu chia 12 Tìm hiểu, 6 Điều hướng, 6 Cân nhắc mua, 6 Giao dịch, không có hai câu cùng câu trả lời.

**Đã làm xong:**

- Toàn bộ luồng chạy được trên giao diện: phân tích brief, sinh câu hỏi, lọc trùng, lưu phiên bản.
- Phần hồ sơ ổn định: ca thiếu sản phẩm và ca khẳng định chưa có bằng chứng đạt ở mọi lượt chạy từ 05/12.
- Chặn được chỉ dẫn lạ chèn trong brief, không làm theo.
- Ngày 11/12 viết lại phần sinh câu: server chỉ giữ luật (số câu, chủ đề, ai được nhắc tên), model tự viết câu. Bộ câu hết rập khuôn như bản trước.
- Ngày 12/12 bỏ các chỗ chỉ hợp ngành sổ tay, hỗ trợ cả hàng hóa và dịch vụ, thêm 4 kịch bản thử nhiều ngành và nhiều chủ đề.
- Cùng ngày sửa tiếp các lỗi làm bộ nhiều chủ đề dừng giữa chừng: gắn sai chủ đề, còn 1 đến 2 câu lỗi khi hết lượt sửa, bước lọc trùng không bù đủ câu.

**Kết quả đo:** xem [bảng hồi quy](hoi-quy-uc01.md).

| Phiên bản | Ca đạt |
| --- | --- |
| Bản trước (11/12) | 8/10 |
| B03 gọn, hai bản sửa (12/12) | 9/15, rồi 10/15 |
| Bản 12/12 hỗ trợ nhiều ngành, 5 kịch bản cũ | 8/15 |
| Bản 12/12 hỗ trợ nhiều ngành, 4 kịch bản nhiều chủ đề | 1/10 |
| Bản 12/12 xếp chủ đề theo khối, 4 kịch bản nhiều chủ đề | 4/12 |
| **Bản cuối 12/12, 5 kịch bản cũ** | **15/15** |
| **Bản cuối 12/12, 4 kịch bản nhiều chủ đề** | **11/12** |
| Bản cuối ngày 12/12, 5 kịch bản cũ, 1 lượt | 5/5 |

Ca hỏng duy nhất dừng ở bước lập kế hoạch và không lưu bộ câu. Số này chỉ đo quy trình có chạy hết và qua kiểm tra tự động hay không, chưa đo câu hỏi có hay không. Mỗi ca mới chạy 3 lượt.

Trung bình một bộ câu ở bản cuối tốn 96.657 token, khoảng 0,022 USD.

Các số trên đo trước ngày 13/12. Ngày 13/12 siết điều kiện miễn lỗi rà chất lượng, mới kiểm trên dữ liệu đã lưu, chưa chạy lại bằng model.

**Chưa đạt:**

- Chưa chấm tay chất lượng câu hỏi. [Phiếu chấm](cham-tay-uc01-20261212.md) đã điền sẵn 90 câu.
- Bộ 40 câu ý định đạt 39/40 (12/12/2026), nhãn đã được thành viên nhóm kiểm chéo.
- Hai lỗi nhỏ tìm thấy khi đọc lại bản cuối (tên thương hiệu viết sai hoa thường, tiệm dịch vụ bị hỏi về giao hàng) đã sửa; chạy lại mỗi ca một lượt đều đạt. Lượt đó lộ thêm lỗi chính tả "mỳt gừng"; đã thêm luật bắt lỗi này, chưa chạy lại bằng model.

**Việc tiếp theo:** chấm tay 90 câu.

Chi tiết: [kiến trúc và chế độ lỗi](kien-truc-uc01.md), [báo cáo UC-01](bao-cao-uc-01.md).
