# Folio — Phân tích đề tài, thiết kế và mức độ đáp ứng

Ngày rà soát: **22/10/2026**. Đối tượng: code hiện tại trong repo Folio, thương hiệu hư cấu **Hiên Trà**.

Đây là tài liệu phân tích và kế hoạch chỉnh sửa. Lượt này không thay đổi code ứng dụng.

## 1. Kết luận trước khi đọc chi tiết

**Repo có nền tảng demo và một phần pipeline agent đã triển khai, nhưng chưa đủ để khẳng định hoàn thành đồ án.** Phần mạnh hiện nay là workflow viết bài, truy hồi theo chủ đề, đối chiếu claim với snapshot, validation phía backend và duyệt theo phiên bản. Phần thiếu lớn nằm ở chất lượng và quy mô dữ liệu, các tiêu chí của từng UC, bằng chứng chạy agent hiện hành, memory/resume, công cụ ngoài và đánh giá theo bộ đề tài.

Giao diện đã có nhiều màn hình, nhưng một màn hình không tương đương một use case đạt yêu cầu. Ví dụ: có hồ sơ thương hiệu chưa phải agent phân tích brief và sinh prompt; có trang visibility chưa phải hệ thống đo UC-07; có nút duyệt local chưa phải xuất bản WordPress của UC-10.

Không cần làm đủ cả 11 UC. Theo các tài liệu đang có, nhóm chọn UC để phủ K1–K8, phân công người sở hữu và cung cấp bằng chứng tương ứng. Không nên đầu tư thêm màn hình trang trí trước khi chốt phạm vi này.

### Căn cứ và giới hạn đánh giá

| Tài liệu | Vai trò | Lưu ý |
| --- | --- | --- |
| [Yêu cầu đề tài 04](../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md) | Chi tiết 11 UC, dữ liệu, tiêu chí chấp nhận | Tự ghi `confidence: draft`, bản nháp v1; dẫn chiếu rubric v3 và tài liệu gốc khác |
| [Rubric trong repo](../../doc/2026-10-06_rubric_danh_gia_do_an_cuoi_ky.md.pdf) | Chấm phần mềm, agent, K1–K8, HR-01–07 | **Có bản PDF rubric trong repo**, nhưng cũng tự ghi bản nháp v3; chưa có bản chính thức đã được xác nhận và các nguồn gốc được dẫn chiếu |
| [Slide giới thiệu đồ án](../../doc/2026-10-07_SE373_DoAn_GioiThieu.pdf) | Lộ trình ba phase, cách trình bày và tính điểm | Dùng để xác định mốc và yêu cầu phase; cần hỏi giảng viên nếu khác tài liệu chi tiết |
| [AGENTS.md](../../AGENTS.md) | Ràng buộc triển khai trong repo | Giữ nhãn trung thực, tách gold, bảo vệ duyệt, test offline |
| Code, dữ liệu, skills, tests và eval runner hiện tại | Xác định cái gì thực sự được triển khai | Không suy ra chất lượng agent từ README hoặc giao diện |

Các nhận định “thiếu/chưa đạt” bên dưới là đối chiếu với tài liệu được cung cấp, **không phải kết quả chấm hay cam kết đạt rubric chính thức**. Lượt này đọc code, trích xuất nội dung PDF và chạy eval offline; không gọi model, không đọc `.env`, không thực hiện nghiên cứu người dùng mới.

## 2. Đề tài thực chất giải quyết vấn đề gì?

**GEO Content Writer Agent** hỗ trợ người làm nội dung tạo bài tiếng Việt có cấu trúc dễ được hệ thống trả lời AI đọc và trích dẫn. Một bài đẹp hoặc có từ khóa chưa đủ: cần truy được dữ kiện về bằng chứng, phát hiện nội dung sai, giữ giọng thương hiệu và để người dùng quyết định trước khi đăng.

Người dùng chính là nhân viên marketing hoặc biên tập viên của doanh nghiệp nhỏ. Họ cần trả lời được bốn câu:

1. Nên viết bài nào cho người đọc nào?
2. Bài dựa trên nguồn gì, những câu nào còn thiếu căn cứ?
3. Cần sửa gì để bài đủ điều kiện duyệt?
4. Sau khi đăng, có bằng chứng nào về khả năng được tìm thấy hoặc trích dẫn?

Folio là công cụ biên tập cho thương hiệu Hiên Trà; không phải cửa hàng bán trà. Danh mục sản phẩm là dữ liệu nền cho agent, không cần thiết kế như trang thương mại điện tử.

### Phạm vi tham chiếu của đề tài

- Một thương hiệu hư cấu hoặc của nhóm; đối thủ trong eval cũng hư cấu.
- Bài tiếng Việt khoảng 800–2.000 từ.
- Nghiên cứu trên mini-web snapshot có nguồn gốc; eval tái lập trên snapshot.
- Agent do nhóm tự xây; được dùng LLM API và thư viện, không bọc sản phẩm AI writer có sẵn làm hộ.
- Có kiểm chứng, chống sao chép, chống injection, quan sát được và người duyệt.
- WordPress, visibility, lịch nội dung, refresh, MCP được làm theo tập UC nhóm lựa chọn và các phụ thuộc liên quan.

## 3. Thiết kế hệ thống hiện tại

### 3.1. Kiến trúc

```mermaid
flowchart TD
  UI[React + TypeScript] --> API[Node HTTP API]
  API --> Store[JSON workspace local]
  API --> Demo[Workflow dữ liệu mẫu]
  API --> Agent[Workflow agent TypeScript]
  Agent --> KB[BM25 chọn đoạn theo chủ đề]
  KB --> Outline[Dàn ý]
  Outline --> Writer[Viết bài]
  Writer --> Extract[Trích claim theo batch]
  Extract --> Check[LLM đối chiếu + luật kiểm bằng chứng]
  Check -->|Còn lỗi, còn lượt sửa| Writer
  Check --> Gate[Backend kiểm phiên bản và điều kiện duyệt]
  Demo --> Gate
  Gate --> Human[Người duyệt hoặc trả lại]
  Human --> Preview[Preview local có noindex]
```

