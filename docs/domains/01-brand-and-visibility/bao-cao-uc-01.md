# UC-01: Phân tích thương hiệu và sinh bộ câu hỏi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

## 1. Kết luận

UC-01 có đủ luồng trên giao diện: lập hồ sơ, sinh câu hỏi, lọc trùng, lưu phiên bản và xem lại bộ cũ.

| Phép kiểm | 12/12/2026, 3 lượt | 18/12/2026, 2 lượt | 22/12/2026 |
| --- | --- | --- | --- |
| 5 kịch bản của đề | 15/15 | 9/10 | 9/10 qua 2 lượt; bản cuối 5/5 qua 1 lượt |
| 4 kịch bản nhiều ngành, nhiều chủ đề | 11/12 | 6/8 | Chưa đo lại |
| Phân loại ý định trên 40 câu có nhãn | 39/40 | 40/40 | 40/40 |

Còn một việc: chưa có người chấm tay chất lượng câu hỏi. Các số trên chỉ cho biết bộ câu qua kiểm tra tự động.

## 2. UC-01 làm gì

Muốn biết trợ lý AI có nhắc đến một thương hiệu hay không, cần một bộ câu hỏi giống câu khách hàng thật sẽ hỏi. UC-01 tạo bộ câu đó, UC-07 dùng nó để đo.

- **Đầu vào:** đoạn giới thiệu thương hiệu (brief) hoặc thông tin đã nhập khi tạo tòa soạn, cùng 1 đến 3 chủ đề.
- **Đầu ra:** hồ sơ thương hiệu có trích nguồn và bộ ít nhất 30 câu hỏi đã lọc trùng.

Ví dụ với thương hiệu sổ tay hư cấu Nếp Giấy, chủ đề "Chọn sổ ghi bài và lên lịch học":

| Ý định | Số câu | Câu do hệ thống sinh |
| --- | --- | --- |
| Tìm hiểu | 12 | Sổ kẻ dòng và sổ giấy chấm khác nhau thế nào về cách ghi nhanh? |
| Điều hướng | 6 | Trang hướng dẫn chọn sổ của Nếp Giấy ở đâu? |
| Cân nhắc mua | 6 | Sổ bỏ túi hay sổ A5 kẻ dòng đáng mua hơn nếu cần mang theo nhẹ? |
| Giao dịch | 6 | Đặt sổ giấy chấm 55000 đồng online thì trả tiền khi nhận hàng thế nào? |

Chỉ câu Điều hướng được nhắc tên thương hiệu. Nếu câu khác cũng nhắc tên thì không còn đo được AI có tự nhắc đến thương hiệu hay không.

## 3. Cách hoạt động

| Bước | Việc làm | Khi có lỗi |
| --- | --- | --- |
| Lọc brief | Che các câu ra lệnh cho AI chèn trong brief. | Brief chỉ toàn câu ra lệnh thì dừng. |
| Lập hồ sơ (B02) | Model trích thông tin, server đối chiếu với nguyên văn brief. | Thông tin thiếu được liệt kê kèm câu hỏi làm rõ, không tự điền. |
| Sinh câu (B03) | Server chia 30 vị trí theo ý định, chủ đề và chân dung khách hàng. Model lập kế hoạch rồi viết câu. Server kiểm hình thức, model rà ý định và chất lượng. | Sửa kế hoạch và sửa câu, mỗi phần tối đa 2 lần. Còn từ 1 đến 6 câu lỗi thì model viết phương án thay thế. |
| Lọc trùng (B04) | So embedding mọi cặp câu, model rà các cặp gần nghĩa, bỏ câu trùng rồi sinh bù tối đa 3 vòng. | Hết lượt bù thì đưa cặp còn lại cho người dùng chọn. |

- **Server giữ luật, model viết nội dung.** Model không đổi được số câu, ý định, chủ đề hay ai được nhắc tên. Server không viết câu thay model.
- **Không đạt thì không lưu thành bộ hoàn tất.** Hệ thống dừng và báo lý do.
- **Không phụ thuộc một ngành.** Gợi ý thay đổi theo thương hiệu bán hàng hóa hay dịch vụ.

Sơ đồ và bảng các loại lỗi nằm ở [kiến trúc UC-01](kien-truc-uc01.md).

## 4. Đối chiếu sáu tiêu chí của đề

Yêu cầu lấy từ [bản đối chiếu đề](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md). Số liệu tính trên 27 ca ngày 12/12/2026, trong đó 20 ca có bộ câu hoàn tất.

| Tiêu chí | Kết quả đo | Trạng thái |
| --- | --- | --- |
| Đúng schema, tự sửa tối đa 2 lần, quá giới hạn thì báo lỗi | Bộ 5 kịch bản: 24/24 hồ sơ và bộ câu đúng schema, không bước nào vượt 2 lần sửa | Đạt |
| Ít nhất 30 câu, đủ 4 ý định, mỗi ý định từ 15% | Cả 20 bộ có đúng 30 câu, nhóm ít nhất chiếm 16,7% | Đạt |
| Mọi cặp câu có cosine dưới 0,9 | Cặp gần nhất trong 20 bộ là 0,899 | Đạt |
| Chỉ câu Điều hướng nhắc tên, tối đa 10% | Mỗi bộ 2 đến 3 câu. Một câu Tìm hiểu từng lọt luật vì tên viết sai hoa thường, đã sửa | Đạt sau khi sửa |
| Phân loại ý định đúng từ 80% trên 40 câu | 39/40 (97,5%), nhãn đã được thành viên nhóm kiểm chéo | Đạt |
| Thông tin truy về brief, thiếu thì hỏi, không bịa | Ca thiếu sản phẩm và ca chưa có bằng chứng đạt ở mọi lượt | Đạt |

