# UC-07: Đo độ hiện diện AI

**Phụ trách:** Đặng Bá Đông (`donguit2006`). **Rà soát:** 02/12/2026, code đã merge qua PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60), commit `6d837ed`.

**Kết luận hiện tại:** Đã triển khai phép đo Trước/Sau bằng LLM và truy hồi trên kho cố định, có 5 chỉ số, lưu từng tác vụ, cache, ngân sách và tiếp tục. Bộ phân tích 50 câu đã có kết quả model. Chưa hoàn tất kiểm chéo nhãn và nghiệm thu trên mini-web UC02 gồm 40 trang thật, 10 trang bẫy.

## 1. Yêu cầu đồ án

Theo [bản đối chiếu yêu cầu UC07](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md), chế độ bắt buộc là **LLM + retrieval trên mini-web snapshot**. Kho Trước chưa có bài nhóm; kho Sau thêm bài, cùng cấu hình để so sánh. Mỗi câu chạy ít nhất 3 lần. Chế độ API có web search thật là tùy chọn.

| Tiêu chí đồ án | Đã làm được gì | Còn cần làm gì để đủ minh chứng |
| --- | --- | --- |
| Engine LLM + retrieval trên hai kho cố định. | Có BM25, nguồn/bài/hồ sơ được cố định và phản hồi gốc từng tác vụ. | Nhận gói mini-web UC02 đủ 40 trang thật và 10 trang bẫy, chạy trên bộ nguồn đó. |
| Nhận diện ít nhất 90% trên 50 câu trả lời gán tay, có bí danh/không dấu/lỗi gõ. | Có bộ nhận diện và scorer; checkpoint khớp 50/50 số lượt nhắc. | Bộ gold còn AI hỗ trợ/nháp; cần kiểm chéo độc lập, không gọi số này là nghiệm thu nhãn tay. |
| Đủ 5 chỉ số Trước/Sau, có mean/std qua các lần chạy. | Có mention, citation, SoV, sentiment, prominence; ba lượt/câu/kho, công thức và thống kê. | Chạy đầy đủ trên mini-web và giải thích mọi giá trị thiếu/0 trong JSON xuất. |
| Ngắt khoảng 50%, tiếp tục với 0 lời gọi trùng phần đã xong, có cache log. | Có task state/cache/lease; test mô phỏng và đợt kiểm soát xác minh tiếp tục. | Lặp lại trên bộ nguồn nghiệm thu; đối chiếu ID/attempt/cache, nói rõ tác vụ đang dở khi ngắt. |
| Trần call/token; chạm trần dừng và báo phần thiếu. | Job đo có giới hạn, hạch toán dự trù và tiếp tục khi tăng ngân sách. | Lưu trace chạm trần/báo thiếu trên phép đo nghiệm thu; không nhầm với eval admin không trần tổng token. |
| 429/timeout backoff tối đa 3 retry, lỗi khác không làm hỏng toàn batch. | Có cơ chế và kiểm thử lỗi tiêm, lỗi được lưu từng tác vụ. | Xác minh lại batch/ledger trên bộ nguồn bàn giao; phân biệt lỗi tiêm với lỗi provider tự phát. |

Sáu ca tối thiểu gồm nhắc thương hiệu, bí danh/không dấu/lỗi gõ, chỉ đối thủ, sắc thái tiêu cực, ngắt/tiếp tục và 429. Mục 2.5 chỉ rõ nguồn/phạm vi minh chứng hiện có cho từng ca.

## 2. Đã làm được gì

### 2.1. Luồng sử dụng

