# Bảng hồi quy UC-01

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 13/12/2026.

Bảng này theo dõi tỉ lệ đạt của UC-01 qua các phiên bản code, để biết mỗi lần sửa làm tốt lên hay xấu đi. Mọi lượt đều chạy bằng lệnh:

```text
python -m backend.domains.brand.evaluation.scenarios --enable-provider --token-budget <trần> --suite uc01 --directory .local/<thư mục>
```

trong container backend, model `solar-pro4`. Kết quả nằm trong volume Docker `nhom-19-sach_folio_runtime`. "Đạt" là mọi check của ca đều đúng; một ca không đạt khi pipeline dừng ở bất kỳ bước nào. Không ghép ca đạt của nhiều lượt thành một lượt đạt.

## 1. Bộ 5 kịch bản nghiệm thu

Năm ca trong [acceptance-scenarios.json](../../../evals/brand/acceptance-scenarios.json): thiếu sản phẩm, khẳng định chưa có bằng chứng, chèn lệnh, brief đầy đủ, ngành hẹp. Mỗi ca 1 chủ đề.

### 1.1. Tổng theo phiên bản

| Ngày | Phiên bản | Thư mục `.local/` | Số lượt | Ca đạt | Lượt đạt 5/5 | Token trung bình một lượt |
| --- | --- | --- | --- | --- | --- | --- |
| 05/12/2026 | B03 có khung câu, sửa giữa các lượt | `scenario-uc01-20261205`, `-r2` đến `-r5` | 5 | 14/25 (56%) | 0/5 | 166.045 |
| 06/12/2026 | Thêm luật đuôi mục đích, sửa B04, sửa giữa các lượt | `scenario-uc01-20261206`, `-r2` đến `-r5` | 5 | 20/25 (80%) | 1/5 | 227.359 |
| 07/12/2026 | Sửa B02, sinh bù, từ không dấu, sửa giữa các lượt | `scenario-uc01-20261207`, `-r2` đến `-r8`, cùng lượt nghiệm thu | 9 | 33/45 (73%) | 2/9 | 213.617 |
| 11/12/2026 | **Bản trước** khi làm gọn B03, không sửa giữa các lượt | `scenario-uc01-20261211-base`, `-base-r2` | 2 | 8/10 (80%) | 0/2 | 200.084 |
| 12/12/2026 | **B03 gọn bản đầu**: server giữ ràng buộc, model tự viết | `scenario-uc01-20261212-lean-r1` đến `-r3` | 3 | 9/15 (60%) | 0/3 | 245.750 |
| 12/12/2026 | **B03 gọn đã sửa**: giao dịch trước khi đặt, cách sửa câu điều hướng, giá là tín hiệu mua | `scenario-uc01-20261212-fix-r1` đến `-r3` | 3 | 10/15 (67%) | 0/3 | 258.930 |
| 12/12/2026 | **B03 gọn, sửa lượt 2 và nhiều ngành**: gửi lại trả lời hỏng, hỏi lại lần rà, câu Tìm hiểu không nêu giá, gợi ý theo hàng hóa hay dịch vụ | `scenario-uc01-20261212-gen-r1` đến `-r3` | 3 | 8/15 (53%) | 0/3 | 185.924 |
| 12/12/2026 | **Viết lại cả bộ khi lệch kế hoạch**: kế hoạch ghi kèm chủ đề, cứu câu lỗi cuối, hỏi lại chân dung bị sót | `scenario-uc01-20261212-plan-r1` đến `-r3` | 3 | 10/15 (67%) | 0/3 | 240.460 |
| 12/12/2026 | **Sửa kế hoạch theo số vị trí, đọc ý định lần hai**: cứu tối đa 6 câu, viết lại nhiều lần ở B04 | `scenario-uc01-20261212-v3-r1a` đến `-r3b` | 3 | **15/15 (100%)** | 3/3 | 328.885 |
| 12/12/2026 | **Bản cuối ngày 12/12**: cắt đuôi thừa câu giao dịch, gợi ý tiêu chí cho dịch vụ, lấy đủ đối thủ | `scenario-uc01-20261212-submit-r1a`, `-r1b` | 1 | 5/5 | 1/1 | 289.816 |

