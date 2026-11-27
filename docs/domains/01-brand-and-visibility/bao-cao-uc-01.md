# UC-01 · Phân tích thương hiệu và sinh bộ câu hỏi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). **Tiến độ ngày 27/11/2026:** Luồng B02 → B03 → B04 đã chạy trong Folia. Bộ câu hỏi đã qua lọc trùng có thể dùng cho UC07. Phần đánh giá chất lượng theo đề vẫn cần bộ 40 câu gán nhãn ý định và kết quả cho đủ năm tình huống.

## Luồng sử dụng

1. **B02 · Hồ sơ thương hiệu.** Chủ tòa soạn nhập brief. Backend phân loại đoạn nguồn rồi trích xuất dữ kiện theo từng trường. Hồ sơ lưu phiên bản, đoạn trích gốc và mục cần bổ sung. Người dùng có thể điền thông tin còn thiếu và lưu phiên bản mới.
2. **Bổ sung từ website.** Nếu brief có tên miền công khai hợp lệ, Folia tự đọc tối đa 5 trang thuộc tên miền đã lưu. Phần đề xuất hiển thị đoạn trích và nguồn cho các trường giới thiệu, khẩu hiệu và sản phẩm. Người dùng chọn phần muốn lưu. Có thể mở **Nguồn và đoạn trích** để đối chiếu thông tin đã nhập.
3. **B03 · Tạo câu hỏi.** Chọn tab **Tạo câu hỏi** hoặc nút **Dùng hồ sơ này** khi đã có tên thương hiệu và chân dung khách hàng. Nhập 1–3 chủ đề, mỗi dòng một chủ đề. Folia dùng phiên bản hồ sơ vừa lưu trong tòa soạn và đề nghị model sinh 30 câu. Câu hỏi có chủ đề, chân dung, từ khóa và ý định.
4. **B04 · Lọc trùng.** Dùng **Chuyển sang lọc trùng** để chuyển đúng tập vừa sinh. Hệ thống dùng embedding và cosine để tìm cặp tương tự. Người dùng có thể giữ, bỏ hoặc sửa từng câu trong cặp cần rà. Nếu tập thiếu câu, hệ thống có thể sinh bù trong giới hạn đã cấu hình rồi kiểm lại. Phiên bản đạt được lưu cùng phiên bản hồ sơ đã dùng.

## Quy tắc và xử lý lỗi

| Bước | Kiểm tra và kết quả khi gặp lỗi |
| --- | --- |
| B02 | Dữ kiện phải chỉ về đoạn nguồn hợp lệ. Thông tin chưa biết xuất hiện trong `missing_info`. Xác nhận vắng mặt cần căn cứ cụ thể. Hai pha phân loại và trích xuất dùng tối đa hai lượt sửa chung. Hết lượt sửa mà đầu ra vẫn lỗi thì báo lý do và dừng. |
| B03 | Tập hợp lệ có ít nhất 30 câu và đủ 4 ý định, mỗi nhóm chiếm ít nhất 15%. Tên hoặc bí danh thương hiệu chỉ xuất hiện trong câu điều hướng và tối đa 10% toàn tập. Backend kiểm lại từ văn bản. Với 30 câu, tối đa 3 câu được nhắc thương hiệu. Mỗi lần sinh có tối đa hai lượt sửa. |
| B04 | Ngưỡng đối chiếu là cosine ≥ 0,90. Cặp cùng đối tượng nhưng hỏi hai tiêu chí khác nhau, ví dụ **giá** và **chất liệu**, có thể được đưa ra rà. Nếu cặp này còn trên ngưỡng, lượt lọc yêu cầu rà và chưa công bố tập mới. Phiên bản đạt phải qua lại các quy tắc B03. |

## Kiểm chứng và phần còn lại