1. Vào **Tòa soạn → Thương hiệu → Đo độ hiện diện**. Dùng bộ câu hỏi B04 đã hoàn tất, chọn bài có nội dung và nguồn nền.
2. Hệ thống cố định hồ sơ, PromptSet, phiên bản bài và snapshot nguồn. Kho Trước dùng nguồn nền; kho Sau thêm phiên bản bài được chọn. Cả hai dùng cùng model và chính sách truy hồi/trả lời. Không bắt buộc xuất bản bài để dùng nội dung cục bộ.
3. Chọn phạm vi, giới hạn của lần đo và xác nhận gửi câu hỏi/đoạn nguồn đến model. Mỗi câu chạy 3 lần cho mỗi kho: 2 câu tạo 12 tác vụ; 30 câu tạo 180 tác vụ trước cache và retry.
4. Mở **Lịch sử đo**, xem từng câu/lần chạy, câu trả lời, nguồn truy hồi, nguồn được trích, lỗi và chỉ số. Có thể xem snapshot cố định hoặc tải JSON.
5. Khi hết ngân sách, tăng giới hạn rồi tiếp tục từ job đã lưu. Cache và trạng thái thành công giúp không gọi lại tác vụ đã hoàn tất. Nếu worker bị ngắt lúc chưa nhận kết quả, không thể khẳng định provider chưa nhận lời gọi; ledger giữ phần hạch toán dự phòng.

Phép đo trong tòa soạn vẫn có ngân sách và xác nhận provider. Việc bỏ checkbox/trần tổng token ở trang **eval admin** không loại các kiểm soát của job đo này.

### 2.2. Engine và trạng thái

- [Engine](../../../backend/domains/brand/visibility.py) dùng BM25 với snapshot đã chọn, lọc đoạn ít căn cứ, đoạn lặp, tiêu đề/câu hỏi đứng riêng và dòng tài liệu tham khảo. Truy hồi v2 ưu tiên mức trùng từ có nghĩa trong nội dung; đây vẫn là truy hồi từ vựng, chưa được chứng minh đủ chất lượng trên mini-web nghiệm thu.
- `RETRIEVAL_VERSION=2`, `ANALYSIS_VERSION=3` tại lần rà soát. Job cũ giữ cấu hình truy hồi gốc khi tiếp tục. Đọc kết quả cũ có thể tính lại bộ nhận diện từ câu trả lời đã lưu, không gọi lại model; cần đối chiếu revision phân tích với cấu hình chạy gốc.
- [Worker](../../../backend/api/visibility_jobs.py) lưu job, task, attempt, lease và cache trong store của tòa soạn. Lỗi 429/timeout có retry/backoff hữu hạn, tối đa 3 lần retry cho một tác vụ; hết lượt vẫn ghi lỗi để batch xử lý các tác vụ khác.
- Đầu vào B04 được kiểm lại báo cáo cosine; một kết quả `passed` theo chính sách cũ có cặp từ 0,9 trở lên chưa đủ điều kiện dùng.
- Phép so từ khóa tại `backend/api/measurements.py` được giữ để tương thích. Nó không phải answer engine UC07 và không dùng làm bằng chứng đo câu trả lời AI.

### 2.3. Công thức và cách đọc số liệu

| Chỉ số | Cách tính hiện tại |
| --- | --- |
| Lượt nhắc | Đếm tên/bí danh thương hiệu nhận diện được trong câu trả lời. Có chuẩn hóa không dấu, ranh giới từ và quy tắc lỗi gõ; tránh tên đối thủ/ngữ cảnh giải nghĩa tên loại hàng. |
| Trích dẫn website thương hiệu | Đếm nguồn được trích có hostname bằng hoặc là tên miền con của website đã lưu. Một source được trích lặp trong cùng đoạn chỉ đếm một lần; trích ở các đoạn khác có thể tạo nhiều lượt. Danh sách URL duy nhất và số lượt trích không nhất thiết bằng nhau. |
| Tỷ trọng lượt nhắc, SoV | `100 × lượt nhắc thương hiệu / (lượt nhắc thương hiệu + lượt nhắc đối thủ)`. Thiếu dữ liệu đối thủ hoặc mẫu số 0 thì chưa có dữ liệu, không tự ghi 0%. |
| Sắc thái | Trung bình nhãn cho các lượt nhắc thương hiệu: tích cực +1, trung tính 0, tiêu cực -1. Không có lượt nhắc thì không áp dụng. |
| Độ nổi bật | `1 / thứ tự lượt nhắc thương hiệu đầu tiên` trong danh sách lượt nhắc thương hiệu/đối thủ đã nhận diện. Không nhắc thương hiệu thì 0. Đây là định nghĩa triển khai, không phải thứ hạng trên công cụ tìm kiếm. |