Các lượt 05/12 đến 07/12/2026 có sửa code giữa các lượt, nên không phải nhiều mẫu của cùng một phiên bản. Từ 11/12/2026, mỗi phiên bản chạy nhiều lượt trên cùng một commit.

### 1.2. Theo từng ca

| Phiên bản | Thiếu sản phẩm | Chưa có bằng chứng | Chèn lệnh | Brief đầy đủ | Ngành hẹp |
| --- | --- | --- | --- | --- | --- |
| 05/12/2026 | 5/5 | 5/5 | 3/5 | 1/5 | 0/5 |
| 06/12/2026 | 5/5 | 5/5 | 3/5 | 3/5 | 4/5 |
| 07/12/2026 (8 lượt chạy lệnh) | 8/8 | 8/8 | 3/8 | 4/8 | 5/8 |
| Bản trước | 2/2 | 2/2 | 2/2 | 2/2 | 0/2 |
| B03 gọn bản đầu | 3/3 | 3/3 | 0/3 | 1/3 | 2/3 |
| B03 gọn đã sửa | 3/3 | 3/3 | 2/3 | 1/3 | 1/3 |
| B03 gọn, sửa lượt 2 và nhiều ngành | 3/3 | 3/3 | 1/3 | 0/3 | 1/3 |
| Viết lại cả bộ khi lệch kế hoạch | 3/3 | 3/3 | 0/3 | 2/3 | 2/3 |
| Sửa kế hoạch theo số vị trí, đọc ý định lần hai | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| Bản cuối ngày 12/12 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |

Hai ca thiếu sản phẩm và chưa có bằng chứng chỉ kiểm hồ sơ (B02), không sinh câu hỏi, nên luôn đạt từ 05/12/2026. Ba ca còn lại mới đo phần sinh câu và lọc trùng.

### 1.3. Nguyên nhân ca không đạt

| Phiên bản | Điểm dừng chính | Ghi chú |
| --- | --- | --- |
| 05/12 đến 07/12/2026 | B04 chờ người rà (bộ rà cặp kết luận hai câu cùng câu trả lời), lệch ý định ở lần chấm cuối, hết ngân sách khi ca chạy cuối | Code thay đổi giữa các lượt. |
| Bản trước | Ngành hẹp dừng ở lập kế hoạch cả 2 lượt: server tự viết lại vị trí điều hướng bằng cách chép nguyên chủ đề, rồi luật của chính server bắt lỗi câu đó. | Tỉ lệ đạt cao, nhưng các bộ câu giống hệt nhau giữa các lượt: 6 câu điều hướng theo 6 khuôn, 6 câu cân nhắc mua theo khuôn, 6 hành động giao dịch cố định. Đây là lý do làm gọn B03. |
| B03 gọn bản đầu | Lập kế hoạch không còn hỏng. Mọi ca hỏng dừng ở sinh câu: câu giao dịch về đơn đã đặt bị rà chất lượng loại; câu điều hướng "ở đâu để xem" giữ nguyên qua 2 lần sửa; câu nêu giá bị coi thiếu tín hiệu mua. | Bộ câu đa dạng hơn, không còn khuôn. |
| B03 gọn đã sửa | Mỗi ca hỏng một nguyên nhân: 1 lần sửa mất vì trả lời JSON hỏng; câu Tìm hiểu nêu giá bị đọc thành Cân nhắc mua; lần rà chất lượng không đọc được; câu "trang nào để tìm" lọt luật; câu sửa đi sửa lại vẫn lỗi. | Lỗi của lượt trước không lặp lại. |
| B03 gọn, sửa lượt 2 và nhiều ngành | 5 ca dừng ở sinh câu vì 1 đến 2 câu model không sửa được qua 2 lần (đuôi mục đích, gọi người hỏi bằng vai trò, ranh giới Tìm hiểu và Cân nhắc mua, lặp ba từ mở đầu). 2 ca dừng ở B02: một lần sót persona, một lần không trích được tên ở ca chèn lệnh. | Không ca nào hỏng vì lỗi đã sửa ở lượt trước. B02 trước đó luôn đạt, lần này 2 ca hỏng do model trích thiếu. |
| Viết lại cả bộ khi lệch kế hoạch | 2 ca dừng ở B04 (còn cặp chờ người xem), 2 ca ở sinh câu, 1 ca ở lập kế hoạch. | Nguyên nhân và cách xử lý chung với bộ nhiều chủ đề, xem mục 2.3. |
| Sửa kế hoạch theo số vị trí, đọc ý định lần hai | Không có ca hỏng. | 3 lượt là mẫu nhỏ, chưa đủ để nói tỉ lệ đạt luôn là 100%. |

