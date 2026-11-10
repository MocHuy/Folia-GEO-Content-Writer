# N2 · B01: hợp đồng brand, prompt và phép đo

B01 cung cấp schema, validator offline, JSON minh họa và contract tests. Không có generator, embedding, answer engine, endpoint mới, migration/job runtime hay UI mới. Hoàn thành gói B01 không đồng nghĩa hoàn thành UC-01/UC-07.

Phạm vi căn cứ [kế hoạch phân công](KiemTraDeTai/10-ke-hoach-phan-cong-5-nguoi.md), [UC-01](KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md), [UC-07](KiemTraDeTai/03-UseCases/UC-07-DoAIVisibility.md) và [kiến trúc đang có](architecture.md). Không dùng kế hoạch cũ trong `doc/plan_doan_se373.md` hay mock preview làm contract runtime.

## 1. Vị trí và cách dùng

- [Module Python](../backend/contracts/brand_visibility.py): định nghĩa schema và validator liên kết/invariant. Chỉ dùng stdlib và `jsonschema` đã có trong requirements; không thêm dependency.
- [Schema JSON bàn giao](../contracts/n2-b01/): bốn file `*.schema.json`, Draft 2020-12, dùng được bên ngoài Python. Đây là bản xuất từ module; không sửa tay. Tests kiểm hai bản giống nhau.
- [Mẫu hợp lệ](../contracts/n2-b01/examples/valid/) và [mẫu không hợp lệ](../contracts/n2-b01/examples/invalid/): mỗi contract có một mẫu; tất cả là fixture minh họa, không phải output model hay phép đo thật.
- [Contract tests](../backend/tests/test_brand_visibility_contract.py): kiểm cấu trúc, phiên bản, provenance, mẫu số thiếu, task và usage.

```python
from backend.contracts.brand_visibility import validate_contract, ContractError

# brand, prompts, config là các JSON snapshot đã được resolve đúng id/version.
try:
    validate_contract('MeasurementResult', result,
                      brand=brand, prompts=prompts, config=config)
except ContractError as error:
    issues = error.issues  # [{"path": "/config", "code": "version_mismatch"}]
```

`validate_structure(kind, value)` chỉ kiểm JSON Schema. `validate_contract` thêm invariant và snapshot liên quan; thiếu snapshot sẽ báo `snapshot_required`. Không tự lấy bản mới nhất. Lỗi chỉ chứa đường dẫn/code, không lặp lại nội dung brief hoặc phản hồi nhạy cảm. Đây là lỗi validation của thư viện, chưa phải HTTP error envelope của API.

Xuất lại schema: `.venv/Scripts/python.exe -m backend.contracts.brand_visibility`.

## 2. Quy tắc chung về ID và phiên bản

| Trường | Ý nghĩa |
| --- | --- |
| `schema_version` | Phiên bản **hình dạng hợp đồng**, hiện là `1.0.0`. Consumer không hiểu phiên bản khác phải từ chối. |
| `id` | Định danh logic ổn định, chuỗi ASCII 1–128 ký tự; không dùng tên hiển thị làm khóa. |
| `version` | Số nguyên dương của **dữ liệu**, bắt đầu 1. Sửa nội dung tạo version mới cùng ID. |
| `{id, version}` | Tham chiếu chính xác snapshot; không có nghĩa “latest”. |
| `errors` | Danh sách lỗi có `code`, `stage`, `message`, `retryable`; không chứa API key, stack trace hay raw request. Config chỉ mô tả cấu hình nên không mang lỗi thực thi. |

Mọi object đóng (`additionalProperties=false`), bắt buộc các trường đã công bố; unknown dùng `null` hoặc mảng rỗng có khai báo trạng thái theo từng contract. Không âm thầm ép chuỗi thành số. NaN/Infinity bị từ chối. ID duy nhất trong phạm vi collection được kiểm bằng Python; tính duy nhất toàn hệ thống và tăng version phải được repository N5 bảo đảm sau này. Snapshot đã dùng trong config phải bất biến; B01 chưa cung cấp lưu trữ để cưỡng chế điều đó.

