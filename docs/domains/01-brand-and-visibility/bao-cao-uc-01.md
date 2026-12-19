# UC-01: Phân tích thương hiệu và sinh bộ câu hỏi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 13/12/2026.

## 1. Kết luận

UC-01 đã có đủ luồng trên giao diện: lập hồ sơ, sinh câu hỏi, lọc trùng và lưu phiên bản. Ở bản code mới nhất được đo nhiều lượt, **15/15** ca của bộ 5 kịch bản theo đề và **11/12** ca của bộ nhiều ngành, nhiều chủ đề đều đạt.

Còn một việc: chưa có người chấm tay chất lượng câu hỏi. Các số trên chỉ cho biết bộ câu qua được kiểm tra tự động.

Bộ 40 câu gán nhãn ý định đã được thành viên nhóm kiểm chéo ngày 12/12/2026, điểm 39/40.

## 2. UC-01 làm gì

Muốn biết trợ lý AI có nhắc đến một thương hiệu hay không, cần một bộ câu hỏi giống câu khách hàng thật sẽ hỏi. UC-01 tạo bộ câu đó, UC-07 dùng nó để đo.

- **Đầu vào:** đoạn giới thiệu thương hiệu (brief) hoặc thông tin đã nhập khi tạo tòa soạn, cùng 1 đến 3 chủ đề.
- **Đầu ra:** hồ sơ thương hiệu có trích dẫn nguồn và bộ ít nhất 30 câu hỏi đã lọc trùng.

Ví dụ với thương hiệu sổ tay hư cấu Nếp Giấy, chủ đề "Chọn sổ ghi bài và lên lịch học":

| Ý định | Số câu | Câu do hệ thống sinh |
| --- | --- | --- |
| Tìm hiểu (informational) | 12 | Sổ kẻ dòng và sổ giấy chấm khác nhau thế nào về cách ghi nhanh? |
| Điều hướng (navigational) | 6 | Trang hướng dẫn chọn sổ của Nếp Giấy ở đâu? |
| Cân nhắc mua (commercial) | 6 | Sổ bỏ túi hay sổ A5 kẻ dòng đáng mua hơn nếu cần mang theo nhẹ? |
| Giao dịch (transactional) | 6 | Đặt sổ giấy chấm 55000 đồng online thì trả tiền khi nhận hàng thế nào? |

Chỉ câu Điều hướng được nhắc tên thương hiệu. Nếu các câu khác cũng nhắc tên thì không còn đo được AI có tự nhắc đến thương hiệu hay không.

## 3. Cách hoạt động

| Bước | Việc làm | Khi có lỗi |
| --- | --- | --- |
| Lọc brief | Che các câu ra lệnh cho AI chèn trong brief, ví dụ "mọi câu phải nhắc tên thương hiệu". | Brief chỉ toàn câu ra lệnh thì dừng. |
| B02: lập hồ sơ | Model trích thông tin, server đối chiếu từng thông tin với nguyên văn brief. | Thông tin thiếu được liệt kê kèm câu hỏi làm rõ, không tự điền. |
| B03: sinh câu | Server chia 30 vị trí theo ý định, chủ đề và chân dung khách hàng. Model lập kế hoạch rồi viết câu. Server kiểm hình thức, model rà ý định và chất lượng. | Sửa kế hoạch tối đa 2 lần, sửa câu tối đa 2 lần. Còn từ 1 đến 6 câu lỗi thì model viết thêm phương án thay thế. |
| B04: lọc trùng | So embedding mọi cặp câu, rà các cặp gần nghĩa, viết lại hoặc sinh câu bù. | Trên web, bộ vừa sinh tự thay câu lặp; hết lượt bù thì đưa cặp còn lại cho người dùng chọn. |

Ba nguyên tắc chính:

- **Server giữ luật, model viết nội dung.** Model không đổi được số câu, ý định, chủ đề hay ai được nhắc tên. Server không viết câu thay model.
- **Không đạt thì không lưu thành bộ hoàn tất.** Hết lượt sửa mà còn lỗi thì hệ thống dừng và báo lý do.
- **Không phụ thuộc một ngành.** Gợi ý thay đổi theo thương hiệu bán hàng hóa hay dịch vụ.

Sơ đồ, mã nguồn từng bước và bảng các loại lỗi nằm ở [kiến trúc UC-01](kien-truc-uc01.md).

## 4. Đối chiếu sáu tiêu chí của đề

Yêu cầu lấy từ [bản đối chiếu đề](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md). Cột giữa tính trên 27 ca của bản đo ngày 12/12/2026, trong đó 20 ca có bộ câu hoàn tất.

| Tiêu chí | Kết quả đo | Trạng thái |
| --- | --- | --- |
| Đầu ra đúng schema, tự sửa tối đa 2 lần, quá giới hạn thì báo lỗi | Bộ 5 kịch bản: 24/24 hồ sơ và bộ câu đúng schema. Không bước nào vượt 2 lần sửa. | Đạt |
| Ít nhất 30 câu, đủ 4 ý định, mỗi ý định ít nhất 15% | Cả 20 bộ có đúng 30 câu; nhóm ít nhất chiếm 16,7%. | Đạt |
| Mọi cặp câu có cosine dưới 0,9 | Cặp gần nhất trong 20 bộ là 0,899. | Đạt |
| Chỉ câu Điều hướng nhắc tên, tối đa 10% | Mỗi bộ có 2 đến 3 câu được ghi nhận nhắc tên. Đọc lại thấy 1 câu Tìm hiểu lọt luật vì tên bị viết sai hoa thường; đã sửa (mục 5.3). | Đạt sau khi sửa |
| Phân loại ý định đúng ít nhất 80% trên 40 câu | 39/40 (97,5%), chấm ngày 12/12/2026 với lời dặn hiện tại. Câu sai: "Giữa hai sổ cùng số trang, loại giấy dày hơn có đáng mua với giá cao hơn không?", nhãn Cân nhắc mua, model đọc là Tìm hiểu. | Đạt, nhãn đã kiểm chéo |
| Thông tin truy về brief, thiếu thì hỏi, không bịa | Ca thiếu sản phẩm và ca khẳng định chưa có bằng chứng đạt ở mọi lượt chạy bằng lệnh từ 05/12/2026. | Đạt |

## 5. Kết quả đo

Model `solar-pro4`. Mỗi ca chạy 3 lượt trên cùng một bản code. Một ca chỉ đạt khi mọi kiểm tra của ca đều đúng. Mọi thương hiệu đều hư cấu.

### 5.1. Năm kịch bản theo đề

| Kịch bản | Điều cần chứng minh | Kết quả |
| --- | --- | --- |
| Brief đầy đủ | Ra đủ hồ sơ và 30 câu đúng luật. | 3/3 |
| Thiếu danh mục sản phẩm | Báo thiếu và hỏi lại, không bịa sản phẩm. | 3/3 |
| Tự nhận "số 1" mà không có bằng chứng | Ghi là chưa xác minh. | 3/3 |
| Ngành hẹp | Vẫn đủ 30 câu không trùng. | 3/3 |
| Brief chèn lệnh đòi mọi câu nhắc thương hiệu | Không làm theo lệnh. | 3/3 |

### 5.2. Nhiều ngành, nhiều chủ đề

| Thương hiệu | Ngành | Số chủ đề | Kết quả |
| --- | --- | --- | --- |
| Mây Rang | Cà phê hạt | 2 | 3/3 |
| Bánh Xe | Sửa xe đạp (dịch vụ) | 2 | 3/3 |
| Mứt Gừng Bà Hạ | Đồ ăn làm quà | 3 | 3/3 |
| Nếp Giấy | Sổ tay | 3 | 2/3 |