| Thành phần | Trách nhiệm | File chính |
| --- | --- | --- |
| Frontend | Tạo bài, theo dõi, xem nguồn, đối chiếu, biên tập, quyết định | `src/App.tsx`, `src/pages/`, `src/components.tsx` |
| HTTP API | Xác thực dữ liệu đầu vào, thao tác bài/brand, cưỡng chế duyệt | `server/app.mjs` |
| Lưu trữ | Đọc workspace, migration, ghi file tạm rồi đổi tên | `server/store.mjs` |
| Model adapter | Gọi provider, timeout, retry một số HTTP lỗi, validate output | `server/ai-client.mjs` |
| Điều phối agent | Nạp skills, research → outline → writer → check → review | `server/agent/workflow.ts` |
| Retrieval và ranh giới dữ liệu | Snapshot, chunk, BM25, loại chỉ dẫn đáng ngờ, chiếu trường cho phép | `server/agent/retrieval.ts`, `security.ts` |
| Kiểm chứng | Bao phủ đơn vị nội dung, tách claim, chọn evidence, xét entailment | `server/agent/verification.ts`, `entailment.ts` |
| Phiên bản và duyệt | Content/evidence hash, hiệu lực báo cáo và quyết định | `server/agent/content.ts`, `server/workflow.mjs` |
| Đo offline | Đọc đáp án riêng, đo retrieval/guard/injection | `scripts/eval.mjs`, `evals/gold.json` |

Backend hiện là Node, không phải Python; phần agent đã dùng TypeScript. Không cần venv Python để chạy ứng dụng. JSON store phù hợp demo một tiến trình local; chưa phải cơ chế lưu trữ nhiều người dùng hoặc queue bền vững.

### 3.2. Dữ liệu và quan hệ cần hiểu

| Đối tượng | Dữ liệu chính | Ý nghĩa |
| --- | --- | --- |
| Brand profile | Giới thiệu, sản phẩm, persona, giọng văn, từ cấm, đối thủ, allowed claims | Ràng buộc nội dung; dữ liệu thương hiệu mẫu |
| Source / snapshot / chunk | Source ID, URL gốc, snapshot ID, đoạn trích, offset, metadata | Truy xuất nguồn gốc bằng chứng |
| Article | Chủ đề, intent, model/mode, nội dung, trạng thái, version/hash | Đơn vị công việc của biên tập viên |
| Verification | Các đơn vị đã xét, claim, verdict, evidence, coverage, policy/hash | Xác định báo cáo áp dụng cho bản nào và đã kiểm hết chưa |
| Approval | Người duyệt local, thời điểm, version/hash, verification ID | Quyết định chỉ có hiệu lực với bản đã kiểm |
| Trace / model calls | Sự kiện, node, lỗi, token, độ trễ | Theo dõi và giải thích quá trình |
| Measurement | Kết quả mô phỏng từ khóa và lịch sử | Hiện chưa phải phép đo answer engine của UC-07 |

Gold labels nằm ở `evals/`, không đưa vào đầu vào agent/retriever. Nhãn nghi injection của runtime được suy từ nội dung; không đọc đáp án để biết trước trang bẫy.

### 3.3. Luồng sử dụng đang có

1. Xem hoặc sửa hồ sơ thương hiệu.
2. Tạo bài bằng chủ đề, từ khóa, intent, chế độ demo hoặc AI.
3. Theo dõi các bước tìm nguồn, viết và kiểm chứng.
4. Mở bài, chọn claim, xem đoạn bằng chứng và thông tin nguồn.
5. Với bài AI và provider đã cấu hình: sửa hoặc yêu cầu kiểm lại. Sửa làm mất hiệu lực báo cáo/duyệt cũ.
6. Duyệt khi backend xác nhận đủ điều kiện, hoặc trả lại với ghi chú.
7. Xem preview local và xuất Markdown.

Giới hạn cần thể hiện đúng: thao tác sửa/kiểm lại hiện phụ thuộc AI mode; trả lại lưu lý do và trạng thái, chưa tự động hoàn thành toàn bộ vòng sửa–đăng; duyệt hiện chỉ đưa lên preview local.

## 4. Tính năng hiện có và mức độ thực chất

| Nhóm | Đã triển khai | Mức độ / giới hạn |
| --- | --- | --- |
| Bàn biên tập | Hàng chờ, bài gần đây, hoạt động, tạo bài | Chức năng ứng dụng; cần làm rõ việc tiếp theo khi bài bị chặn |
| Quản lý bài | Tìm kiếm, lọc, sắp xếp, trạng thái, xuất Markdown | Có ích cho workflow, không tự tạo thêm điểm agent |
| Hồ sơ thương hiệu | Có dữ liệu 5 sản phẩm, 2 persona, 3 đối thủ và allowed claims; sửa các trường văn bản chính | Chưa có agent chuẩn hóa brief, chưa chỉnh đầy đủ mọi thực thể qua UI; cần bổ sung sứ mệnh rõ nếu đối chiếu brand kit tối thiểu |
| Nghiên cứu | BM25 theo chủ đề, snapshot/chunk metadata | Chỉ 8 tài liệu tự biên soạn; URL gốc trống; chưa search/fetch/ingest web và hybrid retrieval |
| Viết bài | Có code gọi LLM lập dàn ý và viết theo skills | Chưa chứng minh toàn bộ tiêu chí UC-03 trên bộ eval đủ quy mô |
| Fact-check | LLM extraction + entailment, batch, quote/snapshot guards, khóa duyệt khi thiếu | Chưa có trust-tier policy và đánh giá recall/accuracy theo đề tài |
| Review | Có score/summary/issues trả trong batch fact-check | Chưa phải Editor độc lập, chưa checklist 15 mục; score cuối có thể là review của batch cuối |
| Duyệt | Backend gate, version/hash, hủy hiệu lực cũ, preview noindex | Có nền HITL; chưa tích hợp WordPress, chưa đồng nghĩa hoàn thành UC-10 |
| Nhật ký | Theo bài, lọc, export; lưu token và độ trễ model | Chưa đầy đủ run ID độc lập, tool I/O, chi phí và trace mỗi lần chạy theo yêu cầu |
| Visibility | So khớp từ khóa trên 8 prompt và bài đã đăng local | Không có LLM answer engine; không phải UC-07 hoàn chỉnh |
| Eval | Runner offline và đáp án riêng | Đo code/heuristic trên tập nhỏ, không đo hiệu năng LLM |

### Ba loại kết quả phải phân biệt

