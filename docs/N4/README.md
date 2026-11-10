# N4: Writer, kiểm tra GEO và Editor

N4.1 gồm OutlinePlan và Writer. N4.2 gồm validator cấu trúc, thương hiệu, citation và 8-gram. N4.3 gồm Editor toàn bài và checklist. Backend dùng Python/FastAPI hiện tại; UI dùng lại ArticleEditor và ArticleDocument.

## Chạy thử offline

```powershell
.\.venv\Scripts\python.exe -m backend.n4_demo
npm test
npm run build
npm run eval
```

Demo ghi vào `.local/n4-demo/`. Toàn bộ nhận xét judge trong demo do stub trả về, có `method=fixture`. Điểm mẫu dùng để thử contract và giao diện, không đo chất lượng model. Có thể lấy `article.fixture.json` và `sample.json` trong `contracts/n4/` để tích hợp panel độc lập.

Khi chạy development, mở **Xem trước giao diện → N4 · Writer/GEO/Editor** để xem dàn ý, bản thảo và checklist bằng fixture. Luồng bài AI dùng hai tab mới Dàn ý/Biên tập trong trang chi tiết bài.

Xuất lại schema và sample khi contract thay đổi:

```powershell
.\.venv\Scripts\python.exe -m backend.n4_demo --export-contracts
```

## Cấu hình model và kiểm tra riêng

Đặt `BASE_URL`, `API_KEY`, `MODEL` trong `.env` đã được Git bỏ qua. Ứng dụng và runner dùng chung adapter chat completions, không theo redirect. URL và danh sách model do server cấu hình; browser chỉ chọn model trong danh sách backend trả về. `.env.example` chỉ có placeholder.

```powershell
.\.venv\Scripts\python.exe -m backend.n4_live --probe
.\.venv\Scripts\python.exe -m backend.n4_live --revisions 1 --max-calls 10
```

Runner gọi LLM thật cho outline, Writer và Editor bằng đầu vào mẫu tự biên soạn; không chạy Fact-checker hoặc xuất bản. Kết quả ở `.local/n4-live/<run>/article.json` và `draft.md`, có trace, usage, checklist và các phiên bản review. Tối đa hai lần sửa schema cho mỗi bước, trong tổng ngân sách `--max-calls`; `--revisions` cho phép 0-2 vòng sửa nội dung. `--model` chỉ override lần chạy CLI. Mọi request HTTP, kể cả retry 429/5xx, đều tính vào ngân sách. Automated tests/eval không nạp `.env` và không gọi provider.

## Dữ liệu và cách đặt tên

Python dùng `snake_case`. Workspace và API dùng `camelCase`. OutlinePlan giữ các tên trong đề: `meta_description`, `primary_keyword`, `target_prompts`, `answer_first`, `needs_citation`. Checklist giữ `rule_id` theo contract EditorReview v2 của N5.

`backend/agent/writer_contracts.py` định nghĩa schema và kiểm tra tham chiếu. JSON Schema xuất ở `contracts/n4/`. Schema chỉ kiểm hình dạng; validator kiểm các quan hệ ID và nội dung hiển thị.

Đầu vào Writer là `brandSnapshot`, `targetPrompts: [{id,text}]` và `evidenceSources` chứa chunks. N2 có thể chuyển `PromptSet.prompts` sang `{id,text}`, giữ ID gốc. BrandProfile đã activate được N5 chiếu sang workspace brand; Writer lưu snapshot của brand đó. Quy tắc xưng hô nhận `pronouns` hoặc cặp xưng hô nêu rõ trong `voice`; nếu thiếu thì báo cần bổ sung.

N3 cung cấp `sources[].id`, `chunks[].id`, `quote` và `security`. Writer chỉ được tham chiếu cặp source/chunk đã cung cấp, không dùng chunk bị quarantine. Bản thảo rỗng citation khi chưa có nguồn hỗ trợ vẫn hợp lệ về schema; validator báo các câu số liệu thiếu citation.

Writer trả các section với `id`, `level`, `target_prompt_ids` và các block `{text,citations:[{sourceId,chunkId}]}`. Materializer chuyển sang `content`, `targetPromptIds`, marker `[n]` và `citations:[{sourceId,chunkId,location}]`. FAQ được hiển thị bằng H3 dưới một H2, đồng thời lưu annotation nguyên văn để N5 sinh JSON-LD. Markdown export giữ cấp heading và danh sách chunk/quote tham khảo.

