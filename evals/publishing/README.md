# JSON-LD, xuất bản và MCP

Nguyễn Hữu Nghĩa (`huunghiac`) phụ trách UC-06, UC-10 và UC-11. `npm run eval` tạo `.local/eval-report.json`; mở **Quản trị → Đánh giá UC**, chọn **JSON-LD và xuất bản** rồi **Tải lại** để xem kết quả từng ca. Trang quản trị chỉ đọc báo cáo, không chạy demo hay gọi provider.

Khi máy chưa có báo cáo hoặc báo cáo cũ thiếu các UC này, trang dùng [bản kiểm thử offline đã lưu](recorded-offline.json): UC-06 đạt 9/9, UC-10 đạt 3/3, UC-11 đạt 4/4. Bản này được trích từ lần chạy `npm run eval` thành công ngày 16/12/2026, có thời gian và kết quả từng ca; chỉ dùng hiển thị quản trị. Giao diện ghi rõ nguồn đã lưu. Kết quả tại máy luôn được ưu tiên, kể cả ca trượt. Báo cáo hỏng vẫn báo lỗi. Docker dùng volume `.local` riêng nên kết quả chạy trên host không tự xuất hiện trong container.

| UC | Kiểm thử trong báo cáo | Kiểm thử bổ sung |
| --- | --- | --- |
| UC-06 | JSON-LD xác định từ bài mẫu: FAQ nguyên văn, HowTo đúng thứ tự, không thêm kiểu khi thiếu nội dung, ký tự đặc biệt, ngày sửa, từ chối trường không có nguồn và giới hạn sửa. | [Validator](../../backend/tests/publishing/test_n5_schema.py) |
| UC-10 | WordPress giả lập: chặn thực thi trước xác nhận, mất phản hồi sau khi ghi, đối soát không ghi lần hai trong kịch bản mẫu. | [API xuất bản](../../backend/tests/publishing/test_n5_publication.py), [trình duyệt](../../tests/e2e/publishing.spec.ts) |
| UC-11 | Kết nối tiến trình MCP cục bộ qua `stdio`: danh mục 5 công cụ và 3 tài nguyên, đọc brand, tra nguồn mẫu và từ chối tạo nháp với scope `read`. | [Giao thức và phân quyền](../../backend/tests/integrations/test_mcp_gateway.py) |

Báo cáo dùng dữ liệu mẫu, không đọc `.env`, không gọi model hay WordPress thật. Số ca đạt không phải điểm nghiệm thu môn học, kết quả Google Rich Results Test hoặc phép đo chất lượng model.