| Bằng chứng | Kết quả | Phạm vi |
| --- | --- | --- |
| Ca B02 về đoạn nguồn, câu phủ định hẹp và ngữ cảnh lượt sửa | Có test hồi quy và phản hồi mẫu để phát lại. | Kiểm cấu trúc và truy xuất nguồn bằng dữ liệu cố định. |
| B03 · Mộc Trà | Eval offline khớp **1/1** ca hợp đồng, với **0 lượt gọi provider**. | Dùng 30 câu mẫu để kiểm bộ luật. |
| B03 · Bến Gốm Studio | Bảng kết quả UIT đã ghi nhận **30 câu**, nhãn khai báo **10/6/7/7**, **3 câu nhắc thương hiệu**, đạt kiểm luật ngay lượt đầu. | Khi đọc lại, p10–p12 thiếu đích điều hướng cụ thể. Nếu loại ba câu này khỏi nhóm điều hướng, nhóm còn **3/30 (10%)**, dưới ngưỡng 15%. |
| B02 → B03 → B04 · Triple Tree Aroma | Trên Folia đã dùng **hồ sơ v2** và lưu bộ **30 câu đã lọc, v2**. Bộ câu hỏi này được dùng tiếp cho lần chạy thử UC07. | Một lần kiểm tra luồng trên giao diện. |
| B04 · Cặp gần trùng và câu bổ sung | Có kiểm thử cho cặp khác tiêu chí, lượt rà thủ công, sinh bù và kiểm lại. | Chất lượng nhận diện ngữ nghĩa cần đối chiếu trên bộ ca gán nhãn. |

Để nghiệm thu UC01, nhóm cần chấm độc lập **40 câu gán nhãn ý định** và đối chiếu ngưỡng **80%**. Cần tổng hợp kết quả có thể chạy lại cho năm tình huống trong đề: brief đầy đủ, thiếu sản phẩm, tuyên bố chưa có bằng chứng, ngành hẹp và chỉ dẫn trong brief yêu cầu mọi câu đều nhắc tên thương hiệu. Ghi rõ model, phiên bản hồ sơ và PromptSet, kết quả luật, kết quả rà ngữ nghĩa và lỗi còn gặp. [Đối chiếu yêu cầu UC01](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md)

### Cách chạy lại

- **Giao diện:** Mở **Tòa soạn → Thương hiệu**, đi qua **Hồ sơ thương hiệu → Tạo câu hỏi → Lọc trùng**.
- **Eval offline:** Chạy `npm run eval`. Xem `promptGeneration` và `promptGenerationRecorded` trong `.local/eval-report.json` hoặc mở **Quản trị → Đánh giá UC → UC-01**. [Bộ dữ liệu và cách đọc](../../../evals/brand/README.md)

## Bàn giao mã nguồn

| Thành phần | Trách nhiệm |
| --- | --- |
| [API hồ sơ](../../../backend/api/routers/brand.py), [lưu hồ sơ](../../../backend/brand_profiles.py), [phân tích brief](../../../backend/domains/brand/brief_analysis.py) | Phân tích, làm rõ, lưu phiên bản và đọc đúng hồ sơ của tòa soạn. |
| [Website B02](../../../backend/domains/brand/website_enrichment.py), [dịch vụ nghiên cứu](../../../backend/research.py), [tải trang](../../../backend/research_fetch.py) | Tìm trang cùng tên miền, đọc nguồn và xác thực đoạn được chọn. Hai file nghiên cứu dùng chung với UC02 có bổ sung hàm tìm URL và đọc sitemap cho B02. |
| [Sinh câu hỏi](../../../backend/domains/brand/prompt_generation.py), [lọc trùng](../../../backend/domains/brand/semantic_dedup.py), [adapter B04](../../../backend/api/prompt_dedup.py) | Sinh, kiểm và lưu bộ câu hỏi theo hồ sơ. |
| [Luồng Thương hiệu](../../../src/pages/BrandWorkflow.tsx), [kiểm thử trình duyệt](../../../tests/e2e/brand-workflow.spec.ts) | Nối B02, B03 và B04 trong cùng tòa soạn. |
