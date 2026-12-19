# Báo cáo UC-06: Schema markup JSON-LD

Ngày: 15/11/2026. Tài liệu đối chiếu: [UC-06](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-06-SchemaMarkupJSON-LD.md). Đây là kết quả offline với dữ liệu mẫu, không phải nghiệm thu model hoặc CMS thật.

## Luồng và phạm vi

- `N5API` kiểm revision và yêu cầu bài đã duyệt nội dung trước khi sinh schema. Với mode AI, nó chụp bài/brand, sau đó kiểm tra lại revision, phê duyệt và binding trước khi lưu kết quả. Gate xuất bản kiểm lại schema; duyệt nội dung và xác nhận xuất bản là các bước riêng.
- `backend/domains/publishing/schema.py` sinh/kiểm tra tập con `Article`, `Organization`, `FAQPage` khi có FAQ gắn nguyên văn và `HowTo` khi có các bước gắn theo thứ tự. `author`/`publisher` lấy từ brand kit; ngày dùng `createdAt` và `contentModifiedAt`, hoặc dùng ngày tạo khi chưa có ngày sửa.
- Thay profile schema làm mất hiệu lực các bài qua `invalidate`; test tích hợp kiểm revision cũ, sửa nội dung, schema sai và thay profile. Việc đổi tòa soạn và cách trạng thái hiển thị trong giao diện vẫn cần kiểm tra đầu cuối ở đợt D.
- Bộ này không hỗ trợ trường rating/review kể cả khi có dữ liệu thật; không thêm các trường đó từ suy đoán. Cần quyết định mở rộng tập con nếu nhóm có yêu cầu dữ liệu thực tế.

## Eval offline tái lập

Chạy tại thư mục repo sau `conda activate se373`:

```powershell
python -m backend.tools.evaluations.eval_n5_schema
```

Runner in JSON chứa kết quả từng case, JSON-LD, lỗi validation, số lần sửa và tổng hợp. Có thể lưu bằng `python -m backend.tools.evaluations.eval_n5_schema | Set-Content -Encoding utf8 .local/uc06-eval.json` sau khi tạo thư mục `.local` nếu chưa có. Không đọc `.env` hay gọi provider.

| Tình huống | Kết quả |
| --- | --- |
| FAQ và ký tự đặc biệt, gồm chuỗi `</script>` | Đạt; đối chiếu nguyên văn và JSON round-trip/escape |
| Hai bước hướng dẫn | Đạt; nội dung thật đúng thứ tự |
| Không có FAQ/steps | Đạt; không sinh FAQPage/HowTo |
| Rating bịa | Đạt; bị từ chối, bản sửa xác định không chứa rating |
| Thiếu brand profile | Đạt; từ chối sinh hợp lệ |
| Sai liên tiếp | Đạt; từ chối sau hai lần sửa |
| Ngày sửa | Đạt; lấy `contentModifiedAt` từ dữ liệu mẫu |

Kết quả: **9/9 case đạt**, **6/6 case kỳ vọng hợp lệ** hợp lệ; trong các output được chấp nhận phép so sánh với bản chuẩn fixture đếm **0 trường/giá trị sai nguồn**. Số lần sửa tối đa quan sát được: **2**. Đây là tập nhỏ tự tạo; phép so sánh dùng cùng logic `build` với validator nên không phải phép đo độc lập về khả năng chống bịa hay chất lượng AI.

Kiểm thử liên quan: `python -m pytest backend/tests/publishing/test_n5_schema.py backend/tests/publishing/test_n5_publication.py backend/tests/publishing/test_publication_v3.py -q` → **53 passed**; có cảnh báo deprecation Starlette TestClient. Các test dùng fixture/mock. Kiểm tra dự án: `npm test` đạt 992, bỏ qua 1; `npm run eval` đạt; `npm run build` thành công nhưng cảnh báo Node 22.11.0 thấp hơn mức Vite yêu cầu (22.12+).

## Việc còn lại

1. Phối hợp Quỳnh/N4 xác định cách Writer tạo annotation `faq` và `steps`, cách cập nhật khi chỉnh bài, cùng nguồn `contentModifiedAt`, author và publisher. Không tự coi annotation mẫu là tích hợp Writer thật.
2. Kiểm tra chuyển tòa soạn, bài/brand và kết quả schema cũ trên UI/API; rà `dateModified` trong luồng cập nhật bài thật (UC-08), không chỉ thay trường trực tiếp trên fixture.
3. Chạy mode AI với model thật khi được cấu hình/cho phép; lưu tách biệt output, validation, repair và chi phí. Chưa thể suy luận hiệu năng model từ eval xác định.
4. Google Rich Results Test là bằng chứng phụ tùy chọn theo UC, không thay validator nhóm; chưa thực hiện ở lượt này.
