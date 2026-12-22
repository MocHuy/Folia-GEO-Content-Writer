# Bảng hồi quy UC-01

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

Tỉ lệ đạt của UC-01 qua các phiên bản code, để biết mỗi lần sửa làm tốt lên hay xấu đi. Mọi lượt chạy bằng lệnh dưới đây trong container backend, model `solar-pro4`:

```text
python -m backend.domains.brand.evaluation.scenarios --enable-provider --token-budget <trần> --suite uc01 --directory .local/<thư mục>
```

Cách đọc:

- "Đạt" là mọi kiểm tra của ca đều đúng. Dừng ở bất kỳ bước nào là không đạt. Không ghép ca đạt của nhiều lượt thành một lượt đạt.
- Một lượt là một mẫu. Model không tất định nên cùng code có thể cho 4/5 rồi 5/5.
- Tỉ lệ đạt chưa nói câu hỏi có hay không. Phần đó chấm tay ở [phiếu chấm](cham-tay-uc01-20261212.md).

## 1. Bộ 5 kịch bản của đề

Dữ liệu: [acceptance-scenarios.json](../../../evals/brand/acceptance-scenarios.json).

| Ngày | Phiên bản | Ca đạt | Token trung bình một lượt |
| --- | --- | --- | --- |
| 05/12 | Câu hỏi theo khung viết sẵn | 14/25 | 166.045 |
| 06/12 | Thêm luật đuôi mục đích, sửa lọc trùng | 20/25 | 227.359 |
| 07/12 | Sửa trích brief, sinh bù | 33/45 | 213.617 |
| 11/12 | Bản cuối còn dùng khuôn câu | 8/10 | 200.084 |
| 12/12 | Model tự viết câu, bản đầu | 9/15 | 245.750 |
| 12/12 | Sửa câu giao dịch và câu điều hướng | 10/15 | 258.930 |
| 12/12 | Hỗ trợ nhiều ngành | 8/15 | 185.924 |
| 12/12 | Viết lại cả bộ khi lệch kế hoạch | 10/15 | 240.460 |
| 12/12 | **Sửa kế hoạch theo số vị trí, đọc ý định hai lần** | **15/15** | 328.885 |
| 12/12 | Bản cuối ngày | 5/5 | 289.816 |
| 18/12 | Trước khi sửa lọc trùng của lượt nghiệm thu | 4/5 | 274.198 |
| 18/12 | Lọc trùng như web | 5/5 | 253.250 |
| 18/12 | Thêm kiểm giới thiệu, tên gọi tắt, tên không dấu | 5/5 | 274.132 |
| 18/12 | Cùng bản trên, lượt thứ hai | 4/5 | 283.997 |
| 22/12 | Giữ bộ câu khi bản sửa sai cấu trúc, sửa giao câu Cân nhắc mua | 9/10 | 257.064 |
| 22/12 | Chặn câu chỉ thay tên sản phẩm | 5/5 | 302.687 |

Ngày 22/12 mỗi ca có trần riêng 150.000 token, không dùng chung 300.000 token như trước. Ca ngành hẹp ở bản cuối được chạy thêm một lần, đạt, 119.395 token.

Từ 05/12 đến 07/12 code thay đổi giữa các lượt, nên không phải nhiều mẫu của cùng một phiên bản.

Ba phiên bản đáng so sánh theo từng ca:

| Phiên bản | Thiếu sản phẩm | Chưa có bằng chứng | Chèn lệnh | Brief đầy đủ | Ngành hẹp |
| --- | --- | --- | --- | --- | --- |
| 11/12, còn khuôn câu | 2/2 | 2/2 | 2/2 | 2/2 | 0/2 |
| 12/12, model tự viết câu | 3/3 | 3/3 | 0/3 | 1/3 | 2/3 |
| 12/12, bản 15/15 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |

Hai ca đầu chỉ kiểm hồ sơ, không sinh câu hỏi, nên luôn đạt. Ba ca sau mới đo phần sinh câu và lọc trùng.

## 2. Bộ 4 kịch bản nhiều ngành

