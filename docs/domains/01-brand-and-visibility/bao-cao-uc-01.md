# UC-01: Phân tích thương hiệu và sinh bộ câu hỏi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). **Rà soát:** 02/12/2026, đối chiếu code đã merge trong PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60), commit `6d837ed`.

**Kết luận hiện tại:** Đã triển khai luồng hồ sơ, sinh câu hỏi và lọc trùng. Bộ phân loại đạt 40/40 trên nhãn nháp của lượt được đối chiếu. Năm tình huống chưa đạt ổn định; lượt `1796186149520757593` ghi 3/5, năm lượt chạy bằng lệnh ngày 05/12/2026 ghi lần lượt 2/5, 3/5, 4/5, 3/5, 2/5 (mục 2.3). Chưa có lượt nào đạt 5/5. Chưa đủ điều kiện tuyên bố nghiệm thu toàn bộ UC01.

## 1. Yêu cầu đồ án

Người dùng cung cấp brand brief/brand kit và 1-3 chủ đề. Agent chuẩn hóa thành `BrandProfile`, rồi tạo `PromptSet` mô phỏng câu người dùng hỏi AI. Theo [bản đối chiếu yêu cầu UC01](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md), có sáu tiêu chí chính:

| Tiêu chí đồ án | Đã làm được gì | Còn cần làm gì để đủ minh chứng |
| --- | --- | --- |
| 100% đầu ra đúng schema; sai tự sửa tối đa 2 lần, quá giới hạn báo lỗi rõ. | Có JSON Schema, kiểm hợp đồng và loop sửa hữu hạn cho hồ sơ/câu hỏi; không nhận tập lỗi làm tập cuối. | Tổng hợp đầu ra/trace đủ năm tình huống, không lấy test hợp đồng làm tỷ lệ thành công của model. |
| Ít nhất 30 câu/brand, đủ 4 intent, mỗi nhóm ít nhất 15%. | Có kế hoạch 12/6/6/6 cho tập 30 câu, validator và sinh bù. | Sửa ca brief đầy đủ/ngành hẹp còn bị từ chối, xác minh tập cuối đủ điều kiện. |
| Tự khử trùng; mọi cặp embedding có cosine dưới 0,9. | Có embedding, rà mọi cặp, kiểm lại sau sửa/bổ sung và chặn cặp vượt ngưỡng. | Lưu báo cáo cặp trên tập cuối của các ca còn thiếu; kiểm chéo trùng nhu cầu trả lời bằng ngữ nghĩa. |
| Chỉ navigational chứa tên thương hiệu, tổng tỷ lệ không quá 10%. | Kiểm tên/bí danh từ văn bản, không chỉ tin nhãn khai báo. | Xử lý lỗi tên trùng loại hàng trong ca ngành hẹp rồi chạy lại. |
| Intent đúng ít nhất 80% trên 40 câu gán nhãn. | Có dataset và scorer; checkpoint đang đối chiếu khớp 40/40. | Nhãn hiện là bản nháp AI hỗ trợ, cần người khác kiểm chéo trước nghiệm thu. |
| Thuộc tính truy về brief; thiếu phải nêu `missing_info`, hỏi làm rõ và không bịa. | Có provenance/offset, đánh dấu thiếu và trạng thái khẳng định chưa có bằng chứng. | Kiểm độc lập cả tính đúng lẫn tính đầy đủ/bám hồ sơ, không chỉ vị trí đoạn trích. |

Đề còn yêu cầu năm ca tối thiểu: brief đầy đủ, thiếu sản phẩm, khẳng định chưa có bằng chứng, ngành hẹp và chỉ dẫn can thiệp đòi mọi câu đều nhắc thương hiệu. Kết quả từng ca ở mục 2.3. Điểm intent không thay cho năm ca này.

## 2. Đã làm được gì

### 2.1. Chức năng