Lượt rà soát này bổ sung `BrandProfile.confirmed_absent` và `MeasurementResult.metrics.*.share_of_voice.pooled`. Đây là thay đổi hình dạng của **bản đề xuất chưa duyệt/chưa triển khai**, tiếp tục hoàn thiện bản dự thảo `1.0.0`; không tuyên bố tương thích với consumer dùng bản đề xuất trước. Các cụm cần lấy lại schema và fixtures cùng lượt. Sau khi duyệt/phát hành, thay đổi phá tương thích phải tăng schema_version theo chính sách nhóm chốt.

## 3. BrandProfile: biết gì và biết từ đâu?

| Nhóm trường | Cách hiểu |
| --- | --- |
| `sources[]` | Bản gốc brief/brand kit/câu trả lời làm rõ: ID, loại, reference và text nguyên bản. Reference không tự được tải qua mạng. |
| `attributes` | `name`, `tagline`, `description`, `audience`, `voice` có thể null. `aliases`, `products`, `forbidden`, `website_domains`, `personas`, `competitors`, `claims` là các danh sách. B01 chỉ chuẩn hóa sản phẩm thành chuỗi; giá/chi tiết có cấu trúc cần nhóm chốt sau. |
| `personas[]` | ID ổn định, name, need; PromptSet tham chiếu ID. |
| `competitors[]` | ID, tên, alias để sau này phân tích SoV; chưa có nhận diện đối thủ tự động. |
| `claims[]` | Nội dung, `unverified`/`supported`, evidence refs. Claim “số 1” từ brief chưa chứng minh phải là `unverified`. Supported cần evidence refs, nhưng contract không xác minh evidence có thực hoặc đủ tin cậy. |
| `provenance[]` | JSON Pointer `path` đến từng lá thuộc tính, `source_id`, quote và `[start,end)` trong source text. Offset theo Unicode code point của Python, không phải byte hoặc UTF-16 index của JS. |
| `missing_info[]` | Tên trường trực tiếp trong attributes còn thiếu/chưa đủ; không phải câu suy đoán thay dữ liệu. |
| `confirmed_absent[]` | Tên trường trực tiếp đã được nguồn xác nhận không có; giá trị attributes tương ứng phải null hoặc `[]`, có provenance tại path toàn trường. Không được đồng thời nằm trong missing_info. |
| `clarification_questions[]` | `field` liên kết missing_info và câu hỏi. Mọi field thiếu phải có câu hỏi, không hỏi field ngoài missing_info. |

Mỗi span phải thỏa **`0 <= start < end <= len(source.text)`** và **`source.text[start:end] == quote`**. Không dựa riêng vào so sánh slice vì Python tự cắt end vượt độ dài chuỗi. Validator kiểm source ID tồn tại, cận span, quote và path; không kiểm được việc quote có thực sự suy ra thuộc tính hay không: đó là kiểm ngữ nghĩa/đối soát sau.

Quy tắc provenance tách hai loại:

- **Dữ kiện thương hiệu:** các scalar, từng alias/product/domain/từ cấm, persona name/need, competitor name/aliases và **claim.text** cần provenance đến nguồn. Chuẩn hóa giá trị không bắt buộc giá trị ấy giống nguyên văn quote; chính quote phải khớp nguyên văn source và cần người/validator ngữ nghĩa kiểm quan hệ hỗ trợ.
- **Metadata hệ thống:** ID kỹ thuật, **claim.status**, **claim.evidence_refs**, version, missing_info/confirmed_absent và câu hỏi làm rõ không cần xuất hiện nguyên văn trong brief. `provenance.path` không được trỏ vào status/evidence_refs. Evidence refs vẫn phải resolve/audit bởi consumer tương lai; `supported` vẫn buộc có ít nhất một evidence ref. Điều này không đồng nghĩa brief là chứng cứ độc lập cho claim hoặc B01 đã xác minh claim.