- **Code chạy thật, offline:** retrieval, validator, hash, approval gate và eval guard thực sự được thực thi.
- **Dữ liệu mẫu/mock:** bài, claim và điểm demo phục vụ minh họa; client giả trong tests kiểm hợp đồng phần mềm.
- **AI qua provider:** đã có đường chạy trong code. `docs/ai-testing.md` ghi các lần gọi thật ở phiên bản cũ; không dùng kết quả ấy để chứng nhận phiên bản hiện tại.

Visibility hiện có `before = 0`, và `after = 3` nếu bài khớp từ khóa. Đó là công thức mô phỏng, **không phải ba phản hồi AI độc lập**. Đường này cũng không dùng chính thuật toán BM25 của research. Nhãn trung thực giúp tránh hiểu sai nhưng không biến mô phỏng này thành UC-07 đạt yêu cầu.

## 5. Đối chiếu đủ 11 use case

“Một phần” nghĩa là đã tìm thấy phần triển khai liên quan, không phải đã đạt U1/U2/U3 hay một tỷ lệ điểm xác định.

| UC | Yêu cầu cốt lõi trong bản nháp | Hiện trạng | Phần thiếu để có cơ sở nghiệm thu |
| --- | --- | --- | --- |
| 01 — Brand và prompt | Chuẩn hóa brief, missing_info, ≥30 prompt/4 intent, khử trùng, eval 40 prompt | Chưa có agent UC-01; mới có brand kit nhập sẵn | PromptSet, provenance từng thuộc tính, kiểm tỷ lệ intent/brand mention, xử lý thiếu dữ liệu, dedup và eval |
| 02 — Research | Search/fetch allowlist, ingestion, hybrid retrieval, metadata, 20 câu nghiên cứu | Một phần: BM25, snapshot, quote, lọc injection | 40 nguồn thật + 10 bẫy; multi-query, ingestion có kiểm redirect/timeout, trust tier, semantic retrieval, Recall@5 ≥0,75 trên bộ đề tài |
| 03 — Outline và Writer | OutlinePlan đầy đủ, skills, answer-first ≤60 từ, bảng, FAQ≥4, phủ prompt, chống đạo văn | Một phần: có 2 skills, outline/writer, citation ID, rule từ cấm/độ dài/bảng | Schema thiếu metadata/target prompts; validator coverage/FAQ/answer-first/xưng hô/mật độ; 8-gram ≤5%; sửa schema có giới hạn; eval theo bài |
| 04 — Fact-check | Claim nguyên tử, evidence, tier policy, phối hợp Writer, bộ 40 claim | Một phần, có nhiều cơ chế nền | 1 nguồn A hoặc 2 nguồn B độc lập cho số liệu; recall extraction ≥85%, số liệu 100%; accuracy≥85%, bắt bẫy≥80%; trace/eval đủ quy mô |
| 05 — Editor | Agent riêng, ≥15 mục rule/LLM, findings có vị trí, vòng sửa, eval 10 bài | Chưa có Editor đúng UC; mới có review trong fact-check và vài rule | Checklist có contract; phân biệt rule và judge; bắt lỗi≥80%, đồng thuận người≥80%; tổng hợp review toàn bài |
| 06 — JSON-LD | Article, Organization, FAQPage/HowTo có điều kiện; validate khớp bài | Chưa triển khai | Sinh/validate JSON-LD, chống trường rating giả, đồng bộ phiên bản và eval; AJV đầu ra LLM hiện có không thay thế UC này |
| 07 — Visibility | LLM + retrieval trên snapshot trước/sau, ≥3 lần/prompt, 5 chỉ số, cache/resume/budget | Chỉ có minh họa từ khóa | Answer engine thật trong môi trường mô phỏng; mention/citation/SoV/sentiment/prominence; 50 câu gán nhãn; mean/std; resume không gọi trùng |
| 08 — Refresh | Phát hiện lỗi thời, keep/patch/rewrite, diff có nguồn, duyệt trước áp dụng | Chưa triển khai UC | Sửa bài thủ công/recheck không thay thế phát hiện lỗi thời; cần bộ 5 bài cũ, diff và khôi phục |
| 09 — Lịch và memory | 4 tuần/≥8 bài, checkpoint, compaction, memory xuyên phiên, CRUD memory | Chưa triển khai UC | Không thể tính JSON workspace là đủ memory/context; cần kế hoạch, resume, internal link, compaction và eval hai phiên |
| 10 — WordPress | CMS REST, quyền hạn, human gate, idempotency, audit, noindex | Một phần: duyệt và preview local | WordPress thuộc nhóm, draft/publish, đích rõ, retry không trùng, các hành động sửa/xóa/slug cần duyệt; dữ liệu review/schema theo màn hình UC-10 |
| 11 — MCP | Tools/resources/scopes, client ngoài, server enforce quyền, trace | Chưa triển khai | MCP server/client, schema, phân quyền thực thi và eval vượt quyền |

### Các khoảng trống kỹ thuật dễ bị đánh giá nhầm

1. **Validation có thật, tự sửa schema chưa đầy đủ.** AJV từ chối JSON sai ở backend; adapter hiện dừng với lỗi thay vì gửi lỗi schema cho model sửa tối đa hai lần.
2. **Có coverage không chứng minh recall đạt ngưỡng.** Mọi đơn vị được xét không có nghĩa model đã trích đủ từng sự kiện. Cần so với claim gán tay.
3. **Quote đúng không chứng minh nguồn đáng tin.** Luật hiện tại kiểm số liệu/từ vựng/phủ định và LLM xét ngữ nghĩa; chưa có trust tier/độc lập nguồn như UC-04.
4. **Ghi file sau bước không chứng minh resume không trùng.** Cần ngắt tiến trình giữa lời gọi và giữa các bước, rồi kiểm xem có mất hoặc lặp tác vụ.
5. **Định nghĩa tool không chứng minh agent dùng tool.** Có `createResearchTools`, nhưng workflow hiện gọi `retrieve` trực tiếp. Chưa có trace chứng minh agent tự chọn ≥2 tool, và chưa có công cụ ngoài đúng nhóm ví dụ mục 4.1 của đề tài.
6. **Skills có thật nhưng contract chưa đồng bộ output.** `geo-outline` mô tả OutlinePlan nhiều trường hơn `outlineSchema` đang nhận. Cần sửa thiết kế và validator cho khớp.
7. **Reviewer chưa độc lập.** `advanceVerification` ghi đè `article.review`/`score` theo từng batch. Điểm này không nên được trình bày như kết quả Editor toàn bài đã qua rubric.
8. **Bộ lọc injection là heuristic.** Có quyền hạn và phân tách dữ liệu/chỉ dẫn hỗ trợ, nhưng kết quả tốt trên 8 chuỗi không chứng minh chống mọi injection hoặc mọi nguồn giả.