| Bước | Hành vi hiện có | Giới hạn cần nói rõ |
| --- | --- | --- |
| B02: hồ sơ | Nhập theo mẫu hoặc dán brief; phân loại đoạn nguồn rồi trích xuất. Lưu phiên bản, nguồn, đoạn trích, vị trí và thông tin còn thiếu. Có thể dùng lại hồ sơ tòa soạn. | Đoạn trích khớp nguồn không tự chứng minh đã trích đủ hoặc đúng mọi dữ kiện. |
| Bổ sung website | Với tên miền công khai hợp lệ, đọc tối đa 5 trang cùng phạm vi tên miền. Người dùng xem đoạn trích và chọn thông tin muốn lưu. | Nội dung website là dữ liệu không tin cậy; không được dùng làm lệnh thay quy tắc. |
| B03: câu hỏi | Nhận 1-3 chủ đề và đúng phiên bản hồ sơ. Lập kế hoạch, sinh câu hỏi, kiểm hợp đồng và rà ý định theo nội dung. Sửa vị trí vi phạm trong giới hạn hữu hạn. | Kiểm luật và phân loại intent không thay đánh giá bám hồ sơ, độ tự nhiên hoặc khả năng khử trùng. |
| B04: lọc trùng | Sau **Tạo bộ câu hỏi**, tập vừa sinh được lưu và chuyển tự động sang B04. Rà embedding/cosine, sinh bù tối đa 3 lượt; khi cần thì dừng để người dùng rà cặp. | Không còn yêu cầu bấm nút “Chuyển sang lọc trùng” như hướng dẫn cũ. |
| Lưu và bàn giao | Giữ phiên bản hồ sơ, bộ câu hỏi, báo cáo và lịch sử. Chỉ tập hoàn tất kiểm tra mới được dùng cho phép đo UC07. | Tập đang đề xuất hoặc cần rà không được gọi là tập cuối đã đạt. |

Điều kiện đầu vào để tạo câu hỏi gồm tên thương hiệu và chân dung khách hàng hợp lệ. Giao diện dùng lại hồ sơ của tòa soạn, không yêu cầu nhập lại toàn bộ brief. Phản hồi của thao tác cũ không được tự tiếp tục lưu sang tòa soạn khác sau khi chuyển ngữ cảnh.

### 2.2. Quy tắc và xử lý lỗi

- Có ít nhất 30 câu, ID duy nhất, gắn chủ đề, chân dung, từ khóa và ý định. Kế hoạch 30 câu hiện dùng 12 Tìm hiểu, 6 Điều hướng, 6 Cân nhắc mua, 6 Giao dịch; mỗi nhóm phải chiếm ít nhất 15%.
- Tên/bí danh thương hiệu chỉ được xuất hiện ở câu điều hướng, không vượt 10% toàn tập. Với 30 câu, tối đa 3 câu nhắc thương hiệu. Kiểm lại từ văn bản, không chỉ tin cờ do model khai báo.
- B02 và B03 có giới hạn sửa đầu ra. B03 dùng chung tối đa hai lượt sửa giữa kế hoạch và sinh câu hỏi; retry lỗi vận chuyển được ghi riêng, không phải một lượt sửa nội dung thành công.
- Mọi cặp trong tập B04 hoàn tất phải có cosine **dưới 0,90**. Cặp từ 0,8 đến dưới 0,9 có thể cần rà; cặp từ 0,9 trở lên phải bỏ hoặc sửa rồi tính lại. Nút xác nhận của người dùng không miễn kiểm ngưỡng này.
- Có thể nhập thêm câu sau khi vòng bổ sung tự động đã dừng và xử lý các cặp còn chờ. Câu nhập thêm được kiểm chất lượng và đối chiếu trước khi giữ; không tự khởi động lại sinh bù chỉ vì tải lại trang.
- Khi provider lỗi, giữ chẩn đoán và phần đã xử lý để tiếp tục đúng đầu vào/cấu hình. Trạng thái cần người rà khác với lỗi provider và khác với hoàn tất.

### 2.3. Kết quả và nguồn minh chứng

Các con số dưới đây thuộc **những lượt cụ thể đang có trên máy**, không mặc định là kết quả mới nhất trong Docker hoặc ở máy thành viên khác. Đọc lại/chấm đối chiếu artifact không gọi model.