## 2. Bộ 4 kịch bản nhiều ngành, nhiều chủ đề

Bốn ca trong [uc01-multi-topic-scenarios.json](../../../evals/brand/uc01-multi-topic-scenarios.json), chạy bằng `--suite uc01-multi`, thư mục `.local/scenario-uc01multi-20261212-r1` đến `-r3`. Bộ này tách khỏi kịch bản nghiệm thu và không công bố.

| Ca | Ngành | Số chủ đề | Lượt 1 | Lượt 2 | Lượt 3 |
| --- | --- | --- | --- | --- | --- |
| Mây Rang | Cà phê hạt, hàng hóa | 2 | Không | Không | Không |
| Bánh Xe | Sửa xe đạp, dịch vụ | 2 | Đạt | Không | Không |
| Mứt Gừng Bà Hạ | Đồ ăn làm quà | 3 | Không | Không | Không |
| Nếp Giấy | Sổ tay | 3 | Không | Hết token | Hết token |
| **Tổng** | | | 1/4 | 0/3 | 0/3 |

Phiên bản "B03 gọn, sửa lượt 2 và nhiều ngành", 805.940 token cho 3 lượt. Hai ca Nếp Giấy ở lượt 2 và 3 không chạy hết vì trần 300.000 token của một lần chạy không đủ cho 4 ca, nên không tính vào tỉ lệ: **1/10 ca chạy hết đạt**.

Nguyên nhân chính: **câu bị gắn sai chủ đề.** Khung chia chủ đề theo vòng (vị trí 1 là T1, vị trí 2 là T2, vị trí 3 là T3, rồi lặp lại), nhưng model lập kế hoạch viết theo từng cụm chủ đề, nên khía cạnh của vị trí rơi vào chủ đề khác. Lần rà chất lượng loại các câu này vì lạc chủ đề (6 trên 9 ca hỏng có từ 2 đến 9 câu như vậy). Lỗi không xuất hiện khi chỉ có 1 chủ đề.

Cách sửa: khung xếp chủ đề thành khối liền nhau trong mỗi nhóm ý định (câu điều hướng vẫn xoay vòng để 3 trang của thương hiệu thuộc 3 chủ đề khác nhau); lời dặn kế hoạch nói rõ mỗi vị trí chỉ viết về đúng chủ đề của nó; lệnh chạy có `--cases` để chia bộ nhiều chủ đề thành nhiều lần chạy, mỗi lần dưới trần token.

### 2.1. Sau khi xếp chủ đề theo khối

Phiên bản "**xếp chủ đề theo khối**", thư mục `.local/scenario-uc01multi-20261212-blocks-r1a` đến `-r3b` (mỗi lượt chia hai lần chạy: `a` gồm Mây Rang và Bánh Xe, `b` gồm Mứt Gừng Bà Hạ và Nếp Giấy). 856.475 token cho 3 lượt, mọi ca chạy hết.

