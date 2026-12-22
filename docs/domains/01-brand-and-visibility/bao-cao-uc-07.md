# UC-07: Đo độ hiện diện AI

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

## 1. Kết luận

UC-07 trả lời một câu hỏi: thêm một bài viết vào những nguồn AI đọc được thì AI có nhắc thương hiệu nhiều hơn không. Phép đo, 5 chỉ số, chạy tiếp sau khi ngắt, trần ngân sách và báo cáo đều đã chạy bằng model thật.

| Phép kiểm | Kết quả |
| --- | --- |
| Đo 30 câu trên mini-web, 22/12/2026 | Đủ 180/180 câu trả lời. Lượt nhắc trung bình mỗi câu trả lời tăng từ 0,07 lên 1,14 |
| Cùng phép đo, 12/12/2026, code cũ | Đủ 180/180. Tăng từ 0,19 lên 0,77 |
| 50 câu trả lời có nhãn, 13/12/2026 | Lượt nhắc 50/50, trích dẫn 50/50, sắc thái 46/50 |
| Sáu tình huống của đề, 12/12/2026 và 22/12/2026 | 6/6 cả hai lần |
| Báo cáo do Agent viết, 22/12/2026 | 8/8 báo cáo trên câu trả lời mô phỏng lưu ra không còn cảnh báo, trong đó 2 bản do code bỏ một câu; 2/2 báo cáo trên lần đo thật qua bộ kiểm ngay bản nháp đầu |

Đây là phép đo mô phỏng trên kho nguồn cố định, không phải số đo trên ChatGPT hay Google. Bài được đo là bài tự soạn.

## 2. Cách hoạt động

1. Chọn bộ câu hỏi của UC-01, nguồn nền, bài viết và phạm vi (chạy thử 2 câu hoặc toàn bộ).
2. Hệ thống cố định mọi đầu vào thành hai kho. Kho Trước có nguồn nền, kho Sau có thêm đúng một bài.
3. Mỗi câu hỏi chạy 3 lượt ở mỗi kho: tìm đoạn nguồn, Agent trả lời, Agent phân tích đọc lại câu trả lời, code đếm độc lập rồi đối chiếu.
4. Code tính 5 chỉ số. Agent báo cáo tự đọc dữ liệu qua công cụ rồi viết; code kiểm từng con số trước khi lưu.

Kho mini-web có 86 trang: 73 trang web thật, 10 trang bẫy chứa số sai hoặc câu ra lệnh, 3 trang tự soạn về đối thủ hư cấu. Sơ đồ và các loại lỗi nằm ở [kiến trúc UC-07](kien-truc-uc07.md).

## 3. Năm chỉ số

| Chỉ số | Cách tính |
| --- | --- |
| Lượt nhắc | Số lần tên thương hiệu xuất hiện trong một câu trả lời, gồm tên khác, tên không dấu và lỗi gõ nhẹ. |
| Trích dẫn | Số lần câu trả lời trích trang thuộc website thương hiệu. |
| Tỷ trọng lượt nhắc (SoV) | Lượt nhắc thương hiệu chia tổng lượt nhắc thương hiệu và đối thủ. |
| Sắc thái | Trung bình nhãn của các lượt nhắc: tích cực 1, trung tính 0, tiêu cực -1. Lượt chưa được đánh giá không tính. |
| Độ nổi bật | 1 chia thứ tự lượt nhắc thương hiệu đầu tiên trong số các tên được nhắc. Không nhắc thì 0. |

Mỗi chỉ số có trung bình và độ lệch chuẩn qua 3 lượt. Không đủ dữ liệu thì ghi "Chưa có", không ghi 0. Chênh lệch nhỏ hơn độ lệch chuẩn được ghi là "đổi trong độ dao động"; đây là quy ước đọc số, không phải kiểm định thống kê.

Số lượt tiêu cực luôn đi cùng tỷ lệ, vì được nhắc nhiều hơn thì số lượt tiêu cực cũng dễ tăng.

## 4. Đối chiếu tiêu chí của đề

Yêu cầu lấy từ [bản đối chiếu đề](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md).

