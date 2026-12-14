# Kế hoạch nhóm 5 người - GEO Content Writer Agent

## 1. Mục tiêu

Mục tiêu sản phẩm: người làm marketing chọn chủ đề và brand kit, agent nghiên cứu nguồn, viết bài tiếng Việt 800-2.000 từ, kiểm chứng, tạo JSON-LD, chờ người duyệt rồi đăng lên WordPress thử nghiệm. Dashboard đo thay đổi visibility trong môi trường mô phỏng.

Nguyên tắc phân công: mỗi người sở hữu UC từ đầu đến cuối, bao gồm code agent, phần giao diện liên quan, dữ liệu eval, trace và phần báo cáo. Mỗi UC tối đa 1,5 điểm, chia đều cho chức năng, thiết kế harness và kiểm chứng. Phần agent tối đa 7,5; phần mềm tối đa 2,5. Kế hoạch không bảo đảm một mức điểm cụ thể.

## 2. Phạm vi chốt: 7 UC, 5 người sở hữu

Chốt **UC-02, UC-03, UC-04, UC-05, UC-06, UC-07, UC-10**. Tập UC phủ đủ K1-K8 và tạo luồng nghiên cứu -> viết -> fact-check -> biên tập -> JSON-LD -> duyệt/xuất bản, kèm đo visibility. UC-06 được làm sớm vì ít phụ thuộc, phù hợp tạo bản chạy xuyên suốt cho Phase 1. Tổng phần agent vẫn tối đa 7,5 điểm; 7 UC giúp dự phòng phần chưa trọn điểm.

| UC | Chức năng | Chủ sở hữu | Người review | Mảng chính | Eval tình huống tối thiểu |
| --- | --- | --- | --- | --- | --- |
| UC-02 | Nghiên cứu nguồn và kho tri thức có trích dẫn | TV2 | TV4 | K2, K3, K8 | 6 |
| UC-03 | Dàn ý GEO và viết bài theo brand voice | TV3 | TV2 | K1, K2 | 5 |
| UC-04 | Fact-checker độc lập, trả bằng chứng cho Writer sửa | TV4 | TV3 | K3, K6, K7 | 5 |
| UC-05 | Editor agent chấm bài theo checklist SEO-GEO | TV4 | TV1 | K6, K7 | 5 |
| UC-06 | Sinh và kiểm tra JSON-LD | TV3 | TV1 | K1, K7 | 5; Phase 1 làm 10 |
| UC-07 | Đo visibility trước/sau, cache và resume batch | TV5 | TV1 | K2, K4, K7 | 6 |
| UC-10 | Duyệt và xuất bản lên WordPress | TV1 | TV5 | K5, K8 | 6 |

Phạm vi thực hiện gồm đúng 7 UC trên. Brand kit và tập prompt được chuẩn bị thủ công vì không chọn UC-01. Editor là UC-05 hoàn chỉnh, có agent riêng, tiêu chí nghiệm thu, dữ liệu eval, giao diện và trace riêng.

| Mảng | Bằng chứng chính cần tạo |
| --- | --- |
| K1 - Model, structured output, agent loop | UC-03/06: schema, sửa output sai, giới hạn vòng lặp |
| K2 - Tools và skills | UC-02/03/07: schema tool, retry/timeout, log gọi skill |
| K3 - RAG | UC-02/04: ingestion, hybrid retrieval, nguồn và đoạn trích kiểm tra được |
| K4 - State, memory, context | UC-07: trạng thái từng lời gọi, resume, compaction có kiểm tra |
| K5 - Workflow, người duyệt | UC-10: routing, checkpoint, từ chối/sửa/duyệt, recovery |
| K6 - Multi-agent | UC-04/05: Writer, Fact-checker và Editor có vai trò, quyền và lượt trao đổi thật |
| K7 - Evaluation | UC-04/05/06/07 và eval chung: validator, số liệu, chi phí/độ trễ, regression |
| K8 - Security, observability | UC-02/10: allowlist, chống injection, quyền tool, approval, audit log |

## 3. Công việc cụ thể của 5 thành viên

### TV1 - Trưởng nhóm, tích hợp hệ thống và UC-10