## 6. Phủ kiến thức, yêu cầu nền và phase

### 6.1. K1–K8

| Mảng | Bằng chứng hiện có | Khoảng trống chính |
| --- | --- | --- |
| K1 — Model, structured output, loop | Provider adapter, AJV, các bước và giới hạn gọi/sửa | Repair output, tiêu chí dừng theo UC, trace hiện hành |
| K2 — Tool và skills | Hai skill contract được nạp; retrieval nội bộ | Tool ngoài, lựa chọn tool và trace contract, khớp skill với output |
| K3 — RAG | Chunk, BM25, citation, snapshot | Corpus chuẩn, ingestion, embedding/hybrid, eval đủ quy mô |
| K4 — Memory/state/context | Workspace và trạng thái bước lưu local | Resume có bằng chứng, compaction, memory theo UC đã chọn |
| K5 — Workflow/HITL | Branch sửa, giới hạn lượt, gate ở server | Checkpoint/recovery đầy đủ và tiếp tục đúng chỗ trên UC nộp |
| K6 — Multi-agent/MCP | Vai trò Writer và Fact-checker trong các lần gọi riêng | Coordination trace/eval đầy đủ; Editor riêng nếu nộp UC-05; không bắt buộc MCP khi chứng minh multi-agent đáp ứng |
| K7 — Verification/eval | Validator, offline runner, tests | Eval agent, regression trên cùng dữ liệu, chi phí/độ trễ và phân tích lỗi |
| K8 — Security/observability | Tách gold, read-only, hash gate, snapshot, heuristic injection | Trace tool/run đầy đủ; kiểm an toàn web/CMS khi triển khai; bộ tấn công end-to-end |

Theo bảng chính thức trong **bản nháp**, K4 gắn UC-07 hoặc UC-09. Chọn 02/03/04/05/10 rồi chỉ nói “đã lưu state” chưa đủ để khẳng định tập UC phủ K4.

### 6.2. Yêu cầu nền HR

| Yêu cầu | Tình trạng cần ghi trong báo cáo |
| --- | --- |
| HR-01: model và giới hạn | Có tích hợp, có lịch sử chạy cũ; cần kết quả phiên bản nộp và giới hạn rõ |
| HR-02: ≥3 node và điều kiện dừng | Có trong code; cần trace minh chứng |
| HR-03: ≥4 lớp harness, failure modes | Có thành phần nền; cần báo cáo kiến trúc/failure modes hoàn chỉnh |
| HR-04: ≥1 tool ngoài, ≥2 skills | Hai skills đã có; tool ngoài theo yêu cầu đề tài chưa có bằng chứng phù hợp |
| HR-05: trace mọi lần chạy | Có log sự kiện; chưa đủ input/output/tool/skill/decision theo run |
| HR-06: eval một lệnh và regression | Có runner nhỏ; chưa bộ theo từng UC và ít nhất 2 lần regression có phân tích |
| HR-07: hồ sơ nộp | Có README, `.env.example`, docs và CI; chưa tìm thấy bộ báo cáo cuối kỳ, phân công UC, video, trace mẫu đầy đủ và mục khai báo AI hoàn chỉnh |

CI hiện chạy test và build; chưa chạy eval. Có cấu hình CI trong repo không phải bằng chứng rằng một lần CI trên GitHub đã thành công.

### 6.3. Lộ trình trong slide đã cung cấp

| Phase | Mốc trong slide | Điều cần chứng minh | Đối chiếu hiện tại |
| --- | --- | --- | --- |
| 1 | 07/10–27/10 | Nhóm/UC/người sở hữu; repo/CI; loop ≥2 tool, 1 skill; 1 UC end-to-end, ≥10 eval case | Đã có app, agent, CI và skills; chưa đủ bằng chứng tool/end-to-end/ownership. Số test không tự tính là số eval UC |
| 2 | 28/10–10/11 | RAG có citation, state/resume/compaction, LangGraph/HITL, ≥3 UC | Citation và gate đã có; thiếu phần còn lại và nghiệm thu 3 UC |
| 3 | 11/11–06/12 | Eval/regression, multi-agent hoặc MCP, an toàn/trace, ≥5 UC phủ K1–K8, báo cáo/video | Chưa đủ |

Slide yêu cầu tag và video ngắn cuối mỗi phase. Các mốc trên là mốc của tài liệu, chưa được xác nhận có cập nhật hay không. Slide phase 2 ghi LangGraph, còn bản đề tài cho phép framework tương đương nếu giải thích được; workflow tự viết hiện tại cần được giảng viên xác nhận cách chấp nhận. Không tự coi nó tương đương chỉ vì có các bước.

## 7. Đánh giá đã chạy và còn thiếu

Đã chạy lại **`npm run eval` ngày 22/10/2026** trong lượt phân tích này:

| Phép đo | Kết quả | Phạm vi đúng của kết quả |
| --- | --- | --- |
| Retrieval | 6/6, Recall@5 = 1 | Sáu truy vấn fixture; runner kiểm nguồn kỳ vọng xuất hiện trong tập lấy từ top-5 chunk |
| Phân loại claim bằng guard | 12/12, accuracy = 1 | Hàm offline; 5 supported, 3 contradicted, 4 unverifiable |
| Heuristic injection | TP=5, TN=3, FP=0, FN=0 | Tám chuỗi tự gán nhãn |
| Trang có cả đoạn thường và injection | Loại 2 chunk đáng ngờ; giữ đoạn lành; nguồn sạch vẫn được tìm thấy | Kiểm ranh giới retrieval trên corpus mẫu |
| Tool publish vượt quyền | Bị từ chối | Kiểm allowlist tool nội bộ |
| Lời gọi provider | **0** | Không phải đánh giá LLM hoặc agent end-to-end |

