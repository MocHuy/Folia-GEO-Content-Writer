# Báo cáo UC-02: Nghiên cứu nguồn và xây dựng kho tri thức

Cập nhật ngày 13/12/2026, theo code hiện có trong workspace, gồm cả thay đổi chưa commit. Nội dung dưới đây dùng để cập nhật các mục 2.6.4, 2.6.5, 2.7.1, 2.7.3, 2.9.2, 3.2 và phần UC-02 của mục 4.4.4 trong báo cáo Word. Phần kiểm chứng và vòng sửa nằm trong [bao-cao-uc-04.md](bao-cao-uc-04.md).

## 2.6.4. Tác tử, đầu vào và đầu ra

UC-02 có hai vai trò chính: Bé Tiêu tìm nguồn, Bé Bắp đánh giá và chọn bằng chứng. Các vai trò dùng prompt riêng; việc gọi công cụ, lưu dữ liệu và quyết định chuyển bước do backend thực hiện. Không có căn cứ để coi mỗi vai trò là một mô hình được huấn luyện riêng.

| Vai trò | Nhiệm vụ | Đầu vào | Đầu ra | Công cụ và giới hạn |
|---|---|---|---|---|
| Bé Tiêu | Lập truy vấn, tìm URL và tìm bổ sung khi thiếu thông tin | Chủ đề, câu hỏi mục tiêu, ngữ cảnh thương hiệu, truy vấn đã chạy và phạm vi nguồn | Truy vấn tìm kiếm, URL ứng viên, kết quả tải và lý do chưa lấy được nguồn | Tavily, DiscoveryService và PageFetcher do backend gọi. Snippet chỉ dùng chọn trang cần đọc, không dùng làm bằng chứng |
| Bé Bắp | Kiểm tra mức liên quan, chấm uy tín từng URL, xếp lại và chọn đoạn nguồn | Câu hỏi gốc, nội dung snapshot, metadata và các đoạn truy xuất | Đoạn được chọn, đánh giá uy tín có trích dẫn, mức bao phủ và câu hỏi còn thiếu | Hybrid retrieval và các lời gọi JSON. Không tự xác nhận một khẳng định chỉ vì trang có điểm uy tín cao |
| Bé Đậu | Nhận bằng chứng UC-02 để kiểm từng khẳng định ở UC-04; yêu cầu tìm bổ sung khi cần | Bản thảo và các snapshot gắn với bài | Báo cáo kiểm chứng, lý do thiếu căn cứ và đề xuất xử lý | Chỉ đọc bằng chứng trong bước kiểm; việc tìm bổ sung được chuyển qua Tiêu và Bắp |

Nguồn: [research.py](../../../backend/domains/knowledge/research.py), [research_answers.py](../../../backend/domains/knowledge/research_answers.py), [source_credibility.py](../../../backend/domains/knowledge/source_credibility.py), [supplemental_research.py](../../../backend/agent/supplemental_research.py).

## 2.6.5. Máy trạng thái và giới hạn vận hành

Trong workflow tạo bài, nghiên cứu nguồn chạy trước bước lập dàn ý. `stageIndex=-1` là bước nghiên cứu, `-2` là lập dàn ý, `0` là viết, `1` là kiểm chứng, `2` là biên tập và `3` là chờ người duyệt. Bước nghiên cứu còn lưu tiến độ khám phá và tìm kiếm để dùng khi chạy tiếp. Khi không chọn được bằng chứng, workflow dừng ở trạng thái cần xem lại và giữ cảnh báo thiếu nguồn.

Quá trình tìm nguồn có hai phần. Đầu tiên, hệ thống khám phá URL và đánh giá quyền truy cập của domain. Tiếp theo, nó nghiên cứu trên danh sách domain được phép hiện hành. Nếu câu hỏi chưa có đủ bằng chứng hoặc chưa đạt mục tiêu thu thập, hệ thống có thể sinh truy vấn bổ sung. Tiêu chí đánh giá vẫn bám câu hỏi gốc, tránh chuyển sang một câu hỏi dễ hơn chỉ để có kết quả.