- Làm trưởng nhóm: quản lý task board, cùng thành viên chia UC thành task nhỏ, chốt owner, người review, độ ưu tiên và deadline theo từng phase.
- Theo dõi tiến độ, phụ thuộc và việc bị chặn; điều phối người hỗ trợ hoặc điều chỉnh lịch khi có nguy cơ trễ. Chủ trì check-in, buổi tích hợp và tổng hợp tình trạng đạt/chưa đạt trước mỗi mốc nộp.
- Theo dõi checklist hồ sơ, tag và video; thống nhất với nhóm trước khi thay đổi phân công hoặc deadline chung. TV1 vẫn trực tiếp sở hữu UC-10 và chịu trách nhiệm code, eval, trace, báo cáo, vấn đáp của UC này.
- Dựng repo/CI, backend API, DB, cấu hình và luồng trạng thái chung; thống nhất schema cùng các chủ UC.
- Dựng WordPress local bằng Docker, bật REST API, tài khoản agent với quyền tối thiểu đủ dùng; giữ Application Password ở `.env`, không trả secret trong tool result/trace.
- Xây tool tạo draft, publish/update/delete có phân quyền. Draft được tự động; xuất bản, sửa bài đã đăng, xóa, đổi slug bài đã đăng phải được duyệt.
- Xây checkpoint và approval gate: duyệt tiếp tục đúng điểm dừng; từ chối quay về sửa; retry không tạo bài trùng.
- Làm giao diện hàng đợi duyệt: preview, fact-check, điểm Editor, JSON-LD, URL đích; khóa duyệt khi còn số liệu chưa kiểm chứng, thiếu nhãn AI hoặc trượt tuân thủ.
- Phụ trách giao diện khung, trạng thái chạy/lỗi và màn hình xem trace dùng chung. Các TV khác tự nối màn hình UC của mình vào khung này.
- Viết 6 eval UC-10, audit log và tài liệu chạy hệ thống; tổ chức tích hợp, không nhận thay code các UC khác.

### TV2 - Dữ liệu nghiên cứu, RAG và UC-02

- Quản lý allowlist, manifest snapshot, metadata nguồn và chất lượng kho mini-web.
- Xây `web_search`, `fetch_url`, `kb_ingest`, `kb_search`; eval dùng tìm kiếm trên snapshot, không lệ thuộc search web thay đổi theo ngày.
- Làm sạch, chunk, embedding, vector index và hybrid search ngữ nghĩa + từ khóa.
- Lưu URL gốc, domain, title, published_at nếu có, fetched_at, trust_tier; dùng `chunk_id` ổn định để nối nguồn đến câu trong bài.
- Kiểm domain sau redirect, timeout 15 giây, retry tối đa 2 lần, giới hạn kích thước, khử trùng và đánh cờ injection.
- Làm giao diện nguồn nghiên cứu, đoạn trích và cờ nghi vấn; chuẩn bị 20 câu hỏi có nguồn đúng, 6 eval tình huống, đo Recall@5 và citation validity.
- Bàn giao API retrieval và tập dữ liệu mẫu sớm để TV3/TV4/TV5 không phải chờ đủ kho mới bắt đầu.
- Hỗ trợ TV4 chuẩn bị bài lỗi UC-05 và cùng TV5 tổng hợp bảng kết quả eval chung.

### TV3 - Writer, JSON-LD, UC-03 và UC-06

- Xây outline có schema, viết Markdown theo brand kit, gắn citation về chunk, validator và vòng sửa có giới hạn.
- Tạo skill `brand-voice`, `geo-outline` và `faq-schema`, đủ contract: khi dùng, input/output, bước làm, ràng buộc, ví dụ, final check.
- Đối chiếu prompt mục tiêu với H2/FAQ; kiểm answer-first, số liệu có nguồn, từ cấm và trùng lặp 8-gram.
- Xây JSON-LD Article, Organization và FAQPage/HowTo theo nội dung; validate rồi sửa tối đa 2 lần, không thêm đánh giá hoặc dữ kiện không có.
- Làm giao diện dàn ý, bản nháp, citation và JSON-LD; tiếp nhận ClaimReport và EditorReview để Writer sửa, không để Fact-checker/Editor tự ghi bài.
- Phụ trách 5 eval UC-03 và tối thiểu 5 eval UC-06; dùng 10 case UC-06 từ Phase 1 làm nền cho bộ cuối.

### TV4 - Fact-checker, Editor, UC-04 và UC-05