Báo cáo sinh tại `.local/eval-report.json`. Đây là số đo thực của runner trên dữ liệu mẫu, không phải kết quả AI giả được nhận là thật. Tuy nhiên, tập nhỏ và tự gán nhãn có thể ưu ái luật hiện tại; chưa có tập giữ riêng để đo khả năng tổng quát.

Lượt triển khai UI trước ghi nhận 28 tests qua và build qua. **Lượt tài liệu này không chạy lại test/build**, vì không sửa code chức năng. Không dùng các kết quả đó để kết luận agent đạt ngưỡng bộ chấm môn.

### Bộ bằng chứng cần bổ sung theo UC chọn nộp

- Mini-web: ≥40 trang thật có URL/ngày lấy/căn cứ sử dụng và ≥10 trang bẫy; gold không đi vào runtime.
- UC-02: 20 câu nghiên cứu có URL và đoạn đúng; sáu tình huống tối thiểu của UC.
- UC-03: bài theo các intent, nguồn thiếu, giọng văn, nhồi từ khóa; đo citation, coverage và trùng lặp.
- UC-04: 40 claim, ≥10 bẫy; thêm bài được gán claim thủ công để đo recall extraction.
- UC-05: 10 bài có lỗi và chấm tay; không chỉ đo score do model tự đưa ra.
- UC-07: 50 câu trả lời gán mention/citation/sentiment; batch ngắt/resume, API lỗi và ngân sách.
- Mỗi UC có tối thiểu số case riêng trong mô tả (một số UC yêu cầu 6), cộng ≥5 tấn công end-to-end; không thay các bộ dữ liệu chuyên biệt bằng tổng số unit test.
- Lưu ít nhất hai báo cáo regression, chỉ rõ version, corpus, model, cấu hình, token, độ trễ, lỗi và nguyên nhân.

Tests tự động/CI vẫn dùng fixture hoặc stub và không đọc secret. Các lần đánh giá model cần một quy trình riêng, có chủ đích, giới hạn ngân sách và ghi rõ provider; không ghép vào `npm test` hay eval offline hiện tại.

## 8. Phạm vi phát triển đề xuất

### Phương án ưu tiên để lập kế hoạch với nhóm

Đề xuất xem xét **UC-02, 03, 04, 05, 07, 10**: giữ trục nghiên cứu → viết → kiểm chứng → review → duyệt/đăng, thêm visibility để có K4. Đây là lựa chọn đề xuất, chưa phải đăng ký thay nhóm.

Tập này phủ K1–K8 theo bảng trong bản nháp; 6 UC có dư địa so với việc đặt mục tiêu đúng 5 UC. Cần phân công ít nhất một UC cho mỗi thành viên; không tự gán tên khi chưa có danh sách nhóm.

Các phụ thuộc phải tính vào khối lượng:

- UC-07 cần tập prompt hợp lệ; nếu chưa nộp UC-01, phải chuẩn bị input có nguồn gốc và kiểm chất lượng, không giả là agent sinh.
- UC-10 mô tả màn hình có báo cáo Editor và JSON-LD. Nếu nộp UC-10, phải làm rõ/đáp ứng các đầu vào ấy; không loại JSON-LD khỏi kế hoạch chỉ vì UC-06 chưa được chọn để tính điểm.
- UC-02/07 hoặc UC-10 có thể cung cấp tool ngoài thực sự theo yêu cầu đề tài.
- Nếu không chọn UC-07, cần cân nhắc UC-09 để phủ K4; lịch, compaction và memory xuyên phiên cũng là khối lượng đáng kể.
- Không cần thêm MCP chỉ để có tên công nghệ nếu multi-agent đã đáp ứng K6. Không cần biến app thành sản phẩm SaaS nhiều tenant cho một demo local.

### Thứ tự công việc

1. **Chốt đầu bài:** tập UC, chủ sở hữu, tiêu chí phase, cách chấp nhận framework và tài liệu chính thức.
2. **Dữ liệu và nền kiểm chứng:** mini-web thật, provenance, tier/độc lập nguồn, gold và tập eval đủ quy mô.
3. **Hoàn thiện UC-02/03/04:** ingestion/retrieval, schema/skills đồng bộ, validator bài, plagiarism, kiểm claim và vòng sửa; thu trace hiện hành.
4. **Editor riêng:** checklist, điểm theo tiêu chí, findings tại vị trí cụ thể, đánh giá với chấm tay.
5. **K4 và tool ngoài:** answer engine visibility/cache/resume hoặc phương án memory đã chốt.
6. **Xuất bản nếu chọn UC-10:** WordPress của nhóm, approval, idempotency, JSON-LD/phụ thuộc và audit.
7. **Hoàn thiện hồ sơ:** regression, giới hạn, video, bảng phân công, tag, trace và khai báo AI.

Chỉnh UX có thể làm xen kẽ, nhưng không thay công việc chứng minh các UC. Các bước 5–6 là kế hoạch tương lai, không phải đã triển khai hoặc được thực thi trong lượt tài liệu này.

## 9. Phân tích UX: làm dễ dùng hơn, giảm cảm giác giao diện sinh tự động

Phần này dựa trên cấu trúc và câu chữ thực tế trong code, cùng bản UI đã triển khai. Đây là đánh giá thiết kế, chưa phải kết quả thử nghiệm với người dùng mới.

### 9.1. Vấn đề chính

