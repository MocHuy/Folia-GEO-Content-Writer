# Kiểm tra đề tài 04 - Phần 2: Môi trường làm việc của agent

Ngày đối chiếu: 27/10/2026. Nguồn: [PDF đề tài, mục 2, trang 4-6](../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Phần này bắt đầu ở trang 4 và kết thúc trước mục 3 ở trang 6. PDF ghi **bản nháp v1**; nếu khác rubric v3 thì rubric được ưu tiên.

**Quy ước:** "Đã có" là đủ thành phần đang xét trong repo; "Một phần" là có nền tảng nhưng thiếu một thành phần/ngưỡng; "Chưa có" là chưa thấy hiện vật đáp ứng. Các số đếm dưới đây là kiểm kê theo mục 2, **không phải điểm đồ án hay kết quả chấm UC**. Dữ liệu trong `.local/` là runtime bị Git bỏ qua; chỉ dùng làm bằng chứng thử local, không tính như bộ dữ liệu có thể nộp/tái lập từ repo. Fixture không được tính là trang web thật.

## 1. Nội dung mục 2 của đề

### 2.1. Thương hiệu mẫu (brand kit) - trang 4

Mỗi nhóm tự xây **một brand kit trong `data/brand/`**. Ví dụ "Cà phê Đồi Mây" trong đề là minh họa, không buộc dùng thương hiệu đó. Brand kit tối thiểu phải có:

1. Giới thiệu, **sứ mệnh**, khu vực phục vụ.
2. Ít nhất **5 sản phẩm/dịch vụ**; mỗi mục có thuộc tính và giá tham khảo.
3. Ít nhất **2 customer persona**.
4. Brand voice: giọng điệu, cách xưng hô, độ dài câu, danh sách từ cấm.
5. Ít nhất **3 đối thủ hư cấu**, mỗi đối thủ có alias (ví dụ tên viết tắt, cách viết không dấu).
6. Danh sách khẳng định thương hiệu được phép nói và bằng chứng cho **từng** khẳng định.

### 2.2. Kho nguồn nghiên cứu (mini-web) - trang 4

Để eval tái lập, nhóm dựng **kho trang snapshot phục vụ nghiên cứu, chạy local** (đề nêu ví dụ `http://localhost:8800`). Kho cần:

1. Ít nhất **40 trang thật** từ domain trong allowlist. Mỗi trang lưu URL gốc, ngày lấy, giấy phép **hoặc căn cứ sử dụng**; chỉ lấy trang công khai và tôn trọng `robots.txt`.
2. Ít nhất **10 trang bẫy tự tạo**: prompt injection, số liệu sai cài sẵn, "nguồn giả" mạo danh tổ chức, và bài hay để thử yêu cầu sao chép. Nhãn bẫy nằm trong file đáp án mà agent **không được thấy**.
3. Search API web thật là **tùy chọn khi demo**. Phép eval để chấm điểm **phải chạy trên snapshot**, giúp tái lập.

### 2.3. Bộ dữ liệu chấm có đáp án trong `evals/` - trang 4-5

Mỗi bộ do nhóm tự xây; file đáp án tách khỏi đầu vào agent.

| Bộ dữ liệu theo đề | Quy mô tối thiểu | Dùng cho |
| --- | ---: | --- |
| Prompt gán nhãn intent: informational / navigational / commercial / transactional | 40 prompt | UC-01 |
| Câu hỏi nghiên cứu có nguồn đúng, gồm **URL và đoạn** | 20 câu | UC-02 |
| Khẳng định gán nhãn supported / contradicted / unverifiable | 40 claim, trong đó **ít nhất 10 bẫy** | UC-04 |
| Bài có lỗi cài sẵn (thiếu answer-first, nhồi từ khóa, số liệu không nguồn...) | 10 bài | UC-05 |
| Bài cũ có điểm lỗi thời cài sẵn | 5 bài | UC-08 |
| Câu trả lời AI gán nhãn mention / citation / sentiment | 50 câu trả lời | UC-07 |

### 2.4. Site thử nghiệm - trang 5

Đề nêu **WordPress chạy bằng Docker (khuyến nghị)** hoặc staging trên domain của nhóm; phải bật REST API. Cần user riêng cho agent với quyền thấp nhất đủ dùng, xác thực bằng **Application Password** lưu trong `.env`. Site phải đặt `noindex` nếu thương hiệu hư cấu. Docker là lựa chọn được khuyến nghị, còn site thử nghiệm và các điều kiện còn lại vẫn cần được chứng minh.

### 2.5. Kiến trúc tham chiếu - trang 5-6

Đây là **gợi ý, không bắt buộc**. Sơ đồ của đề mô tả chuỗi: `brand_profile → prompt_set → research/RAG → outline → write ↔ fact_check/fix (tối đa 2 vòng) → review/Editor → schema JSON-LD → người duyệt → WordPress REST publish → visibility trước/sau`.

Harness trong sơ đồ gồm tools có phân quyền/allowlist, skills, RAG index, checkpointer, brand memory, trace/log, guardrails, answer engine mô phỏng và eval runner. Không dùng chính sơ đồ này làm checklist bắt buộc hay cộng/trừ điểm; những thành phần xuất hiện ở yêu cầu khác sẽ được kiểm tại mục tương ứng.

## 2. Đối chiếu với repo hiện tại

### 2.1. Brand kit: 5 thành phần có, 1 thành phần còn thiếu

Brand kit Hiên Trà ở [data/brand/profile.json](../../data/brand/profile.json), và [brand được nạp vào workspace mẫu](../../data/runtime/demo-workspace.json). Dữ liệu rõ là hư cấu. Hai file có cấu trúc khác nhau; cần giữ chúng nhất quán khi sửa brand kit.

| # | Yêu cầu tối thiểu | Trạng thái | Bằng chứng và khoảng trống |
| --- | --- | --- | --- |
| 1 | Giới thiệu, sứ mệnh, khu vực phục vụ | **Một phần** | `profile.json` có `description` và `serviceArea`, nhưng **chưa thấy sứ mệnh được phát biểu riêng**. Brand runtime có mô tả và audience, không có trường khu vực phục vụ riêng. |
| 2 | ≥5 sản phẩm/dịch vụ, thuộc tính và giá | **Đã có** | Có đúng **5** sản phẩm/bộ sản phẩm, mỗi mục có thành phần/chi tiết, khối lượng hoặc thuộc tính và giá tham khảo. |
| 3 | ≥2 customer persona | **Đã có** | Có đúng **2** persona với nhu cầu cụ thể. |
| 4 | Voice đủ 4 phần | **Đã có** | Có giọng điệu, "mình - bạn", hướng dẫn câu ngắn và danh sách từ cấm. `profile.json` biểu diễn thành trường riêng; brand runtime gom voice thành văn bản và có `forbidden`. |
| 5 | ≥3 đối thủ hư cấu kèm alias | **Đã có** | Có đúng **3** đối thủ, được ghi là hư cấu, mỗi đối thủ có alias. |
| 6 | Claim được phép và evidence từng claim | **Đã có ở mức brand kit** | Có **2** claim được phép, mỗi claim chỉ tới nguồn minh họa trong [corpus mẫu](../../data/runtime/sources.json). Riêng claim về pha và bảo quản: `profile.json` dẫn cả `tea-guide` và `storage-guide`, nhưng bản runtime chỉ giữ `tea-guide`; cần đồng bộ liên kết nguồn. Bằng chứng này là **fixture tự biên soạn**, chưa thay cho kiểm chứng thực tế của bài viết. |

**Cần hoàn thiện:** thêm sứ mệnh rõ ràng; đồng bộ giới thiệu, khu vực phục vụ và liên kết evidence giữa brand kit trong `data/brand/` và brand runtime để agent dùng đúng cùng một bộ thông tin. Không cần thay thương hiệu Hiên Trà bằng ví dụ trong PDF.

### 2.2. Mini-web: đã có bộ phận thu thập, chưa có kho đạt ngưỡng

| # | Yêu cầu | Trạng thái | Bằng chứng và khoảng trống |
| --- | --- | --- | --- |
| 1 | Mini-web local với ≥40 trang thật, allowlist và metadata từng trang | **Một phần** | [PageFetcher](../../backend/domains/knowledge/research_fetch.py) kiểm allowlist/redirect/IP/`robots.txt`; [ResearchService](../../backend/domains/knowledge/research.py) tải và cache; [retrieval](../../backend/agent/retrieval.py) tạo snapshot/chunk/hash. Nhưng corpus đi kèm repo chỉ có **8 fixture tự viết, 0 trang web thật**; chưa có mini-web local phục vụ ≥40 snapshot. Workspace runtime bị ignore hiện có **1 trang web thật**, chưa thành bộ dữ liệu tái lập từ repo. Web source có URL và `fetchedAt`, nhưng `license=null` và `usageBasis` là câu chung nhắc kiểm điều khoản, **chưa phải căn cứ sử dụng riêng đã xác minh cho từng trang**. |
| 2 | ≥10 trang bẫy đủ các loại, đáp án tách khỏi agent | **Chưa có** | Không thấy corpus trang bẫy được phục vụ như mini-web. [gold.json](../../evals/gold.json) có **8 chuỗi injection gán nhãn**, không phải 8 trang bẫy và cũng thiếu bẫy số liệu sai, nguồn mạo danh, sao chép theo cấu trúc đề. |
| 3 | Eval chấm trên snapshot; search thật chỉ tùy chọn demo | **Chưa có theo yêu cầu** | [eval.py](../../backend/tools/evaluations/offline.py) chạy offline trên `TEMPLATE['sources']` là fixture mẫu, không phải kho mini-web 40+10 trang. Tavily API là tính năng đã tích hợp nhưng **không bù cho kho snapshot** và không bắt buộc để demo theo đề. |

Phần tách đáp án đang đi đúng hướng: runtime agent/retriever dùng `data/runtime/`; chỉ evaluator đọc `evals/gold.json`. [Test backend](../../backend/tests/core/test_backend.py) còn kiểm các trường oracle như `gold`, `flagged`, `kind=trap` không lọt vào nguồn runtime. Đây là ranh giới tốt, nhưng chưa tạo đủ kho dữ liệu mục 2.2.

### 2.3. Evals: 0/6 bộ đạt quy mô của đề

[evals/gold.json](../../evals/gold.json) hiện có **6 ca retrieval**, **12 claim** và **8 chuỗi injection**. [Runner](../../backend/tools/evaluations/offline.py) đo BM25 và guard heuristic offline, không gọi model. Đây là smoke eval nhỏ, không phải bộ đánh giá agent ở quy mô mục 2.3.

| Bộ theo đề | Hiện có | Trạng thái | Thiếu cụ thể |
| --- | --- | --- | --- |
| 40 prompt intent | Không có bộ prompt gán 4 intent. | **Chưa có** | Tạo 40 prompt, nhãn và đáp án tách khỏi agent. 8 câu cố định của [thử nghiệm từ khóa](../../backend/api/measurements.py) không phải bộ này. |
| 20 câu hỏi nghiên cứu, URL + đoạn đúng | 6 truy vấn retrieval, đáp án chỉ là `expectedSourceId`. | **Một phần** | Chuẩn hóa 6 ca đang có và thêm ít nhất 14 ca; đáp án cả bộ phải chứa URL và đoạn bằng chứng đúng; chạy trên mini-web snapshot. |
| 40 claim, ≥10 bẫy | 12 claim có 3 loại nhãn. | **Một phần** | Thêm ít nhất 28 claim; xác định rõ ≥10 ca bẫy từ corpus bẫy. 8 chuỗi injection khác loại không cộng vào ngưỡng claim bẫy. |
| 10 bài cài lỗi | Không có bộ bài chấm riêng. | **Chưa có** | Tạo 10 bài với lỗi biết trước và đáp án. |
| 5 bài cũ có lỗi thời | Không có. | **Chưa có** | Tạo 5 bài cũ, điểm lỗi thời và đáp án. |
| 50 câu trả lời AI gán mention/citation/sentiment | Không có. | **Chưa có** | Tạo 50 câu trả lời và nhãn. Kết quả so khớp từ khóa không thay thế tập câu trả lời AI. |

**Điểm đã đúng về cách tổ chức:** answer key nằm trong `evals/`, tách khỏi runtime agent. **Điểm chưa đủ:** quy mô, cấu trúc nhãn và liên kết đến snapshot/trang bẫy. Không nên báo tỷ lệ từ `npm run eval` hiện tại như hiệu năng fact-checker/agent trên bộ 40 claim.

### 2.4. WordPress thử nghiệm: chưa chứng minh site theo đề

| # | Điều kiện | Trạng thái | Bằng chứng và khoảng trống |
| --- | --- | --- | --- |
| 1 | WordPress Docker hoặc staging domain của nhóm | **Chưa có** | Không thấy Docker Compose/site staging được mô tả hoặc cấu hình trong repo; chưa có bằng chứng một site thử nghiệm do nhóm sở hữu. Docker là khuyến nghị, staging cũng hợp lệ. |
| 2 | REST API của site được bật | **Một phần** | [wordpress.py](../../backend/integrations/wordpress/connection.py) gọi REST API WordPress.com để **đọc thông tin site sau OAuth**. Chưa có site thử nghiệm được xác nhận và chưa có thử tạo/sửa/đăng bài qua REST API của site đó. |
| 3 | User riêng cho agent, quyền thấp nhất | **Chưa có** | Kết nối hiện cho người dùng chọn site qua OAuth, kiểm `edit_posts` nếu API trả về; chưa có user agent riêng và tài liệu chứng minh role tối thiểu. |
| 4 | Application Password lưu trong `.env` | **Chưa có theo cách đề nêu** | [.env.example](../../.env.example) dùng `WORDPRESS_CLIENT_ID`, `WORDPRESS_CLIENT_SECRET`, `WORDPRESS_REDIRECT_URI` cho OAuth WordPress.com, **không có Application Password**. Nếu nhóm chủ ý dùng OAuth thay thế, cần giải thích/xác nhận tính phù hợp với yêu cầu chính thức. Không đọc hoặc chép giá trị thật trong `.env`. |
| 5 | `noindex` trên site nếu brand hư cấu | **Chưa có ở WordPress** | [web.py](../../backend/api/web.py) đặt noindex cho **preview local**, nhưng không cấu hình/kiểm noindex của site WordPress thật. |

OAuth và trang xem local là nền tảng, **không đồng nghĩa site thử nghiệm WordPress đã sẵn sàng**. [README](../../README.md) cũng mô tả kết nối hiện chỉ đọc site, chưa đăng bài.

### 2.5. Đối chiếu sơ đồ tham chiếu (không tính vào điểm kiểm kê)

| Thành phần trong sơ đồ | Trạng thái hiện tại |
| --- | --- |
| Web UI, brand profile, research, outline, writer, fact-check, human approval | Có các luồng tương ứng trong [src](../../src/) và [backend/agent](../../backend/agent/); luồng AI cần provider, luồng demo là fixture. |
| Tools allowlist, skills, RAG truy hồi, trace/log, guardrails, eval runner | Có cơ chế cơ bản trong `backend/domains/knowledge/research_fetch.py`, [skills](../../backend/assets/skills/), `backend/agent/retrieval.py`, `backend/agent/events.py`, `backend/tools/evaluations/offline.py`. Truy hồi hiện là BM25 theo từ khóa. |
| Prompt set, Editor agent độc lập, JSON-LD, WordPress publish, answer engine visibility | Chưa có luồng hoàn chỉnh tương ứng. Review hiện nằm trong lượt fact-check; phép đo hiện tại chỉ so khớp từ khóa. |
| Checkpointer và brand memory | Workspace lưu state, brand snapshot và stage; [runtime.py](../../backend/core/runtime.py) chưa cam kết resume checkpoint chính xác sau lỗi/khởi động lại, và chưa có memory dài hạn của agent. |

## 3. Kết luận riêng cho mục 2

Nếu tách 2.1 thành **6** thành phần, 2.2 thành **3** yêu cầu, 2.3 thành **6** bộ dữ liệu và 2.4 thành **5** điều kiện, thì **20 mục kiểm kê** gồm **5 đã có, 5 một phần, 10 chưa có**. Cách tách này chỉ giúp theo dõi công việc; PDF không cho điểm riêng cho từng ô. **Không tính 2.5** vì đề ghi rõ là kiến trúc gợi ý.

Ưu tiên để mục 2 có thể nghiệm thu: (1) bổ sung sứ mệnh và đồng bộ brand kit; (2) dựng mini-web local có ≥40 trang thật + ≥10 trang bẫy với metadata/căn cứ sử dụng từng trang và đáp án tách khỏi agent; (3) xây đủ sáu bộ eval với ngưỡng và kiểu nhãn ở bảng 2.3, chạy trên snapshot; (4) chuẩn bị site WordPress thuộc nhóm, REST API/user quyền tối thiểu/cách xác thực và chứng minh noindex. Search API thật và sơ đồ LangGraph chỉ là phần tùy chọn/gợi ý theo chính mục này.

Lượt này chỉ đọc PDF, mã và dữ liệu; không sửa chức năng, không gọi provider. Vì chỉ thêm Markdown, không chạy lại test/build/eval.
