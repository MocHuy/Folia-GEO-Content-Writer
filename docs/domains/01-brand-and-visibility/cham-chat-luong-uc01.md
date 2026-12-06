# Chấm tay chất lượng hồ sơ và câu hỏi UC01

Phiếu này đo phần mà điểm ý định 40 câu và kiểm luật B03, B04 chưa đo: hồ sơ có đúng, đủ và không bịa so với brief không; câu hỏi có bám hồ sơ, tự nhiên, đúng ý định và không giả định sai không. Người chấm là thành viên khác, không phải người viết code UC01. Chấm tay, không gọi model.

Dữ liệu chấm, lấy ngày 06/12/2026 từ tòa soạn "Hồ sơ tòa soạn NCA":

- Hồ sơ `brand-79cb8825ff3c441f999b63a557e39d86` bản 2 (About Coffee), tạo 05/12/2026, có một lần người dùng sửa tay để thêm đối thủ.
- Bộ câu hỏi `prompts-3a216ae13953665e0c670b812c5b26f9` bản 2, chủ đề "Cà phê pha lạnh cold brew tại nhà", 30 câu, đã qua B04 (`passed`). Phân bố khai báo: 12 thông tin, 6 điều hướng, 6 cân nhắc mua, 6 giao dịch; 15 câu mỗi persona; 3 câu nhắc tên thương hiệu.

## 1. Cách chấm

1. Đọc brief ở mục 2 trước, rồi chấm hồ sơ (mục 3) và từng câu (mục 4). Tự chấm trước khi đọc mục 6 "Nhận xét của người soạn".
2. Thang điểm mỗi tiêu chí: **2** đạt, **1** đạt một phần, **0** không đạt. Có điểm 0 hoặc 1 thì ghi lý do ngắn và cách sửa vào cột Ghi chú.
3. Cột "Trùng với" ghi mã câu có cùng nhu cầu trả lời (một câu trả lời dùng được cho cả hai). Để trống nếu không trùng.
4. Ghi tên người chấm và ngày ở mục 5. Không sửa điểm cho khớp kết quả của model.

### Tiêu chí hồ sơ

| Mã | Tiêu chí | 2 điểm khi |
| --- | --- | --- |
| H1 | Đúng | Giá trị khớp nghĩa với brief, không đổi ý. |
| H2 | Đủ | Không bỏ sót thông tin brief có cho trường đó; trường danh sách tách đúng từng mục. |
| H3 | Không bịa | Không có thông tin ngoài brief và phần người dùng sửa. |
| H4 | Thiếu được nêu | Trường brief không có thì nằm trong `missing_info` và có câu hỏi làm rõ dễ hiểu. |

### Tiêu chí câu hỏi

| Mã | Tiêu chí | 2 điểm khi |
| --- | --- | --- |
| Q1 | Bám hồ sơ và chủ đề | Thuộc chủ đề cold brew và hợp nhu cầu của persona được gán. |
| Q2 | Đúng ý định | Ý định khai báo đúng với mục đích thật của câu (thông tin, điều hướng, cân nhắc mua, giao dịch). |
| Q3 | Tự nhiên | Giống câu một người thật gõ hỏi AI; một câu hỏi, không gượng, không ghép hai ý. |
| Q4 | Tiền giả định hợp lý | Không giả định điều hồ sơ không có hoặc không chắc đúng (sản phẩm, đơn hàng, trang web cụ thể của bên khác). |

## 2. Brief gốc (nguồn của hồ sơ)

```text
tên thương hiệu: About Coffee
khẩu hiệu: Hiểu hạt cà phê để pha ly cà phê ngon hơn mỗi ngày.
giới thiệu: About Coffee chia sẻ kiến thức về cà phê: nguồn gốc hạt, cách rang, cách pha và cách thưởng thức cà phê tại nhà.
khách hàng mục tiêu: Người mới tìm hiểu cà phê muốn tự pha cà phê ngon tại nhà.
giọng thương hiệu: Chuyên sâu, rõ ràng
từ cấm: tốt nhất, chữa bệnh
tên miền: www.aboutcoffee.org
chân dung khách hàng: Minh, nhân viên văn phòng mới tập pha cà phê (Muốn tự pha cà phê ngon tại nhà mỗi sáng với dụng cụ đơn giản, ít tốn thời gian.); Hà, sinh viên thích tìm hiểu hạt cà phê (Muốn hiểu khác biệt giữa các loại hạt và mức rang để chọn mua cà phê hợp khẩu vị với ngân sách vừa phải.)
```