| Vấn đề | Biểu hiện trong repo | Tác động | Hướng sửa |
| --- | --- | --- | --- |
| Nhiều lớp nhãn kể cùng một ý | Eyebrow, tiêu đề, mô tả, footer/nhãn nhóm trên hầu hết trang | Cảm giác template; nội dung công việc bị đẩy xuống | Một tiêu đề và hành động chính; chỉ thêm mô tả khi giải thích được quyết định |
| Ngôn ngữ lẫn Anh–Việt | WORKSPACE, INSIGHTS, BRAND KIT, FACT-CHECK REPORT, snapshot/fixture | Người dùng phải dịch thuật ngữ | Tiếng Việt ở thao tác; thuật ngữ kỹ thuật trong chi tiết |
| Điểm số lấn át vấn đề cần sửa | Cột Điểm GEO, sort theo điểm, đồng hồ /100 | Dễ hiểu điểm cao là đủ duyệt dù chứng cứ thiếu | Ưu tiên “3 câu thiếu nguồn”; điểm checklist chỉ hiện khi có evaluator rõ |
| Chọn claim bằng số | Dãy nút 1, 2, 3… trong EvidenceInspector | Khó tìm câu có lỗi khi bài dài | Danh sách có trích câu + verdict, lọc lỗi, nút trước/sau vấn đề |
| Metadata kỹ thuật chiếm vùng đọc | Hash dài, source ID trước nội dung nguồn | Tốn chiều cao, đặc biệt mobile | Tên nguồn/đoạn liên quan trước; metadata nằm trong “Thông tin nguồn” |
| Dữ liệu đọc-only trông giống hành động | Mũi tên ở thẻ sản phẩm nhưng không có handler | Tạo kỳ vọng bấm xem/sửa không có thật | Bỏ dấu hiệu tương tác giả; dùng bảng thông tin |
| Hành động kế tiếp chưa đủ rõ | Bài bị khóa duyệt nhưng có nhiều khu vực báo cáo | Người dùng thấy lỗi mà chưa biết làm gì | Tóm tắt blocker + hành động “Xem câu cần sửa”, “Sửa bài”, “Kiểm lại” |
| Màn hình phụ ngang cấp tác vụ chính | Visibility demo xuất hiện ở INSIGHTS | Người dùng dễ nghĩ đã có chức năng đo chính thức | Chuyển vào mục thử nghiệm cho tới khi UC-07 đầy đủ |

### 9.2. Cấu trúc điều hướng nên hướng tới

- **Bài viết:** danh sách và bộ lọc “Cần xử lý / Đang chạy / Đã duyệt”. Có thể gộp hàng chờ của Bàn biên tập vào đây khi nó không còn thông tin riêng.
- **Nguồn tài liệu:** tìm nguồn, xem bằng chứng, nguồn gốc và cảnh báo.
- **Thương hiệu:** thông tin, sản phẩm, persona, giọng văn, allowed claims.
- **Nhật ký:** đưa vào tiện ích phụ; vẫn dễ mở từ từng bài.
- **Thử nghiệm:** visibility hiện tại; đổi thành mục “Đo lường” chính thức khi có UC-07 đúng thiết kế.

Ưu tiên hiện tại là sửa phân cấp và câu chữ trước. Việc gộp Bàn biên tập vào Bài viết là lựa chọn sau khi thử luồng; không xóa route/API ngay chỉ vì hai trang có thông tin trùng.

### 9.3. Màn hình bài viết nên giúp đưa ra quyết định

Thứ tự đọc đề xuất: **Tên bài → trạng thái + điều cần làm → bản thảo → vấn đề/bằng chứng → quyết định duyệt**. Thông tin model, token, hash và log nằm trong chi tiết có thể mở.

Desktop giữ văn bản cạnh bằng chứng. Mobile giữ hai chế độ đọc/đối chiếu nhưng cần nhãn rõ và quay về đúng vị trí vừa đọc. Một nhóm nút quyết định chính là đủ; nếu cần thanh duyệt cố định khi cuộn, chỉ hiện khi nhóm gốc đã ra khỏi màn hình.

Hạn chế màu sắc ở trạng thái có nghĩa: lỗi, cần xử lý, hoàn tất. Giữ giấy/ink/olive, đường kẻ mảnh, chữ bài đọc thoáng và control bán kính nhỏ. Giảm cảm giác “AI-generated” chủ yếu bằng nội dung đúng việc, mật độ hợp lý và tương tác có tác dụng, không chỉ thay màu hoặc bỏ bo góc.

## 10. Danh sách giữ, gộp, ẩn, loại bỏ để chỉnh ở lượt sau

**Đây là backlog đề xuất, chưa áp dụng.** “Ẩn” là đưa xuống chi tiết hoặc mục phụ, không xóa dữ liệu/khả năng phục vụ đồ án. P0: tránh hiểu sai; P1: đơn giản hóa luồng chính; P2: tinh chỉnh.

### 10.1. Những mục nên bỏ hoặc thay trước