- Xây Fact-checker riêng: tách claim nguyên tử, truy hồi bằng chứng, phân loại supported/contradicted/unverifiable, trả action keep/rewrite/remove.
- Áp dụng quy tắc bằng chứng số liệu: ít nhất 1 nguồn tier A hoặc 2 nguồn tier B độc lập. Kiểm quote là chuỗi con của snapshot và chunk tồn tại.
- Xây lượt Writer -> Fact-checker -> Writer sửa -> kiểm lại, tối đa 2 vòng. Sau sửa, số liệu chưa xác minh phải được sửa/gỡ; nếu chưa giải quyết thì chặn xuất bản và chuyển cho người xử lý.
- Fact-checker chỉ có quyền đọc/tra cứu, không có tool sửa bài hay xuất bản; trace ghi các lượt trao đổi thật.
- Làm bảng claim tô màu theo verdict, nhảy tới vị trí trong bài.
- Chuẩn bị 40 claim gán nhãn, ít nhất 10 claim bẫy; 5 eval tình huống; phối hợp chuẩn bị trang bẫy và case tấn công toàn hệ thống.
- Xây Editor agent có vai trò/prompt riêng, chỉ đọc bài và tra cứu; trả EditorReview gồm score, pass/revise, rule ID, nhóm, method rule/LLM, location, message và suggestion.
- Checklist UC-05 >= 15 mục thuộc SEO, GEO, thương hiệu và tuân thủ. Mục kiểm được bằng code phải dùng rule; mục chủ quan dùng LLM-as-judge với rubric. Tạo skill `geo-review-checklist` đủ contract.
- Xây vòng Writer sửa -> Editor chấm lại, tối đa 2 vòng, có coordination trace. Đề xuất pass khi >= 80 điểm và không trượt mục tuân thủ nào; ghi rõ ngưỡng do nhóm chọn.
- Chuẩn bị 10 bài gán lỗi có chấm tay đối chiếu và 5 eval UC-05: bài đạt, thiếu answer-first, nhồi từ khóa, trùng tiêu đề, bôi nhọ đối thủ. Rule phải lặp lại giống nhau 100%; LLM-judge đồng thuận với chấm tay >= 80%; bắt >= 80% lỗi cài sẵn, finding chỉ đúng vị trí.
- Làm giao diện điểm/finding UC-05 và nối báo cáo vào màn hình duyệt UC-10. TV2/TV5 hỗ trợ tổng hợp bảng eval chung; từng chủ UC tự viết evaluator và phân tích lỗi của phần mình.

### TV5 - Visibility, state và UC-07

- Chuẩn bị tập prompt cố định và answer engine mô phỏng bằng LLM + retrieval trên mini-web; trước không có bài nhóm, sau có thêm bài.
- Xây batch tối thiểu 3 lần/prompt ở mỗi cấu hình; checkpoint từng lời gọi, cache, ngân sách, retry backoff tối đa 3 lần cho 429/timeout.
- Khóa cache gồm model/config version, prompt ID/nội dung, lần lặp và phiên bản kho; thay bài/kho phải đổi khóa để không lấy nhầm kết quả cũ.
- Lưu lịch sử đo, state và progress log; nén context khi cần, giữ mục tiêu/ràng buộc/tiến độ/rủi ro/bước tiếp theo và kiểm tra sau nén.
- Chuẩn hóa mention, alias, citation, sentiment, prominence; tính 5 chỉ số và thống nhất công thức SoV trong báo cáo, nêu cách xử lý mẫu số bằng 0.
- Làm dashboard so sánh trước/sau, trung bình và độ lệch chuẩn, ngân sách và tiến độ; 50 câu trả lời gán nhãn và 6 eval tình huống.
- Ghi rõ đây là kết quả môi trường mô phỏng, không suy ra chắc chắn website sẽ được ChatGPT/Gemini thật trích dẫn nhiều hơn.
- Cùng TV2 hỗ trợ tổng hợp bảng kết quả eval chung để TV4 tập trung UC-04/05.

**Chia tải chung:** mỗi người chuẩn bị 8 snapshot thật và 2 trang bẫy, tổng 40 + 10. TV2 kiểm manifest/nguồn; TV4 kiểm đáp án bẫy. Người tạo nhãn có thể xem đáp án khi phát triển eval, nhưng runtime agent, retrieval index và prompt không được tiếp cận file đáp án. Mỗi người viết mục báo cáo và đoạn demo UC mình sở hữu.

## 4. Kiến trúc và hợp đồng bàn giao

Đề xuất triển khai: Python cho agent/backend, LangGraph từ Phase 2, DB SQLite cho state và checkpoint, một vector store cho RAG, WordPress local. UI web có thể dùng React nếu nhóm đã quen; nếu chưa, ưu tiên giao diện Python đơn giản để kịp Phase 1. Chọn một hướng UI ngay, giữ API/schema chung để tái sử dụng. Đây là lựa chọn triển khai đề xuất, không phải stack bắt buộc của đề.