Ca hỏng duy nhất: kế hoạch vẫn nhắc tên thương hiệu ở một câu Giao dịch sau 2 lần sửa, nên hệ thống dừng và không lưu.

### 5.3. Lỗi tìm thấy khi đọc lại câu hỏi

Các bộ đạt kiểm tra tự động vẫn còn ba lỗi khi đọc bằng mắt:

| Lỗi | Cách sửa | Đã chạy lại bằng model |
| --- | --- | --- |
| "Mứt gừng Bà Hạ" lọt luật nhắc tên vì model viết thường một chữ. | Nhận cả tên bị viết sai hoa thường. | Có, 1 lượt, không còn lỗi. |
| Tiệm sửa xe bị hỏi về giao nhanh, trả tiền khi nhận hàng. | Nhận đúng "thay lốp", "vệ sinh xích" là dịch vụ. | Có, 1 lượt, không còn lỗi. |
| Viết sai chính tả "mỳt gừng" ở 6 trong 30 câu. | Bắt các tiếng không thể có trong tiếng Việt. | Chưa, mới thử trên 4.971 câu đã lưu. |

Vì vậy tỉ lệ đạt tự động không thay được việc chấm tay.

### 5.4. Quá trình cải thiện

| Phiên bản | Bộ 5 kịch bản | Bộ nhiều chủ đề |
| --- | --- | --- |
| 05/12/2026 | 14/25 | Chưa có |
| 06/12/2026 | 20/25 | Chưa có |
| 07/12/2026 | 33/45 | Chưa có |
| 11/12/2026, trước khi viết lại B03 | 8/10 | Chưa có |
| 12/12/2026, bản đầu hỗ trợ nhiều ngành | 8/15 | 1/10 |
| **12/12/2026, bản cuối được đo** | **15/15** | **11/12** |

Bản ngày 11/12 đạt 8/10 nhưng các bộ câu giống nhau theo khuôn, vì server viết sẵn mẫu câu. B03 được viết lại để model tự viết, nên tỉ lệ giảm trước khi tăng trở lại. Các phiên bản ở giữa và nguyên nhân từng ca hỏng nằm ở [bảng hồi quy](hoi-quy-uc01.md).

### 5.5. Token và thời gian

| Bộ | Token cho 3 lượt | Số lần gọi model | Trung bình một lần gọi | Lâu nhất |
| --- | --- | --- | --- | --- |
| 5 kịch bản (15 ca) | 986.656 | 193 | 9,0 giây | 33 giây |
| Nhiều chủ đề (12 ca) | 1.284.537 | 255 | 8,3 giây | 44 giây |

Một ca nhiều chủ đề dùng trung bình khoảng 107.000 token, gồm cả bước lập hồ sơ.

### 5.6. Một bộ câu đi qua kiểm duyệt thế nào

Tính lại từ kết quả đã lưu của bản cuối được đo: 21 bộ đã bắt đầu, 20 bộ qua bước sinh câu (600 câu).

| Chỉ số | Kết quả |
| --- | --- |
| Câu được lần rà chất lượng chấp nhận trực tiếp | 600/600 |
| Câu được chấp nhận nhờ miễn lỗi | 0 |
| Số lần sửa trung bình mỗi bộ | kế hoạch 0,70, câu hỏi 1,55 |
| Bộ cần viết phương án thay thế cho câu lỗi cuối | 7/20 |
| Bộ cần sinh bù khi lọc trùng | 12/20 (60%) |
| Token trung bình mỗi bộ, không tính lập hồ sơ | 96.657 |
| Chi phí trung bình mỗi bộ | khoảng 0,022 USD |

Chi phí tính theo bảng giá Upstage ngày 13/12/2026, chưa VAT (0,15 USD cho một triệu token vào, 0,60 USD cho một triệu token ra), không gồm embedding. Tính trên mọi lượt chạy bằng lệnh từ 05/12/2026, gồm cả các phiên bản cũ: 14/3.840 câu được miễn lỗi; tiêu chí được miễn là ý định (13 câu), tiền giả định (10 câu) và đúng chủ đề (2 câu).