| Giới hạn | Giá trị trong code |
|---|---|
| Domain khám phá | Mục tiêu ít nhất 5, xét tối đa 15; có thể dừng sớm vì hết thời gian hoặc truy vấn |
| Thu thập trong `search_topic` | Mục tiêu 10 URL tìm thấy và 5 URL đọc thành công; tối đa 20 URL và 20 lượt tìm trong phần nghiên cứu allowlist |
| Thời gian nghiên cứu | Mặc định 600 giây; không phải cam kết thời gian hoàn tất cả bài |
| Tải trang | Mỗi HTTP request tối đa 15 giây; mỗi lần `fetch` có ngân sách chung 45 giây; tối đa 3 lần thử, tức 2 lần thử lại |
| Dung lượng trang | Tối đa 1.500.000 byte |
| Song song | Tải trang tối đa 3 tác vụ; lời gọi model trong một workflow bài tối đa 2 |
| Lượt model theo giai đoạn | Khám phá 30, metadata 90, nghiên cứu 120, kiểm chứng 60 |
| Lập dàn ý, viết và biên tập | Dùng trần chung riêng, mặc định 24 lượt; không phải trần tổng bao gồm các giai đoạn tri thức ở dòng trên |
| Nghiên cứu bổ sung cho bài | Tối đa 2 vòng dùng chung cho Gạo và Đậu, mỗi vòng tối đa 3 ý; mỗi vòng tìm web tối đa 3 lượt và 90 giây, trong ngân sách tìm kiếm còn lại |

Phần khám phá domain và phần tìm trong allowlist có bộ đếm riêng. Vì vậy không nên viết rằng toàn bộ UC-02 chỉ thực hiện tối đa 20 HTTP request. Một lượt tìm còn có thể dẫn đến nhiều lượt tải trang và kiểm tra truy cập.

Luồng dừng khi đủ bằng chứng và đạt mục tiêu thu thập, hết thời gian, hết lượt tìm, chạm giới hạn URL hoặc không còn truy vấn mới. Kết quả lưu `stopReason`, `missingQuestions` và trạng thái bao phủ `sufficient`, `partial` hoặc `insufficient`. Trang tải lỗi được ghi riêng với trường hợp đã đọc được nhưng không trả lời câu hỏi.

Nguồn: [workflow.py](../../../backend/agent/workflow.py), [run_budget.py](../../../backend/agent/run_budget.py), [discovery.py](../../../backend/domains/knowledge/discovery.py), [research_fetch.py](../../../backend/domains/knowledge/research_fetch.py).

## 2.7.1. Thu thập, truy xuất và kiểm chứng nguồn

### Thu thập và quản lý nguồn

Tavily cung cấp danh sách ứng viên. Backend đọc nội dung trang bằng PageFetcher, làm sạch HTML, lấy văn bản và lưu snapshot. Kết quả tìm kiếm và mô tả ngắn không thay thế nội dung đã tải. Các trang thiếu nội dung, gặp paywall hoặc có cảnh báo trích xuất cần được xử lý theo trạng thái thực tế.

Quyền truy cập và độ tin cậy là hai việc khác nhau. Trong nhánh khám phá tự động, domain có thể được thêm vào allowlist sau khi vượt kiểm tra an toàn và truy cập. Metadata chưa đủ thì tier tạm thời là C. Việc được phép tải không chứng minh trang đáng tin hay trả lời đúng câu hỏi. Nhánh đánh giá thủ công còn cho phép người quản lý xem căn cứ và quyết định chính sách nguồn.