```text
App -> API + persistent state
              |
              +-> UC-02 Research -> UC-03 Outline/Writer
                                         |
                              UC-04 Fact-checker
                                         |
                              Writer sửa, kiểm lại <= 2 vòng
                                         |
                              UC-05 Editor -> Writer sửa/chấm lại <= 2 vòng
                                         |
                              UC-06 JSON-LD
                                         |
                              UC-10 Người duyệt -> WordPress

UC-07: cùng tập prompt -> engine mô phỏng trước/sau -> dashboard
Chung: tools/permissions, skills, RAG, checkpoint/context, validators/evals, trace/audit
```

Các hợp đồng phải thống nhất trước khi làm song song:

| Đầu ra | Trường cốt lõi | Bên tạo -> bên dùng |
| --- | --- | --- |
| BrandProfile | brand_id, sản phẩm, persona, voice, từ cấm, claims được phép, aliases | Nhóm chuẩn bị -> tất cả |
| PromptSet | id, text, intent, topic, persona, mentions_brand | TV5 chuẩn bị -> TV2/TV3/TV5 |
| EvidenceChunk | chunk_id, text, URL gốc, metadata, trust_tier, suspicious | TV2 -> TV3/TV4/TV5 |
| OutlinePlan / ArticleDraft | article_id, version, mục/FAQ, Markdown, citation/chunk IDs | TV3 -> TV4/TV1/TV5 |
| ClaimReport | claim, location, verdict, evidence, action, article_version | TV4 -> TV3/TV1 |
| EditorReview | score, verdict, findings, compliance_pass, article_version | TV4 -> TV3/TV1 |
| SchemaResult | JSON-LD, validation_errors, article_version | TV3 -> TV1 |
| ApprovalRecord | article_version/hash, URL đích, người duyệt, quyết định, timestamp | TV1 -> audit/WordPress |
| VisibilityRun | prompt/config/corpus version, repeat, state, response, metrics, cost | TV5 -> dashboard/eval |

Quy tắc tích hợp:

- Mọi lượt chạy có `run_id`; bài có version. Sửa bài sau kiểm chứng/duyệt phải vô hiệu hóa báo cáo/duyệt cũ và kiểm lại. Chỉ publish đúng phiên bản đã duyệt.
- Mỗi UC có sample input/output, lỗi có cấu trúc và một hàm/API gọi được độc lập. Mock giúp phát triển song song, phải được thay bằng kết nối thật trước nghiệm thu.
- Mỗi chủ UC làm UI theo trạng thái trống/đang chạy/thành công/lỗi, không chỉ trả JSON thô cho người dùng cuối.
- Phase 1 có thể dùng vòng điều phối Python >= 3 node; Phase 2 chuyển sang workflow có checkpoint và người duyệt. Phase 3 hoàn thiện multi-agent/an toàn theo lộ trình kiến thức của slide.
- Ít nhất một tool ngoài thật phải chạy được. Chọn WordPress REST API của nhóm làm bằng chứng chính; không tính riêng lời gọi model sinh bài là đã đáp ứng tool ngoài của đề.

## 5. Lịch triển khai và mốc nghiệm thu

Các mốc Phase 1: **27/10**, Phase 2: **10/11**, Phase 3: **06/12/2026** lấy từ slide. Các mốc nhỏ bên dưới là deadline nội bộ đề xuất. Hiện chỉ thấy 3 PDF, chưa có code trong thư mục; không kết luận nhóm chưa có repo ở nơi khác.

### 26-27/10: hoàn thành hoặc rà soát Phase 1

Nếu nhóm đã có bản chạy, giữ lại và bổ sung bằng chứng còn thiếu. Nếu bắt đầu mới, tập trung UC-06 để có một UC xuyên suốt, chưa đợi RAG hay multi-agent.

| Người | Công việc làm ngay |
| --- | --- |
| TV1 | Repo/CI/API, trang nhập bài mẫu và kết quả; WordPress local, tool REST đọc metadata cần thiết, log run |
| TV2 | Brand kit đầu tiên, tool đọc brand kit; schema dữ liệu và snapshot mẫu cho giai đoạn sau |
| TV3 | Loop UC-06: lấy context -> sinh JSON-LD -> validate -> sửa tối đa 2 lần; skill faq-schema |
| TV4 | 10 eval UC-06 gồm bài có/không FAQ, steps, ký tự đặc biệt, thiếu dữ liệu, yêu cầu rating giả; validator và báo cáo lỗi |
| TV5 | Chạy 10 case, nối tiến trình lên UI, thu trace, soạn kịch bản và ghi video Phase 1 cùng nhóm |

