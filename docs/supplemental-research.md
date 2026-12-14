# Nghiên cứu bổ sung trong pipeline viết bài

Gạo có thể trả `research_requests` trong kết quả của từng batch. Mỗi yêu cầu gồm câu hỏi trung tính `text`, lý do `reason` và `section_id` đang viết. Bắp kiểm tra phạm vi theo câu hỏi mục tiêu và dàn ý trước khi Tiêu tìm nguồn. Không coi ý tưởng của Gạo là dữ kiện đã đúng. Kết quả được trả về trong `research_feedback` để Gạo viết tiếp batch đó hoặc bỏ ý thiếu căn cứ.

Sau khi kiểm chứng xong, Đậu có thể gửi các khẳng định chưa đủ căn cứ hoặc bị bác bỏ để Tiêu tìm và Bắp đối chiếu cả hai chiều. Đậu giữ nguyên bản thảo. Khi có thêm nguồn hoặc chunk, báo cáo cũ bị vô hiệu hóa và toàn bài được kiểm lại. Lỗi trích dẫn tại câu được gửi về Gạo sửa, không tự tìm thêm nguồn để hợp thức hóa câu.

## Giới hạn và tính ổn định

Nếu Gạo trả `research_requests` rỗng nhưng có `missing_info`, các ghi chú còn thiếu cũng được chuyển thành yêu cầu cho đúng batch đang viết. Không gửi lại ghi chú đã xử lý trong cùng batch. Bắp đối chiếu từng ý trong một phản hồi riêng để tránh cắt kết quả khi nhiều ý cùng có nhiều đoạn bằng chứng.

Tin nhờ tìm nguồn, tiến trình của Tiêu và phản hồi của Bắp được đẩy vào nhật ký trực tiếp qua `researchEventEntry`, sau đó lưu cùng ID để không hiển thị trùng. Tab Trao đổi nhóm theo lượt bổ sung, tách khỏi lần nghiên cứu đầu. Với lịch sử cũ chưa có số lượt, giao diện suy ra ranh giới từ tin bàn giao. Lỗi giới hạn token ở bước tìm nguồn được giữ đúng thông báo, không đổi thành thông báo đang viết.

- Tối đa hai vòng bổ sung dùng chung cho một bài, mỗi vòng tối đa ba ý. Không tìm lại cùng yêu cầu.
- Giữ các ngân sách gọi AI hiện có. Mỗi vòng web tối đa ba lượt tìm trong phần ngân sách tìm kiếm còn lại và tối đa 90 giây cho pha nghiên cứu trong allowlist. Discovery tiếp tục dùng giới hạn riêng của ResearchService và ngân sách discovery/metadata hiện có.
- Chế độ thư viện chỉ dùng nguồn của bài và tri thức thương hiệu được phép. Không tự chuyển sang web.
- Giữ nguyên vị trí nguồn, snapshot và chunk đang được trích. Chỉ nối nguồn mới hoặc chunk mới của cùng snapshot. Một snapshot mới cho cùng ID không tự thay thế snapshot cũ.
- Nhật ký ghi yêu cầu, bé gửi, kết quả tìm, lý do dừng và nguồn bổ sung. Lỗi provider, hết ngân sách và không tìm thấy bằng chứng là các kết quả khác nhau.

## Đánh giá từng khẳng định

`evidenceAssessment` lưu mỗi đoạn nguồn, quan hệ `entails/refutes/neutral`, lý do và các kiểm tra chủ thể, nội dung, số liệu, phạm vi. Tổng hợp bằng `pass/fail/unknown` cho hỗ trợ trực tiếp, phạm vi, độc lập, quy tắc Tier, thời điểm, bất đồng và trích dẫn tại câu. Đây là rubric của Folia, không phải điểm tin cậy đã được hiệu chuẩn hay xác suất khẳng định đúng.

Quy tắc số liệu một nguồn A hoặc hai nguồn B độc lập giữ nguyên theo yêu cầu đồ án UC4. Chỉ đếm nguồn trực tiếp hỗ trợ đủ số liệu. Một nguồn nói sạc nhanh nhưng không nêu thời lượng không chứng minh số giờ nghe. Nguồn thiếu ngày luôn có thời điểm `unknown`. Nguồn cũ về đúng model cũ không mặc định bị loại. Nếu có hỗ trợ lẫn bác bỏ cùng phạm vi, giữ `unverifiable` và yêu cầu làm rõ.

Kết luận hiển thị được tạo sau tất cả guard, không ghép nhãn mới với giải thích cũ. Giữ riêng `modelVerdict/modelExplanation` để chẩn đoán. Các phản hồi provider cũ chưa có đánh giá riêng từng chunk vẫn được đọc bằng đường tương thích bảo thủ. Trích dẫn và số liệu tiếp tục bị kiểm tra ở server; không tự công bố bài.

Tiêu chí hỗ trợ theo đoạn nguồn tham khảo cách đặt vấn đề attribution của [AIS](https://research.google/pubs/measuring-attribution-in-natural-language-generation-models/) và đánh giá citation của [ALCE](https://aclanthology.org/2023.emnlp-main.398/). Tính liên quan và thời điểm tham khảo checklist [CRAAP](https://library.csuchico.edu/sites/default/files/craap-test.pdf). Các tài liệu này không quy định rubric, trọng số hay ngưỡng riêng của Folia. Giới hạn hai vòng, ba ý và phát hiện câu lặp từ 12 từ là lựa chọn triển khai của dự án.

Độc lập hiện được kiểm tra bằng domain và snapshot khác nhau theo hàm chính sách sẵn có. Hệ thống chưa đối chiếu quan hệ sở hữu giữa các nhà xuất bản; đây là giới hạn của phép kiểm tra, không phải chứng nhận độc lập tuyệt đối.

## Kiểm tra

`backend/tests/agent/test_supplemental_research.py` dùng stub, không đọc `.env` hay gọi provider. Bao phủ tìm được nguồn, không có nguồn, nguồn bác bỏ, hết ngân sách, ngoài phạm vi, vòng lặp, snapshot, trích dẫn và việc Đậu không sửa nội dung. Test trình duyệt kiểm tra hiển thị lý do và trạng thái chưa rõ. Đây là kiểm thử hợp đồng; không trình bày tỷ lệ test qua là độ chính xác của AI. Đo citation precision/recall và độ đúng verdict thực tế cần bộ khẳng định được người đánh giá gắn nhãn riêng, giữ ngoài đầu vào runtime.

Thay đổi áp dụng cho lần viết hoặc kiểm lại tiếp theo; không tự sửa bài và dữ liệu đã lưu.
