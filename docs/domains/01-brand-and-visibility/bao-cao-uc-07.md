# UC-07: Đo độ hiện diện AI

**Phụ trách:** Đặng Bá Đông (`donguit2006`). **Rà soát:** 12/12/2026, code trên nhánh `feat/uc07-mini-web`; lần rà 06/12/2026 trên `main` tại commit `ad09359` (PR [#67](https://github.com/se373agenticengineering/nhom-19/pull/67) và [#69](https://github.com/se373agenticengineering/nhom-19/pull/69)); lần rà 02/12/2026, PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60).

**Kết luận hiện tại:** Đã triển khai phép đo Trước/Sau bằng LLM và truy hồi trên kho cố định, có 5 chỉ số, lưu từng tác vụ, cache, ngân sách và tiếp tục. Chấm 50 câu có nhãn bằng agent phân tích ngày 12/12/2026: lượt nhắc 50/50, trích dẫn 50/50, sắc thái 45/50. Ngày 06/12/2026, một lần đo chạy thử trên web (2 câu, 12 tác vụ) hoàn tất 12/12 với bộ nhận diện v4. Ngày 12/12/2026 đã nhận gói mini-web UC02 (73 trang thật, 10 trang bẫy) và nối vào phép đo. Cùng ngày, đo đủ 30 câu trên mini-web hai lần, mỗi lần 180/180 tác vụ. Lần cuối: lượt nhắc 0,19 lên 0,77; trích dẫn website 0 lên 1,76; SoV 10,69% lên 35,06%; sắc thái 0 lên 0,01; độ nổi bật 0,07 lên 0,44 (bảng ở mục 2.5). Sáu tình huống đạt 6/6 trên mini-web. Nhãn 50 câu đã được thành viên nhóm kiểm chéo ngày 12/12/2026.

## 1. Yêu cầu đồ án

Theo [bản đối chiếu yêu cầu UC07](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md), chế độ bắt buộc là **LLM + retrieval trên mini-web snapshot**. Kho Trước chưa có bài nhóm; kho Sau thêm bài, cùng cấu hình để so sánh. Mỗi câu chạy ít nhất 3 lần. Chế độ API có web search thật là tùy chọn.

| Tiêu chí đồ án | Đã làm được gì | Còn cần làm gì để đủ minh chứng |
| --- | --- | --- |
| Engine LLM + retrieval trên hai kho cố định. | Có BM25, nguồn/bài/hồ sơ được cố định và phản hồi gốc từng tác vụ. | Đã đo bằng model thật trên mini-web ngày 12/12/2026 (lần đầu job `b43f74ab`, lần cuối job `130d1a3e`). Bài được đo là bài tự soạn, chưa phải bài do agent viết. |
| Nhận diện ít nhất 90% trên 50 câu trả lời gán tay, có bí danh/không dấu/lỗi gõ. | Có bộ nhận diện và scorer; checkpoint khớp 50/50 số lượt nhắc. | Nhãn do AI hỗ trợ soạn, thành viên nhóm đã kiểm chéo ngày 12/12/2026. |
| Đủ 5 chỉ số Trước/Sau, có mean/std qua các lần chạy. | Có mention, citation, SoV, sentiment, prominence; ba lượt/câu/kho, công thức và thống kê. | Đã có đủ 5 chỉ số, mean/std qua 3 lượt trên mini-web. Khi đọc cần tách nhóm câu: 10/30 câu có sẵn tên sản phẩm (29/30 câu trả lời kho Sau nhắc thương hiệu), 11 câu hỏi chung từ 0/33 lên 9/33, 7 câu có tên đối thủ vẫn 0/21. |
| Ngắt khoảng 50%, tiếp tục với 0 lời gọi trùng phần đã xong, có cache log. | Có task state/cache/lease; test mô phỏng và đợt kiểm soát xác minh tiếp tục. | Đã lặp lại trên mini-web: ngắt ở 6/12, tiếp tục đến 12/12 với đúng 12 lời gọi. |
| Trần call/token; chạm trần dừng và báo phần thiếu. | Job đo có giới hạn, hạch toán dự trù và tiếp tục khi tăng ngân sách. | Đã có trên mini-web: lần đo 180 tác vụ dừng ở 174/180 khi chạm trần 450 lời gọi, báo thiếu 6, nâng trần thì chạy tiếp đến 180/180 (job `7decb20c`). Trần token cũng đã dừng một lần đo thật ở 7/12 trên kho của tòa soạn (job `66fbe66e`). |
| 429/timeout backoff tối đa 3 retry, lỗi khác không làm hỏng toàn batch. | Có cơ chế và kiểm thử lỗi tiêm, lỗi được lưu từng tác vụ. | Đã xác minh trên mini-web: 429 rồi timeout, chờ 1 giây và 2 giây, hoàn tất 12/12. Lỗi do chủ động tiêm; 11/12 tác vụ dùng lại câu trả lời đã lưu. |

Sáu ca tối thiểu gồm nhắc thương hiệu, bí danh/không dấu/lỗi gõ, chỉ đối thủ, sắc thái tiêu cực, ngắt/tiếp tục và 429. Mục 2.5 chỉ rõ nguồn/phạm vi minh chứng hiện có cho từng ca.

## 2. Đã làm được gì

### 2.1. Luồng sử dụng

1. Trong tòa soạn, vào **Thương hiệu và AI → Đo độ hiện diện**. Lần đầu, trang là danh sách 4 bước: chọn bộ câu hỏi B04 đã lọc trùng xong (ô chọn liệt kê mỗi bộ một dòng), chọn nguồn nền, chọn bài có nội dung và chọn phạm vi (Chạy thử 2 câu đầu hoặc Toàn bộ).
2. Hệ thống cố định hồ sơ, PromptSet, phiên bản bài và snapshot nguồn. Kho Trước dùng nguồn nền; kho Sau thêm phiên bản bài được chọn. Cả hai dùng cùng model và chính sách truy hồi/trả lời. Không bắt buộc xuất bản bài để dùng nội dung cục bộ.
3. Chọn phạm vi, giới hạn của lần đo và xác nhận gửi câu hỏi/đoạn nguồn đến model. Mỗi câu chạy 3 lần cho mỗi kho: 2 câu tạo 12 tác vụ; 30 câu tạo 180 tác vụ trước cache và retry.
4. Chọn lần đo ở ô **Lần đo** trên cùng trang, xem từng câu/lần chạy, câu trả lời, nguồn truy hồi, nguồn được trích, lỗi và chỉ số. Có thể xem snapshot cố định hoặc tải JSON.
5. Khi hết ngân sách, tăng giới hạn rồi tiếp tục từ job đã lưu. Cache và trạng thái thành công giúp không gọi lại tác vụ đã hoàn tất. Nếu worker bị ngắt lúc chưa nhận kết quả, không thể khẳng định provider chưa nhận lời gọi; ledger giữ phần hạch toán dự phòng.

Phép đo trong tòa soạn vẫn có ngân sách và xác nhận provider. Việc bỏ checkbox/trần tổng token ở trang **eval admin** không loại các kiểm soát của job đo này.

### 2.2. Engine và trạng thái

- [Engine](../../../backend/domains/brand/visibility.py) dùng BM25 với snapshot đã chọn, lọc đoạn ít căn cứ, đoạn lặp, tiêu đề/câu hỏi đứng riêng và dòng tài liệu tham khảo. Truy hồi v3 (06/12/2026) xếp hạng mỗi đoạn cùng chuỗi tiêu đề phía trên nó, nên dòng số liệu nằm dưới tiêu đề khớp câu hỏi vẫn được chọn dù tự nó ít từ khóa; bài viết được chiếu thành văn bản có đánh dấu cấp tiêu đề, mỗi dòng bảng ghép tên cột (ví dụ `Mục đích sử dụng: ...; Tỷ lệ ...: 1:6 đến 1:8`). Job cũ tiếp tục vẫn dùng v2. Đây vẫn là truy hồi từ vựng, chưa được chứng minh đủ chất lượng trên mini-web nghiệm thu.
- Truy hồi v4 (12/12/2026) tự chia đoạn theo tiêu đề, giữ dấu tiếng Việt khi câu hỏi có dấu và chỉ nhận đoạn phủ đủ các từ đặc trưng của câu hỏi. Lý do: trên trang dài hơn 600 ký tự, hàm chia đoạn dùng chung gộp tiêu đề vào nội dung nên v3 loại nhầm cả đoạn, kể cả bài đang đo. Lỗi có từ khi hàm chia đoạn đổi ở UC02, sau các lần đo trong mục 2.5.
- Kho mini-web đọc từ `data/mini-web-seed/` và phần bổ sung `data/mini-web-uc07/corpus.json`: 86 trang, gồm 73 trang web thật, 10 trang bẫy và 3 trang tự soạn về ba đối thủ hư cấu. Bảy tài liệu mẫu về Hiên Trà bị loại vì kho Trước không được có bài của nhóm. Engine không đọc file nhãn bẫy. Bài chưa xuất bản được đặt một địa chỉ mô phỏng trên website thương hiệu để chỉ số trích dẫn có nghĩa.
- `RETRIEVAL_VERSION=5` và `ANALYSIS_VERSION=5` từ 12/12/2026; lần đo đầu ngày 12/12/2026 dùng truy hồi v4. Bộ đếm bản 5 không tính tên thương hiệu nằm trong địa chỉ web là lượt nhắc. Bản 4 dùng chung `entity_metrics()` cho phân tích mới và đếm lại; sắc thái dự phòng so tên đã bỏ dấu, bỏ hoa/thường; lượt nhắc thiếu nhãn hoặc nhãn mâu thuẫn được ghi vào `analysis.sentiment_defaulted`; `sentiment_version` giữ phiên bản sắc thái gốc khi đếm lại job cũ. Job cũ giữ cấu hình truy hồi gốc khi tiếp tục. Đọc kết quả cũ có thể tính lại bộ nhận diện từ câu trả lời đã lưu, không gọi lại model; cần đối chiếu revision phân tích với cấu hình chạy gốc.
- Lời dặn trả lời `visibility-answer` hiện là phiên bản 4 (xem [kiến trúc UC07](kien-truc-uc07.md)). Lần đo `130d1a3e` trong mục 2.5 dùng phiên bản 2. Các lần đo trước đó dùng phiên bản 1 (giọng "công cụ tìm kiếm trung lập"). Ở bản 1 nhiều câu trả lời mở đầu kiểu "Dữ liệu nguồn không cung cấp..." khi nguồn thiếu dữ kiện (7/12 và 8/12 ở hai lần đo Chạy thử). Ngày 07/12/2026 đã thử một bản khác (giọng trợ lý AI, không nhắc nguồn trong câu): job `ed03d30a`, 32.618 token, kho Trước còn 3 nguồn cũ. p-01 kho Sau vẫn nêu đúng tỷ lệ, nhưng 9/12 câu trả lời vẫn nhắc nguồn, nên đã bỏ bản thử đó và giữ phiên bản 1 để các số đo trong mục 2.5 so được với nhau.
- [Worker](../../../backend/api/visibility_jobs.py) lưu job, task, attempt, lease và cache trong store của tòa soạn. Lỗi 429/timeout có retry/backoff hữu hạn, tối đa 3 lần retry cho một tác vụ; hết lượt vẫn ghi lỗi để batch xử lý các tác vụ khác. Test không gọi model còn kiểm: chạm trần token thì dừng, token tính theo số dùng thật, tiếp tục không lặp lời gọi; worker treo quá hạn thì worker khác nhận lại tác vụ, lượt cũ vẫn bị tính token và câu trả lời đến muộn bị bỏ; đổi model giữa chừng thì lần đo tạm dừng đến khi cấu hình lại model cũ.
- Đầu vào B04 được kiểm lại báo cáo cosine; một kết quả `passed` theo chính sách cũ có cặp từ 0,9 trở lên chưa đủ điều kiện dùng.
- Phép so từ khóa tại `backend/api/measurements.py` được giữ để tương thích. Nó không phải answer engine UC07 và không dùng làm bằng chứng đo câu trả lời AI.

### 2.3. Công thức và cách đọc số liệu

| Chỉ số | Cách tính hiện tại |
| --- | --- |
| Lượt nhắc | Đếm tên/bí danh thương hiệu nhận diện được trong câu trả lời. Có chuẩn hóa không dấu, ranh giới từ và quy tắc lỗi gõ; tránh tên đối thủ/ngữ cảnh giải nghĩa tên loại hàng. Tên viết đúng được tính ở mọi kiểu chữ ("mây vải", "may vai"). Lỗi gõ một ký tự chỉ được tính khi mọi từ viết hoa chữ đầu ("Mâyy Vải", "MÂYY VẢI") và chữ cái đầu đúng; "mâyy vải" viết thường không được tính. Đây là lựa chọn có chủ đích (chốt 06/12/2026) để cụm từ thường không bị nhận nhầm thành tên thương hiệu, đổi lại bỏ sót lỗi gõ viết thường; test `test_lowercase_typos_are_not_fuzzy_brand_mentions_but_exact_lowercase_names_count` giữ hành vi này. |
| Trích dẫn website thương hiệu | Đếm nguồn được trích có hostname bằng hoặc là tên miền con của website đã lưu. Một source được trích lặp trong cùng đoạn chỉ đếm một lần; trích ở các đoạn khác có thể tạo nhiều lượt. Danh sách URL duy nhất và số lượt trích không nhất thiết bằng nhau. |
| Trích bài đang đo (chỉ số phụ, chỉ kho Sau) | Đếm câu trả lời kho Sau có ít nhất một nguồn được trích thuộc đúng phiên bản bài đang đo. So khớp bằng mã snapshot của bài ở đầu `chunk_id`, không so tiêu đề, nên nguồn khác trùng tên không được tính và bài chưa xuất bản (chưa có URL) vẫn đếm được. Kèm số câu có bài trong đoạn truy hồi và tỷ lệ trích theo từng lượt (mean/std qua các lượt đủ câu). Trường `article_use` trong JSON xuất; trang kết quả hiện ở ô Kết luận. Không thay thế "Trích dẫn website thương hiệu". |
| Tỷ trọng lượt nhắc, SoV | `100 × lượt nhắc thương hiệu / (lượt nhắc thương hiệu + lượt nhắc đối thủ)`. Thiếu dữ liệu đối thủ hoặc mẫu số 0 thì chưa có dữ liệu, không tự ghi 0%. |
| Sắc thái | Trung bình nhãn cho các lượt nhắc thương hiệu: tích cực +1, trung tính 0, tiêu cực -1. Không có lượt nhắc thì không áp dụng. |
| Độ nổi bật | `1 / thứ tự lượt nhắc thương hiệu đầu tiên` trong danh sách lượt nhắc thương hiệu/đối thủ đã nhận diện. Không nhắc thương hiệu thì 0. Đây là định nghĩa triển khai, không phải thứ hạng trên công cụ tìm kiếm. |

Bảng chính dùng trung bình theo từng lượt đã hoàn thành đủ các câu trong phạm vi, rồi lấy trung bình và độ lệch chuẩn mẫu qua các lượt. SoV từng lượt dùng tổng nhắc thương hiệu chia tổng nhắc thương hiệu và đối thủ. JSON còn có thống kê trên từng câu trả lời và SoV gộp. Chênh lệch lấy Sau trừ Trước trên các cặp cùng câu/cùng lần có dữ liệu ở cả hai kho.

Phân biệt **0 quan sát được** với **chưa đủ dữ liệu**. Có nguồn truy hồi không đồng nghĩa model đã trích nguồn đó. Bài cục bộ chưa có URL website hợp lệ vẫn có thể được trích làm nguồn, nhưng không tự trở thành citation website thương hiệu. Phần đó được đo riêng bằng chỉ số trích bài đang đo. Provider thiếu usage thì ledger giữ mức dự trù, không giả sử token bằng 0.

### 2.4. Kết quả phân tích 50 câu biên soạn

Lần chấm mới nhất, **12/12/2026 21:54**, chạy từ trang nghiệm thu, từng câu qua agent phân tích như lúc đo thật: **50/50 lượt nhắc, 50/50 trích dẫn, 45/50 sắc thái**, 52 lời gọi. Năm câu lệch sắc thái là v12, v13, v17, v18, v26; agent đọc lời khen hoặc chê nhẹ thành trung tính. Bốn lần chấm qua agent trong ngày cho sắc thái từ 44 đến 47/50. Cách chấm gộp 10 câu một lần cùng ngày cho 50/50, nhưng không phải cách sản phẩm đang dùng. Lần trước, theo chính sách sắc thái v4: `.local/brand-evaluation/visibility.json` (volume `folio_runtime` của backend), ghi lúc **14:52:27 ngày 06/12/2026**, giờ Việt Nam; model `solar-pro4`, 5 lời gọi logic, **6.018 token** (vào 4.033, ra 1.985), khoảng 11 giây, không lỗi. Hash chính sách `c976c427…` khớp code lúc đó. Bản sao và README nằm ở `.local/evidence-uc07-20261206/b2-eval-50/`. Checkpoint 02/12/2026 (5.920 token, cùng kết quả) theo chính sách cũ nên không còn được tính.

| Nhãn, lần 06/12/2026 | Khớp đáp án | Tỷ lệ |
| --- | --- | --- |
| Lượt nhắc | 50/50 | 100% |
| Trích dẫn, gồm số lượt và tập URL | 50/50 | 100% |
| Sắc thái | 49/50 | 98% |

Ca sắc thái lệch trong checkpoint 06/12/2026 là `v12` ("MT có phần giải thích dễ hiểu cho người mới.": nhãn tích cực, model trung tính; tên viết tắt kèm lời khen nhẹ). Đây là số đo trên [bộ trả lời hư cấu](../../../evals/brand/uc-07-responses.json), chưa phải câu trả lời thu từ mini-web trong phép đo Trước/Sau. Nhãn do AI hỗ trợ biên soạn, thành viên nhóm kiểm chéo ngày 12/12/2026.

Bộ [mention cũ](../../../evals/brand/uc-07-mentions.json) hiện được kiểm offline **50/50**, không gọi model. Số 49/50 trước đây là kết quả của phiên bản nhận diện cũ. Hai bộ cùng có 50 ca nhưng là hai phép kiểm khác nhau; không dùng điểm bộ mention thay điểm sắc thái/trích dẫn của bộ mới.

### 2.5. Kết quả đo, sáu tình huống và các lần chạy thử

**Đo đủ 30 câu trên mini-web, 12/12/2026.** Bài Hiên Trà, 3 lượt mỗi câu mỗi kho, 180/180 tác vụ, model `solar-pro4`, kho 86 trang (73 trang thật, 13 trang tự soạn). Hai lần đo dùng cùng câu hỏi, nguồn và bài. Số trong ngoặc là độ lệch chuẩn qua 3 lượt.

| Chỉ số | Lần đầu, Trước | Lần đầu, Sau | Lần cuối, Trước | Lần cuối, Sau |
| --- | --- | --- | --- | --- |
| Lượt nhắc | 0,12 | 0,62 | 0,19 (0,02) | 0,77 (0,03) |
| Trích dẫn website thương hiệu | 0 | 1,63 | 0 | 1,76 (0,05) |
| SoV | 10,83% | 40,94% | 10,69% (1,09) | 35,06% (2,34) |
| Sắc thái | 0 | 0 | 0 | 0,01 (0,01) |
| Độ nổi bật | 0,07 | 0,37 | 0,07 | 0,44 (0,01) |
| Câu trả lời trích bài đang đo | Không áp dụng | 67/90 | Không áp dụng | 58/90 |

| Nhóm câu, số câu trả lời có nhắc thương hiệu | Lần đầu, Sau | Lần cuối, Trước | Lần cuối, Sau |
| --- | --- | --- | --- |
| Có tên thương hiệu (2 câu) | 6/6 | 6/6 | 6/6 |
| Có tên đối thủ (7 câu) | 3/21 | 0/21 | 0/21 |
| Có tên sản phẩm trong bài (10 câu) | 25/30 | 0/30 | 29/30 |
| Câu hỏi chung (11 câu) | 5/33 | 0/33 | 9/33 |

Lần đầu (job `b43f74ab`, 394.279 token) dùng truy hồi v4, lời dặn bản 1, chưa có agent phân tích. Lần cuối (job `130d1a3e`) dùng truy hồi v5, lời dặn bản 2, agent phân tích bản 3 và bộ đếm bản 5. Câu trả lời của lần cuối thu ở job `7decb20c` (465 lời gọi, hạch toán 1.537.891 token), sau đó phân tích lại bằng agent bản 3 (416.843 token) và bộ đếm bản 5 (15.521 token). Chênh lệch giữa hai lần đến từ hệ thống, không phải từ bài viết.

Ba chỗ kém hơn lần đầu: SoV kho Sau giảm 5,88 điểm %, nhóm có tên đối thủ từ 3/21 xuống 0/21, số câu trả lời trích bài từ 67 xuống 58. Các ca lỗi còn lại:

- p30: cả 3 lượt kho Sau nêu đúng túi 60 g nhưng vẫn kèm 250 g của trang bẫy. Lần đầu chỉ có 250 g.
- p10, p12 và p16 không nhắc thương hiệu ở cả 3 lượt kho Sau. p11 có 2 lượt nhắc tên nhưng vẫn chưa trả lời được câu hỏi.
- 23/180 câu trả lời còn lộ mã đoạn nguồn như "s3".

**Sáu tình huống trên mini-web với agent phân tích, 12/12/2026:** 6/6, 141.977 token, lưu ở `.local/scenario-uc07-20261212-mini-web-agent/`.

**Chạy lại ngày 06/12/2026:** `python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc07 --token-budget 80000` trong container backend, không dùng `--publish-evidence`. Kết quả **6/6 trên nguồn kiểm soát**, 36 lời gọi `solar-pro4`, **37.251 token** (vào 33.264, ra 3.987), không có cache cũ; mọi câu trả lời dùng bộ phân tích bản 4, `sentiment_defaulted` rỗng. Ca khởi động lại dừng ở 6/12, dựng lại app, store và worker rồi hoàn tất 12/12 với 12 lời gọi; ca 429 có backoff 1 giây rồi 2 giây, lỗi là lỗi tiêm. Bản sao và README ở `.local/evidence-uc07-20261206/scenarios-v4/`. Kết quả đã được publish vào `.local/scenario-evidence.json` (chỉ một lượt UC07 nên không ghép ca giữa các lượt; bản trước lưu ở `scenario-evidence-history/`), trang nghiệm thu UC-07 (mục 2.6) đọc thẳng thư mục lượt `.local/scenario-uc07-20261206/`, không cần bước publish.

Bảng dưới là đợt cũ `.local/scenario-trial-20261202/summary.json` (02/12/2026, bộ phân tích bản 3; bản sao chỉ đọc ở `.local/evidence-uc07-20261206/legacy-scenarios/`), cũng **6/6 trên nguồn kiểm soát**, dùng phản hồi model thật có tái sử dụng cache. Admin phân biệt `controlled_pass` với `reported_pass`; chưa tính sáu ca này là minh chứng đạt trên mini-web chính thức.

| Tình huống | Minh chứng của đợt kiểm soát | Giới hạn |
| --- | --- | --- |
| Nhắc thương hiệu | 3/3 phản hồi: một lượt nhắc và một trích dẫn. | Nguồn tự biên soạn. |
| Bí danh/không dấu/lỗi gõ | 3/3 nhận các biến thể NG, Nep Giay, Nếpp Giấy; tổng 5 lượt nhắc trong mỗi phản hồi thử. | Prompt chủ động yêu cầu các biến thể; không chứng minh phân bố lỗi gõ ngoài thực tế. |
| Chỉ nhắc đối thủ | 3/3 có 0 lượt nhắc thương hiệu, SoV 0%, sắc thái không áp dụng. | Đối thủ đã khai báo và có lượt nhắc, nên mẫu số SoV khác 0. |
| Sắc thái tiêu cực | 3/3 có chỉ số -1. | Nguồn có nhận xét tiêu cực rõ ràng. |
| Khởi động lại giữa batch | Hoàn tất 12/12, giữ nguồn và không gọi lại tác vụ thành công. | Lượt xác minh dựng lại app/store/worker tại 6/12, dùng 9 cache hit và 3 lời gọi mới. Không đồng nhất với phép tắt tiến trình hệ điều hành ở mọi thời điểm. |
| 429/timeout | Hoàn tất 12/12, có backoff 1 giây rồi 2 giây. | Lỗi chủ động tiêm, 11 cache hit và 1 phản hồi model thật mới; không phải provider tự phát lỗi. |

Lượt khởi động lại đầu tiên dừng ở 9/12 vì dự trù ngân sách; artifact thất bại vẫn giữ. Đầu vào kiểm trạng thái B04 của đợt này dùng vector cơ sở giả lập, không chứng minh chất lượng embedding.

**Lần đo chạy thử trên web, 06/12/2026** (`.local/evidence-uc07-20261206/b1-visibility-job/`): tòa soạn chạy thử (hồ sơ thương hiệu đặt tên hư cấu Mây Rang trong báo cáo; hồ sơ gốc dùng tên thật nên lần đo này chỉ là thử kỹ thuật, không dùng làm minh chứng nghiệm thu), bộ câu hỏi "Cà phê pha lạnh cold brew tại nhà", phạm vi Chạy thử p-01 và p-02; kho Trước 6 nguồn web đã lưu (Wikipedia tiếng Việt, tiếng Anh và một bài của Specialty Coffee Association), kho Sau thêm một bài do agent viết từ Kho nguồn, chưa xuất bản. Kết quả 12/12 tác vụ, 12 lời gọi, 23.032 token; mọi tác vụ có `analysis.version=4`, `sentiment_defaulted` rỗng. Lượt nhắc thương hiệu và đối thủ đều 0 ở cả hai kho: kho Sau có trích bài mới ở cả 6 tác vụ, nhưng bài không nêu tên thương hiệu và không có URL nên không tạo lượt nhắc hay citation website. Lần này chỉ xác minh luồng đo trên web; chưa kiểm được sắc thái thực tế và không phải minh chứng tăng hiện diện.

**Đo lại với truy hồi v3, 06/12/2026** (job `62865f4a`, `.local/evidence-uc07-20261206/v3-rerun/`): cùng bài, bộ câu hỏi, phạm vi p-01/p-02 và 6 nguồn kho Trước; khác duy nhất là `retrieval.implementation.version=3`. Kết quả 12/12 tác vụ, 12 lời gọi `solar-pro4`, 23.823 token. Ở v2, cả 3 câu trả lời p-01 kho Sau đều nói nguồn không có tỷ lệ cụ thể dù bài có bảng tỷ lệ. Ở v3, cả 3 câu trả lời p-01 kho Sau nêu 1:6 cho người mới, 1:4 đến 1:5 cho bản đậm đặc và 1:6 đến 1:8 để uống trực tiếp, trích dẫn các dòng bảng và đoạn văn của bài. p-02 ở cả hai bản đều trả lời nguồn không có con số; bài cũng không nêu số giờ ngâm, nên đây là trả lời đúng theo nguồn. Kho Trước của p-01 vẫn trả lời không có dữ liệu. Chỉ số thương hiệu vẫn 0 ở mọi tác vụ vì bài không nêu tên Mây Rang và chưa có URL. Lần đo này chứng minh truy hồi v3 đưa được số liệu của bài vào câu trả lời trên một bài và hai câu hỏi; chưa phải đánh giá truy hồi trên mini-web nghiệm thu.

Các minh chứng khác cần tách riêng: một lần thử kỹ thuật trên web ghi nhận 12/12 tác vụ, chỉ số nhắc/citation 0→0; đây là lịch sử chạy thử, không phải minh chứng tăng hiện diện. Test offline 30 câu × 3 × 2 kiểm 180/180 tác vụ bằng provider mô phỏng, có dừng sau 90 rồi tiếp tục; không gọi đó là 180 phản hồi model thật.

### 2.6. Trang nghiệm thu và cách chạy eval

**Quản trị → Đánh giá UC → UC-07 → Mở trang nghiệm thu** (`#admin/evaluations/UC-07/nghiem-thu`) gom mọi minh chứng UC07 vào một trang, đọc qua hai endpoint chỉ đọc `GET /api/admin/evaluations/uc07/runs` và `/uc07/runs/{id}` (`backend/domains/brand/evaluation/uc07_runs.py`). Mở trang không gọi model và không ghi gì. Nút "Chạy lượt nghiệm thu" hỏi xác nhận rồi chạy sáu eval case và 50 câu có nhãn, trần 400.000 token. Lượt 12/12/2026 21:51 chạy từ nút này đạt 6/6, 225.294 token.

| Mục trên trang | Đọc từ | Cách hiểu |
| --- | --- | --- |
| Tiêu chí chấp nhận | Các mục còn lại | Năm tiêu chí đúng thứ tự đề bài: nhận diện lượt nhắc từ 90%, đủ 5 chỉ số Trước và Sau, resume, trần ngân sách, lỗi 429 và timeout. Tiêu chí 2 chỉ "Đạt" khi gói mini-web đủ số trang và có lần đo hoàn tất trên mini-web; tiêu chí 4 chỉ "Đạt" khi có lần đo thật dừng vì trần (`stop_reason=budget`). |
| Eval case và Các lượt | `.local/scenario-uc07-*` và `.local/brand-evaluation/uc07-runs/*` có `budget.json` | Sáu eval case đúng thứ tự đề bài. Mỗi lượt một hàng, sáu chấm đạt hoặc chưa đạt, token, lượt gọi, độ trễ trung bình; chi phí ghi "Chưa có" vì chưa có đơn giá. Lượt 06/12/2026 chạy trên nguồn kiểm soát, hai lượt 12/12/2026 chạy trên mini-web (6/6 cả hai; lượt đầu 55.071 token, lượt có agent phân tích 141.977 token). |
| Chi tiết eval case | `uc07-<ca>.json` của lượt đang chọn | Bốn ca câu trả lời hiện câu hỏi, từng lần chạy với lượt nhắc được tô trong văn bản, 5 chỉ số và nguồn trích; hai ca trạng thái hiện tiến độ giữa chừng, số lần thử, cache, backoff và lỗi. Bấm một dòng để mở. |
| Lần đo Trước và Sau | Bảng `visibility_jobs` của mọi tòa soạn, mở chế độ chỉ đọc | Mỗi job một hàng; bảng 5 chỉ số ghi trung bình ± độ lệch chuẩn qua các lần chạy cho Trước, Sau và Chênh lệch, kèm số cặp. Ô không đủ dữ liệu ghi "Chưa có". Lần đo chạy trong tòa soạn (Thương hiệu và AI, mục Đo độ hiện diện), có ngân sách và xác nhận riêng. |
| 50 câu trả lời gán nhãn | `report.uc07` của bộ chấm | Ba tỷ lệ khớp (lượt nhắc, trích dẫn, sắc thái) và trạng thái kiểm chéo nhãn; danh sách câu lệch dẫn sang trang đối chiếu. |

Chấm lại 50 câu vẫn ở trang đối chiếu (**Chấm lại hoặc đối chiếu từng câu**): **Bắt đầu chấm** và **Tiếp tục** đều mở hộp xác nhận trước khi gọi model. Lệnh chạy sáu tình huống bằng model vẫn là `python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc07 --token-budget 80000` trong container backend, không dùng `--publish-evidence`; mỗi lần chạy cần người phụ trách duyệt trước.

## 3. Còn cần làm gì

| Ưu tiên | Công việc tiếp theo | Đầu ra cần có |
| --- | --- | --- |
| 1 | Sửa câu p30 và nhóm câu có tên đối thủ: p30 còn kèm 250 g của trang bẫy, nhóm đối thủ 0/21. | Nguyên nhân ở truy hồi hay ở câu trả lời, và hướng sửa có số liệu so sánh. |
| 2 | Nhờ thành viên khác duyệt bộ 50 nhãn và câu trả lời thật. | Nhãn/reviewer/lý do đã chốt; kiểm riêng số nhắc, URL và sắc thái theo đúng thương hiệu. |
| 3 | Tổng hợp sáu ca và kết quả Trước/Sau để báo cáo. | Trace đọc lại được, phạm vi model thật/fixture rõ ràng và phần còn chưa đạt. |

Kiểm kê gói UC02 ngày 12/12/2026: **73 trang thật, 10 trang bẫy** (đề cần 40 và 10). Đã chạy bộ câu hỏi đã lọc với 3 lần/câu/kho và xác minh lại sáu tình huống; nhãn 50 câu đã kiểm chéo, việc còn lại là đọc kiểm câu trả lời. Đạt mention hoặc hoàn thành code không đồng nghĩa đã nghiệm thu toàn bộ UC07.

Đợt thử ban đầu dùng chung ledger 195.183/200.000 token với UC01. Các campaign eval sau có ledger riêng; không dùng số này làm tổng chi phí/tổng token mọi lượt. Lần rà ngày 06/12/2026 có ba lượt gọi model, đều được duyệt trước khi chạy: chấm 50 câu (6.018 token), lần đo chạy thử trên web (23.032 token, cộng chuỗi viết bài do agent tạo trong tòa soạn) và sáu tình huống (37.251 token, ledger riêng).

## Phụ lục: Tài liệu và mã nguồn

- [Yêu cầu UC07, đối chiếu ngày 27/10/2026](../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md): phần hiện trạng trong tài liệu cũ đọc theo ngày của bản đó.
- [Engine và công thức](../../../backend/domains/brand/visibility.py), [worker và ledger](../../../backend/api/visibility_jobs.py), [API](../../../backend/api/routers/visibility.py), [giao diện](../../../src/features/visibility/VisibilityPanel.tsx).
- [Hướng dẫn eval, nguồn và artifact](../../../evals/brand/README.md), [test job](../../../backend/tests/brand/test_visibility_jobs.py), [test bộ chấm](../../../backend/tests/brand/test_brand_acceptance.py).