Trong request tới model, Writer dùng `sections` là object có key cố định theo section ID và `faq` có key `faq-1`, `faq-2`. Mỗi FAQ trả `question`, `text`, `citations`; Writer sửa được câu hỏi, title, meta_description và heading, còn server giữ keyword chính/phụ, section ID, thứ tự, level, format và prompt mapping. Outline/Writer/Editor đều nhận intent được chọn. H2 trả riêng block `answer_first` dài 1-60 từ, `paragraphs` chứa các đoạn còn lại. Response có `faq_intro` và `missing_info`. Server dựng lại ArticleDraft canonical và validate lần nữa; không tự tạo nội dung để lấp phần thiếu.

Section `format=steps` cần list không rỗng. Materializer giữ format và tạo `steps` từ đúng các dòng hiển thị cho N5; sửa bài cũng dựng lại annotation này. Markdown dùng danh sách đánh số, HTML giữ H2/H3 và danh sách bước theo thứ tự.

Vòng sửa nhận `current_draft` lấy từ bài hiện tại, không lấy lại bản cũ trong trace. Snapshot giữ nội dung, metadata và source/chunk theo từng block; marker [n] được đổi về citation object. `current_revision` có version/hash và `location_map` nối vị trí finding tới field trong response Writer. Vì vậy Writer sửa đúng đoạn được báo, giữ phần còn đạt, thay vì chỉ viết lại từ outline và nhận xét. `writerHistory` giữ snapshot mỗi lần chấm để đối chiếu trước/sau.

Nếu tất cả chunk an toàn đều không có chữ số, `numeric_data_available=false` và server từ chối response tự thêm chữ số vào phần nội dung hiển thị. URL Markdown và source/chunk ID không bị coi là số liệu. Đây là guard cho trường hợp nguồn thiếu số liệu, không thay thế Fact-checker: khi nguồn có số liệu vẫn cần kiểm citation và quan hệ claim/evidence. Thông tin Writer báo thiếu được lưu trong `writerMissingInfo`, gắn content hash và hiển thị trên panel biên tập.

Editor nhận schema theo từng bài: object `reviews` có đúng sáu rule ID, mỗi rule gồm passed/location/message/suggestion. Location bị giới hạn bằng enum của revision hiện tại. Server chuyển thành checklist và tính score/verdict. Adapter gửi schema cả trong `response_format` và chỉ dẫn system để model biết chính xác tên trường dù gateway không áp dụng constrained decoding.

Ngữ cảnh model bỏ bản sao toàn văn nguồn và các finding đã đạt, giữ toàn bộ chunk an toàn với ID/quote nguyên văn, brand, target prompts và bản thảo hiện tại. `continuity` giữ mục tiêu, intent, version, ngân sách, ràng buộc, claim cần sửa, thông tin thiếu và bước tiếp theo. Sau compaction, code đối chiếu lại cặp source/chunk và quote; `writerContext` lưu kết quả kiểm tra vào state. Test restart tiếp tục từ checkpoint sau Writer và không gọi lại bước viết. Workflow hiện vẫn điều phối bằng Python/SQLite.

Rubric `n4-editor-v2` đánh giá theo phạm vi đầu vào. Editor không được bắt Writer tự thêm nhiệt độ/thời gian/giá hoặc thương hiệu/model sản phẩm chưa có căn cứ. Nếu dữ liệu đó bắt buộc để trả lời prompt, Editor trả revise và yêu cầu bổ sung nguồn. Với nguồn hoàn toàn thiếu chữ số, gợi ý định lượng mới bị từ chối; gợi ý gỡ số liệu đã có trong bản thảo vẫn được phép. Các ngưỡng điểm và lỗi bắt buộc không thay đổi.

Vị trí theo contract N5: `article`, `title`, `excerpt`, `metaDescription`, `content.0.heading`, `content.0.paragraphs.0`, `content.0.list.0`, `content.0.table.1.0`. Metadata được kiểm từ cấm, xưng hô và chỉ dẫn ẩn riêng, không cộng vào số từ bài. N1 dùng `onLocate(location)` để cuộn và focus đúng đoạn; meta được mở trong phần thông tin bản thảo. Các panel nhận dữ liệu qua props.

## Pipeline và API