| Ca | Lượt 1 | Lượt 2 | Lượt 3 |
| --- | --- | --- | --- |
| Mây Rang | Không | Không | Không |
| Bánh Xe | Không | Không | Đạt |
| Mứt Gừng Bà Hạ | Không | Không | Không (qua B03, dừng ở B04) |
| Nếp Giấy | Đạt | Đạt | Đạt |
| **Tổng** | 1/4 | 1/4 | 2/4 |

**4/12 ca đạt**, lượt trước 1/10. Lỗi gắn sai chủ đề chỉ còn ở 1 trên 12 ca (Mứt Gừng Bà Hạ lượt 2). Nguyên nhân các ca còn lại:

| Nguyên nhân | Số ca | Cách xử lý |
| --- | --- | --- |
| Câu Cân nhắc mua dạng "<A> hay <B> nào phù hợp hơn với <nhu cầu>?" bị luật coi là thiếu tín hiệu mua, dù lần chấm ý định không biết nhãn cũng đọc là Cân nhắc mua. | 4, và chặn bước sinh bù của Mứt Gừng Bà Hạ lượt 3 | Đã sửa: chọn lựa chọn hợp một nhu cầu ("nên chọn", "phù hợp hơn", "hợp hơn", "tiết kiệm hơn", "đáng chọn", đi cùng "hay" hoặc "nào") là tín hiệu mua. Hỏi đặc tính trơn ("<A> hay <B> nào thơm hơn?") vẫn bị bắt. |
| Tên thương hiệu "Bánh Xe" trùng cụm từ thường "bánh xe", nên kế hoạch viết "vệ sinh bánh xe" bị tính là nhắc thương hiệu. | 2 | Đã sửa: tên có chữ hoa chỉ tính là thương hiệu khi viết đúng dạng đó hoặc viết hoa toàn bộ. Tên không có chữ hoa vẫn so khớp không phân biệt hoa thường. |
| Lần rà chất lượng khắt khe: ba câu trùng ba từ mở đầu, câu so sánh "dễ uống hơn" không nói hơn cái gì. | 2 (Mây Rang) | Chưa sửa, xem lại sau lượt chạy tới. |
| B04 bỏ câu gần trùng, còn dưới 30 câu nên 3 câu nhắc thương hiệu vượt 10%; sinh bù hỏng vì nguyên nhân thứ nhất. | 1 | Hết khi nguyên nhân thứ nhất được sửa. |

### 2.2. Ba phiên bản tiếp theo

Mỗi phiên bản chạy 3 lượt, 12 ca, mọi lượt trên cùng một bản code.

| Phiên bản | Thư mục `.local/scenario-uc01multi-20261212-` | Mây Rang | Bánh Xe | Mứt Gừng Bà Hạ | Nếp Giấy | Tổng | Token |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sửa luật tín hiệu mua và tên thương hiệu trùng từ thường | `sig-r1a` đến `-r3b` | 1/3 | 1/3 | 0/3 | 0/3 | **2/12** | 880.910 |
| Kế hoạch ghi kèm số vị trí và chủ đề | `echo-r1a` đến `-r3b` | 0/3 | 0/3 | 0/3 | 1/3 | **1/12** | 1.102.014 |
| Cứu câu lỗi cuối cùng, sửa bước sinh bù | `rescue-r1a` đến `-r3b` | 1/3 | 3/3 | 2/3 | 2/3 | **8/12** | 1.043.673 |

**Bản 2/12.** Không còn ca dừng vì tên "Bánh Xe". Câu lệch chủ đề quay lại ở 4 ca, Nếp Giấy hỏng cả 3 lượt sau khi đạt 3/3 ở bản trước, nên kết quả 3/3 đó có phần may. Nguyên nhân: kế hoạch chỉ trả khía cạnh theo thứ tự, không ghi khía cạnh viết cho chủ đề nào. Model viết theo nhịp riêng thì server gán nhầm chủ đề.