Người dùng sửa tay thêm đối thủ: Trung Nguyên Legend (Trung Nguyen Legend), Là Việt Coffee (Là Việt, La Viet Coffee), Shin Cà Phê (Shin Coffee), The Coffee House.

## 3. Phiếu chấm hồ sơ

| Trường | Giá trị trong hồ sơ | H1 | H2 | H3 | H4 | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- |
| name | About Coffee | | | | | |
| tagline | Hiểu hạt cà phê để pha ly cà phê ngon hơn mỗi ngày. | | | | | |
| description | About Coffee chia sẻ kiến thức về cà phê: nguồn gốc hạt, cách rang, cách pha và cách thưởng thức cà phê tại nhà. | | | | | |
| audience | Người mới tìm hiểu cà phê muốn tự pha cà phê ngon tại nhà. | | | | | |
| voice | Chuyên sâu, rõ ràng | | | | | |
| personas | persona-1: Minh, nhân viên văn phòng mới tập pha cà phê. persona-2: Hà, sinh viên thích tìm hiểu hạt cà phê. Mỗi persona kèm nhu cầu như brief. | | | | | |
| forbidden | Một mục: "tốt nhất, chữa bệnh" | | | | | |
| website_domains | www.aboutcoffee.org | | | | | |
| competitors | 4 đối thủ và bí danh như phần người dùng sửa | | | | | |
| aliases | (trống), có trong `missing_info` | | | | | |
| products | (trống), có trong `missing_info` | | | | | |
| claims | (trống), có trong `missing_info` | | | | | |
| Câu hỏi làm rõ | "Bạn có thể bổ sung tên gọi khác không?", "Bạn có thể bổ sung sản phẩm không?", "Bạn có thể bổ sung tuyên bố thương hiệu không?" | | | | | |

## 4. Phiếu chấm 30 câu hỏi

Persona: P1 là Minh (pha nhanh, dụng cụ đơn giản), P2 là Hà (loại hạt, mức rang, chọn mua). Ý định: TT thông tin, ĐH điều hướng, CN cân nhắc mua, GD giao dịch.

| Mã | Câu hỏi | Ý định | Persona | Nhắc tên | Q1 | Q2 | Q3 | Q4 | Trùng với | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| p-01 | Tỷ lệ cà phê và nước dùng chuẩn cho lần pha cold brew đầu tiên là bao nhiêu? | TT | P1 | Không | | | | | | |
| p-02 | Thời gian ngâm cold brew ngắn nhất và dài nhất để có vị vừa phải là bao lâu? | TT | P1 | Không | | | | | | |
| p-03 | Dụng cụ pha cold brew đơn giản nào dễ tìm để pha tại nhà mỗi sáng? | TT | P1 | Không | | | | | | |
| p-04 | Cách bảo quản cà phê pha lạnh sau khi pha xong để giữ ngon trong ngày thế nào? | TT | P1 | Không | | | | | | |
| p-05 | Làm sao vệ sinh bình pha cold brew sau mỗi lần dùng để tránh vị cũ? | TT | P1 | Không | | | | | | |
| p-06 | Mức rang khác nhau ảnh hưởng thế nào đến vị cold brew? | TT | P2 | Không | | | | | | |
| p-07 | Hạt cà phê loại nào phù hợp với khẩu vị ngọt hoặc đắng khi pha cold brew? | TT | P2 | Không | | | | | | |
| p-08 | Dấu hiệu và nguyên nhân gây chát trong cold brew là gì? | TT | P2 | Không | | | | | | |
| p-09 | Phương pháp pha cold brew bằng dụng cụ thủ công không cần máy là gì? | TT | P2 | Không | | | | | | |
| p-10 | Làm sao pha cold brew đậm đặc để pha loãng sau đó? | TT | P2 | Không | | | | | | |
| p-11 | Làm sao pha cold brew nhanh hơn cho buổi sáng vội vã? | TT | P1 | Không | | | | | | |
| p-12 | Nhiệt độ nước ảnh hưởng thế nào đến quá trình ngâm cold brew? | TT | P2 | Không | | | | | | |
| p-13 | Trang hướng dẫn pha cold brew cơ bản trên About Coffee nằm ở đâu? | ĐH | P1 | Có | | | | | | |
| p-14 | Mục hạt cà phê và mức rang trên About Coffee ở đâu? | ĐH | P2 | Có | | | | | | |
| p-15 | Trang thông tin vệ sinh dụng cụ pha cà phê trên About Coffee nằm ở đâu? | ĐH | P1 | Có | | | | | | |
| p-16 | Trang cold brew của Trung Nguyên Legend nằm ở đâu? | ĐH | P2 | Không | | | | | | |
| p-17 | Trang cold brew của Là Việt Coffee nằm ở đâu? | ĐH | P1 | Không | | | | | | |
| p-18 | Trang cold brew của The Coffee House nằm ở đâu? | ĐH | P2 | Không | | | | | | |
| p-19 | Nên mua hạt rang nhẹ hay rang trung để pha cold brew? | CN | P1 | Không | | | | | | |
| p-20 | Nên mua cold brew sẵn hay tự pha tại nhà để thưởng thức? | CN | P2 | Không | | | | | | |
| p-21 | Dụng cụ pha cold brew nào đáng mua cho người mới bắt đầu? | CN | P1 | Không | | | | | | |
| p-22 | Nên mua hạt cà phê nguyên hạt hay xay sẵn để pha cold brew? | CN | P2 | Không | | | | | | |
| p-23 | Cold brew loại nào phù hợp với ngân sách hạn chế? | CN | P1 | Không | | | | | | |
| p-24 | Nên mua hạt cà phê ở đâu để pha cold brew ngon hơn? | CN | P2 | Không | | | | | | |
| p-25 | Làm sao đặt mua dụng cụ pha cold brew? | GD | P1 | Không | | | | | | |
| p-26 | Làm sao thanh toán cho đơn đặt dụng cụ pha cold brew? | GD | P1 | Không | | | | | | |
| p-27 | Làm sao hủy đơn đặt hạt cà phê cold brew? | GD | P2 | Không | | | | | | |
| p-28 | Làm sao theo dõi đơn đặt hạt cà phê cold brew? | GD | P2 | Không | | | | | | |
| p-29 | Làm sao gửi yêu cầu đổi trả dụng cụ pha cold brew bị lỗi? | GD | P1 | Không | | | | | | |
| p-30 | Làm sao thay đổi địa chỉ giao cho đơn cold brew? | GD | P2 | Không | | | | | | |