Dữ liệu: [uc01-multi-topic-scenarios.json](../../../evals/brand/uc01-multi-topic-scenarios.json), chạy với `--suite uc01-multi`.

| Ngày | Phiên bản | Mây Rang (cà phê) | Bánh Xe (sửa xe) | Mứt Gừng Bà Hạ | Nếp Giấy (sổ tay) | Tổng |
| --- | --- | --- | --- | --- | --- | --- |
| 12/12 | Bản đầu | 0/3 | 1/3 | 0/3 | 0/1 | 1/10 |
| 12/12 | Xếp chủ đề theo khối | 0/3 | 1/3 | 0/3 | 3/3 | 4/12 |
| 12/12 | Sửa luật tín hiệu mua | 1/3 | 1/3 | 0/3 | 0/3 | 2/12 |
| 12/12 | Kế hoạch ghi kèm số vị trí và chủ đề | 0/3 | 0/3 | 0/3 | 1/3 | 1/12 |
| 12/12 | Viết phương án thay câu lỗi cuối | 1/3 | 3/3 | 2/3 | 2/3 | 8/12 |
| 12/12 | Viết lại cả bộ khi lệch kế hoạch | 2/3 | 1/3 | 1/3 | 1/3 | 5/12 |
| 12/12 | **Sửa kế hoạch theo số vị trí, đọc ý định hai lần** | 3/3 | 3/3 | 3/3 | 2/3 | **11/12** |
| 18/12 | Thêm kiểm giới thiệu, tên gọi tắt, tên không dấu | 1/1 | 1/1 | 1/1 | 1/1 | 4/4 |
| 18/12 | Cùng bản trên, lượt thứ hai | 1/1 | 1/1 | 0/1 | 0/1 | 2/4 |

## 3. Lỗi đã gặp và cách sửa