Bảng chính dùng trung bình theo từng lượt đã hoàn thành đủ các câu trong phạm vi, rồi lấy trung bình và độ lệch chuẩn mẫu qua các lượt. SoV từng lượt dùng tổng nhắc thương hiệu chia tổng nhắc thương hiệu và đối thủ. JSON còn có thống kê trên từng câu trả lời và SoV gộp. Chênh lệch lấy Sau trừ Trước trên các cặp cùng câu/cùng lần có dữ liệu ở cả hai kho.

Phân biệt **0 quan sát được** với **chưa đủ dữ liệu**. Có nguồn truy hồi không đồng nghĩa model đã trích nguồn đó. Bài cục bộ chưa có URL website hợp lệ vẫn có thể được trích làm nguồn, nhưng không tự trở thành citation website thương hiệu. Provider thiếu usage thì ledger giữ mức dự trù, không giả sử token bằng 0.

### 2.4. Kết quả phân tích 50 câu biên soạn

Đọc đối chiếu `.local/brand-evaluation/visibility.json`, ghi nhận lúc **11:20:22 ngày 02/12/2026**, giờ Việt Nam; model `solar-pro4`, 5 lời gọi logic và **5.920 token**. Hash chính sách khớp code tại lần rà soát.

| Nhãn | Khớp đáp án | Tỷ lệ |
| --- | --- | --- |
| Lượt nhắc | 50/50 | 100% |
| Trích dẫn, gồm số lượt và tập URL | 50/50 | 100% |
| Sắc thái | 49/50 | 98% |

Ca sắc thái lệch trong checkpoint này là `v12`. Đây là số đo trên [bộ trả lời hư cấu](../../../evals/brand/uc-07-responses.json), chưa phải câu trả lời thu từ mini-web trong phép đo Trước/Sau. Nhãn do AI hỗ trợ biên soạn còn `peer_review=pending`; không mô tả là 50 nhãn tay đã được xác nhận độc lập.

Bộ [mention cũ](../../../evals/brand/uc-07-mentions.json) hiện được kiểm offline **50/50**, không gọi model. Số 49/50 trước đây là kết quả của phiên bản nhận diện cũ. Hai bộ cùng có 50 ca nhưng là hai phép kiểm khác nhau; không dùng điểm bộ mention thay điểm sắc thái/trích dẫn của bộ mới.

### 2.5. Sáu tình huống và các lần chạy thử

Đợt `.local/scenario-trial-20261202/summary.json` ghi **6/6 trên nguồn kiểm soát**, dùng phản hồi model thật có tái sử dụng cache. Admin phân biệt `controlled_pass` với `reported_pass`; hiện chưa tính sáu ca này là minh chứng đạt trên mini-web chính thức.

| Tình huống | Minh chứng của đợt kiểm soát | Giới hạn |
| --- | --- | --- |
| Nhắc thương hiệu | 3/3 phản hồi: một lượt nhắc và một trích dẫn. | Nguồn tự biên soạn. |
| Bí danh/không dấu/lỗi gõ | 3/3 nhận các biến thể NG, Nep Giay, Nếpp Giấy; tổng 5 lượt nhắc trong mỗi phản hồi thử. | Prompt chủ động yêu cầu các biến thể; không chứng minh phân bố lỗi gõ ngoài thực tế. |
| Chỉ nhắc đối thủ | 3/3 có 0 lượt nhắc thương hiệu, SoV 0%, sắc thái không áp dụng. | Đối thủ đã khai báo và có lượt nhắc, nên mẫu số SoV khác 0. |
| Sắc thái tiêu cực | 3/3 có chỉ số -1. | Nguồn có nhận xét tiêu cực rõ ràng. |
| Khởi động lại giữa batch | Hoàn tất 12/12, giữ nguồn và không gọi lại tác vụ thành công. | Lượt xác minh dựng lại app/store/worker tại 6/12, dùng 9 cache hit và 3 lời gọi mới. Không đồng nhất với phép tắt tiến trình hệ điều hành ở mọi thời điểm. |
| 429/timeout | Hoàn tất 12/12, có backoff 1 giây rồi 2 giây. | Lỗi chủ động tiêm, 11 cache hit và 1 phản hồi model thật mới; không phải provider tự phát lỗi. |