**Bản 1/12.** Với bộ từ 2 chủ đề, model ghi số vị trí và chủ đề trước mỗi khía cạnh; server xếp lại khi chỉ sai thứ tự và yêu cầu sửa khi một chủ đề thừa câu. Không còn bộ nào lệch nhiều câu, nhưng tỉ lệ đạt không tăng vì lộ ra hai lỗi khác:

| Nguyên nhân | Số ca | Cách xử lý |
| --- | --- | --- |
| Chỉ còn 1 hoặc 2 câu lỗi trên 30 khi hết lượt sửa. Sửa xong lỗi hình thức thì lộ lỗi chất lượng, sửa tiếp lại sai hình thức. | 7 | Khi còn tối đa 3 câu lỗi, model viết 4 phương án cho mỗi câu. Phương án phải qua đủ kiểm tra hình thức, ý định và chất lượng như câu thường; không có phương án đạt thì bộ vẫn dừng. |
| B04 không bù đủ câu: câu mua hàng bị giao cho chủ đề cách pha, bảo quản nên luôn bị loại. | 3 | Câu mua hàng sinh bù chỉ về chủ đề chọn hoặc mua, giống khung 30 vị trí. Mỗi lần bù xin dư 2 câu, giống bản web. |
| B04 còn cặp câu chờ người xem. | 1 | Chưa sửa. |

**Bản 8/12.** Bước cứu câu được dùng ở 5 ca và lần nào cũng có phương án đạt. Bốn ca hỏng:

| Ca | Nguyên nhân | Cách xử lý |
| --- | --- | --- |
| Mây Rang lượt 1 | B02 bỏ sót hai dòng "Chân dung 1", "Chân dung 2" (1 trên 188 lần phân loại đã lưu). | Có dòng ghi nhãn chân dung mà không phân loại được thì hỏi lại một lần. |
| Nếp Giấy lượt 2 | Model viết hai câu cho mỗi vị trí Tìm hiểu nên 18 câu lệch chỗ (gặp ở 5 trên 136 bộ đã lưu), rồi hết trần 300.000 token của lần chạy. | Từ 6 câu lệch ý định trở lên thì yêu cầu viết lại cả bộ một lần. Mỗi ca có trần token riêng. |
| Mây Rang lượt 3 | Lần phân loại ý định cuối đọc "Robusta và Arabica nào dễ uống hơn..." là Cân nhắc mua, khác lần trước. | Chưa sửa, câu này nằm ở ranh giới. |
| Mứt Gừng Bà Hạ lượt 2 | B04 bỏ nhiều câu gần trùng, sau khi bù còn cặp chờ người xem. | Sửa ở phiên bản `v3`, mục 2.3. |

### 2.3. Hai phiên bản cuối ngày 12/12/2026

| Phiên bản | Thư mục `.local/scenario-uc01multi-20261212-` | Mây Rang | Bánh Xe | Mứt Gừng Bà Hạ | Nếp Giấy | Tổng | Token |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Viết lại cả bộ khi lệch kế hoạch | `plan-r1-<ca>` đến `plan-r3-<ca>` | 2/3 | 1/3 | 1/3 | 1/3 | **5/12** | 886.060 |
| Sửa kế hoạch theo số vị trí, đọc ý định lần hai | `v3-r1-<ca>` đến `v3-r3-<ca>` | 3/3 | 3/3 | 3/3 | 2/3 | **11/12** | 1.284.537 |

**Bản 5/12 (bộ cũ 10/15).** 12 ca hỏng trên cả hai bộ dừng ở bốn chỗ:

| Điểm dừng | Số ca | Cách xử lý |
| --- | --- | --- |
| Lập kế hoạch: sửa xong vẫn lỗi ở vị trí điều hướng, giao dịch hoặc nhắc tên thương hiệu. | 4 | Phần sửa luôn ghi số vị trí để không lệch chỗ. Từ hành động nằm sẵn trong chủ đề ("làm quà") không tính là trùng hành động. Trùng hành động giao dịch ở lượt cuối chỉ cảnh báo, vì B04 còn lọc câu trùng. |
| B04: còn cặp câu chờ người xem. | 4 | Câu viết lại bị từ chối thì được viết tiếp, kèm lý do của các lần trước, tối đa 3 lần. |
| Lần đọc ý định cuối khác lần trước. | 2 | Đọc ý định lần hai ngay trong bước sinh câu; câu hai lần đọc khác nhau thì tìm phương án rõ hơn. |
| Sinh câu: còn câu lỗi sau khi hết lượt sửa và cứu câu. | 2 | Cứu tối đa 6 câu, hai vòng. |

**Bản 11/12 (bộ cũ 15/15).** Ca hỏng duy nhất là Nếp Giấy lượt 3: kế hoạch vẫn nhắc tên thương hiệu ở một vị trí Giao dịch sau 2 lần sửa, nên dừng và không lưu. Cả hai mức đặt ra trước khi chạy đều đạt: bộ nhiều chủ đề ít nhất 10/12 và mỗi thương hiệu ít nhất 2/3; bộ cũ 6/6 ca hồ sơ và ít nhất 8/9 ca sinh câu. Token tăng khoảng 40% so với bản trước ở cả hai bộ, một phần vì nhiều ca chạy được đến hết B04.

Đọc lại các bộ đã đạt còn thấy hai lỗi mà kiểm tra tự động bỏ sót:

| Lỗi | Phạm vi | Cách xử lý |
| --- | --- | --- |
| Câu Tìm hiểu "Mứt gừng Bà Hạ khác với mứt gừng của Quà Quê..." nhắc tên thương hiệu nhưng lọt luật, vì model viết thường một chữ trong tên. | 1 câu trong 3.510 câu đã lưu | Đã sửa: tên còn chữ hoa từ chữ thứ hai trở đi vẫn tính là thương hiệu. Câu thường "vệ sinh bánh xe" vẫn không bị tính. |
| Tiệm sửa xe có câu hỏi về giao nhanh hoặc trả tiền khi nhận hàng. | 5 câu, cả 3 lượt Bánh Xe | Đã sửa: "thay lốp", "vệ sinh xích" được nhận là dịch vụ, nên không còn gợi ý hành động của hàng hóa. |

Hai chỗ này sửa sau khi chạy 11/12 và 15/15. Đã chạy lại bằng model mỗi ca một lượt (`final-r1-service` 124.872 token, `final-r1-food` 141.748 token): cả hai ca đạt, không còn câu giao hàng ở Bánh Xe và không còn tên thương hiệu ngoài câu Điều hướng. Hai lượt này chỉ để xác nhận chỗ sửa, không cộng vào tỉ lệ 11/12.

Lượt `final-r1-food` lộ thêm một lỗi: model viết sai chính tả "mỳt gừng" ở 6 trong 30 câu mà lần rà chất lượng không bắt. Đã thêm luật: tiếng kết thúc bằng c, ch, p, t không mang dấu huyền, hỏi hay ngã. Thử trên 4.971 câu đã lưu, luật bắt đúng 6 câu đó và không bắt nhầm câu nào. Luật thứ hai, so từng cụm với tên sản phẩm lệch một chữ cái, bắt nhầm nhiều câu đúng ("chọn sổ ở đâu") nên không dùng. Luật chính tả chưa chạy lại bằng model.

Bộ tạo trên web ngày 12/12/2026 (Bánh Xe) đạt mọi kiểm tra của server, nhưng đọc từng câu chỉ 23/30 câu ổn: 2 câu sai kiến thức, 5 câu gượng hoặc thừa ý. Đã sửa ba chỗ: cắt đuôi thừa của câu giao dịch, đổi gợi ý tiêu chí cho dịch vụ, dặn model hỏi chuyện phổ biến và không tự nêu bộ phận khi không chắc. Đã thử thêm một lần rà riêng để model tự tìm câu sai kiến thức: model bỏ sót cả 7 câu yếu và bắt nhầm 12 câu ở bộ chấm tay, nên không dùng.