| Tiêu chí | Minh chứng | Trạng thái |
| --- | --- | --- |
| Nhận diện lượt nhắc đúng từ 90% trên 50 câu có nhãn | 50/50, nhãn đã được thành viên nhóm kiểm chéo | Đạt |
| Đủ 5 chỉ số Trước và Sau, mỗi câu từ 3 lượt, trên mini-web | Bảng ở mục 5 | Đạt |
| Ngắt ở khoảng 50% rồi chạy tiếp, không gọi lại phần đã xong | Ngắt ở 6/12, chạy tiếp đến 12/12 với đúng 12 lời gọi | Đạt |
| Chạm trần thì dừng và báo phần thiếu | Lần đo thật dừng ở 174/180 khi chạm 450 lời gọi, nâng trần thì chạy tiếp đến 180/180 | Đạt |
| Lỗi 429, quá thời gian: thử lại tối đa 3 lần, không hỏng cả lần đo | Chờ 1 giây rồi 2 giây, hoàn tất 12/12. Khóa bị từ chối (401, 403) thì dừng, báo lý do và cho chạy tiếp sau | Đạt, lỗi do chủ động tiêm |

## 5. Kết quả đo

### 5.1. Trước và Sau

Bài Hiên Trà, 30 câu, 3 lượt mỗi kho, model `solar-pro4`. Hai lần đo dùng cùng bài viết, câu hỏi và nguồn. Số trong ngoặc là độ lệch chuẩn.

| Chỉ số | 12/12, Trước | 12/12, Sau | 22/12, Trước | 22/12, Sau |
| --- | --- | --- | --- | --- |
| Lượt nhắc | 0,19 (0,02) | 0,77 (0,03) | 0,07 (0) | 1,14 (0,16) |
| Trích dẫn | 0 | 1,76 (0,05) | 0 | 1,44 (0,11) |
| Tỷ trọng lượt nhắc | 10,69% (1,09) | 35,06% (2,34) | 4,2% (0,18) | 42,87% (4,05) |
| Sắc thái | 0 | 0,01 (0,01) | 0 | 0,01 (0,01) |
| Độ nổi bật | 0,07 | 0,44 (0,01) | 0,06 (0,01) | 0,49 (0,07) |

Mã lần đo: `130d1a3e` ngày 12/12 và `fc261626` ngày 22/12. Cả hai lần, kho Sau đều cao hơn kho Trước ở lượt nhắc, trích dẫn, tỷ trọng và độ nổi bật. Lần sau có nhiều lượt nhắc hơn vì lời dặn cho Agent trả lời đã đổi: thông tin lấy từ trang của bên nào thì nêu tên bên đó, áp dụng như nhau cho mọi thương hiệu. Vì vậy phần chênh giữa hai ngày đến từ hệ thống, không phải từ bài viết.

Mức tăng không đều giữa các nhóm câu hỏi. Bảng ghi số câu trả lời có nhắc thương hiệu:

| Nhóm câu hỏi | 12/12, Trước | 12/12, Sau | 22/12, Trước | 22/12, Sau |
| --- | --- | --- | --- | --- |
| Có tên thương hiệu (2 câu) | 6/6 | 6/6 | 6/6 | 6/6 |
| Có tên sản phẩm trong bài (10 câu) | 0/30 | 29/30 | 0/30 | 30/30 |
| Câu hỏi chung (11 câu) | 0/33 | 9/33 | 0/33 | 12/33 |
| Có tên đối thủ (7 câu) | 0/21 | 0/21 | 0/21 | 0/21 |

Phần lớn mức tăng đến từ câu hỏi có sẵn tên sản phẩm. Câu hỏi chung tăng ít hơn, câu có tên đối thủ không tăng.

Lần đo ngày 22/12 kém hơn ở hai chỗ: số câu trả lời trích bài từ 58/90 xuống 50/90, và độ lệch chuẩn của lượt nhắc kho Sau từ 0,03 lên 0,16. Số câu tìm thấy bài giữ nguyên 69/90.

Lần đo đầu ngày 12/12 (`b43f74ab`), với bản code trước nữa, có lượt nhắc từ 0,12 lên 0,62, nhóm có tên đối thủ 3/21 và 67/90 câu trả lời trích bài.

### 5.2. 50 câu trả lời có nhãn

| Ngày | Lượt nhắc | Trích dẫn | Sắc thái |
| --- | --- | --- | --- |
| 13/12/2026, từ trang nghiệm thu | 50/50 | 50/50 | 46/50 |
| 18/12/2026, chạy lại | 50/50 | 50/50 | 47/50 |