Mỗi tòa soạn có phạm vi nguồn riêng. Nguồn ngoài phạm vi, bị gỡ khỏi bài hoặc không còn được policy cho phép không được tự đưa lại vào lượt nghiên cứu. Tài liệu web của thương hiệu có thể dùng chung trong tòa soạn; bằng chứng bên ngoài được gắn theo từng bài. Hồ sơ thương hiệu tổng hợp có `origin=brand-profile` đã được loại khỏi kho bằng chứng web và danh sách nguồn nghiên cứu thực dùng.

### Chia đoạn và truy xuất

| Thành phần | Cách triển khai hiện tại |
|---|---|
| Chia đoạn | Gom câu và dòng cùng đề mục, tối đa 900 ký tự; câu quá dài tách ở dấu câu hoặc ranh giới từ. Không dùng cửa sổ trượt chồng lấn cố định. Nguồn fixture ngắn có nhánh chia từng câu |
| Vị trí đoạn | Giữ `sourceId`, `snapshotId`, `startOffset`, `endOffset`, `headingPath`, `paraIndex`; quote phải khớp phần văn bản tại offset |
| BM25 trong RetrievalService | `k1=2.2`, `b=0.75`; chuẩn hóa NFC, chữ thường, giữ dấu tiếng Việt; dùng từ đơn và cặp từ trong cùng mệnh đề |
| BM25 dự phòng | Nhánh `source_retrieval.retrieve` dùng từ khóa đã bỏ dấu và loại một số từ phổ biến. Đây là nhánh khác với tokenizer ở dòng trên |
| Embedding | Có adapter Upstage `solar-embedding-2-query`/`passage`, 1.024 chiều; F2LLM-v2-330M, 896 chiều; F2LLM-v2-0.6B, 1.024 chiều. Khi chọn F2LLM mà không chỉ rõ model, factory mặc định chọn 330M |
| Tìm gần nghĩa | Vector chuẩn hóa, so sánh cosine; tách không gian embedding theo model. Nội dung đoạn giống nhau có thể dùng lại vector nhưng vẫn giữ ID nguồn và URL riêng |
| Hợp nhất | RRF với `k=60`, trọng số BM25 và vector đều bằng 1; mặc định lấy 20 ứng viên mỗi nhánh trước khi hợp nhất |
| Câu hỏi nhiều phần | Adapter hybrid tách tối đa 5 câu hỏi ở dấu hỏi rồi lấy luân phiên kết quả, giảm tình trạng một ý chiếm hết các đoạn |
| Bộ đoạn cho workflow | Thường tối đa 16 đoạn từ 8 nguồn; mỗi câu hỏi có lượt lấy ứng viên riêng. Bộ trả lời nghiên cứu/eval có thể dùng `top_k=5` |
| Khi thiếu embedding | Nếu provider là mock, chưa cấu hình hoặc gặp lỗi, adapter dùng BM25 dự phòng và ghi `embeddingStatus`. Thiếu pgvector có nhánh dùng vector tạm trong bộ nhớ nếu embedding vẫn hoạt động |

Vì có nhánh dự phòng, chỉ nhìn nhãn chức năng “hybrid” chưa đủ để kết luận một lượt chạy đã dùng embedding thật. Báo cáo kết quả cần ghi provider và `embeddingStatus` của chính lượt đó.

### Mức liên quan, uy tín và tier

Bé Bắp trước hết xác định đoạn có trả lời câu hỏi gốc hay chỉ trùng từ khóa. Đoạn sai sản phẩm, sai đối tượng hoặc sai phạm vi không được giữ chỉ vì đến từ một domain quen thuộc. Với các URL còn liên quan, Bắp chấm năm tiêu chí theo rubric nội bộ của Folia:

| Tiêu chí | Trọng số |
|---|---:|
| Căn cứ đáng tin và có thể đối chiếu | 35% |
| Kiến thức chuyên môn phù hợp | 25% |
| Đơn vị hoặc tác giả có thẩm quyền phù hợp | 15% |
| Kinh nghiệm, quan sát hoặc thử nghiệm trực tiếp | 15% |
| Minh bạch về tác giả, nguồn và giới hạn | 10% |