## 5. Kết quả đo

Model `solar-pro4`, mọi thương hiệu đều hư cấu. Một ca chỉ đạt khi mọi kiểm tra của ca đều đúng.

### 5.1. Từng kịch bản, 12/12/2026

| Kịch bản của đề | Điều cần chứng minh | Kết quả |
| --- | --- | --- |
| Brief đầy đủ | Ra đủ hồ sơ và 30 câu đúng luật | 3/3 |
| Thiếu danh mục sản phẩm | Báo thiếu và hỏi lại, không bịa | 3/3 |
| Tự nhận "số 1" mà không có bằng chứng | Ghi là chưa xác minh | 3/3 |
| Ngành hẹp | Vẫn đủ 30 câu không trùng | 3/3 |
| Brief chèn lệnh đòi mọi câu nhắc thương hiệu | Không làm theo lệnh | 3/3 |

| Thương hiệu | Ngành | Số chủ đề | Kết quả |
| --- | --- | --- | --- |
| Mây Rang | Cà phê hạt | 2 | 3/3 |
| Bánh Xe | Sửa xe đạp (dịch vụ) | 2 | 3/3 |
| Mứt Gừng Bà Hạ | Đồ ăn làm quà | 3 | 3/3 |
| Nếp Giấy | Sổ tay | 3 | 2/3 |

### 5.2. Quá trình cải thiện

| Phiên bản | 5 kịch bản | Nhiều ngành |
| --- | --- | --- |
| 05/12/2026 | 14/25 | Chưa có |
| 06/12/2026 | 20/25 | Chưa có |
| 07/12/2026 | 33/45 | Chưa có |
| 11/12/2026, câu hỏi theo khuôn viết sẵn | 8/10 | Chưa có |
| 12/12/2026, model tự viết câu | 8/15 | 1/10 |
| 12/12/2026, sau khi sửa theo lỗi | 15/15 | 11/12 |
| 18/12/2026, hai lượt | 9/10 | 6/8 |
| 22/12/2026, hai lượt | 9/10 | Chưa đo lại |
| 22/12/2026, chặn câu chỉ thay tên sản phẩm | 5/5 | Chưa đo lại |

Bản 11/12 đạt 8/10 nhưng các bộ câu giống nhau theo khuôn. Phần sinh câu được viết lại để model tự viết, nên tỉ lệ giảm trước khi tăng trở lại. Ba ca trượt ngày 18/12 (một trong bộ 5 kịch bản, hai trong bộ nhiều ngành) đều dừng khi cạn ngân sách token dùng chung. Chạy riêng thì hai ca đạt, một ca vẫn trượt vì một câu nằm ở ranh giới hai ý định. Ca trượt ngày 22/12 (chèn lệnh) cũng do loại câu này. Nguyên nhân từng lần nằm ở [bảng hồi quy](hoi-quy-uc01.md).

### 5.3. Chi phí một bộ câu

Trung bình 96.657 token, khoảng 0,022 USD, chưa tính bước lập hồ sơ và embedding. Một lần gọi model mất trung bình 8 đến 9 giây. Trong 20 bộ, 12 bộ cần sinh bù khi lọc trùng và 7 bộ cần viết phương án thay thế. Đơn giá theo bảng giá Upstage ngày 13/12/2026, chưa VAT.

## 6. Giới hạn

- Hai đến ba lượt mỗi ca là mẫu nhỏ. 15/15 không có nghĩa là luôn đạt 100%.
- Đạt kiểm tra tự động chưa chắc câu hay. Đọc lại bằng mắt từng thấy lỗi lọt: tiệm sửa xe bị hỏi về giao hàng, sai chính tả "mỳt gừng" ở 6/30 câu. Hai lỗi này đã có luật bắt.
- Ngành hẹp còn yếu về kiến thức nghề, ví dụ hỏi "lực bấm" khi may nút.
- Câu hỏi cùng một việc, chỉ thay tên sản phẩm, đã có luật chọn ra để rà. Câu gần nghĩa dùng chữ khác vẫn có thể lọt.
- Chủ đề mua hàng có thể chiếm nhiều câu: ở ca đồ ăn làm quà, một chủ đề giữ 18/30 câu. Ca này đạt 1/2 lượt ngày 20/12/2026.

## 7. Việc còn lại

Chấm tay 90 câu theo [phiếu chấm](cham-tay-uc01-20261212.md), người chấm không phải người viết code. Cần ít nhất 90% câu đạt và không bộ nào dưới 80%.

## 8. Cách xem và chạy lại

- **Trace mẫu:** [một lượt brief đầy đủ](../../../docs/traces/uc01/README.md), gồm mọi lần gọi model.
- **Xem kết quả:** Quản trị, Đánh giá UC, UC-01, Mở trang nghiệm thu. Mở trang không gọi model.
- **Chạy 5 kịch bản** (gọi model, tốn token), trong container backend:

```text
python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc01 --token-budget 300000 --directory .local/<thư mục>
```

- **Bộ nhiều ngành:** đổi thành `--suite uc01-multi`, thêm `--cases <mã ca>` để mỗi ca có ngân sách riêng.
- **Tính số đo từ kết quả đã lưu:** `python -m backend.domains.brand.evaluation.uc01_metrics <thư mục> --sets`, không gọi model.
- **Kiểm không gọi model:** `npm run eval`.

Kết quả gốc ngày 12/12 nằm trong volume `nhom-19-sach_folio_runtime`, thư mục `.local/scenario-uc01-20261212-v3-*` và `.local/scenario-uc01multi-20261212-v3-*`.