Ví dụ brief có claim “Trà số 1 Việt Nam”: chỉ `/attributes/claims/0/text` cần quote. Hệ thống ghi `status="unverified"`, `evidence_refs=[]` mà không phải tìm chữ “unverified” trong brief. Mẫu [claim chưa xác minh](../contracts/n2-b01/examples/valid/BrandProfile.unverified-claim.json) minh họa quy tắc này.

Phân biệt chưa biết và đã xác nhận không có:

| Trạng thái | Giá trị attributes | Khai báo và bằng chứng |
| --- | --- | --- |
| Chưa biết | Scalar null hoặc danh sách `[]` | Trường nằm trong missing_info, có câu hỏi làm rõ, không nằm trong confirmed_absent. Không suy diễn nguồn không đề cập thành “không có”. |
| Đã xác nhận không có | Scalar null hoặc danh sách `[]` | Trường nằm trong confirmed_absent, không nằm trong missing_info, không hỏi lại; có provenance ở `/attributes/<field>` đến lời xác nhận rõ ràng. |
| Có dữ kiện | Giá trị khác null/không rỗng | Provenance đến từng lá dữ kiện. Nếu mới biết một phần thì vẫn có thể nằm trong missing_info và có câu hỏi bổ sung. Không được nằm trong confirmed_absent. |

Ví dụ `aliases=[]` + `missing_info=["aliases", ...]` là chưa biết alias; `aliases=[]` + `confirmed_absent=["aliases"]` + quote xác nhận không có tên gọi khác là đã xác nhận không có. Xem [mẫu xác nhận không có](../contracts/n2-b01/examples/valid/BrandProfile.confirmed-absent.json). Validator từ chối trạng thái rỗng không khai báo, trạng thái mâu thuẫn, hoặc xác nhận không có nhưng thiếu nguồn. Phạm vi hiện tại là trường trực tiếp; chưa có trạng thái thiếu từng phần tử lồng nhau. Quy tắc metadata claim nêu trên không biến `evidence_refs=[]` thành thiếu dữ kiện thương hiệu cần hỏi người dùng.

Hồ sơ chưa có tên hay persona vẫn lưu được. Tuy nhiên hồ sơ không có persona chưa thể tạo PromptSet hợp lệ: phải hỏi làm rõ trước. Đây là tách **khả năng biểu diễn dữ liệu thiếu** khỏi **đủ điều kiện chạy bước sau**.

## 4. PromptSet: tập câu hỏi liên kết với đúng brand

`brand_profile` ghim phiên bản hồ sơ; `topics` có 1–3 chủ đề không trùng. `prompts[]` có `id`, `text`, `intent`, `topic`, `persona`, `keywords`, `mentions_brand`. Bốn intent là informational/navigational/commercial/transactional. ID prompt duy nhất trong tập; topic thuộc topics; persona thuộc đúng snapshot brand; `mentions_brand=true` chỉ được đi với navigational. Navigational không bắt buộc phải nhắc tên brand.

**Ba lớp kiểm khác nhau:**

1. JSON Schema: kiểu, trường, enum, chuỗi không trắng, chủ đề 1–3.
2. Invariant contract: ID trùng, tham chiếu brand/version, persona/topic tồn tại, cờ mention phù hợp intent.
3. Chất lượng/đủ điều kiện UC (chưa triển khai trong B01): ≥30 prompt; đủ bốn intent, mỗi loại ≥15%; mentions ≤10%; xác minh cờ mention từ text và alias; câu hỏi tự nhiên tiếng Việt; đúng intent; cosine mọi cặp <0,9; coverage. Cần validator/rubric/embedding/eval tương ứng, không thể chứng nhận bằng JSON Schema.

Vì vậy mẫu chỉ có một prompt vẫn đúng contract để bàn giao, **không đạt nghiệm thu tập prompt UC-01**. Sửa bất kỳ text/metadata nào phải tạo PromptSet.version mới; prompt ID giữ ổn định nếu vẫn là cùng câu hỏi logic. Khóa prompt đầy đủ gồm PromptSet ID/version + prompt ID.