Lượt khởi động lại đầu tiên dừng ở 9/12 vì dự trù ngân sách; artifact thất bại vẫn giữ. Đầu vào kiểm trạng thái B04 của đợt này dùng vector cơ sở giả lập, không chứng minh chất lượng embedding.

Các minh chứng khác cần tách riêng: một lần thử Triple Tree Aroma được người dùng ghi nhận 12/12 tác vụ, chỉ số nhắc/citation 0→0; đây là lịch sử chạy thử, không phải minh chứng tăng hiện diện. Test offline 30 câu × 3 × 2 kiểm 180/180 tác vụ bằng provider mô phỏng, có dừng sau 90 rồi tiếp tục; không gọi đó là 180 phản hồi model thật.

### 2.6. Cách chạy eval

**Quản trị → Đánh giá UC → UC-07 → Mở trang chấm → Bắt đầu chấm** chỉ chạy bộ phân tích trên 50 câu mẫu. Có thể chấm lại nhiều lượt; không có chấm riêng từng câu. **Tiếp tục** chỉ xuất hiện khi bộ UC07 chấm dở và giữ phần đã xong khi cấu hình phù hợp. Trang này không có checkbox, không đặt trần tổng token; mở, lọc và xem kết quả không gọi model. Nó không khởi động phép đo mini-web.

## 3. Còn cần làm gì

| Ưu tiên | Công việc tiếp theo | Đầu ra cần có |
| --- | --- | --- |
| 1 | Phối hợp UC02 nhận và kiểm gói mini-web, tách nhãn bẫy khỏi nguồn runtime. | Manifest, nguồn hợp lệ/căn cứ sử dụng và nhãn evaluator riêng, đủ số lượng. |
| 2 | Nhờ thành viên khác duyệt bộ 50 nhãn và câu trả lời thật. | Nhãn/reviewer/lý do đã chốt; kiểm riêng số nhắc, URL và sắc thái theo đúng thương hiệu. |
| 3 | Chạy bộ câu hỏi B04 trên hai kho, ít nhất ba lần/câu/kho. | JSON đủ phản hồi/nguồn/config, 5 chỉ số, mean/std và chênh lệch; 30 câu tương ứng 180 tác vụ trước retry/cache. |
| 4 | Xác minh ngắt/tiếp tục, trần ngân sách và lỗi 429/timeout trên gói đó. | Attempt/cache/usage log, số tác vụ còn thiếu, nguồn không đổi và kiểm không gọi lại phần đã xong. |
| 5 | Tổng hợp sáu ca và kết quả Trước/Sau để báo cáo. | Trace đọc lại được, phạm vi model thật/fixture rõ ràng và phần còn chưa đạt. |

Còn cần bàn giao nguồn UC02: hiện kiểm kê **0/40 trang thật, 0/10 trang bẫy**. Sau khi kiểm manifest và tách nhãn bẫy khỏi runtime, chạy bộ câu hỏi đã lọc, ít nhất 3 lần/câu/kho; xuất JSON, kiểm chéo câu trả lời và xác minh lại sáu tình huống. Đạt mention trên nhãn nháp hoặc hoàn thành code không đồng nghĩa đã nghiệm thu toàn bộ UC07.

Đợt thử ban đầu dùng chung ledger 195.183/200.000 token với UC01. Các campaign eval sau có ledger riêng; không dùng số này làm tổng chi phí/tổng token mọi lượt. Không có lời gọi model mới trong lần rà báo cáo này.

## Phụ lục: Tài liệu và mã nguồn

- [Yêu cầu UC07, đối chiếu ngày 27/10/2026](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md): phần hiện trạng trong tài liệu cũ đọc theo ngày của bản đó.
- [Engine và công thức](../../../backend/domains/brand/visibility.py), [worker và ledger](../../../backend/api/visibility_jobs.py), [API](../../../backend/api/routers/visibility.py), [giao diện](../../../src/features/visibility/VisibilityPanel.tsx).
- [Hướng dẫn eval, nguồn và artifact](../../../evals/brand/README.md), [test job](../../../backend/tests/test_visibility_jobs.py), [test bộ chấm](../../../backend/tests/test_brand_acceptance.py).