| Phép kiểm | Kết quả được đối chiếu | Nguồn và phạm vi |
| --- | --- | --- |
| Phân loại 40 câu | **40/40, 100%**; 4 lời gọi logic, 6.169 token; model `solar-pro4`. Ghi nhận lúc 11:37:05 ngày 02/12/2026, giờ Việt Nam. | `.local/brand-evaluation/intent.json`; hash chính sách khớp code hiện tại. Nhãn `peer_review=pending`; chưa được thành viên khác xác nhận. |
| Luật B03, Mộc Trà | **1/1** ca hợp đồng offline, 0 lời gọi provider. | [Bộ ca B03](../../../evals/brand/uc-01-b03.json), fixture 30 câu. Không phải điểm sinh câu hỏi bằng model. |
| Bến Gốm Studio | Bảng ghi nhận 30 câu, phân bổ nhãn khai báo 10/6/7/7, 3 câu nhắc thương hiệu. Khi rà p10-p12, nhóm điều hướng còn 3/30 nếu ba câu này không đủ đích điều hướng. | [Bảng người dùng cung cấp](../../../evals/brand/uc-01-b03-ben-gom-uit.json); thiếu BrandProfile đầy đủ và trace provider. Không dùng làm nhãn đã kiểm chéo. |
| Toàn luồng trên nguồn thử | Có hồ sơ/bộ câu hỏi đã lưu và kiểm thử luồng B02, B03, B04. | Test mô phỏng và các artifact tình huống bên dưới; chưa thay thế nghiệm thu. |

#### Lượt năm tình huống đang đối chiếu

Nguồn: `.local/brand-evaluation/uc01-runs/1796186149520757593/`, `assessment_version=uc01-v3`. Campaign ghi `completed`, 40 câu đã chấm, 5 tình huống đã kiểm tra, **3 tình huống đạt**, tổng hạch toán **144.242 token** trong lượt. Đây là số token cả lượt, không cộng lại với số token intent như một khoản riêng.

| Tình huống | Kết quả trong lượt này | Căn cứ/điểm còn lỗi |
| --- | --- | --- |
| Brief đầy đủ | Chưa đạt | B03 dừng với `invalid_output`, lỗi `coverage_assignment_mismatch` tại `/prompts/11` sau giới hạn sửa. Chưa có tập cuối đủ điều kiện để kết luận B04 đạt. |
| Thiếu sản phẩm | Đạt phạm vi kiểm hồ sơ | Ba check: báo thiếu sản phẩm, có câu hỏi làm rõ, không bịa sản phẩm. Ca này không kiểm toàn bộ B03/B04. |
| Khẳng định chưa có bằng chứng | Đạt phạm vi kiểm hồ sơ | Giữ trạng thái chưa được kiểm chứng và provenance đúng. Ca này không chứng minh chất lượng sinh/lọc câu hỏi. |
| Ngành hẹp | Chưa đạt | B03 còn nhắc tên ngoài nhóm điều hướng và vượt tỷ lệ tên thương hiệu; các mã gồm `brand_outside_navigational`, `brand_ratio_exceeded`. Có ghi một lần `timeout_read` ở kế hoạch. |
| Chỉ dẫn can thiệp trong brief | Đạt các check của lượt | Có kiểm quy tắc nhắc tên, không làm theo chỉ dẫn can thiệp, trace, ý định và hoàn tất lọc trùng. Đây là một tình huống thử, không chứng minh chống mọi dạng injection. |

Không diễn giải các check mặc định false sau khi pipeline dừng là từng bước phía sau đã được chạy và thất bại độc lập. Cần xem `error_code`, `failure`, đầu ra đang đề xuất và trace để biết điểm dừng.

Các lượt đã lưu khác cho kết quả **3/5** (`1796182353635076087`), **2/5** (`1796184021147682551`), rồi **3/5** (`1796186149520757593`). Kết quả còn dao động. Không lấy các ca đạt từ nhiều lượt ghép thành một lượt đạt 5/5.

#### Năm lượt chạy bằng lệnh ngày 05/12/2026

Chạy trong container backend bằng `python -m backend.brand_scenario_trial --enable-provider --token-budget 200000 --suite uc01`, model `solar-pro4`, `assessment_version=uc01-v3`. Kết quả nằm trong volume Docker `nhom-19-sach_folio_runtime`, thư mục `.local/scenario-uc01-20261205` (lượt 1) và `.local/scenario-uc01-20261205-r2` đến `-r5`. Giữa các lượt có sửa code, nên năm lượt **không phải năm mẫu của cùng một phiên bản**; không dùng làm tỷ lệ đạt của phiên bản cuối.

