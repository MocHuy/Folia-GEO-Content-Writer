# Tóm tắt UC-01

**UC-01 làm gì:** nhận đoạn giới thiệu thương hiệu (brief) và 1 đến 3 chủ đề, trả về hồ sơ thương hiệu có trích nguồn và 30 câu hỏi giống câu khách hàng thật sẽ hỏi trợ lý AI: 12 Tìm hiểu, 6 Điều hướng, 6 Cân nhắc mua, 6 Giao dịch. UC-07 dùng bộ câu này để đo.

**Kết quả:**

| Phép kiểm | Kết quả |
| --- | --- |
| 5 kịch bản của đề, 3 lượt ngày 12/12/2026 | 15/15 |
| 4 kịch bản nhiều ngành, 3 lượt ngày 12/12/2026 | 11/12 |
| Đo lại hai lượt ngày 18/12/2026 | 5 kịch bản 9/10, nhiều ngành 6/8 |
| Đo lại ngày 22/12/2026, 5 kịch bản | 9/10, sau khi sửa câu na ná nhau 5/5 |
| Phân loại ý định trên 40 câu có nhãn | 39/40 (12/12), 40/40 (18/12 và 22/12) |

**Cách làm:** server giữ luật (số câu, ý định, chủ đề, câu nào được nhắc tên), model viết câu. Không đạt sau khi hết lượt sửa thì dừng, không lưu thành bộ hoàn tất.

**Còn thiếu:** chưa có người chấm tay chất lượng câu hỏi ([phiếu 90 câu](cham-tay-uc01-20261212.md)). Các số trên chỉ cho biết bộ câu qua kiểm tra tự động.

Chi tiết: [báo cáo](bao-cao-uc-01.md), [kiến trúc](kien-truc-uc01.md), [các lần đo](hoi-quy-uc01.md).