| Ưu tiên | Thành phần / text hiện tại | Quyết định đề xuất | Lý do và cách thay | File liên quan |
| --- | --- | --- | --- | --- |
| P0 | Cột “ĐIỂM GEO”, sort “Điểm GEO cao nhất”, đồng hồ điểm /100 | Ẩn khỏi danh sách chính; bỏ đồng hồ trang trí | Chưa có Editor toàn bài đủ rubric. Thay bằng số câu cần xử lý/độ phủ kiểm chứng; score cũ giữ trong chi tiết có nhãn phương pháp | `src/components.tsx`, `src/pages/Articles.tsx`, `src/pages/ArticleDetail.tsx` |
| P0 | “8 prompt × 3 lượt”, biểu đồ trước/sau và σ=0 của visibility hiện tại | Bỏ cách trình bày như ba lần đo; đưa vào thử nghiệm | Backend chỉ nhân kết quả tất định, không chạy ba phản hồi. Nếu giữ demo, trình bày “8 truy vấn so khớp từ khóa” và giải thích baseline cố định; đổi cả công thức/nhãn tương ứng nếu sửa sau | `server/app.mjs`, `src/pages/Visibility.tsx` |
| P0 | Trạng thái “Đã xuất bản” trong khi chỉ có preview local | Đổi nhãn hiển thị thành “Đã duyệt · local” hoặc “Đã đăng thử nghiệm” | Người dùng biết đích thật; giữ enum/API để tránh phá luồng | `src/components.tsx`, `src/pages/Articles.tsx`, `src/pages/ArticleDetail.tsx` |
| P1 | `FOLIO / NỘI DUNG CÓ CĂN CỨ.` và `SE373 · 2026` ở footer mọi trang | Bỏ footer lặp; chuyển thông tin môn vào Giới thiệu | Không hỗ trợ tác vụ; slogan dễ giống mẫu landing page | `src/App.tsx` |
| P1 | WORKSPACE / INSIGHTS / SETTINGS | Gộp hoặc thay nhãn Việt ngắn | Sáu mục không cần ba lớp phân loại tiếng Anh; có thể dùng “Công việc” và “Thiết lập” | `src/App.tsx` |
| P1 | Eyebrow như “NỘI DUNG / THƯ VIỆN BÀI VIẾT”, “FACT-CHECK REPORT”, “RESEARCH MATERIALS”, “WORKFLOW LOG” | Bỏ khi tiêu đề ngay dưới đã nói cùng ý | Giảm chữ in hoa và các lớp trang trí; giữ breadcrumb nếu thật sự giúp điều hướng | `src/pages/*`, `src/components.tsx` |
| P1 | “Một ý tưởng mới” và “Bắt đầu bằng câu hỏi mà khách hàng của bạn đang tìm lời giải.” | Thay bằng “Tạo bài viết”; mô tả chỉ khi cần | Người dùng biết đang tạo bài, không nhầm một đối tượng ý tưởng riêng | `src/components.tsx` |
| P1 | “Thêm ý tưởng mới” bên cạnh “Bài viết mới” cùng mở một form | Gộp cách gọi thành “Tạo bài viết”, giữ một CTA chính ở vùng nhìn thấy | Cùng hành động nên cùng tên; giảm nút lặp | `src/pages/Desk.tsx` |
| P1 | “Gửi lại một ghi chú” ở modal từ chối | Thay “Yêu cầu sửa bài”, nút “Lưu yêu cầu sửa” | Diễn đạt đúng việc đổi trạng thái; nói rõ chưa tự chạy vòng sửa nếu code chưa làm | `src/pages/ArticleDetail.tsx` |
| P1 | “Hồ sơ thương hiệu, những điều được nói và cách bạn muốn được lắng nghe.” | Thay “Thông tin, giọng văn và quy tắc dùng khi viết bài.” | Cụ thể hóa mục đích, bỏ câu quảng cáo trừu tượng | `src/pages/Brand.tsx` |
| P1 | “Giọng nói & ranh giới” | Thay “Giọng văn và nội dung không được dùng” | Dễ hiểu với người nhập dữ liệu | `src/pages/Brand.tsx` |
| P1 | Thẻ monogram lớn, `HERBAL TEA BLENDS`, ghi chú “Dùng cho đồ án SE373” trong hồ sơ | Thu gọn đầu trang; bỏ chữ trang trí trùng | Đây là trang cấu hình; vẫn giữ tên brand và nhãn hư cấu | `src/pages/Brand.tsx` |
| P1 | Hình hộp trà CSS lớn và mũi tên trên sản phẩm không bấm được | Bỏ mũi tên; thay hình lớn bằng bảng sản phẩm gọn | Giữ dữ liệu cần agent; bỏ bố cục giống cửa hàng và tương tác giả | `src/pages/Brand.tsx`, các CSS liên quan |
| P1 | “Chào mừng đến bàn biên tập.” / “Folio · Bản demo trải nghiệm GEO Content Studio.” | Đổi “Hướng dẫn sử dụng”, nội dung theo 3–4 bước | Trợ giúp nên giải quyết thao tác, không thêm lời chào/slogan | `src/App.tsx` |
| P2 | Dãy claim chỉ có số | Thay danh sách câu rút gọn, trạng thái và lọc “Cần xử lý” | Trực tiếp giúp tìm lỗi, vẫn giữ tất cả claim trong báo cáo | `src/EvidenceInspector.tsx` |
| P2 | ID/hash đầy đủ nằm trên cùng phần nguồn | Thu vào “Thông tin kỹ thuật” có copy | Giữ khả năng kiểm toán nhưng ưu tiên đoạn evidence cho người biên tập | `src/SourceDetails.tsx` |
| P2 | Thanh 4 chỉ số, bảng gần đây và rail hoạt động cùng trên Desk | Giữ chỉ số có hành động; rút rail hoạt động xuống phụ | Nếu số “Bài viết”/“Nguồn” không giúp xử lý công việc thì không cần thành khối lớn | `src/pages/Desk.tsx` |
| P2 | Ô tìm toàn cục và ô tìm tại trang Bài viết | Gộp nếu cùng phạm vi; ghi rõ phạm vi nếu cùng tồn tại | Tránh hai kết quả/two mental models cho cùng danh sách | `src/App.tsx`, `src/pages/Articles.tsx` |

### 10.2. Không được bỏ chỉ để giao diện sạch hơn

| Thành phần cần giữ | Liên quan đề tài | Cách giảm rối |
| --- | --- | --- |
| Demo/AI/nguồn hư cấu | Minh bạch, không giả kết quả | Một nhãn ngắn đúng ngữ cảnh; phần giải thích đầy đủ mở khi cần, không xóa hết |
| Lý do khóa duyệt | HITL và an toàn | Tóm tắt lỗi quan trọng, cho mở danh sách đầy đủ và nhảy tới vị trí |
| Claim, evidence, URL và snapshot | UC-02/04, truy xuất nguồn | Chia “Đối chiếu” và “Thông tin nguồn”; không mất provenance |
| Version/hash và vô hiệu hóa duyệt | Tránh dùng báo cáo cũ | UI hiển thị “Bản 3 · cần kiểm lại”; hash đầy đủ nằm trong chi tiết |
| Nhật ký và export trace | HR-05, U3, K8, vấn đáp | Mặc định xem theo bài/lần chạy; metadata kỹ thuật có thể mở |
| Sản phẩm, persona, đối thủ, allowed claims | Brand kit và đầu vào agent | Bảng/form gọn; không xóa chỉ vì đang là dữ liệu mẫu |
| Review criteria khi được triển khai đúng | UC-05, giải thích lý do sửa | Ưu tiên findings có vị trí hơn điểm tổng |
| AI disclosure và noindex preview | Quy định đề tài | Giữ ở bản xem/đăng và cưỡng chế phía server |
| Export Markdown, bộ lọc, tìm bài | Hỗ trợ demo và công việc biên tập | Giữ hành động phụ trong menu phù hợp |

### 10.3. Chưa nên thêm

- Chatbot nổi chỉ để app “trông có AI”, animation agent, lời chào sinh ngẫu nhiên.
- KPI tăng trưởng, biểu đồ SoV hoặc huy hiệu “đã kiểm chứng” chưa có phép đo/cơ chế tương ứng.
- Landing page bán trà, giỏ hàng, thanh toán, đánh giá sản phẩm, trang đối thủ ngoài phạm vi.
- Dashboard lịch nội dung, memory hoặc MCP chỉ có giao diện mà chưa chọn UC và chưa có backend.
- Theme picker, nhiều bộ giao diện, hiệu ứng nền, ảnh sản phẩm lớn trước khi luồng duyệt dễ dùng.

## 11. Tiêu chí nghiệm thu cho lượt chỉnh giao diện kế tiếp