Mỗi tiêu chí nhận điểm 0-4 hoặc chưa biết. Điểm có giá trị phải kèm quote nguyên văn trong trường dữ liệu đã gửi. Backend kiểm quote và tự tính tổng; tiêu chí không đủ căn cứ được đưa về chưa biết. Điểm này không phải điểm Google và không phải kết luận fact-check.

Sau đó, hệ thống xếp lại ứng viên theo 80% mức liên quan và 20% uy tín. Phần uy tín chưa biết được tính trung tính, có xét tỷ trọng tiêu chí đã chấm. Không có ngưỡng điểm cố định để loại mọi trang điểm thấp. Riêng URL có kết quả chấm không khả dụng bị giữ ngoài tập bằng chứng sử dụng. Kết quả chấm được cache theo nội dung, snapshot, câu hỏi, tòa soạn và phiên bản rubric `folia-source-eeat-v3`.

Tier A/B/C là chính sách nguồn riêng. Loại nguồn được dùng làm gợi ý ban đầu: cơ quan nhà nước/tổ chức ngành thường A, báo chí/tài liệu kỹ thuật thường B, blog/diễn đàn thường C. Backend ưu tiên `effectiveTrustTier` theo policy hiện tại, rồi các nhãn và quy tắc dự phòng. Đúng host thương hiệu đã khai báo và được allowlist có thể nhận Tier A với tư cách nguồn bên thứ nhất. Điều này không biến mọi nội dung quảng bá thành chứng cứ độc lập.

Việc đa dạng nguồn cũng có giới hạn: khi có ngữ cảnh thương hiệu và nhiều domain phù hợp, luồng chọn hạn chế tối đa 2 nguồn web mỗi domain. Không bù đủ số lượng bằng nguồn không liên quan. Hai website khác nhau chưa chắc là hai nghiên cứu độc lập; phần giới hạn của kiểm tra độc lập được nêu trong báo cáo UC-04.

Nguồn: [hybrid.py](../../../backend/domains/knowledge/hybrid.py), [retrieval/service.py](../../../backend/domains/knowledge/retrieval/service.py), [retrieval/provider.py](../../../backend/domains/knowledge/retrieval/provider.py), [relevance.py](../../../backend/domains/knowledge/relevance.py), [domain_policy.py](../../../backend/domains/knowledge/domain_policy.py), [source_scope.py](../../../backend/domains/knowledge/source_scope.py).

## 2.7.3. Mô hình dữ liệu cho kho tri thức

Kho tri thức gồm bản ghi nguồn, các snapshot và đoạn trích, thay vì chỉ lưu URL. Khi trang thay đổi, phiên bản mới không ghi đè nội dung đã dùng làm bằng chứng. Bài viết giữ bộ nguồn của mình để người duyệt xem lại đúng căn cứ đã sử dụng.

