# Báo cáo N6.1: Đặng Bá Đông

**Cập nhật:** 02/12/2026. Bản này thay nhận xét cũ rằng UC07 mới có đếm từ khóa. Code chức năng đã tích hợp qua PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60), commit `6d837ed`.

| UC | Đã làm | Chưa đủ điều kiện kết luận |
| --- | --- | --- |
| UC01 | Luồng B02 phân tích brief/provenance, hồ sơ có phiên bản, B03 tạo câu hỏi, B04 lọc trùng/sinh bù/rà cặp và bộ eval. | Cần kiểm chéo nhãn, chấm bám hồ sơ/độ tự nhiên và ổn định năm tình huống. |
| UC07 | Engine LLM và BM25 Trước/Sau, 5 chỉ số, ba lượt/câu/kho, cache, budget/resume, lưu lịch sử và bộ phân tích 50 câu. | Cần gói mini-web UC02 và nghiệm thu bằng câu trả lời/nguồn được kiểm chéo. |

Lượt UC01 `1796186149520757593` ghi 40/40 intent và 3/5 tình huống; các lượt khác từng có 2/5 và 3/5 nên chưa ổn định. Checkpoint UC07 đang đối chiếu có 50/50 nhắc, 50/50 trích dẫn và 49/50 sắc thái. Nhãn cả hai bộ còn chờ thành viên khác duyệt. Sáu ca UC07 đạt trên nguồn kiểm soát không thay minh chứng mini-web.

Tại lần tích hợp `4eaf148`, toàn repo có 1.334 test backend đạt, 1 bỏ qua; build và eval offline đạt. Bộ trình duyệt ghi 37 ca đạt, 1 bỏ qua; trên Windows bước đóng tiến trình sau các ca còn treo. Hai check của PR #60 sau đó đều đạt theo kết quả người dùng cung cấp. Các kết quả này thay mốc kỹ thuật 75 test trong báo cáo N6.1 cũ, nhưng không phải điểm nghiệm thu chất lượng model.

Phép so từ khóa cũ vẫn giữ để tương thích; không còn mô tả nó là toàn bộ UC07 hiện tại. Các import facade của domain vẫn giữ để caller cũ dùng được.

[Báo cáo UC01](../../../domains/01-brand-and-visibility/bao-cao-uc-01.md) · [Báo cáo UC07](../../../domains/01-brand-and-visibility/bao-cao-uc-07.md) · [Bản đồ bàn giao](../../../domains/01-brand-and-visibility/n61-handoff.md).