Luồng AI: retrieval, nạp hai skill, outline, draft, validator/8-gram, fact-check, Editor. Outline/Writer/Editor có tối đa hai lần sửa schema sau lần gọi đầu; mọi lần đều tính vào `maxRunCalls` (mặc định 24). Writer nhận lỗi có vị trí, checklist và claim để sửa. Luồng phối hợp Editor cho phép tối đa hai lần Writer sửa rồi chấm lại, nằm trong trần ba vòng tự sửa của UC-03. Dừng sớm nếu đạt hoặc hết ngân sách. Khi hết ngân sách, báo cáo chưa hoàn tất chặn duyệt.

`outline_article(article, call)`, `write_article(article, call)`, `validate_article(article, related, comparison_sources)` và `review_article(article, call, ...)` chạy riêng được với dependency inject. Callback `call(node, system, data, schema, name, max_tokens, validate_output=None)` trả JSON đã validate. Editor chỉ đọc snapshot, không sửa bài và không có tool ghi.

| API | Dữ liệu và hành vi |
| --- | --- |
| `POST /api/articles` | Thêm `targetPrompts` vào body hiện có. Bỏ trống thì dùng một prompt từ chủ đề, đánh dấu `targetPromptsOrigin=topic`. |
| `POST /api/articles/:id/validate` | Writer chạy rule và similarity offline trên bản thảo đã dừng. |
| `POST /api/articles/:id/editor` | Body rỗng, server xếp bước Editor. Giữ báo cáo fact-check. Không nhận điểm/verdict từ browser. |
| `POST /api/articles/:id/edit` | Bài N4 cần `contentVersion`, `title`, `excerpt`, `content`; nhận thêm `metaDescription`, `secondaryKeywords`, `citations`. Kiểm source/chunk và version trước khi lưu. |

Sửa bài tạo content hash/version mới, vô hiệu Editor/verification/schema/duyệt cũ và chạy kiểm chứng lại. N4 giữ `editorReview` tách khỏi `review/score` batch fact-check. Review kèm `revisionId`, `contentHash`, `rubricVersion`, `compliance`; N5 đọc đúng contract v2. `writerHistory` lưu các review trước vòng sửa. `writerTrace` lưu run ID, node, attempt, input/output/usage của lần thành công và mã lỗi an toàn khi retry. Trace không chứa API key.

Output bị từ chối được giữ trong trace cùng đường dẫn schema lỗi. Lần sửa schema tiếp nhận dữ liệu `repair` có lỗi cụ thể và output cũ; output cũ vẫn là dữ liệu không tin cậy. Thông báo lỗi public không in nội dung model hoặc thông tin xác thực.

Bài AI từ trước contract N4 cần chạy lại Writer để có section ID, metadata, prompt mapping và citation source/chunk. API Editor không tự gắn nhãn contract mới lên nội dung cũ.

## Quy ước kiểm tra

Đếm từ bằng token Unicode, chuẩn NFC và casefold; giữ dấu tiếng Việt, bỏ marker citation, markup và URL của Markdown link. Đếm title, excerpt, heading, paragraph, list và ô bảng đúng một lần theo dữ liệu hiển thị. Meta, trace, source quote và annotation FAQ không cộng thêm vào độ dài bài.

H2 cần đoạn đầu dài 1-60 từ. Code kiểm vị trí và độ dài; LLM chấm mức trả lời trực tiếp. Bảng cần header, ít nhất một hàng dữ liệu và hai cột cùng kích thước. FAQ cần bốn câu khác nhau khớp heading/paragraph hiển thị. Coverage theo mapping ID được kiểm bằng code; LLM đọc từng prompt để xác nhận nội dung thực sự trả lời đúng intent. Citation được kiểm tại từng câu chứa số. Kiểm source/chunk tồn tại không thay thế kết luận đúng/sai của Fact-checker.

Mật độ keyword là số lần xuất hiện cụm từ chính chia tổng token bài, tối đa 3%. Title 8-70 ký tự; meta 50-160 ký tự. Thiếu internal link/từ khóa phụ là cảnh báo. Các quy tắc khác là lỗi bắt buộc. Thiếu quy tắc xưng hô được báo thiếu dữ liệu, không tự chọn cách xưng hô thay brand.