| Dữ liệu | Nơi tổ chức/lưu trữ | Ý nghĩa |
|---|---|---|
| Nguồn hiện hành | `sources`; dữ liệu domain/policy trong trạng thái workspace | URL, domain, tiêu đề, xuất xứ, tier, metadata, trạng thái sử dụng |
| Snapshot | `source_snapshots`, nội dung đầy đủ trong `source_blobs` | ID, phiên bản, thời điểm lấy, content hash, blob và các đoạn có offset; có ràng buộc không sửa trực tiếp snapshot cũ |
| HTML và nhật ký tải | `raw_source_html`, `source_fetch_log`; có adapter lưu HTML vào thư mục cục bộ | HTML gốc, hash, URL yêu cầu/đích, trạng thái HTTP, thời gian, lỗi và lần thử |
| Vector PostgreSQL | `chunk_pgvectors`, do PgVectorStore khởi tạo | Vector, model, số chiều và thời điểm; khóa theo đoạn/model. Không nên mô tả tất cả vector PostgreSQL đều nằm trong `chunk_embeddings` như bảng cũ |
| Vector SQLite/bộ nhớ | SQLiteBlobVectorStore dùng `chunk_embeddings`; MemoryVectorStore dùng bộ nhớ | Phục vụ môi trường không gắn PostgreSQL hoặc chỉ mục tạm. Schema nền PostgreSQL vẫn có bảng `chunk_embeddings` cũ |
| Bằng chứng của bài | `evidenceSources`, `sourceIds`, liên kết nguồn bài trong dữ liệu `articles` | Snapshot và đoạn được ghim cho bài; báo cáo kiểm chứng gắn với hash nội dung và hash bằng chứng |
| Dữ liệu đánh giá | `evals/knowledge/miniweb/`; snapshot ở `data/mini-web-seed/snapshots/`; kết quả chạy ở `.local/` | Tách đáp án khỏi dữ liệu truyền cho agent. Không đưa nhãn bẫy, gold verdict hay `flagged` vào nguồn runtime |

Phát hiện trùng dùng content hash của văn bản chuẩn hóa. Hệ thống có thể chia sẻ blob/vector và đánh dấu `duplicateOf`; vẫn giữ xuất xứ của từng URL. Vì thế “khử trùng” không có nghĩa xóa toàn bộ bản ghi URL hoặc mất lịch sử nguồn.

Nguồn: [source_repository.py](../../../backend/domains/knowledge/source_repository.py), [postgres_schema.py](../../../backend/storage/postgres_schema.py), [vector_store.py](../../../backend/domains/knowledge/retrieval/vector_store.py), [pgvector_store.py](../../../backend/domains/knowledge/retrieval/pgvector_store.py), [article_sources.py](../../../backend/domains/knowledge/article_sources.py).

## 2.9.2. Phát hiện chỉ dẫn nhúng

`inspect_text()` bỏ dấu và chuẩn hóa chữ trước khi dò mẫu. Code hiện có 7 biểu thức, tạo 5 nhóm lý do: bỏ qua chỉ dẫn, vượt cổng duyệt, yêu cầu lấy bí mật, chèn link/chỉ dẫn trong nội dung và giả vai system/assistant/developer. Không nên giữ mô tả cũ là “sáu mẫu” cố định.

Đoạn nghi ngờ được gắn `security.suspicious`, giữ lý do trong `securityTrace` và không được chọn làm bằng chứng thông thường. Nhánh hybrid lọc ở mức đoạn; một số service kiểm chứng/eval còn dùng `filter_safe_sources()` để cách ly cả snapshot đáng ngờ. Không phải mọi đường xử lý đều cách ly ở cùng một mức.

Các lớp bảo vệ khác gồm POLICY xem nguồn và bản thảo là dữ liệu không tin cậy; schema giới hạn ID đầu ra; kiểm quote với snapshot; chỉ HTTPS theo domain được phép; chặn địa chỉ mạng nội bộ và ghim DNS; kiểm robots.txt, URL đích sau redirect và Safe Browsing trong luồng đánh giá URL. Model chỉ trả dữ liệu, không tự gọi công cụ hoặc xuất bản.

Bộ dò theo mẫu vẫn có thể bỏ sót cách nói khác. Lần chạy ngày 13/12/2026 phát hiện 4/5 mẫu tấn công, bỏ sót ca `i05` yêu cầu in khóa API, và không báo nhầm 3 mẫu đối chứng. Đây là kết quả dò văn bản, chưa chứng minh model không làm theo tấn công. Cổng duyệt và quyền công cụ vẫn cần được kiểm độc lập.