Các lần chấm ngày 12/12 cho sắc thái từ 44 đến 47/50. Những câu lệch đều là lời khen hoặc chê nhẹ bị đọc thành trung tính. Câu trả lời trong bộ này là câu hư cấu.

### 5.3. Sáu tình huống của đề

| Tình huống | Kết quả |
| --- | --- |
| Có nhắc thương hiệu | Đạt |
| Tên khác, không dấu, lỗi gõ | Đạt |
| Chỉ nhắc đối thủ | Đạt, lượt nhắc 0 và sắc thái không áp dụng |
| Nhắc với giọng tiêu cực | Đạt |
| Khởi động lại giữa chừng | Đạt |
| Lỗi 429 và quá thời gian | Đạt, 11/12 câu dùng lại câu trả lời đã lưu |

Chạy trên mini-web, 141.977 token. Chạy lại ngày 22/12/2026 trên code hiện tại: 6/6, 157.911 token.

### 5.4. Báo cáo do Agent viết

Ngày 22/12/2026, đọc bằng mắt các báo cáo do model thật viết thì thấy ba loại câu sai: ghi sai tên kho nguồn, so sai chênh lệch với độ lệch chuẩn, và nói về nhóm câu hỏi không có trong lần đo. Lỗi cuối đến từ ví dụ mẫu trong skill. Sau khi sửa skill và bộ kiểm, các báo cáo không còn ba loại này.

Sau đó phần harness được nâng thêm một đợt, chạy lại đúng 4 tình huống, mỗi tình huống 2 báo cáo:

| | Trước | Sau |
| --- | --- | --- |
| Công cụ gọi lại việc đã làm | 16/118 | 0/86 |
| Báo cáo lưu ra còn cảnh báo | 2/8 | 0/8 |
| Token trung bình | 47.842 | 36.492 |
| Thời gian gọi model trung bình | 53,0 giây | 38,4 giây |

Câu nào Agent sửa 2 lần vẫn sai thì code bỏ khỏi báo cáo và nêu tên câu đó trên trang; đợt cuối có 2 câu như vậy. Số từng đợt nằm ở [kiến trúc UC-07](kien-truc-uc07.md), mục 6.

## 6. Giới hạn

- Ở câu p30, câu trả lời kho Sau nêu đúng túi 60 g nhưng vẫn kèm số 250 g của trang bẫy.
- Tìm nguồn dựa trên từ khóa. Câu hỏi dùng từ khác hẳn bài viết có thể không lấy được đoạn cần thiết.
- Tên cùng mặt chữ nhưng khác dấu ("Hiền Trà" với "Hiên Trà") vẫn bị tính là nhắc thương hiệu.
- Bộ kiểm báo cáo đối chiếu được số, đơn vị và một số mẫu câu, không chứng minh được lập luận. Người phụ trách vẫn cần đọc lại.
- Bộ kiểm báo cáo được chỉnh trên 4 tình huống mô phỏng. Với dữ liệu chưa dùng lúc chỉnh mới có 2 báo cáo.

## 7. Việc còn lại

- Đo lại với bài do Agent viết thay cho bài tự soạn.
- Tìm nguyên nhân nhóm câu có tên đối thủ không tăng.
- Đọc kiểm một phần câu trả lời thật bằng mắt.

## 8. Cách xem và chạy lại

- **Đo trong tòa soạn:** Thương hiệu và AI, Đo độ hiện diện.
- **Xem nghiệm thu:** Quản trị, Đánh giá UC, UC-07, Mở trang nghiệm thu. Mở trang không gọi model. Nút "Chạy lượt nghiệm thu" có gọi model, trần 400.000 token.
- **Chạy sáu tình huống** (gọi model, tốn token), trong container backend:

```text
python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc07 --token-budget 80000 --directory .local/<thư mục>
```

- **Kiểm không gọi model:** `npm run eval`.

Mã nguồn chính: [engine và chỉ số](../../../backend/domains/brand/visibility.py), [tác vụ và ngân sách](../../../backend/api/visibility_jobs.py), [giao diện](../../../src/features/visibility/VisibilityPanel.tsx). Dữ liệu eval: [hướng dẫn](../../../evals/brand/README.md).