## 5. MeasurementConfig: đóng băng điều kiện thí nghiệm

| Trường | Nội dung được cố định |
| --- | --- |
| `brand_profile`, `prompt_set`, `prompt_ids` | Đúng phiên bản và tập con prompt được chọn, không có ID ngoài tập. |
| `mode` | Hiện chỉ đề xuất `mini_web_llm_retrieval`: LLM + mini-web retrieval theo UC-07. Không phải phép so keyword hiện hành; chưa có adapter chạy mode này. |
| `model` | Provider, name, revision cụ thể, temperature, top_p, max output tokens, seed (null nếu không hỗ trợ). Không dùng alias latest. Contract không thể kiểm nhà cung cấp có giữ model revision ổn định thật hay không. |
| `system_prompt` | Reference version và SHA-256 nội dung system prompt. |
| `retrieval` | Implementation version, top_k, chunker version, embedding model/version hoặc null nếu BM25. |
| `corpora.before/after` | Snapshot/version/hash, index/version và các revision bài nhóm. Before không có bài nhóm; after phải có. Hai hash phải khác. Kiểm snapshot có thực sự chỉ khác bài nhóm cần N3 thực hiện, B01 không đọc kho. |
| `repeats` | Ít nhất 3 lượt độc lập mỗi prompt mỗi kho. |
| `analysis_policy` | Version quy tắc parser, alias matching và công thức chỉ số. |
| `budget` | Trần calls/tokens/cost USD; cost null nghĩa chưa đặt trần tiền, không phải miễn phí. |
| `retry` | Tối đa 3 retry sau lần đầu, backoff dương. Runtime sau này áp dụng cho 429/timeout; B01 chưa chạy retry. |

Một config là một model. Đo model khác tạo config mới. Expected tasks = `len(prompt_ids) × repeats × 2`; retry không tăng số task, nhưng tăng attempt/call. Cache key tương lai phải bao gồm toàn bộ config snapshot (hoặc hash canonical của nó) + prompt ID + phase + repeat; không cache chung ba lượt. B01 chưa triển khai canonical hash/cache/resume. Không ghi secret vào config.

## 6. MeasurementResult: kết quả thật, thiếu ở đâu nói ở đó

`config` ghim cấu hình; `origin` phân biệt fixture/provider; `created_at` có timezone. `status` biểu diễn pending/running/partial/completed/failed/cancelled. `progress` có total/succeeded/failed/pending; tổng phải đúng config. Pending gồm mọi task chưa có kết quả terminal, kể cả đang chạy. `tasks[]` hiện chứa kết quả terminal; B01 không thay hợp đồng job/lease/attempt history mà N5 sẽ cung cấp.

Mỗi task: prompt ID, before/after, repeat (1-based), succeeded/failed, số attempts, response, analysis reference, usage và errors. Khóa `(prompt_id, phase, repeat)` duy nhất. Thành công phải có text hoặc reference đến raw response, kèm SHA-256 UTF-8; text có mặt thì validator kiểm hash, reference-only cần storage kiểm lúc resolve. Response lỗi có thể giữ để chẩn đoán; failed luôn có lỗi. `analysis_reference` trỏ đến phân tích có version/evidence để sau này audit, không tự lấy raw text làm chỉ số. B01 chưa định nghĩa parser artifact chi tiết.

`metrics.before/after` mỗi bên có đúng năm chỉ số. Mỗi chỉ số mang `n`, `missing`, `mean`, `std`, `unavailable_reason`. Đây là thống kê trên các task prompt×repeat cùng phase, không gộp before với after. `n + missing` bằng số task kỳ vọng mỗi phase; n không vượt số task thành công có analysis reference. Riêng SoV có thêm `pooled` để biểu diễn tỷ lệ trên tổng lượt nhắc, tách khỏi thống kê tỷ lệ từng response.