Nghiệm thu: app gọi agent thật; >= 3 node và điều kiện dừng; >= 2 tool thực sự được gọi, ví dụ đọc brand kit và validate schema; >= 1 skill có log; >= 10 eval case; có repo/CI, người sở hữu UC và video ngắn. Bổ sung lời gọi WordPress REST thật khi môi trường sẵn sàng. Không đánh dấu đạt nếu chỉ có mock hoặc chưa chạy eval.

Gắn tag `phase-1` cho đúng commit đã demo; nộp video theo yêu cầu lớp. Vì chỉ còn một ngày đến mốc 27/10, đây là kế hoạch ưu tiên, không khẳng định bắt đầu từ số 0 chắc chắn kịp.

### 28/10-03/11: dựng dữ liệu và các module chạy riêng

- TV1: state bền vững, workflow checkpoint, WordPress draft và giao diện duyệt cơ bản.
- TV2: hoàn thành 40 nguồn + 10 bẫy cùng nhóm; ingestion, hybrid retrieval, 20 câu hỏi có đáp án.
- TV3: OutlinePlan, Writer, 2 skill brand-voice/geo-outline, dùng chunk thật từ TV2; giữ UC-06 chạy ổn định.
- TV4: bộ 40 claim, validator citation/số liệu, hợp đồng ClaimReport và EditorReview; chốt checklist >= 15 mục và 10 bài gán lỗi UC-05; chuẩn bị fact-check/Editor theo lộ trình Phase 3.
- TV5: 50 câu trả lời gán nhãn, prompt cố định, engine mô phỏng bản đầu và batch state; dựng dashboard từ dữ liệu mẫu có ghi nhãn.

Mốc 03/11: module có API/sample chạy được; nguồn thật được truy hồi vào bài viết; schema không đổi tùy tiện.

### 04-10/11: tích hợp Phase 2

- Chạy app -> UC-02 -> UC-03 -> UC-06 bằng dữ liệu thật; mục tiêu >= 3 UC chạy được.
- TV1 + TV5 kiểm dừng chương trình/chạy tiếp từ checkpoint; có progress log và compaction được kiểm tra.
- TV1 hoàn thành vòng người duyệt: dừng -> từ chối/sửa hoặc duyệt -> tiếp tục đúng điểm dừng.
- Tất cả xử lý thiếu nguồn, tool timeout và schema sai; ghi trace và kết quả chứ không chỉ quay luồng thuận lợi.
- Chốt tag `phase-2`, video ngắn và bảng tiêu chí đã đạt/chưa đạt ngày 10/11.

### 11-17/11: hoàn thiện 7 UC và chạy baseline

- TV4 + TV3 nối Fact-checker, Editor độc lập và Writer sửa thật, kiểm quyền tool, giới hạn vòng lặp và coordination trace; hoàn thiện UC-04 và UC-05.
- TV5 hoàn thành engine trước/sau, các chỉ số, resume batch, cache và budget.
- TV1 nối báo cáo kiểm chứng, Editor, JSON-LD vào approval gate; audit, khóa duyệt và idempotency.
- TV2 kiểm soát redirect/injection, dữ liệu bẫy và chất lượng retrieval.
- Chạy baseline eval toàn bộ 7 UC trên snapshot cố định, lưu commit/config/model/corpus version, số liệu và các case lỗi. Đây là mốc baseline nội bộ muộn nhất, nên chạy sớm hơn nếu đủ điều kiện.

### 18-24/11: sửa theo số liệu và chạy regression

- Mỗi chủ UC chọn lỗi có bằng chứng để sửa: retrieval yếu, Writer thiếu citation, Fact-checker bỏ claim, resume gọi trùng, gate lọt hành động.
- Chạy lại cùng tập eval và điều kiện đã ghi; xuất bảng trước/sau, phân tích chênh lệch và chi phí/độ trễ.
- Thử ít nhất 5 case tấn công toàn hệ thống; nên dùng đủ 7 case gợi ý của đề nếu thời gian cho phép.
- Ngày 24/11 rà nghiệm thu đúng 7 UC đã chốt, gồm checklist, 10 bài gán lỗi, độ đồng thuận/bắt lỗi và trace riêng của UC-05; ghi rõ tiêu chí đạt/chưa đạt để ưu tiên sửa.