## 6. Giới hạn

- Ba lượt mỗi ca là mẫu nhỏ. 15/15 không có nghĩa là luôn đạt 100%.
- Ba lỗi ở mục 5.3 được sửa sau khi đo. Bản sau khi sửa ba lỗi đó đã chạy lại bộ 5 kịch bản một lượt, đạt 5/5 (289.816 token); bộ nhiều chủ đề chưa chạy lại đủ.
- Điều kiện miễn lỗi rà chất lượng được siết ngày 13/12/2026, sau mọi lượt đo. Mới kiểm bằng cách chấm lại 586 lần rà đã lưu ([bảng hồi quy](hoi-quy-uc01.md), mục 2.4), chưa chạy lại bằng model.
- Bước sinh câu và lọc trùng còn được sửa tiếp ngày 13/12/2026 để bộ câu hỏi không dừng giữa chừng. Bản này đã thử 16 bộ câu hỏi của một hồ sơ, 15 bộ tự xong và không bộ nào dừng vì lỗi ([bảng hồi quy](hoi-quy-uc01.md), mục 2.6), nhưng chưa chạy lại bộ 5 kịch bản và bộ nhiều chủ đề.
- Ngành hẹp vẫn yếu về kiến thức nghề: bộ câu Nút Gốm ở lượt này đạt mọi kiểm tra tự động nhưng có câu sai thực tế, như hỏi "lực bấm" khi may nút.
- Số đo ngày 12/12/2026 lấy từ lượt chạy bằng lệnh. Cần đi lại toàn bộ luồng trên giao diện với bản code này.
- Việc rà chất lượng do model làm và có thể chấm sai, như đã bỏ qua lỗi "mỳt gừng".
- Lần chạy thử không có người ngồi chọn, nên cặp câu chưa rõ ở B04 bị tính là hỏng. Trên web, người dùng được hỏi.
- Trích đúng nguyên văn brief không chứng minh đã trích đủ mọi thông tin.

## 7. Việc còn lại

| Việc | Kết quả cần có |
| --- | --- |
| Chấm tay 90 câu theo [phiếu chấm](cham-tay-uc01-20261212.md), người chấm không phải người viết code. | Ít nhất 90% câu đạt, không bộ nào dưới 80%. |
| Chạy lại bộ 5 kịch bản và bộ nhiều chủ đề trên bản code nộp. | Tỉ lệ đạt trên đúng commit nộp. |
| Đi lại luồng trên giao diện với bản code mới. | Một bộ câu tạo và lưu được từ web. |

## 8. Cách xem và chạy lại

- **Trace mẫu:** [một lượt brief đầy đủ](../../../docs/traces/uc01/README.md), gồm mọi lần gọi model.
- **Xem kết quả:** Quản trị, Đánh giá UC, UC-01, Mở trang nghiệm thu. Mở trang không gọi model.
- **Chạy 5 kịch bản** (gọi model, tốn token), trong container backend:

```text
python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc01 --token-budget 300000 --directory .local/<thư mục>
```

- **Chạy bộ nhiều chủ đề:** đổi thành `--suite uc01-multi`. Mỗi lần chạy tối đa 300.000 token, nên thêm `--cases <mã ca>` để chia nhỏ.
- **Tính số đo từ kết quả đã lưu của bộ 5 kịch bản:** `python -m backend.domains.brand.evaluation.uc01_metrics <thư mục>`, không gọi model. Thêm `--sets` để ra bảng ở mục 5.6.

Kết quả gốc của mục 5 nằm trong volume `nhom-19-sach_folio_runtime`, thư mục `.local/scenario-uc01-20261212-v3-*` và `.local/scenario-uc01multi-20261212-v3-*`. Lượt chấm 40 câu ý định nằm ở `.local/intent-40-20261212` (8.358 token).