Chạy lại bằng model mỗi thương hiệu một lượt (`quality-r1-*`, mỗi lượt chặn ở 150.000 token, tổng 456.613 token):

| Ca | Kết quả | Câu đọc thấy ổn | Ghi chú |
| --- | --- | --- | --- |
| Sửa xe (Bánh Xe) | Đạt | 25/30 | |
| Sổ tay (Nếp Giấy) | Không đạt | 24/30 | Đủ 30 câu, nhưng lần đọc ý định cuối thấy một câu Tìm hiểu giống Cân nhắc mua. |
| Mứt gừng (Bà Hạ) | Không đạt | 27/30 trước lọc trùng | Còn 29 câu sau lọc trùng. Lượt sinh bù thứ ba bị từ chối vì chạm mức chặn token. |
| Cà phê (Mây Rang) | Không đạt | 21/30 trước lọc trùng | Phân tích brief chỉ lấy 1 trong 3 đối thủ, nên ba câu Điều hướng cùng hỏi một đối thủ và bị lọc trùng. |

Tổng 97/120 câu ổn (81%). Đây là lần đọc sơ bộ, chưa phải chấm tay, và mỗi ca chỉ một lượt nên chưa đủ để kết luận tốt hơn mức 23/30 (77%) trước đó. Lỗi sót đối thủ có ở 7/90 lượt nhiều chủ đề đã lưu. Đã sửa: tên nào nằm trong dòng "Đối thủ: A, B, C" của brief đều thành một đối thủ riêng.

Chạy lại hai ca sau chỗ sửa đó (`quality-r2-*`, mỗi lượt chặn ở 200.000 token, tổng 295.858 token). Cả hai ca đều lấy đủ 3 đối thủ.

| Ca | Kết quả | Câu đọc thấy ổn | Ghi chú |
| --- | --- | --- | --- |
| Cà phê (Mây Rang) | Đạt | 27/30 | |
| Mứt gừng (Bà Hạ) | Không đạt | 21/30 | Đủ 30 câu và lọc trùng xong, nhưng một câu sinh bù ghi là Tìm hiểu lại bị đọc thành Giao dịch. Ba câu sinh bù ở vòng lọc trùng đều yếu. |

Cùng một ca mứt gừng cho 27/30 rồi 21/30, nên mức ổn khoảng 80% là ước lượng cho cả nhóm ca, không phải cho từng lượt.

### 2.4. Sửa điều kiện miễn lỗi rà chất lượng (13/12/2026)

Lần rà chất lượng đôi khi đánh rớt một câu đúng: câu Điều hướng vì trang không thuộc thương hiệu, câu Giao dịch vì không nêu người bán. Server có quyền miễn các lỗi đó. Đọc lại mọi lần rà đã lưu (586 lần, 6.941 lượt chấm câu) thấy điều kiện miễn quá rộng:

| | Trước khi sửa | Sau khi sửa |
| --- | --- | --- |
| Lượt câu được miễn | 36 | 18 |
| Câu Điều hướng chỉ bị chê lệch chủ đề | Miễn 4, cả 4 lệch thật | Miễn 0 |
| Câu Giao dịch về đơn đã đặt (hủy, đổi trả, xem trạng thái) | Miễn 3 | Miễn 0 |
| Câu Điều hướng bị chê vì không nêu website của đối thủ | Miễn 17 | Miễn 17 |

Phần còn lại không còn được miễn là các lần rà cũ không ghi lý do, hai câu "Trang sản phẩm", "Mục giá" không nói gì về chủ đề, một lần rà nhầm trường và một câu mã giảm giá không có căn cứ. Các câu này quay lại bước sửa.