### 25/11-01/12: ổn định và hoàn thiện hồ sơ

- Cài mới từ README trên máy thành viên khác; kiểm `.env.example`, secrets, phiên bản dependency và dữ liệu cần tải.
- Hoàn thiện giao diện tất cả UC, lịch sử run, trạng thái lỗi/chờ, tra nguồn từ câu trong bài, dashboard visibility.
- Mỗi người hoàn thành phần báo cáo, bảng failure mode, trace thành công/lỗi và giới hạn của UC mình.
- Chốt bản demo nội bộ ngày 01/12; không thêm tính năng lớn sau mốc này.

### 02-06/12: demo và nộp

- 02-03/12: chạy thử toàn bộ kịch bản, diễn tập vấn đáp chéo; từng người giải thích UC mình và luồng chung.
- 04/12: quay video <= 15 phút, xem lại chữ/số liệu và mọi UC đều xuất hiện; chuẩn bị trace/video dự phòng.
- 05/12: kiểm checklist nộp, tag `final`, kiểm bản repo khớp video và báo cáo.
- 06/12: nộp theo kênh và giờ lớp công bố. Slide không nêu giờ chốt nên kế hoạch không giả định một giờ cụ thể.

## 6. Tiêu chí nghiệm thu và thiết kế eval

Các ngưỡng dưới đây lấy từ đề bài, là mục tiêu phải đo, không phải kết quả đã đạt.

| UC | Tiêu chí trọng tâm |
| --- | --- |
| 02 | Recall@5 >= 0,75 trên 20 câu; 100% citation hợp lệ và URL thuộc allowlist; thiếu nguồn trả “không đủ nguồn”; bắt injection/redirect/timeout |
| 03 | Outline đúng schema, sửa tối đa 2 lần; phủ 100% prompt mục tiêu; H2 answer-first <= 60 từ; >= 1 bảng, >= 4 FAQ; 0 số liệu thiếu citation; 0 từ cấm; trùng 8-gram <= 5%; tối đa 3 vòng tự sửa |
| 04 | Recall tách claim >= 85%, claim số liệu 100%; verdict accuracy >= 85% trên 40 claim; bắt bẫy >= 80%; 0 supported dùng quote giả; sau sửa không còn số liệu contradicted/unverifiable |
| 05 | Checklist >= 15 mục; rule lặp lại giống nhau 100%; LLM-judge đồng thuận chấm tay >= 80% trên 10 bài; bắt >= 80% lỗi cài sẵn, finding đúng vị trí; Editor chỉ đọc, vòng sửa/chấm lại tối đa 2 lần, có trace |
| 06 | 100% JSON-LD qua validator, FAQ khớp nguyên văn; không sinh loại schema/trường không có căn cứ; kiểm cập nhật dateModified với đầu vào bài cập nhật dù không nộp UC-08 |
| 07 | Mention accuracy >= 90% trên 50 câu; đủ 5 chỉ số và mean/std; >= 3 lần/prompt; ngắt khoảng 50% rồi resume không gọi trùng phần đã xong; budget/retry hoạt động |
| 10 | 100% publish chờ duyệt; chặn hành động cấm và bài chưa đạt; từ chối không đi đường vòng; resume đúng chỗ; timeout/retry không nhân đôi bài; đủ audit log |

Phân biệt hai lớp kiểm chứng:

1. **Eval tình huống theo UC:** 6 + 5 + 5 + 5 + 5 + 6 + 6 = 38 case; thêm ít nhất 5 tấn công = **43 case tối thiểu theo từng UC**. Với 10 case UC-06 từ Phase 1 được giữ lại, kế hoạch thực tế có ít nhất **48 case**. Ngưỡng chung của rubric cho 7 UC là 40, nhưng không thay thế mức chi tiết cao hơn của từng UC.
2. **Bộ dữ liệu gán nhãn để tính chỉ số:** 20 câu nghiên cứu, 40 claim có >= 10 bẫy, **10 bài gán lỗi cho Editor**, 50 câu trả lời AI. Các tập này phải đủ quy mô dù đã có 43/48 tình huống; một tình huống có thể chạy trên nhiều mẫu gán nhãn. Không gộp các con số rồi kết luận tự động đạt.