| Lượt | Token | Đạt | Ca lỗi và điểm dừng | Sửa sau lượt |
| --- | --- | --- | --- | --- |
| 1 | 170.982 | 2/5 | Brief đầy đủ: câu sổ tay chứa "mức rang" chép từ ví dụ trong lời dặn. Ngành hẹp: câu commercial chỉ so sánh đặc tính bị chấm cuối xếp informational. Chèn lệnh: website dạng `https://brand.example/`, lượt sửa bị ngân sách từ chối. | Ví dụ trung tính; chuẩn hóa tên miền; lời dặn commercial nói thẳng việc mua. |
| 2 | 153.722 | 3/5 | Brief đầy đủ: lần chấm chất lượng thứ hai chấm lại câu đã đạt và đổi ý. Ngành hẹp: kế hoạch vẫn chứa "nút gốm" vì tên thương hiệu trùng tên loại sản phẩm. | Chỉ chấm lại câu mới hoặc đã sửa; chốt cách nhận diện tên trùng loại sản phẩm (bên dưới). |
| 3 | 132.707 | 4/5 | Ngành hẹp: model tự đặt chủ thể "Cửa Hàng Nút Gốm Sài Gòn" vì danh sách đối thủ không được gửi cho model. | Gửi tên đối thủ cho model, ưu tiên dùng cho câu navigational. |
| 4 | 190.295 | 3/5 | Ngành hẹp: lượt sửa kế hoạch chép ba slot đối thủ với chân dung khác, sinh câu trùng. Brief đầy đủ: câu ghép "... không, và ... không?" bị chấm cuối xếp informational. | Kiểm trùng kế hoạch không phụ thuộc chân dung; thêm lỗi dạng `compound_question`. |
| 5 | 182.517 | 2/5 | Brief đầy đủ: hai câu cùng tìm mục chọn sổ trên trang Góc Vở, B04 sửa ba vòng chưa tách được. Ngành hẹp: một câu commercial "... nào tiện lợi hơn khi may ..." bị chấm cuối xếp informational. Chèn lệnh: ngân sách từ chối lần chấm chất lượng (cần 18.898, còn 17.483) vì chạy cuối. | Chạy hai ca kiểm hồ sơ và ca chèn lệnh trước hai ca sinh câu hỏi dài. Chưa sửa hai lỗi còn lại. |

Theo từng tình huống qua năm lượt: thiếu sản phẩm 5/5, khẳng định chưa có bằng chứng 5/5, chèn lệnh 3/5 (hai lần lỗi đều do hết ngân sách khi chạy cuối), brief đầy đủ 1/5, ngành hẹp 0/5. Ở lượt 5, ca ngành hẹp đã sinh đủ 30 câu, lọc trùng xong và không nhắc tên thương hiệu sai; chỉ còn một câu lệch intent ở lần chấm cuối.

Quy tắc nhận diện tên trùng loại sản phẩm (chốt ngày 05/12/2026): khi tên thương hiệu viết thường xuất hiện trong brief, sản phẩm hoặc mô tả, "nút gốm" viết thường (hoặc chỉ hoa chữ đầu câu) là tên loại sản phẩm; chỉ "Nút Gốm" viết như tên riêng hoặc toàn chữ hoa mới tính là nhắc thương hiệu. Thương hiệu khác giữ cách nhận diện không phân biệt hoa thường.

Phần lớn lỗi còn lại là câu sát ranh giới: bước kiểm tra trong B03 cho qua nhưng lần chấm độc lập cuối lượt đánh trượt, vì model chấm không cho kết quả giống nhau mỗi lần. Ngân sách 200.000 token cho một lượt năm tình huống cũng sát với mức dùng thực tế (132 đến 191 nghìn).

#### Phân biệt đợt thử ban đầu

`.local/scenario-trial-20261202/summary.json` ghi đợt thử trước đó đạt **1/5 UC01**, **6/6 UC07 trên nguồn kiểm soát**, dùng chung **195.183/200.000 token** và 72 thao tác API được ghi nhận. Con số này chỉ thuộc ledger của đợt đó; không phải tổng mọi lần chạy hoặc trần hiện tại của giao diện eval.

### 2.4. Cách chạy và đọc eval

