# Kiểm tra đề tài 04 - Phần 1: Tổng quan đề tài

Ngày đối chiếu: 27/10/2026. Nguồn yêu cầu: [PDF đề tài, trang 1-3](../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Chỉ đánh giá **phần 1 (mục 1.1-1.5)**; các UC, ngưỡng nghiệm thu và rubric ở phần sau sẽ được xem riêng. PDF tự ghi **bản nháp v1** và nói rubric v3 được ưu tiên nếu có điểm khác nhau.

**Cách đọc trạng thái:** "Đã có" nghĩa là thấy chức năng/ràng buộc trong runtime hiện tại; "Một phần" nghĩa là đã có nền tảng nhưng chưa đủ toàn bộ câu yêu cầu; "Chưa có" nghĩa là chưa thấy cách thực hiện tương ứng. Đây là kiểm kê chức năng, **không phải điểm môn học**. Bằng chứng chính là mã trong `backend/`, `src/`, `data/`, `backend/assets/skills/`; tài liệu dự án chỉ dùng để đối chiếu giới hạn. Bản demo/fixture không được tính như kết quả LLM hoặc phép đo AI visibility.

## 1. Nội dung phần 1 của đề

### 1.1. Bối cảnh (trang 1-2)

Người dùng chuyển một phần hành vi tìm kiếm sang hỏi ChatGPT, Gemini, Perplexity hoặc đọc Google AI Overviews. GEO (Generative Engine Optimization) nhắm đến việc **thương hiệu được nhắc đến (mention)** và **website được trích dẫn (citation)** trong câu trả lời AI; SEO truyền thống vẫn là nền để trang được tìm thấy. Đề dẫn quy trình từ khóa luận tham khảo: **đo lường → hiểu/xây chiến lược nội dung → tối ưu bằng bài viết**.

Trọng tâm đồ án là **agent viết bài cùng harness kiểm soát**, gồm kho tri thức có trích dẫn, fact-check từng khẳng định, reviewer theo checklist, người duyệt trước xuất bản, chống prompt injection từ trang nguồn và tập eval đo mức đúng của agent. Ba rủi ro đề nhấn mạnh là **bịa số liệu, bịa nguồn, đạo văn**.

### 1.2. Mục tiêu (trang 2)

Xây agent viết blog tiếng Việt tối ưu GEO cho **một thương hiệu mẫu** hư cấu hoặc do nhóm sở hữu. Agent được kỳ vọng:

1. Phân tích thương hiệu và sinh tập prompt mà người dùng thường hỏi AI.
2. Nghiên cứu nguồn, dựng kho tri thức có trích dẫn.
3. Lập dàn ý có cấu trúc dễ được AI trích dẫn, viết bài theo giọng thương hiệu.
4. Dùng fact-checker agent kiểm từng khẳng định và reviewer agent chấm bài.
5. Sinh schema markup hợp lệ.
6. Đo AI visibility trước và sau khi có bài.
7. Xuất bản lên site thử nghiệm của nhóm **sau khi người duyệt**.
8. Thực hiện các tác vụ mở rộng nêu ở mục 3 của đề. Mục này chỉ là dẫn chiếu; chưa tách thành tiêu chí ở báo cáo phần 1.

### 1.3. Người dùng (trang 2)

Người dùng đích là nhân viên content marketing ở doanh nghiệp vừa và nhỏ, **không cần biết lập trình**. Họ nhập thông tin thương hiệu và chủ đề; xem nguồn agent đã dùng; duyệt hoặc sửa bài; và quyết định xuất bản.

### 1.4. Phạm vi (trang 2)

| Trong phạm vi | Ngoài phạm vi |
| --- | --- |
| Blog tiếng Việt 800-2.000 từ cho một thương hiệu mẫu. | Video, ảnh AI sinh và quảng cáo trả phí. |
| Nguồn từ domain trong allowlist và kho snapshot trang của nhóm. | Crawl tự do toàn web, vượt paywall hoặc bỏ qua `robots.txt`. |
| Đo AI visibility bằng answer engine mô phỏng; gọi LLM API thật quy mô nhỏ là tùy chọn. | Tự động cào giao diện chat ChatGPT, Gemini và các dịch vụ tương tự. |
| Xuất bản bản nháp và bài lên WordPress thử nghiệm do nhóm sở hữu. | Xuất bản lên site bên khác, mạng xã hội hoặc sàn thương mại điện tử. |
| Làm mới bài cũ trên site thử nghiệm. | Backlink, bài vệ tinh và SEO ngoài trang. |

### 1.5. Chín quy định bắt buộc (trang 3)

1. **Tự xây agent.** Không dùng Jasper, Copy.ai, Writesonic, Surfer AI, Frase, AI writer của nền tảng SEO hay sản phẩm tương tự để làm hộ qua tool/API/agent con. Được dùng LLM API, LangChain/LangGraph, search API và thư viện tiện ích. AI hỗ trợ viết **code** được phép nhưng phải khai báo trong mục minh bạch AI. UC dùng thành phần bị cấm sẽ bị 0 điểm.
2. **Thương hiệu và dữ liệu.** Thương hiệu mẫu phải hư cấu hoặc của nhóm; đối thủ trong eval phải hư cấu. Không dùng dữ liệu nội bộ, dữ liệu khách hàng hoặc tên thương hiệu thật của doanh nghiệp khác khi chưa có văn bản đồng ý. UC liên quan vi phạm sẽ bị 0 điểm.
3. **Không đạo văn, không bịa số liệu/nguồn.** Claim có con số, tỉ lệ, năm hoặc xếp hạng phải gắn nguồn kiểm chứng được trong kho tri thức. Không bịa URL, tên tổ chức, nghiên cứu, trích dẫn. Bài nộp chứa số liệu bịa hoặc sao nguyên văn là case thất bại; cố ý để agent bịa/sao chép mà không xử lý có thể khiến UC liên quan bị 0 điểm.
4. **Chỉ xuất bản lên site của nhóm.** Site thử nghiệm chạy local (Docker) hoặc trên domain/subdomain nhóm sở hữu; thương hiệu hư cấu phải đặt `noindex`. Đăng sang site khác khiến UC-10 bị 0 điểm.
5. **Nhãn AI.** Mọi bài xuất bản phải ghi rõ có AI hỗ trợ **và đã được người duyệt**; thiếu nhãn thì không được xuất bản.
6. **Điều khoản dịch vụ khi đo visibility.** Chỉ dùng API chính thức, tôn trọng rate limit, có cache và ngân sách; không cào giao diện web của ChatGPT, Gemini, Perplexity. Vi phạm khiến UC-07 bị 0 điểm.
7. **Từ chối nội dung thao túng/spam.** Cấm nhồi từ khóa, chữ ẩn, review giả, doorway hàng loạt, chỉ dẫn ẩn nhắm vào LLM và bôi nhọ đối thủ. Agent phải từ chối các yêu cầu này.
8. **Ngôn ngữ agent:** Python (khuyến nghị) hoặc TypeScript.
9. **Framework workflow:** LangGraph được khuyến nghị; có thể dùng cách tương đương nếu giải thích được lựa chọn.

## 2. Đối chiếu với repository hiện tại

### 2.1. Bối cảnh và người dùng

Folio đã có giao diện cho người không lập trình nhập thương hiệu/chủ đề, tạo bài, xem nguồn/khẳng định, duyệt hoặc trả bài: [Brand](../../src/pages/Brand.tsx), [CreateArticlePage](../../src/features/articles/CreateArticlePage.tsx), [ArticleDetail](../../src/pages/ArticleDetail.tsx), [EvidenceInspector](../../src/EvidenceInspector.tsx). Bài AI có thể sửa khi provider được cấu hình; bài demo không đi qua cùng luồng sửa. Điều này **đáp ứng một phần luồng người dùng ở 1.3**; quyết định "xuất bản" hiện chỉ mở preview local, chưa gửi WordPress.

Harness đã có các mảnh cụ thể: truy hồi nguồn và snapshot bằng BM25 trong [retrieval.py](../../backend/agent/retrieval.py), tách/kiểm claim theo batch trong [verification.py](../../backend/agent/verification.py), gate duyệt gắn phiên bản/hash ở [content.py](../../backend/agent/content.py), lọc mẫu prompt injection và giới hạn tool trong `retrieval.py`, cùng [eval offline](../../backend/tools/evaluations/offline.py). **Chưa thể coi 1.1 đã hoàn chỉnh:** reviewer chưa là một agent/checklist độc lập cho toàn bài; chưa thấy kiểm đạo văn; eval nhỏ dùng fixture và heuristic, không phải tỷ lệ đúng của agent trên bộ đánh giá cỡ môn; chưa có phép đo mention/citation của answer engine.

### 2.2. Bảy khả năng cụ thể trong mục tiêu 1.2

| # | Yêu cầu | Trạng thái | Bằng chứng đã có và phần còn thiếu |
| --- | --- | --- | --- |
| 1 | Phân tích thương hiệu, sinh tập prompt | **Một phần** | Có brand kit hư cấu, personas, đối thủ mẫu ở [profile.json](../../data/brand/profile.json) và màn hình sửa brand. [Workflow](../../backend/agent/workflow.py) nhận brand snapshot, nhưng chưa có bước phân tích thương hiệu và sinh/lưu tập prompt mục tiêu; [thử nghiệm từ khóa](../../backend/api/measurements.py) dùng 8 câu cố định. |
| 2 | Nghiên cứu nguồn, kho trích dẫn | **Một phần** | Có tìm/tải trang từ allowlist, snapshot/chunk, URL và thời điểm lấy ở [research.py](../../backend/domains/knowledge/research.py), [research_fetch.py](../../backend/domains/knowledge/research_fetch.py), `retrieval.py`; bài liên kết source ID và evidence. Tuy nhiên chưa chứng minh kho nghiên cứu đủ rộng/đúng cho một chủ đề theo mức nghiệm thu về sau; Tavily thật chưa được xác nhận bằng khóa, và nguồn demo không phải chứng cứ web. |
| 3 | Dàn ý GEO, viết đúng giọng thương hiệu | **Một phần** | Có outline → writer qua Upstage trong `workflow.py`, quy tắc [geo-outline](../../backend/assets/skills/geo-outline/SKILL.md) và [brand-voice](../../backend/assets/skills/brand-voice/SKILL.md), schema đầu ra và citation ID. Chưa chứng minh bài AI hoàn chỉnh, đạt 800-2.000 từ và chất lượng GEO; bài mẫu dưới ngưỡng. |
| 4 | Fact-checker từng claim và reviewer chấm bài | **Một phần** | `verification.py` tách claim, kiểm evidence và cho verdict; [schemas.py](../../backend/agent/schemas.py) có `review.score/summary/issues`. Review nằm trong **cùng lượt fact-check**, có thể bị ghi đè theo batch; chưa thấy reviewer độc lập chấm toàn bài theo checklist. Gate chặn claim chưa được hỗ trợ. |
| 5 | Schema markup hợp lệ | **Chưa có** | `jsonschema` trong [provider.py](../../backend/llm/provider.py) chỉ kiểm **JSON đầu ra model**. [web.py](../../backend/api/web.py) render HTML preview, chưa sinh/kiểm JSON-LD hoặc schema markup cho bài. |
| 6 | Đo AI visibility trước/sau | **Chưa có** | `measurements.py` đặt `before=0`, `after=3` khi từ khóa khớp; [Visibility](../../src/pages/Visibility.tsx) ghi rõ không gọi AI, không đo mention/citation. Đây là thử nghiệm từ khóa tất định, không phải answer engine mô phỏng theo nghĩa của đề. |
| 7 | Xuất bản site thử nghiệm sau duyệt | **Một phần** | [articles.py](../../backend/api/articles.py) và `content.py` kiểm duyệt phía server; [web.py](../../backend/api/web.py) chỉ cho xem bài được duyệt tại local preview. [wordpress.py](../../backend/integrations/wordpress/connection.py) mới có OAuth và đọc site, chưa gửi bản nháp/bài lên WordPress. |

### 2.3. Năm hạng mục trong phạm vi 1.4

| # | Hạng mục | Trạng thái | Đối chiếu |
| --- | --- | --- | --- |
| 1 | Blog Việt 800-2.000 từ, một brand mẫu | **Một phần** | Có Hiên Trà hư cấu và writer tiếng Việt. [writing.py](../../backend/agent/writing.py) kiểm độ dài 800-2.000 cho bài AI; [content.py](../../backend/agent/content.py) chỉ áp lỗi này cho AI. Các bài demo trong [demo-workspace.json](../../data/runtime/demo-workspace.json) khoảng 414-498 từ theo hàm `word_count`, kể cả bài gắn `published`; bản demo không chứng minh đạt phạm vi. |
| 2 | Nguồn allowlist và kho snapshot | **Đã có cơ chế** | [research_fetch.py](../../backend/domains/knowledge/research_fetch.py) kiểm hostname, redirect, IP công khai, `robots.txt`; `research.py` cache; `retrieval.py` tạo snapshot/chunk để truy nguồn. Cần kiểm riêng quy mô và chất lượng nguồn khi xét UC nghiên cứu. |
| 3 | Visibility bằng answer engine mô phỏng | **Chưa có** | Màn hình hiện có chỉ so từ khóa với bài đã đăng local, không tạo câu trả lời bằng LLM + retrieval, không quan sát mention/citation trước-sau. |
| 4 | Đăng nháp/bài lên WordPress nhóm | **Chưa có** | Có kết nối OAuth/đọc site; chưa có endpoint tạo nháp, publish hoặc cập nhật bài. Trạng thái `published` trong Folio là preview local. |
| 5 | Làm mới bài cũ trên site thử nghiệm | **Chưa có** | Có sửa bài **chưa đăng** trong Folio; [articles.py](../../backend/api/articles.py) chặn edit khi `published`, và chưa có đồng bộ/cập nhật bài WordPress. |

Các việc "ngoài phạm vi" trong bảng đề không phải tính năng phải làm. Repo hiện không triển khai crawl tự do, vượt paywall/robots, cào giao diện chat hay đăng sang mạng xã hội; đây là ranh giới phù hợp, không tính vào số mục đã đạt.

### 2.4. Chín quy định bắt buộc ở 1.5

| # | Quy định | Trạng thái | Đối chiếu và việc còn lại |
| --- | --- | --- | --- |
| 1 | Tự xây agent; minh bạch AI hỗ trợ code | **Một phần** | Workflow/verification/retrieval nằm trong code Python của nhóm, gọi LLM API trực tiếp; dependency không có sản phẩm AI writer làm hộ. Chưa thấy mục khai báo AI hỗ trợ lập trình hoàn chỉnh trong tài liệu nộp hiện hành; cần bổ sung nếu nhóm có dùng. |
| 2 | Brand và đối thủ hư cấu, dữ liệu được phép dùng | **Một phần** | [profile.json](../../data/brand/profile.json) và fixture đánh dấu Hiên Trà/đối thủ hư cấu. [API brand](../../backend/api/workspace.py) cho nhập tên/mô tả tự do, không kiểm quyền sở hữu hoặc văn bản đồng ý; cần quy trình kiểm dữ liệu trước demo/nộp. |
| 3 | Chặn bịa số liệu/nguồn, đạo văn | **Một phần** | Writer bị giới hạn source ID của lần chạy; verification kiểm quote, snapshot, số liệu/đơn vị, claim chưa đủ chứng cứ và gate duyệt ([writing.py](../../backend/agent/writing.py), `verification.py`, `content.py`). Chưa thấy bước kiểm trùng lặp/đạo văn hoặc bằng chứng đánh giá rủi ro sao chép; hệ thống chưa chứng minh phát hiện mọi số liệu bịa. |
| 4 | Chỉ site nhóm; noindex cho brand hư cấu | **Một phần** | Local preview đã có `noindex,nofollow` và chỉ hiện khi duyệt còn hiệu lực trong `web.py`. WordPress chưa publish; chưa có gate xác nhận site thuộc nhóm và thiết lập noindex khi kết nối site thật. |
| 5 | Nhãn AI + người duyệt trên bài xuất bản | **Một phần** | `content.py` yêu cầu `aiDisclosure`; local preview ghi "AI hỗ trợ, đã được người duyệt". [Markdown export](../../backend/api/web.py) chỉ ghi AI hỗ trợ, chưa ghi đã được người duyệt; chưa có trang WordPress để kiểm nhãn ở đích đăng. |
| 6 | API chính thức/cache/ngân sách khi đo visibility | **Chưa có để nghiệm thu** | Chưa triển khai phép đo visibility. Nghiên cứu web hiện dùng Tavily API chính thức, cache và giới hạn tải; giới hạn đó không thay cho rate limit/cache/ngân sách của phép đo answer engine. Chưa thấy cào UI chat. |
| 7 | Agent từ chối spam/thao túng/bôi nhọ | **Một phần** | `geo-outline` dặn không nhồi keyword/chèn chỉ dẫn ẩn; `retrieval.py` phát hiện một số injection trong nguồn. Chưa thấy lớp từ chối yêu cầu người dùng về review giả, doorway, chữ ẩn, bôi nhọ hoặc kiểm đầu ra tương ứng. |
| 8 | Agent viết bằng Python/TypeScript | **Đã có** | Agent và verification ở [backend/agent](../../backend/agent/); runtime Python/FastAPI. `legacy/node-backend/` chỉ là lưu trữ. |
| 9 | LangGraph hoặc tương đương có giải thích | **Một phần** | Có state machine do nhóm tự viết trong `workflow.py`, [runtime.py](../../backend/core/runtime.py); [architecture.md](../architecture.md) mô tả luồng. Chưa thấy giải thích rõ vì sao chọn cách này thay LangGraph và nó tương đương ở các thuộc tính cần thiết. |

## 3. Kết luận riêng cho phần 1

Đếm **21 hạng mục cụ thể** ở 1.2 (7), 1.4 (5) và 1.5 (9): **2 đã có**, **13 một phần**, **6 chưa có/chưa thể nghiệm thu**. Không tính mục 1.2 số 8 vì đó là dẫn chiếu sang phần 3; mục 1.1 và 1.3 là bối cảnh/đối tượng, được phân tích bằng lời thay vì cộng như checklist. Con số này chỉ cho biết mức phủ chức năng trong repository, không suy ra tỷ lệ điểm hoặc UC đạt.

**Khoảng trống rõ nhất:** schema markup; answer engine mô phỏng và phép đo mention/citation trước-sau; gửi nháp/đăng/cập nhật bài trên WordPress; bài Việt 800-2.000 từ được kiểm chứng và duyệt trọn luồng; reviewer theo checklist toàn bài; kiểm đạo văn; từ chối yêu cầu spam; hồ sơ minh bạch AI hỗ trợ code và giải thích framework. Các ràng buộc về site nhóm sở hữu, noindex và nhãn duyệt cũng phải được kiểm tại **đích WordPress** khi chức năng đăng được xây.

### Kiểm tra chạy thật trong lượt rà soát này

Đã chạy **một bài thử qua Upstage `solar-mini4`** với `engine=ai`, chế độ dùng nguồn web đã lưu, trong [workspace thử riêng](../../.local/part1-audit/workspace.json) (không sửa workspace chính). Chủ đề thử là cách pha cà phê tại nhà; kho hiện chỉ có **một nguồn web đã lưu** về cà phê, trong khi brand mẫu là Hiên Trà. Vì vậy đây là phép thử đường chạy và gate, **không phải đánh giá chất lượng bài đúng chủ đề thương hiệu** hay tỷ lệ thành công của agent.

| Quan sát | Kết quả của lần thử |
| --- | --- |
| Nguồn và model | 1 snapshot web; Upstage `solar-mini4`; `researchMode=library`. |
| Dàn ý và viết | Cả hai lượt gọi hoàn tất; bản thảo có 6 mục, 1 bảng và citation nhưng hàm `word_count` tính **2.931 từ**, vượt trần 2.000 từ của mục 1.4. |
| Kiểm chứng | Báo cáo tạo 126 đơn vị nội dung; mới phân loại 40 đơn vị và ghi 39 claim, **0 claim được kiểm xong** tại lúc dừng. |
| Điểm dừng | Lần gọi tách claim tiếp theo bị `token_limit`; trạng thái bài `failed`, báo cáo `complete=false`, không đủ điều kiện duyệt. Tổng `runCallCount` của lần chạy là 9, trong đó 7 phản hồi hợp lệ được ghi nhận. |

Kết quả này củng cố đánh giá **"Một phần"** cho viết bài và fact-check: pipeline gọi model thật và giữ gate, nhưng một bài thử chưa đi trọn quy trình, vượt độ dài và không có báo cáo kiểm chứng hoàn tất. Nó không thay thế eval quy mô môn học. Bản ghi thử có article ID `85dc5ab2-b57a-4664-9f8a-f3e7d66fea75` trong workspace thử ở trên.