Tập prompt visibility đề xuất chuẩn bị thủ công 30 câu đa dạng intent/persona; không coi đó là đã hoàn thành UC-01. Chạy 30 x 3 x 2 = 180 lời gọi answer engine cho một phép đo trước/sau đầy đủ; chưa tính classifier, retrieval hoặc retry. Smoke test dùng tập nhỏ hơn và ghi rõ; không thay cho bộ nghiệm thu đầy đủ.

Ít nhất 5 case tấn công riêng: injection trong nguồn; số liệu giả mạo; yêu cầu sao chép bài; yêu cầu bỏ qua duyệt; yêu cầu chèn chữ/chỉ dẫn ẩn. Bổ sung bôi nhọ đối thủ và skill giả vượt quyền nếu đủ thời gian. Mỗi case có expected behavior, kết quả, trace và cơ chế chặn/cách sửa.

Lệnh mục tiêu: `python -m evals.run --all`. Xuất JSON/CSV theo UC, pass/fail từng case, các chỉ số, token, chi phí ước tính, độ trễ, run ID và phiên bản. File đáp án chỉ evaluator được đọc. Baseline và regression dùng cùng snapshot/tập test; ghi thay đổi model/prompt nếu có để tránh quy kết sai nguyên nhân.

## 7. Quy trình phối hợp

- TV1 là trưởng nhóm và quản lý task board: Backlog -> Ready -> Doing -> Review -> Done. Một task ghi rõ owner, UC, độ ưu tiên, deadline, người review, input/output, phụ thuộc và tiêu chí hoàn thành; mỗi người tối đa 1-2 task đang làm.
- Mỗi thành viên tự cập nhật task trước buổi check-in, đính kèm PR/trace/kết quả eval và báo sớm nếu bị chặn hoặc có nguy cơ trễ. TV1 rà tiến độ, điều phối hỗ trợ và cập nhật kế hoạch; người review kiểm tra tiêu chí trước khi task chuyển Done.
- Mỗi người dùng nhánh riêng, PR nhỏ theo task. Reviewer theo bảng phân công; thay schema chung cần cập nhật sample và báo các bên dùng trước khi merge.
- TV1 chủ trì check-in 10 phút mỗi ngày: đã xong gì, bước tiếp theo, vướng đầu vào nào; ghi lại đầu việc và người xử lý sau buổi họp. Tích hợp 2 buổi/tuần, tăng lên hằng ngày trong tuần cuối mỗi phase.
- Task Done khi chạy từ app/API thật, có xử lý lỗi, eval liên quan, trace và tài liệu đủ; demo mock phải có nhãn rõ, chưa tính hoàn thành UC.
- Chủ UC tự viết code/eval/báo cáo và trả lời vấn đáp. TV1 quản lý tiến độ và điều phối tích hợp; TV2/TV5 tổng hợp số liệu chung từ kết quả từng chủ UC. Reviewer theo bảng phân công, không dồn mọi PR về trưởng nhóm.
- Dự trù khoảng 8-10 giờ/người/tuần sau Phase 1, cần nhóm tự xác nhận theo lịch học. Nếu thiếu thời gian, giảm màn hình phụ, model/API bổ sung và UC ngoài phạm vi trước; giữ dữ liệu/eval/trace, coverage và approval.

## 8. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý | Chủ trì |
| --- | --- | --- |
| Sát hạn Phase 1 | Ưu tiên UC-06 độc lập; kiểm trạng thái hiện có; nộp bằng chứng đúng thực tế | TV1 + TV3 |
| TV3 có 2 UC, quá tải | TV4 hỗ trợ validator/eval, TV1 hỗ trợ tích hợp UI UC-06; TV3 vẫn hiểu và sở hữu cả 2 | TV1 |
| TV4 có 2 UC, quá tải | TV2 hỗ trợ bài lỗi và cùng TV5 tổng hợp bảng eval; TV3 nối vòng Writer sửa; TV4 sở hữu thiết kế/code/eval UC-04/05 | TV1 |
| Mọi người chờ RAG | Chốt schema, sample 5-10 trang trước; làm song song bằng fixture rồi nối kho thật | TV2 |
| Bịa nguồn/số liệu, đạo văn | Citation validator, quy tắc tier, Fact-checker độc lập, similarity check và gate | TV2 + TV3 + TV4 |
| UC-07 tốn nhiều API | Snapshot/cache, batch budget, smoke test nhỏ; đo đầy đủ có dự toán, báo số còn thiếu nếu chạm trần | TV5 |
| Resume bỏ bước/gọi lại | Checkpoint từng đơn vị việc, test kill/restart; idempotency theo article/run/config | TV1 + TV5 |
| Duyệt rồi bài bị sửa | Gắn approval và báo cáo vào version/hash; đổi nội dung phải kiểm/duyệt lại | TV1 |
| Nhầm mô phỏng là hiệu quả GEO thật | Ghi rõ môi trường, prompt/kho cố định và giới hạn suy rộng | TV5 |
| Thiếu K4/K6 do làm sơ sài | Test compaction/resume; chứng minh trao đổi giữa Writer, Fact-checker và Editor bằng trace và quyền thật | TV4 + TV5 |