| Chỉ số | Quy ước đề xuất cho một response được phân tích |
| --- | --- |
| `brand_mentions` | Số mention của brand (kể cả alias, theo policy), ≥0. Không nhắc =0 khi parser đã chạy thành công. |
| `citation` | Số citation occurrences trỏ website_domains của brand; quy tắc chuẩn hóa domain/dedup phải nằm trong policy. Không có citation =0 khi đã phân tích được. Thiếu website_domains khiến chỉ số thiếu, không tự gán 0. |
| `share_of_voice` | `pooled.value`: tỷ lệ trên tổng lượt nhắc của các response được đưa vào cùng phase. `mean/std`: thống kê tỷ lệ từng response hợp lệ, chỉ số phụ khác với pooled. Mẫu số 0 ⇒ null. Chi tiết đối chiếu đề gốc bên dưới. |
| `sentiment` | Trung bình nhãn mention brand: tích cực +1, trung tính 0, tiêu cực −1. Không có mention ⇒ thiếu. Chính sách phân loại và trường hợp hỗn hợp phải được version hóa. |
| `prominence` | Đề xuất reciprocal rank `1/r` của lần xuất hiện brand đầu trong danh sách brand/đối thủ theo thứ tự mention; không xuất hiện =0 nếu phân tích hoàn tất. Phạm vi [0,1]. Nhóm cần duyệt cách định nghĩa nổi bật này trước parser. |

`mean=null` khi n=0; `std=null` khi n<2. Dùng sample std (`ddof=1`), không dựng std=0 cho một mẫu. Missing hoặc thiếu mẫu tính std phải có reason. Phản hồi chưa phân tích không tạo chỉ số. Số 0 hợp lệ phải phân biệt với null. Contract kiểm số lượng/range và điều kiện thiếu, chưa tính lại mean/std từ artifact bên ngoài; parser/aggregator sau này chịu trách nhiệm và cần test công thức.

### Đối chiếu SoV với đề tài gốc

Đã đọc trực tiếp [PDF đề tài gốc](../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf), **trang PDF 14/22, UC-07**, bảng chỉ số. Tài liệu mô tả SoV là tỷ lệ phần trăm lượt nhắc thương hiệu trên tổng lượt nhắc thương hiệu và đối thủ trên cùng tập prompt. Cùng trang yêu cầu báo cáo mean/std qua các lần chạy nhưng không mô tả chi tiết thứ tự gộp prompt/repeat. Đây là căn cứ phân biệt hai đại lượng sau, không coi chúng thay thế nhau:

- **Tỷ lệ tổng lượt nhắc (pooled):** với B_i/C_i là lượt nhắc brand/đối thủ trong response i, `100 × sum(B_i) / sum(B_i + C_i)`. B01 lưu `pooled.brand_mentions`, `pooled.competitor_mentions`, `pooled.value`, `included`, `missing`; tách before/after và model qua config. Đây là cách diễn giải bám vào lượt nhắc của đề gốc, đề xuất làm SoV chính của báo cáo.
- **Trung bình tỷ lệ từng response:** `mean(100 × B_i / (B_i + C_i))` trên response có mẫu số dương. Mỗi response có trọng số bằng nhau dù số mention khác nhau. B01 giữ `share_of_voice.mean/std` với nghĩa phụ này; tuyệt đối không gắn nhãn nó là tỷ lệ tổng lượt nhắc.

Ví dụ số học minh họa, không phải số đo model: response A có B=1, C=0; response B có B=9, C=2. Pooled là `100×10/12 ≈83,33%`; trung bình tỷ lệ là `(100% + 81,82%)/2 ≈90,91%`. Hai số khác nhau vì pooled dùng trọng số theo tổng mention.

`pooled.included` là số response đã phân tích được đầy đủ cả brand/đối thủ (kể cả response có 0 mention); `pooled.missing` là phần còn lại. Khi included=0, cả hai tổng mention và value đều null (chưa có dữ liệu). Khi included>0 nhưng cả hai tổng bằng 0, tổng mention là 0 đã quan sát, value vẫn null vì mẫu số 0. Response 0 mention được tính trong included của pooled nhưng không nằm trong n của thống kê tỷ lệ response. Validator kiểm tổng coverage, n≤included≤số response có analysis, điều kiện null và phép chia từ các tổng đã khai báo; chưa kiểm các tổng đó với raw response/artifact. Nếu missing>0, pooled chỉ phản ánh phần đã phân tích và phải hiển thị độ phủ, không nhận là SoV của batch đầy đủ.