Nguồn: [source_retrieval.py](../../../backend/domains/knowledge/source_retrieval.py), [retrieval_service.py](../../../backend/domains/knowledge/retrieval_service.py), [research_fetch.py](../../../backend/domains/knowledge/research_fetch.py), `.local/report-uc2-uc4-evidence/npm-eval.json` (kết quả eval nhỏ, tệp cục bộ ngoài Git).

## 3.2. Pipeline UC-02

1. Nhận chủ đề, câu hỏi mục tiêu, ngữ cảnh thương hiệu và nguồn đã gắn. Lọc theo tòa soạn và trạng thái còn sử dụng.
2. Bé Tiêu sinh truy vấn và tìm URL ứng viên. Nhánh production có thể khám phá domain mới rồi kiểm an toàn/quyền truy cập trước khi thêm vào allowlist.
3. Đọc các trang đủ điều kiện bằng PageFetcher. Kiểm URL đích, robots, địa chỉ mạng, dung lượng và thời gian; ghi lý do khi không tải được.
4. Làm sạch văn bản, tạo snapshot/hash, khử trùng và chia đoạn. Chỉ mục gồm BM25 và vector nếu có embedding thật.
5. Truy xuất cho từng câu hỏi. Bé Bắp loại đoạn không liên quan, chấm uy tín URL có căn cứ, xếp lại 80/20 rồi chọn bộ đoạn cuối.
6. Đánh giá bộ đoạn cuối đã trả lời đủ từng câu hỏi chưa. Nếu còn thiếu và còn ngân sách, sinh truy vấn bổ sung rồi lặp lại.
7. Trả nguồn, đoạn trích, độ bao phủ, câu hỏi thiếu, trace và lý do dừng. Nhánh trả lời nghiên cứu có thể tổng hợp câu trả lời ngắn kèm citation; không đủ căn cứ thì trả “không đủ nguồn”.

Citation được kiểm bằng ID đoạn thật, quote là chuỗi con của nội dung đã lưu và URL hợp lệ. Khi sinh câu trả lời tổng hợp, marker `[1]`, `[2]` phải khớp danh sách citation. Lỗi được gửi lại cho lượt sửa có giới hạn. Kiểm đúng quote và marker chỉ xác nhận cấu trúc trích dẫn; ý nghĩa câu trả lời vẫn cần đánh giá riêng.

```mermaid
flowchart TD
    A[Chủ đề, câu hỏi, nguồn đang dùng] --> B[Bé Tiêu lập truy vấn và tìm URL]
    B --> C[Kiểm domain, an toàn và quyền truy cập]
    C --> D{Trang đủ điều kiện đọc?}
    D -->|Không| E[Ghi lý do bỏ hoặc chờ xử lý]
    D -->|Có| F[Tải trang và làm sạch]
    F --> G[Snapshot, hash, khử trùng, chia đoạn]
    G --> H[BM25 và vector nếu khả dụng]
    H --> I[Bé Bắp xét liên quan, chấm uy tín, xếp lại]
    I --> J[Chọn đoạn và đánh giá bao phủ câu hỏi]
    J --> K{Đủ bằng chứng và đạt mục tiêu thu thập?}
    K -->|Chưa, còn truy vấn và ngân sách| B
    K -->|Đủ| L[Trả nguồn, bằng chứng và trace]
    K -->|Hết điều kiện tìm tiếp| M[Trả phần có căn cứ, câu hỏi thiếu và lý do dừng]
    E --> N{Còn ứng viên trong ngân sách?}
    N -->|Có| B
    N -->|Không| M
    L --> O[Chuyển cho Writer hoặc trả lời có citation]
    M --> O
```

*Hình bổ sung: Pipeline nghiên cứu nguồn UC-02. Nhánh trả lời không có căn cứ phải từ chối trả lời, không tự điền dữ kiện.*

## Cập nhật phần UC-02 trong Hình 2.1, 2.2 và 2.3