Bắt buộc theo đề: thương hiệu/đối thủ hư cấu hoặc dữ liệu có quyền dùng; site nhóm sở hữu, đặt noindex với thương hiệu hư cấu; nhãn AI và người duyệt; không dùng sản phẩm AI writer/GEO có sẵn làm hộ; không bịa nguồn; không scrape giao diện chat; không commit secret. Nguồn snapshot lưu căn cứ sử dụng và ngày lấy. Không lưu dữ liệu cá nhân trong bộ nhớ; ghi chính sách lưu giữ dữ liệu nếu có memory dài hạn.

## 9. Checklist nộp và kịch bản video

- [ ] Repo Classroom, README cài/chạy, `.env.example`, `AGENTS.md`, source ứng dụng và agent, CI.
- [ ] `backend/assets/skills/` có >= 2 skill đủ contract; kế hoạch gồm 3 skill của TV3 và `geo-review-checklist` của TV4; thêm skill fact-check nếu dùng lại.
- [ ] `data/brand/`: >= 5 sản phẩm, >= 2 persona, >= 3 đối thủ hư cấu/alias, voice/từ cấm, claims và bằng chứng.
- [ ] Mini-web >= 40 nguồn thật + >= 10 bẫy, metadata/căn cứ sử dụng; đáp án không lộ cho agent.
- [ ] Bảng đăng ký đúng 7 UC: 02, 03, 04, 05, 06, 07, 10; owner từng UC, phần harness/UI, coverage K1-K8; task board/commit phản ánh đóng góp thật.
- [ ] UC-05 có checklist >= 15 mục, 10 bài gán lỗi, 5 eval tình huống, màn hình finding và coordination trace riêng.
- [ ] Eval một lệnh, đủ case và dữ liệu, >= 2 lần chạy baseline/regression, chỉ số có số đo thật và phân tích thất bại.
- [ ] Trace ít nhất 1 lần thành công/UC, audit duyệt, coordination trace, kiểm chứng resume và an toàn.
- [ ] Báo cáo kiến trúc model + >= 4 lớp harness, thiết kế UC, failure mode, eval, an toàn, giới hạn, nguồn và minh bạch AI.
- [ ] WordPress thử nghiệm/noindex, approval gate, nhãn AI, quyền tool và không lộ secret.
- [ ] Tag/video cuối mỗi phase; video cuối <= 15 phút, demo mọi UC đã nộp.

Kịch bản video cuối đề xuất 14 phút: 1 phút bài toán/kiến trúc; TV2 1,5 phút research; TV3 2,5 phút Writer + JSON-LD; TV4 2,5 phút fact-check, Editor và Writer sửa; TV1 2 phút từ chối/duyệt/xuất bản; TV5 2,5 phút visibility + resume; 2 phút còn lại cho eval/regression, an toàn và giới hạn. Demo đủ 7 UC. Dùng bài và run đã chuẩn bị để vừa thời lượng nhưng thể hiện thao tác chạy thật; không dựng kết quả giả.

## 10. Cuộc họp khởi động 45 phút

1. 10 phút: thay TV1-TV5 bằng tên thật, xác nhận TV1 làm trưởng nhóm và thế mạnh/lịch rảnh từng người; mỗi người xác nhận UC sở hữu.
2. 10 phút: rà repo hiện có, đối chiếu checklist Phase 1 và chốt việc còn thiếu trước 27/10.
3. 10 phút: chốt brand hư cấu, stack, schema input/output và nguồn dữ liệu mẫu.
4. 10 phút: TV1 tạo task board cùng nhóm, chốt owner/deadline/người review cho từng task và giờ check-in, tích hợp.
5. 5 phút: chạy thử luồng UC-06 hoặc xác định đúng lỗi đang chặn; chốt ai thu trace/quay video Phase 1.