**Đề xuất chưa chốt với nhóm:** dùng pooled trên toàn phase làm tỷ lệ chính; để đáp ứng mean/std **qua các lần chạy**, tính thêm SoV trên toàn tập prompt riêng ở repeat r (`100×sum_p B_pr/sum_p(B_pr+C_pr)`), rồi thống kê giữa các repeat có cùng phạm vi prompt. Mean/std giữa repeat khác mean/std giữa response hiện có. B01 chưa có trường thống kê SoV theo repeat và chưa có aggregator; cần thống nhất đơn vị lần chạy, xử lý repeat thiếu prompt/mẫu số 0, trọng số và artifact tương ứng trước khi mở rộng contract/chạy B05. Không tuyên bố mean/std từng response hiện tại đã đáp ứng đầy đủ yêu cầu này của UC-07.

`usage` có provider_calls/cache_hits, input_tokens/output_tokens/cost/currency. Token/cost null nghĩa nhà cung cấp chưa báo/không xác định; không đổi thành 0. Tổng usage phải bằng tổng task, nếu một task thiếu token/cost thì tổng tương ứng null. Calls/usage mỗi task phải bao gồm mọi attempt, kể cả thất bại. Cache hit không tính thêm provider call hay tính lại chi phí lịch sử. Job đang gọi dở cần N5 lưu attempt ledger; result hiện chỉ tổng hợp terminal tasks.

`completed` yêu cầu không còn task pending/failed, nhưng vẫn có thể thiếu chỉ số không áp dụng (ví dụ SoV mẫu số 0). Hoàn thành thu phản hồi không chứng nhận đầy đủ phân tích/chất lượng phép đo. N1 cần hiển thị cả status và độ phủ n/missing.

## 7. Ví dụ đi qua bốn hợp đồng

Mẫu fixture: brief “Mộc Trà. Người pha trà tại nhà. Học cách pha trà.” → BrandProfile v1 biết tên và một persona, các trường khác thiếu được hỏi lại → PromptSet v1 có câu “Pha trà tại nhà cần lưu ý gì?” liên kết persona `home` → Config v1 chọn prompt này ×3 lượt ×2 kho =6 task → Result fixture ở pending, 0 provider call, 6 task chưa chạy, toàn bộ mean/std null. Không có response model hay số đo được tạo ra. Hash kho trong mẫu chỉ là placeholder đúng hình dạng; không phải snapshot đang tồn tại.

Mẫu invalid và lý do: BrandProfile thiếu provenance; PromptSet trỏ BrandProfile v2 trong khi snapshot là v1; Config repeats=0; Result gán SoV=0 khi n=0. Một số mẫu invalid vẫn đúng JSON Schema nhưng sai invariant: consumer cần cả hai lớp kiểm.

## 8. Mapping và bàn giao

| Hiện hành | B01 và phần tích hợp để sau |
| --- | --- |
| `src/types.ts: Brand.name/tagline/description/audience/voice` | Mapping vào attributes tương ứng; dữ liệu cũ chưa có provenance nên không được tự chứng nhận profile hợp lệ. N1/N2 cần nhập nguồn/xác nhận lại. |
| `Brand.forbidden` chuỗi | Chuyển thành danh sách chỉ sau khi chốt cách tách; không âm thầm split dấu phẩy. |
| `Brand.personas` name/need, không ID | Cấp ID ổn định khi import và ghi provenance nguồn. |
| `Brand.products` name/detail/price | B01 products chuỗi; adapter tương lai phải giữ chi tiết gốc, chưa thay kiểu đang dùng. |
| `Brand.competitors/approvedClaims` | Thêm ID/provenance; evidenceId cũ cần resolve trước khi công nhận supported. |
| `Measurement.before/after/rate/rows` của keyword endpoint | Không chuyển thành năm chỉ số B01. Giữ nhãn thử keyword; không thể tạo raw response hoặc mean/std thật từ hệ số 3. |