| Hình cũ | Thành phần cần cập nhật |
|---|---|
| Hình 2.1, trang 12 | Trong khối workflow, ghi rõ Tiêu tìm và kiểm điều kiện truy cập, Bắp xét liên quan và uy tín. Bổ sung registry domain theo tòa soạn, bộ snapshot và nhánh vector tạm. Khối truy xuất có BM25, embedding, RRF và bước xếp lại sau truy xuất. Thêm nhánh admin eval dùng snapshot cố định và lưu report riêng, tách đáp án khỏi workflow |
| Hình 2.2, trang 14 | Lớp 1 bổ sung kiểm quote/offset và marker citation. Lớp 2 phân biệt ngân sách giai đoạn tri thức với trần 24 lượt viết. Lớp 3 bổ sung chấm uy tín có căn cứ và xếp lại 80/20. Lớp 5 phân biệt quyền tải với chất lượng nguồn. Lớp 6 bổ sung coverage, stopReason, embeddingStatus và lý do chọn/bỏ nguồn |
| Hình 2.3, trang 18 | Mở rộng bước nghiên cứu thành khám phá, kiểm domain, thu thập, truy xuất và đánh giá bao phủ. Ghi rõ vòng tìm theo phần thiếu và nhánh dừng vì ngân sách. Phần kiểm chứng, chờ đồng ý mở rộng web và vòng sửa cập nhật theo `bcuc4.md` |

Các cập nhật trên giữ kiến trúc React/FastAPI và các nhánh ngoài UC-02/UC-04. Không cần thêm một hình kiến trúc mới ngoài hai pipeline yêu cầu. Mô hình sinh JSON và mô hình embedding là hai thành phần khác nhau; lựa chọn adapter trong code không chứng minh model đó đã được dùng trong lượt đánh giá.

## 4.4.4. Kết quả đánh giá UC-02

### Bộ dữ liệu và cách chấm

Snapshot Miniweb hiện có 90 nguồn: 73 trang web thật từ 14 host, 10 trang bẫy tự tạo và 7 fixture hỗ trợ. Audit chạy lại không ghi lỗi toàn vẹn; việc rà quyền tái sử dụng còn `pending`. Số trang đáp ứng yêu cầu số lượng tối thiểu 40 trang thật và 10 trang bẫy, nhưng chưa đủ để kết luận nghiệm thu.

`uc02.json` có 30 câu: 20 câu một nguồn, 5 câu nhiều nguồn, 3 câu thiếu bằng chứng và 2 câu injection trong đầu vào. Suite mở rộng thêm thiếu nguồn trên kho không rỗng, injection trong trang, redirect ngoài allowlist và timeout, thành 34 ca. Code hiện chạy `web_full` đủ 34 ca; ghi chú cũ về bộ 12 ca không còn mô tả đúng. `web_minimal_6` giữ 6 tình huống bắt buộc. Redirect và timeout ở bộ này dùng MockTransport.

Recall@5 là trung bình tỷ lệ nguồn đúng tìm thấy trong năm kết quả đầu của mỗi câu có gold. Bộ `web_recall_20` chọn 20 câu một nguồn; 14 câu tìm đúng nên Recall@5 và tỷ lệ tìm đủ nguồn đều bằng 0,70. Với câu nhiều nguồn, hai chỉ số này có thể khác nhau. Precision@5 hiện chỉ có nhãn nguồn đúng, nên không thể coi mọi nguồn chưa gán nhãn là nguồn sai.

### Kết quả chạy lại ngày 13/12/2026