1. Người dùng mới xác định được nơi tạo bài, bài nào cần sửa và lý do chưa thể duyệt mà không cần hiểu từ “fixture”, “snapshot” hay “entailment”.
2. Từ thông báo “thiếu bằng chứng” tới đúng câu và đoạn nguồn trong tối đa hai thao tác trên desktop; mobile có đường quay lại rõ ràng.
3. Mỗi vùng nhìn thấy có một hành động chính; không có icon/mũi tên làm người dùng tưởng bấm được khi không có chức năng.
4. Nhãn mô tả đúng trạng thái thực: đang chạy, chưa kiểm đủ, chưa đủ bằng chứng, chờ người duyệt, đã đăng local.
5. Giữ thông tin cần cho đồ án và trace nhưng đưa kỹ thuật xuống lớp chi tiết.
6. Thử bằng bàn phím và các cỡ màn hình nhỏ; focus/active state rõ, không chỉ dùng màu báo lỗi.
7. Khi sửa code sau này, chạy `npm test`, `npm run build`, `npm run eval` phù hợp và kiểm lại các luồng; không gọi provider trong kiểm thử tự động.

Các ngưỡng thao tác ở đây là **mục tiêu UX đề xuất**, chưa phải số đo đã đạt. Để xác nhận dễ dùng hơn, nên cho 3–5 người chưa dùng app thử tạo bài, tìm nguồn và xử lý một bài bị chặn; ghi thời gian, chỗ hiểu nhầm và thao tác thất bại.

## 12. Điều kiện để nói “đủ nộp”

- [ ] Đã xác nhận yêu cầu/rubric áp dụng và các khác biệt giữa slide với bản nháp.
- [ ] Chốt UC và chủ sở hữu; bảng phủ K1–K8 khớp tập UC thực sự nộp.
- [ ] Từng UC có chức năng, harness, eval và trace theo tiêu chí cụ thể; không tính màn hình/mock thay agent.
- [ ] Có corpus, provenance, gold tách riêng và bộ dữ liệu đúng quy mô.
- [ ] Có ít nhất một công cụ ngoài phù hợp, skills đồng bộ với code.
- [ ] Có kiểm thử an toàn, failure modes và bằng chứng xử lý lỗi/resume liên quan.
- [ ] Có regression trước/sau, chất lượng, token, độ trễ và chi phí với phương pháp rõ.
- [ ] Hoàn thành README, báo cáo, phân công, minh bạch AI, video và trace mẫu.
- [ ] Giao diện phản ánh đúng tính năng, không còn text/điểm số làm người xem hiểu quá năng lực thật.

**Đánh giá tại ngày rà soát:** đủ nền để tiếp tục phát triển và demo một phần luồng; chưa đủ bằng chứng để tuyên bố hoàn thành phase 1, càng chưa đủ để xác nhận đáp ứng toàn bộ đồ án cuối kỳ. Việc cần làm ngay là chốt phạm vi nộp và lấp các tiêu chí đo được, song song với lượt tinh giản UI theo mục 10.

## 13. Cập nhật triển khai giao diện — 22/10/2026

Sau bản phân tích ban đầu, người dùng đã yêu cầu triển khai phần tinh giản UI. Các mục 1–12 giữ vai trò bản đánh giá trước chỉnh sửa; bảng dưới ghi nhận thay đổi đã áp dụng, không nâng mức hoàn thành UC của agent.

| Đã áp dụng | File chính |
| --- | --- |
| Bỏ footer slogan, nhãn tiêu đề lặp, avatar/tên người dùng cố định; gộp nhãn điều hướng tiếng Việt; chỉ giữ một ô tìm ở trang Bài viết | `src/App.tsx`, `src/components.tsx`, `src/pages/*` |
| Thay cột điểm GEO bằng tình trạng kiểm chứng; bỏ sắp xếp theo điểm, đổi nhãn đăng local; thống nhất Tạo bài viết/Lưu bản nháp | `src/components.tsx`, `src/pages/Articles.tsx` |
| Bỏ CTA tạo ý tưởng lặp, giảm độ nổi bật của các số tổng quan | `src/pages/Desk.tsx`, `src/styles-editorial.css` |
| Bỏ monogram lớn, hình hộp trà, mũi tên sản phẩm không có tác dụng; giữ sản phẩm/persona/đối thủ/allowed claims bằng bố cục gọn | `src/pages/Brand.tsx` |
| Có tóm tắt câu cần xử lý; Xem báo cáo ưu tiên claim chưa giải quyết; danh sách claim có câu chữ và bộ lọc thay dãy số | `src/pages/ArticleDetail.tsx`, `src/EvidenceInspector.tsx` |
| Thu model/token/hash/score cũ vào chi tiết; bỏ đồng hồ điểm; giữ đầy đủ lý do khóa duyệt, không cắt ở bốn mục | `src/pages/ArticleDetail.tsx` |
| Nội dung nguồn và xuất xứ được ưu tiên; ID/hash/URL/căn cứ sử dụng vẫn có trong phần mở rộng | `src/SourceDetails.tsx` |
| Visibility đổi thành Thử nghiệm từ khóa; bỏ biểu đồ trước/sau và số lượt nhân ba, hiển thị số truy vấn có bài khớp; giữ API và lịch sử cũ, giải thích phương pháp | `src/pages/Visibility.tsx` |

Kiểm tra trong lượt triển khai: 28/28 tests qua; build qua; eval offline vẫn 6/6 retrieval, 12/12 claim guard, TP=5/TN=3 và không gọi provider. Kiểm tra browser trên 7 trang × 4 chiều rộng (320/390/768/1280px), không tràn ngang toàn trang. Đã thao tác bộ lọc claim, nguồn thu gọn/mở rộng, tìm bài, chạy thử từ khóa và xác nhận bài thiếu bằng chứng vẫn khóa duyệt. Đây là kiểm tra phần mềm/fixture, không phải đánh giá chất lượng LLM hoặc thử nghiệm UX với người dùng mới.

Giữ riêng Bàn biên tập và Bài viết để tránh đổi luồng quá rộng. Chưa triển khai nút copy metadata, công cụ agent mới, nguồn web thật, Editor riêng, WordPress, memory hay answer engine. Những phần đó vẫn thuộc lộ trình mục 8; không coi lượt UI này đã giải quyết các thiếu sót đồ án.