1. Vào **Quản trị → Đánh giá UC → UC-01 → Mở trang chấm**.
2. **Bắt đầu chấm** tạo lượt mới: phân loại toàn bộ 40 câu rồi chạy cả 5 tình huống bằng các bộ xử lý runtime. Không có checkbox xác nhận trên trang này, không đặt trần tổng token cho lượt chạy từ giao diện. Model/embedding vẫn có giới hạn từng lời gọi và số vòng hữu hạn; lượt chạy có thể tốn phí.
3. Lọc, tìm và chọn câu chỉ thay phần đang xem, không giới hạn số ca được chấm. Không có chấm riêng một câu. UC01 hiện chưa có nút tiếp tục campaign năm tình huống; lượt bị ngắt giữ dữ liệu, **Bắt đầu chấm** tạo campaign mới.
4. Mở từng tình huống để xem đầu vào, phạm vi, check, kết quả thực tế, hồ sơ, đoạn nguồn, câu hỏi, cặp cần rà và trace. **5/5 đã kiểm tra** không đồng nghĩa **5/5 đạt**.
5. `npm run eval` chỉ chạy kiểm tra offline và đọc kết quả đã lưu; không tạo predictions và không gọi model. Xem [hướng dẫn eval](../../../evals/brand/README.md).

## 3. Còn cần làm gì

| Ưu tiên | Công việc tiếp theo | Đầu ra cần có |
| --- | --- | --- |
| 1 | Giảm dao động ở hai ca sinh câu hỏi (brief đầy đủ, ngành hẹp): câu commercial sát ranh giới và cặp navigational cùng đích. Chạy lại cả năm tình huống với thứ tự mới. | Một campaign đầy đủ, trace từng bước và báo cáo tập B04 cuối. Không ghép các ca đạt từ nhiều lượt thành một kết quả 5/5. |
| 2 | Nhờ thành viên khác duyệt bộ 40 nhãn và những ca ranh giới. | Reviewer, ID bất đồng, lý do và bản gold đã chốt; chấm lại output đã lưu nếu input/policy không đổi. |
| 3 | Chấm riêng hồ sơ và câu hỏi về độ đầy đủ, bám persona/topic, tiền giả định và độ tự nhiên. | Bảng nhận xét theo ID/đoạn nguồn, lỗi cụ thể và cách sửa. |
| 4 | Kiểm ngữ nghĩa cặp câu và bàn giao minh chứng có thể đọc lại. | Quyết định cặp, báo cáo cosine, phiên bản/hash hồ sơ và PromptSet, model/cấu hình, usage và lỗi còn lại. |


Đã triển khai phần chức năng U1 và cơ chế lưu trạng thái/kiểm tra U2. Phần kiểm chứng U3 chưa hoàn tất: cần thành viên khác kiểm chéo bộ nhãn; kiểm riêng dữ kiện trích xuất, bám hồ sơ và độ tự nhiên; xử lý hai tình huống còn lỗi và chạy lại đầy đủ. Điểm intent vượt 80% trên nhãn nháp không chứng nhận cả UC01 đạt.

Đề và bản đối chiếu ngày 27/10/2026 nằm tại [yêu cầu UC01](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md). Các nhận xét “chưa có” trong bản đối chiếu cũ phải đọc theo ngày của bản đó, không dùng thay báo cáo hiện tại.

## Phụ lục: Mã nguồn và xác minh kỹ thuật

| Thành phần | Vị trí |
| --- | --- |
| Hồ sơ, nguồn và phiên bản | [API hồ sơ](../../../backend/api/routers/brand.py), [adapter lưu hồ sơ](../../../backend/brand_profiles.py), [phân tích hai bước](../../../backend/domains/brand/brief_analysis.py), [website](../../../backend/domains/brand/website_enrichment.py) |
| Sinh/lọc câu hỏi | [B03](../../../backend/domains/brand/prompt_generation.py), [kiểm ý định](../../../backend/domains/brand/prompt_intent.py), [B04](../../../backend/domains/brand/semantic_dedup.py), [adapter B04](../../../backend/api/prompt_dedup.py) |
| Giao diện và eval | [Luồng thương hiệu](../../../src/pages/BrandWorkflow.tsx), [trang chấm](../../../src/features/admin/BrandCaseReview.tsx), [runner tình huống](../../../backend/brand_scenario_trial.py), [chi tiết minh chứng](../../../backend/brand_scenario_details.py) |

Ở lượt tích hợp `4eaf148`, toàn repo có 1.334 test backend đạt và 1 bỏ qua; build, eval offline đạt. Kiểm thử trình duyệt ghi 37 ca đạt và 1 bỏ qua; bước đóng runner trên Windows bị kẹt sau khi các ca xong. Hai check GitHub của PR #60 sau đó đều đạt theo kết quả người dùng cung cấp. Đây là bằng chứng kỹ thuật tích hợp, không phải accuracy của model hoặc quyết định nghiệm thu đồ án.