Các API `/api/brand`, `/api/visibility`, workspace và TypeScript hiện tại giữ nguyên. Chưa có endpoint nào nhận bốn contract mới, chưa có database table mới. N1 có thể dùng JSON Schema tạo type/adapters sau khi nhóm duyệt; không bắt FE dùng trực tiếp module Python.

Các quyết định cần nhóm thống nhất:

- **N1:** null/missing UX, ID persona, cách hiển thị độ phủ chỉ số và nhãn fixture/provider; mapping types/API.
- **N3:** snapshot/index/hash, bảo đảm kho before–after chỉ khác revision bài; alias/domain/citation policy và kiểm provenance hỗ trợ thuộc tính thật.
- **N4:** trường brand/product cần cho Writer, target prompt reference theo version; model revision/generation parameters/system prompt chung.
- **N5:** immutable snapshot repository, version transaction, job attempt/lease ledger, cache key canonical, resolve response/analysis artifacts, quyền và route. Không để service tự mở Store ghi đè state.
- **Cả nhóm:** phê duyệt pooled SoV làm tỷ lệ chính, bổ sung thống kê giữa repeat sau khi chốt đơn vị lần chạy, prominence, schema products, quy tắc confirmed_absent và semantic quality gate trước phép đo chính thức. Thay contract cần cập nhật schema, sample, test và báo consumer.

## 9. Kiểm chứng và giới hạn nghiệm thu

Chạy test riêng: `.venv/Scripts/python.exe -m pytest backend/tests/test_brand_visibility_contract.py -q -p no:cacheprovider --basetemp .local/pytest-b01`.

Chạy hồi quy: `npm.cmd test`, `npm.cmd run build`, `npm.cmd run eval`.

Kết quả lượt triển khai đầu ngày 04/11/2026 (trước lượt rà soát bổ sung):

- Test riêng B01: **43 passed**.
- `npm.cmd test`: **145 passed, 1 warning** deprecation Starlette/httpx (23,54 giây).
- `npm.cmd run build`: thành công (TypeScript + Vite).
- `npm.cmd run eval`: `providerCalls=0`, retrieval **6/6**, claim guard **12/12**, injection **5 TP + 3 TN**, không FP/FN.
- `git diff --check`: không có lỗi whitespace.

Kết quả sau lượt rà soát B01 cùng ngày:

- Test riêng B01: **68 passed**, gồm 25 ca bổ sung về span, claim metadata, confirmed_absent, pooled SoV và mẫu JSON mới.
- `npm.cmd test`: **170 passed, 1 warning** deprecation Starlette/httpx (41,44 giây).
- `npm.cmd run build`: thành công (TypeScript + Vite).
- `npm.cmd run eval`: `providerCalls=0`, retrieval **6/6**, claim guard **12/12**, injection **5 TP + 3 TN**, không FP/FN.
- `git diff --check`: không có lỗi whitespace.

Hai lệnh test/eval ban đầu chưa chạy do bước tự động xét duyệt quyền bị timeout; lần thử lại đã chạy thành công như trên. Đọc PDF dùng pypdf trong `.local/pdf-tools`, không thay requirements hay môi trường dependency runtime của dự án; không sửa tài liệu gốc.

Không dùng số test pass làm accuracy model. Eval nhỏ là fixture offline, không thay bộ ≥40 intent/50 response hay đánh giá cấp môn.

Để hoàn thành UC-01 còn generator, vòng sửa tối đa hai lần, quality validators, embedding dedup và eval. Để hoàn thành UC-07 còn answer engine, parser/aggregator, budget/retry/cache/state/resume, lưu snapshot/history, UI/API và bộ nghiệm thu thật. Gói B01 chỉ làm nền contract có thể kiểm tra cho các phần đó.