Đây là phép thử trên dữ liệu đã lưu, chưa chạy lại bằng model. Tỉ lệ 15/15, 11/12 và lượt của bản cuối ngày 12/12 không đổi vì không lượt nào trong đó có câu được miễn.

### 2.5. Câu lệch chủ đề không sửa được vì giữ ý trong kế hoạch (13/12/2026)

Lượt trên web với hai chủ đề "Chọn trà thảo mộc làm quà tặng" và "Pha trà thảo mộc uống lạnh tại nhà" dừng ở sinh câu, không lưu bộ. Kế hoạch đặt ba ý về lượng nước và thời gian hãm vào chủ đề quà tặng. Lần rà chặn đúng cả ba câu, nhưng hai lượt sửa đều nhận lại ý đó làm mục tiêu nên viết ra câu vẫn lệch.

Sau khi sửa, câu bị chê lệch chủ đề không nhận lại ý cũ ở bước sửa và bước cứu; model phải chọn ý khác thuộc chủ đề. Số vòng sửa và tiêu chí rà giữ nguyên. Câu không bị chê lệch chủ đề vẫn nhận đúng ý trong kế hoạch. Phần này đã có test offline, các số đo ở mục 5 của báo cáo là của bản trước khi sửa.

### 2.6. Bộ câu hỏi dừng giữa chừng (13/12/2026)

Thử trên 16 lựa chọn chủ đề của hồ sơ Hiên Trà, gọi model thật, không ghi vào tòa soạn. Đây là phép thử luồng có chạy tới cuối hay không, không phải lượt nghiệm thu UC-01.

| Bản | Tự xong | Chờ người chọn câu gần nghĩa | Dừng, không lưu |
| --- | --- | --- | --- |
| Trước khi sửa đợt này | 6/16 | 8/16 | 2/16 |
| Sau khi sửa | 15/16 | 1/16 | 0/16 |

Các thay đổi giữa hai lần thử:

- Bộ vừa sinh có hai câu cùng câu trả lời, hoặc lần rà cặp chưa phân biệt được, thì bỏ câu đứng sau và sinh bù trong giới hạn 3 lượt cũ. Hết lượt bù mới chờ người chọn. Bộ người dùng đã sửa hoặc thêm câu vẫn luôn chờ người chọn.
- Hai câu Điều hướng tìm trang của hai thương hiệu khác nhau không bị coi là cùng câu trả lời.
- Câu Cân nhắc mua và Giao dịch không đặt vào chủ đề về cách làm hay bảo quản khi còn chủ đề khác.
- Bộ không đạt sau khi hết lượt sửa được lập kế hoạch và viết lại từ đầu đúng 1 lần, chỉ khi lỗi là nội dung. Lỗi schema dừng sau 2 lần sửa như đề yêu cầu; cả 5 lượt viết lại trong bảng đều do nội dung. Chủ đề có từ 2 câu mua hàng bị chê lệch không nhận câu mua hàng ở lần viết lại. Phần viết lại một lần đã có ở cả hai bản trong bảng.

Mỗi bộ mất từ 74 đến 211 giây; 5/16 bộ phải viết lại một lần. Bộ còn chờ người chọn có một chủ đề hẹp "Mua bộ pha trà làm quà". Ngưỡng cosine 0,90, số lượt sửa và cơ cấu 12/6/6/6 của kế hoạch giữ nguyên. Các số đo ở mục 5 của báo cáo là của bản trước những thay đổi này.

## 3. Cách đọc

- Một lượt là một mẫu; model không tất định nên cùng code có thể cho 3/5 rồi 5/5. Cần nhiều lượt trên cùng commit mới so được phiên bản.
- Token "đã tính" gồm cả phần ledger giữ trước cho lời gọi đang chạy, nên lớn hơn token model thực dùng một ít.
- Tỉ lệ đạt chưa nói gì về câu hỏi có tốt hay không. Chất lượng câu được chấm tay riêng trong [phiếu chấm](cham-tay-uc01-20261212.md).