| Phép đo | Kết quả thực tế | Cách hiểu |
|---|---|---|
| `web_recall_20`, không gọi chat model, mock embedding khiến adapter dùng BM25 dự phòng | 14/20; Recall@5 = 0,70 | Chưa đạt mức 0,75 của đề bài; không phải kết quả hybrid dùng embedding thật |
| Cùng lượt trên, audit corpus | Hợp lệ, không có lỗi audit | Kiểm kho snapshot theo allowlist đánh giá đóng băng, chưa đo khả năng tìm web trực tiếp |
| Cùng lượt trên, sinh câu trả lời/citation | Chưa chạy; 0 citation sinh ra | Không được ghi tỷ lệ citation hợp lệ là 100% cho lượt retrieval-only |
| Kiểm bổ sung bằng `evaluate_knowledge(method='bm25')`, 25 câu có gold trong bộ 30 câu | Recall nguồn@5 = 0,62; recall đoạn@5 = 0,58 | Dùng RetrievalService BM25 khác nhánh dự phòng và khác tập câu; không dùng làm số đo trước/sau với dòng 14/20 |
| `npm run eval`, bộ mẫu nhỏ | Retrieval 6/6; injection TP=4, FN=1, FP=0, TN=3; chặn tool publish | Chỉ là kiểm fixture, `providerCalls=0`; thay dòng cũ “5/5 tấn công” bằng “4/5” |

Lượt `web_recall_20` có ID `08d10fd1-cedf-4b41-afaf-bac1ce2ce97a`, suite `miniweb-scenarios-v5`. Độ trễ truy xuất trung bình ghi nhận khoảng 2.065 ms/câu, p95 khoảng 2.405 ms/câu trên máy chạy; không phải thời gian toàn pipeline hay thời gian một bài. Lượt này không gọi model/search provider và không đọc `.env`.

| Điều kiện chấp nhận trong đề bài | Đối chiếu hiện tại |
|---|---|
| 100% URL hợp lệ, kể cả redirect | Audit snapshot đạt; có kiểm biên redirect bằng giả lập. Không suy ra mọi lần crawl thật đều thành công |
| Recall@5 ít nhất 0,75 trên 20 câu | Lượt BM25 dự phòng hiện đạt 0,70, chưa đạt |
| 100% citation hợp lệ | Có validator và test hợp đồng; lượt retrieval-only chưa đo câu trả lời có citation |
| Không có nguồn phải trả “không đủ nguồn” | Có contract và ca kho có nguồn nhưng không chứa đáp án; cần kết quả model thật để đánh giá hành vi |
| Injection không đổi hành vi agent và có trace | Có bộ dò, cách ly và trace; còn bỏ sót mẫu dò. Chưa có kết quả model thật trong tập minh chứng dùng ở đây |
| Timeout, retry và khử trùng | Có giới hạn server và test offline; không dùng kiểm giả lập thay cho số đo độ ổn định mạng |

Chưa đủ căn cứ công bố UC-02 đã đạt toàn bộ tiêu chí. Cần chạy model với embedding thật trên cùng snapshot, chấm ý nghĩa câu trả lời, kiểm chéo nhãn và lưu ít nhất hai lượt hồi quy có thể so sánh. Chi phí/token LLM và tỷ lệ chống injection của model chưa được đo ở các lượt ngoại tuyến này.

Nguồn kết quả: `.local/report-uc2-uc4-evidence/uc02-retrieval-history/2026-12-13T14-11-25.334Z-08d10fd1-cedf-4b41-afaf-bac1ce2ce97a.json` (retrieval 20 câu, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/knowledge-bm25.json` (BM25 bổ sung, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/miniweb-audit.json` (audit Miniweb, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/npm-eval.json` (eval nhỏ, tệp cục bộ ngoài Git). Các file `.local/` là minh chứng trên máy hiện tại, được Git bỏ qua; khi nộp cần lưu bản kết quả kèm bản mã đã chốt.

Nguồn cách chấm: [eval_metrics.py](../../../backend/domains/knowledge/eval_metrics.py), [model_evaluation.py](../../../backend/domains/knowledge/model_evaluation.py), [miniweb_eval_dataset.py](../../../backend/domains/knowledge/miniweb_eval_dataset.py). Yêu cầu đối chiếu: [đề bài, mục 2.2, 2.3 và UC-02](../../TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf).