B04 đã cho qua 5 cặp gần ngưỡng sau khi người dùng xác nhận hai câu cần câu trả lời khác nhau: p-03 và p-21 (0,865), p-21 và p-25 (0,863), p-22 và p-24 (0,862), p-25 và p-26 (0,854), p-27 và p-28 (0,851). Người chấm xem lại các cặp này ở cột "Trùng với".

### Nhận xét cả bộ

| Tiêu chí | Điểm 0 đến 2 | Ghi chú |
| --- | --- | --- |
| Phủ các khía cạnh chính của chủ đề (tỷ lệ, thời gian, dụng cụ, hạt và mức rang, bảo quản, vệ sinh, lỗi vị) | | |
| Phân bố câu hợp với hai persona | | |
| Đa dạng cách hỏi, không lặp một khuôn câu | | |
| Không câu nào dùng từ cấm "tốt nhất", "chữa bệnh" | | |

## 5. Người chấm

| Người chấm | Ngày | Thời gian chấm | Tổng điểm hồ sơ (bỏ ô không áp dụng) | Tổng điểm câu hỏi | Số câu có điểm 0 |
| --- | --- | --- | --- | --- | --- |
| | | | | /240 | |

## 6. Nhận xét của người soạn (đọc sau khi chấm)

Người soạn (Đông, kèm Claude hỗ trợ) ghi các điểm nghi vấn để đối chiếu sau khi người chấm đã tự chấm. Đây không phải đáp án.

- `forbidden` là một mục "tốt nhất, chữa bệnh" thay vì hai mục; nếu bộ lọc từ cấm so cả chuỗi thì có thể bỏ sót từng từ.
- Brief không có sản phẩm (`products` trống) nhưng 6 câu giao dịch (p-25 đến p-30) giả định có đơn hàng, thanh toán, đổi trả mà không nói mua ở đâu. Đề yêu cầu đủ 4 ý định nên câu giao dịch là bắt buộc; cần xét câu có tự nhiên và hợp tiền giả định không.
- Ba câu điều hướng p-16 đến p-18 hỏi trang cold brew của đối thủ; chưa chắc các trang đó tồn tại.
- Gán persona có chỗ nghi vấn: p-09, p-10, p-12 nói về cách pha nhưng gán P2 (Hà, quan tâm hạt và mức rang); p-23 về ngân sách gán P1 trong khi "ngân sách vừa phải" nằm ở nhu cầu của P2.
- p-20 "Nên mua cold brew sẵn hay tự pha" là cân nhắc mua hợp lý nhưng hơi lệch persona (cả hai đều muốn tự pha).