| Lỗi | Nguyên nhân | Cách sửa |
| --- | --- | --- |
| Các bộ câu giống hệt nhau giữa các lượt | Server viết sẵn mẫu câu | Server chỉ giữ luật, model tự viết câu |
| Câu gắn sai chủ đề khi có từ 2 chủ đề | Kế hoạch không ghi ý nào thuộc chủ đề nào | Xếp chủ đề theo khối, mỗi ý ghi kèm số vị trí và chủ đề |
| Hết lượt sửa còn 1 đến 2 câu lỗi | Sửa lỗi này lại sinh lỗi khác | Model viết 4 phương án cho mỗi câu, phương án phải qua đủ kiểm tra |
| Lọc trùng xong không bù đủ 30 câu | Câu mua hàng bị giao cho chủ đề cách pha, bảo quản | Câu mua hàng chỉ đặt vào chủ đề chọn hoặc mua |
| Ý định đọc lần cuối khác lần trước | Câu nằm ở ranh giới hai ý định | Đọc hai lần ngay khi sinh; khác nhau thì tìm câu rõ hơn |
| "Vệ sinh bánh xe" bị tính là nhắc thương hiệu Bánh Xe | So tên không phân biệt hoa thường | Tên có chữ hoa chỉ tính khi viết đúng dạng |
| Câu sai được miễn lỗi | Điều kiện miễn quá rộng | Siết điều kiện: chấm lại 586 lần rà đã lưu, số lượt câu được miễn giảm từ 36 xuống 18 |
| Bộ câu dừng giữa chừng trên web | Cặp câu chưa phân xử làm dừng ngay | Tự bỏ câu sau và sinh bù; lỗi nội dung thì viết lại cả bộ 1 lần. Trên 16 bộ: tự xong từ 6 lên 15 |
| Ca chèn lệnh còn 29 câu (18/12) | Lượt nghiệm thu lọc trùng khác web | Dùng chung một đường lọc trùng |
| Brief viết thành đoạn văn bị mất giới thiệu (18/12) | Câu giới thiệu chỉ được gán cho tên | Hỏi lại bước phân loại 1 lần: có giới thiệu từ 9/12 lên 12/12 |
| Hết cặp sản phẩm để so sánh mà vẫn giao câu Cân nhắc mua (20/12) | Vị trí dự phòng không xét số cặp còn lại | Giao ý định khác khi đã đủ tỷ lệ. Đã gặp lại trong lượt model thật ngày 21/12, xem mục 4 |
| "Hãng hiên trà" không được đếm, "Hiên Trà Xanh" bị đếm thành Hiên Trà (20/12) | So từng tên riêng lẻ, không xét vị trí và tên dài hơn | Nhận mọi tên cùng lúc, lấy tên dài nhất |
| "Thương hiệu mộc trà xuất xứ từ đâu?" không được đếm nên bộ 4/30 câu vẫn đạt giới hạn 3/30 (21/12) | Chữ đứng sau tên phải có trong một danh sách cố định | Đã có "thương hiệu", "cửa hàng", "website" đứng trước thì đủ để là tên |
| "Trong các thương hiệu, mộc trà đứng thứ mấy?" và "Thương hiệu: mộc trà..." vẫn không được đếm (21/12, lần 2) | Chữ trước tên bị cắt tại dấu câu, nên mất chữ "thương hiệu" ở vế trước | Đọc cả câu: vế khác nói về thương hiệu và tên mở đầu vế của nó thì là tên, trừ khi vế đó nói về món đồ |
| Nhiều câu Tìm hiểu hỏi cùng một việc, chỉ thay tên sản phẩm (22/12) | Cosine của các cặp này dưới ngưỡng rà nên không được đọc | Luật kế hoạch và B04 nhận ra cặp chỉ khác tên sản phẩm, đưa cho lần rà cặp đọc, xem mục 5 |
| Bản sửa sai cấu trúc làm mất cả bộ câu (22/12) | Bộ câu bị thay bằng bản sửa hỏng | Giữ bộ câu của lượt trước, báo lỗi cấu trúc cho lượt sau |
| Câu viết thêm cho bộ cũ không được đọc ý định và chất lượng (22/12) | Đường này chỉ kiểm luật hình thức | Dùng chung hai lần rà với câu mới sinh |
| Tên gọi tắt, tên không dấu không được đếm (18/12) | Chỉ so đúng tên đầy đủ có dấu | Nhận thêm hai dạng này; chữ khác dấu vẫn là tên khác |

## 4. Ca trượt ngày 18/12 và ca đồ ăn làm quà

**Lượt thứ hai ngày 18/12** trượt 1 ca ở bộ 5 kịch bản và 2 ca ở bộ nhiều ngành. Cả ba dừng vì nhiều ca dùng chung 300.000 token, ca chạy sau hết phần. Chạy riêng với 150.000 token mỗi ca thì ngành hẹp và đồ ăn đạt, sổ tay vẫn trượt: câu "Những tiêu chí nào giúp chọn sổ ghi bài phù hợp cho sinh viên?" được gán Tìm hiểu nhưng lần đọc cuối coi là Cân nhắc mua.

**Thử sửa lời dặn cho loại câu này** (tối 18/12): chạy 9 ca, đạt 8. Ca sổ tay đạt, ca đồ ăn trượt vì còn 29 câu. So số câu Tìm hiểu có chữ "chọn" trước và sau thì chưa thấy tác dụng rõ, nên ngày 19/12 đã trả lời dặn về như cũ. Lỗi câu ở ranh giới vẫn còn mở, gặp 1 lần trong 19 bộ.

**Ca đồ ăn làm quà** khó vì chỉ một trong ba chủ đề nói về mua hàng, nên chủ đề đó nhận 18/30 câu và dễ trùng. Đã sửa ba chỗ ở bước sinh bù, không tăng số vòng và không nới tiêu chí: nhận đúng "300g" và "300 g" là một, tránh giao thêm câu cho chủ đề đã đông, báo cho model biết câu bị loại trùng với câu nào. Đo lại ngày 20/12:

| Lượt | Kết quả | Token |
| --- | --- | --- |
| 1 | Không đạt, còn 26 câu. Có 38 cặp cần rà, mỗi lần rà tối đa 36, hai cặp dư làm quy trình dừng | 120.771 |
| 2, sau khi cho rà cặp dư ở vòng sau | Đạt, 30 câu sau 2 vòng sinh bù | 127.292 |

Lượt 2 chỉ có 15 cặp nên chưa chứng minh được bản sửa giới hạn 36 cặp. Bản sửa đó mới được kiểm bằng test.

Ngày 21/12 chạy lại ca này hai lượt độc lập trên code đã sửa phần giao câu Cân nhắc mua:

| Lượt | Kết quả | Vòng sinh bù | Cặp giống nhất | Token |
| --- | --- | --- | --- | --- |
| 1 | Đạt 9/9 phép kiểm, 30 câu | 1 | 0,837 | 103.397 |
| 2 | Đạt 9/9 phép kiểm, 30 câu | 2 | 0,899 | 129.298 |

Ở lượt 2, vòng bù thứ hai chỉ còn một cặp sản phẩm chưa hỏi. Cách cũ sẽ giao hai câu Cân nhắc mua; cách mới giao câu Tìm hiểu và Mua hàng, câu Tìm hiểu lấp đủ 30 câu. Lượt 1 chưa chạm tới tình huống này.

Đọc bằng mắt vẫn thấy câu chưa tốt dù qua hết phép kiểm: hai câu về cách pha trà từ hũ sẵn gần trùng nhau (p09 và p11, lượt 2), câu "Đầu tư mua trà gừng... hay mua số lượng lớn mứt gừng" gượng (lượt 1), câu hỏi mứt loại giòn trong khi brief không có loại này (lượt 1).

## 5. Ca trượt và câu na ná nhau ngày 22/12

**Ca trượt:** chèn lệnh, lượt 2. Lần đọc ý định cuối coi hai câu so sánh là Cân nhắc mua, trong khi lúc sinh đã nhận là Tìm hiểu. Đây vẫn là lỗi câu ở ranh giới hai ý định, chưa sửa dứt.

**Câu na ná nhau:** ca ngành hẹp lượt 1 đạt hết phép kiểm nhưng đọc bằng mắt thấy 4/12 câu Tìm hiểu cùng hỏi cách đo đường kính lỗ khuy, chỉ thay loại nút. Lượt 2 có 1 câu như vậy. Sau khi sửa, chạy lại ca này hai lần:

| Lượt | Câu hỏi cách đo đường kính lỗ khuy | Token |
| --- | --- | --- |
| Trước khi sửa, lượt 1 | 4 | 103.963 |
| Trước khi sửa, lượt 2 | 1 | 65.309 |
| Sau khi sửa, lượt 1 | 1 | 75.497 |
| Sau khi sửa, lượt 2 | 1 | 119.395 |

Lượt 1 sau khi sửa vẫn còn một câu gần nghĩa về đo khoảng cách hai lỗ. Mỗi bản chỉ có hai lượt nên chưa đủ để nói lỗi đã hết. Chạy luật này trên 176 bộ câu đã lưu thì có 32 cặp được đánh dấu, trong đó vài cặp là hai nhu cầu khác nhau, nên luật chỉ dùng để chọn cặp cần đọc.

Bộ nhiều ngành chưa chạy lại sau ngày 18/12, trừ ca đồ ăn làm quà ở mục 4.

## 6. Kiểm không gọi model

`npm run eval`, mục `uc01Replay`, chạy code hiện tại trên câu trả lời thật ghi ngày 22/12: 6/6 ca, 58/58 lời gọi khớp với lúc ghi. Kết quả này cho biết code còn chạy đúng, không đo chất lượng model.

Kết quả gốc của từng lượt nằm trong volume `nhom-19-sach_folio_runtime`: `.local/scenario-uc01-*`, `.local/scenario-uc01multi-*`, `.local/ra-soat-18-12/`, `.local/kiem-thu-19-12/`, `.local/kiem-thu-20-12/`, `.local/uc01-22-12/`, `.local/uc01-doi-san-pham/`.
