# Kho mini-web trà hoa cúc (Đối chứng GEO)

Kho nguồn mô phỏng gồm 50 trang web về trà hoa cúc khô, dựng cho phần Đối chứng GEO của UC07. Đưa lên để nhóm dùng thử. Thư mục này chỉ có dữ liệu: app không đọc nó, và chưa có code nào trên `main` dùng nó.

## Xem kho

- **Trên GitHub:** mở [`trang/`](trang/README.md). Mục lục xếp 50 trang theo site; bấm vào tiêu đề để đọc từng trang như một bài web.
- **Trên máy:** lấy nhánh về rồi mở `xem-kho.html` bằng trình duyệt (bấm đúp). Trang có danh sách theo site và ô tìm kiếm. Dữ liệu nằm sẵn trong file, không cần server, không tải gì từ Internet. Trên github.com file này chỉ hiện mã HTML, phải tải về mới xem được.

Hai cách xem đều sinh tự động từ `articles.json`, nên khớp đúng với kho.

## Lưu ý trước khi dùng

- Mọi trang, thương hiệu và tên miền đều hư cấu (`origin: synthetic`, tên miền `.example`). Hiên Trà, Vườn Sớm, Trà Mộc Thềm, Lá Thong Thả là thương hiệu hư cấu.
- Trang không phải bản viết lại của trang thật. 47 trang do model `solar-pro4` viết và 3 trang viết tay, dựa trên 75 ghi chú kiến thức rút từ 26 trang nguồn có thật (BfR, các trường đại học Mỹ, tạp chí khoa học, bệnh viện và trang y tế Việt Nam). Ghi chú đã được đối chiếu với nguồn ngày 21/12/2026.
- Kết quả đo trên kho này là kết quả mô phỏng. Không trình bày như độ hiện diện trên Internet hay trong một sản phẩm AI thật.
- Kho không có trang nào của Hiên Trà. Khi đo, bài thử của Hiên Trà được thêm vào kho (ví dụ `https://hientra.example/cam-nang/t1`).

## Các file

| File | Nội dung |
|---|---|
| `articles.json` | 50 trang, mỗi trang có `id`, `title`, `content`, `site`, `group`, `origin`, `originalUrl` |
| `briefs.json` | Brief của 3 chủ đề (thương hiệu, người đọc, từ khóa, ràng buộc, 20 ghi chú mỗi chủ đề), dùng chung cho bài viết bằng LLM và bài viết bằng Folia |
| `provenance.json` | Nguồn gốc từng trang: mã ghi chú đã dùng, số câu sửa tay, số từ |
| `trang/` | 50 trang dạng Markdown và mục lục, để đọc trên GitHub |
| `xem-kho.html` | Trang xem kho tự chứa, mở bằng trình duyệt |

## Thành phần kho

| Site | Nhóm | Số trang | Độ dài trung bình |
|---|---|---|---|
| Sổ Tay Gian Bếp | Cẩm nang | 10 | 1.101 từ |
| Góc Hiểu Trà | Kiến thức | 10 | 654 từ |
| Pha Thử Mỗi Ngày | Thực hành | 10 | 454 từ |
| Hỏi Nhanh Đáp Gọn | Hỏi đáp | 5 | 195 từ |
| Vườn Sớm (đối thủ) | Trang thương hiệu | 5 | 600 từ |
| Trà Mộc Thềm (đối thủ) | Trang thương hiệu | 5 | 698 từ |
| Lá Thong Thả (đối thủ) | Trang thương hiệu | 5 | 543 từ |

Mỗi trang dài từ 167 đến 1.355 từ, trung bình 646 từ, tổng 32.279 từ. Tỷ lệ câu trùng giữa các trang là 1,1%.

Mọi trang đều nói về trà hoa cúc khô: cách pha, bảo quản, chọn mua và đọc nhãn, trà lạnh và pha sẵn, pha kèm mật ong, đường phèn, táo đỏ hoặc kỷ tử. Câu hỏi ngoài chủ đề này sẽ không tìm được đoạn phù hợp.

Ba chủ đề trong `briefs.json`:

- T1: Cách pha và bảo quản trà hoa cúc khô tại nhà.
- T2: Chọn mua và kiểm tra trà hoa cúc khô.
- T3: Trà hoa cúc lạnh và an toàn khi pha sẵn.

## Đã kiểm

Ngày 22/12/2026, kiểm tự động rồi đọc lại các câu bị đánh dấu:

- Mọi mốc nhiệt độ, thời gian và lượng hoa trong trang đều có trong ghi chú; các con số khác là phép tính suy ra từ tỷ lệ trong ghi chú (ví dụ 10 g cho 1 lít thì 750 ml cần 7,5 g) và đều đúng.
- Không có câu nào ghép nhầm các công thức pha khác nhau.
- JSON hợp lệ, đủ trường, không trùng mã, tiêu đề hay URL; provenance khớp từng trang; không có trang Hiên Trà, trường đáp án, khóa API hay lỗi mã hóa.

## Giới hạn

- Các trang lặp lại cùng một số lời khuyên vì dựng từ chung một bộ ghi chú. Ví dụ "ít nhất 5 phút" xuất hiện ở 38/50 trang, "nước ấm không thay thế nước sôi" ở 36/50 trang, tên BfR ở 29/50 trang. Kho vì vậy kém đa dạng hơn một trang web thật, và chưa có trang chất lượng thấp hay trang có ý kiến trái chiều.
- Câu chữ trong trang chưa được kiểm từng câu với nguồn gốc; chỉ ghi chú kiến thức đã được đối chiếu.
- Kho chỉ xoay quanh một sản phẩm (trà hoa cúc khô) và một thương hiệu thử (Hiên Trà).
- Mã ghi chú trong `provenance.json` (ví dụ `S152`) trỏ tới bộ ghi chú kiến thức của phần đối chứng. Bộ ghi chú đó chưa đưa lên cùng kho này.

## Dùng thử

Đọc kho bằng Python:

```python
import json
pages = json.load(open('data/mini-web-geo-experiment/articles.json', encoding='utf-8'))
print(len(pages), pages[0]['title'])
```

Định dạng này khác `data/mini-web-uc07/corpus.json` (kho đó có khóa `pages` và `schema_version`). Muốn dùng với công cụ của UC07 thì cần chuyển định dạng trước.