8-gram dùng cửa sổ trượt tám token trên bài. Với từng trang nguồn hoặc bài liên quan: số cửa sổ của bài xuất hiện trong nguồn chia tổng số cửa sổ của bài. Cùng một cụm xuất hiện nhiều lần trong bài được tính từng lần; một cửa sổ trùng nhiều chỗ trong cùng nguồn chỉ tính một lần. Lấy tỷ lệ lớn nhất giữa các nguồn, so sánh trực tiếp với 0,05 trước khi làm tròn. Không dùng Jaccard và không cộng tỷ lệ các nguồn. Loại chính article hiện tại khỏi bài liên quan. Không đủ tám token hoặc corpus rỗng thì `complete=false`, không cho qua.

PDF yêu cầu 8-gram ≤5% nhưng không chỉ định mẫu số, tokenizer hoặc cách gộp nguồn. Đây là quy ước triển khai của nhóm cần giữ nhất quán khi so sánh kết quả. Finding trả nguồn, đoạn trùng, token span và location. Corpus dùng toàn bộ nguồn web đã lưu, thêm evidence của run nếu chưa có; bài liên quan lấy từ workspace. Không tìm kiếm Internet để đo độ trùng với toàn web.

## Rubric và ngưỡng

Editor gồm 22 mục rule và 6 mục LLM trong bốn nhóm SEO, GEO, brand, compliance. Chi tiết rule tại `validators.py`; rubric LLM tại `editor.py`. Mỗi rule dùng đúng một kết quả trong checklist; toàn bộ finding của rule được giữ trong `writerValidation.issues`.

Mỗi nhóm chiếm 25% điểm tổng. Trong nhóm, mỗi mục có trọng số như nhau. Pass cần tổng ≥80, mỗi nhóm ≥60, không lỗi validator bắt buộc, tất cả compliance đạt và các mục LLM direct-answer/prompt-quality/brand-claims đạt. Score do code tính, LLM không được cấp score hay verdict. Judge lỗi schema, trùng rule ID, thiếu nhận xét hoặc vị trí không tồn tại bị từ chối và retry có giới hạn. Thiếu dữ liệu trả revise với gợi ý bổ sung.

`npm run eval` có thêm 10 ca fixture N4 chạy rule offline; đáp án ở `evals/n4.json`. Các ca này kiểm hồi quy chức năng. Chưa đo agreement LLM với 10 bài chấm tay hoặc recall trên bộ bài course-sized. Các lượt gọi model thủ công chỉ kiểm tra tích hợp trên đầu vào mẫu, không đại diện chất lượng mô hình.

## Kiểm tra ngày 09/11/2026

Sau đợt rà UC-03/UC-05, đã sửa truyền intent, câu hỏi FAQ có thể biên tập, kiểm metadata, ngân sách tính cả retry HTTP và annotation steps. Ứng dụng dùng chung adapter với runner. `npm test`: 356 passed; build và eval offline đạt. Các test mới nằm trong các file test N4 hiện có, gồm compaction và restart sau Writer.

Ca gọi model sau sửa trả dàn ý, bản thảo và Editor đúng contract sau bốn request; Writer cần một lần sửa output tự thêm số liệu. Bài có 821 từ, Editor 86,11 điểm và `revise`, còn keyword/SEO, direct-answer và prompt quality. Lượt Writer sửa theo review bị lỗi kết nối ở request thứ năm trước khi có phản hồi; bản thảo và review cũ được giữ. Trace ở `.local/n4-live/2026-11-09T133333493Z-ff1ee7/`, đầu vào tự biên soạn, chưa chạy Fact-checker. Đây là kiểm tra tích hợp, chưa nghiệm thu chất lượng UC.

Kết quả trước đợt rà:

Writer tạo được bản thảo và sửa một lần bằng nội dung hiện tại, metadata và citation theo block. Ở lần sửa nội dung thứ hai, cả ba response đều thêm số liệu khi nguồn không có; guard từ chối và giữ bản thảo hợp lệ trước đó. Run dừng với `invalid_output` sau chín lời gọi, không tự tăng giới hạn retry.

Một lượt Editor riêng dùng rubric v2 trên bản thảo được giữ lại trả đúng contract: 79,17 điểm, `revise`. Các mục chưa đạt là internal link, từ khóa phụ, xưng hô, prompt quality và brand voice. Kết quả ở `editor-v2-review.json`; không thay thế review cũ của run lỗi. Rubric đã thay đổi giữa các lượt, không dùng chênh lệch điểm làm kết quả so sánh chất lượng. Nguồn đầu vào tự biên soạn, chưa chạy Fact-checker và chưa xuất bản.
