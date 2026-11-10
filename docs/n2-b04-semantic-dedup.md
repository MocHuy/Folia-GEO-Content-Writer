# B04 — Loại prompt trùng ngữ nghĩa

## Bàn giao cập nhật ngày 10/11/2026

Thông tin dưới đây do người dùng xác minh qua lần chạy thật và kiểm tra thủ công trên ứng dụng. Lượt chốt tài liệu chỉ ghi nhận kết quả đã cung cấp, không gọi lại API hoặc chỉnh báo cáo gốc. Các mục kiểm thử phía dưới giữ lịch sử tại thời điểm triển khai, không thay thế bản cập nhật này.

**Luồng đã chạy:** tập đầu vào 30 câu viết sẵn → embedding Upstage thật → lọc trùng → model chat sinh bổ sung một câu → model review → embedding/validator kiểm lại → lưu phiên bản v1/v2 và lịch sử. Người dùng đã kiểm tra v1/v2 và lịch sử vẫn còn sau tải lại trang; đây là kiểm tra thủ công, không phải kiểm thử trình duyệt tự động. Tập đầu vào không phải model vừa sinh; câu bổ sung do model sinh, còn vector lấy từ embedding thật. Không đồng nhất ba nguồn dữ liệu này hoặc coi vector thật là bằng chứng chất lượng câu hỏi.

**Đánh giá 30 cặp theo nhãn tạm:**

| Chỉ số | Kết quả |
| --- | ---: |
| TP | 2 |
| FP | 1 |
| FN | 7 |
| TN | 20 |
| Precision = TP / (TP + FP) | 66.7% |
| Recall = TP / (TP + FN) | 22.2% |

Nguồn báo cáo cục bộ: `.local/b04-eval-bbee10a0d4ce45938a68188c796026c4.json` (không đưa file vào Git). Nhãn ban đầu do người/AI soạn, **chưa được review độc lập**. Các tỷ lệ trên là đối chiếu với nhãn tạm của bộ 30 cặp này, không phải accuracy tổng quát hoặc chứng nhận chất lượng embedding trên mọi ngành/chủ đề.

**Giới hạn quan sát được:** p15 bị loại khi cosine(p13,p15)=0.906115, nhưng review thủ công phân biệt p13 tìm tài liệu và p15 tìm đầu mối liên hệ; có khả năng loại nhầm do khác mục tiêu điều hướng. Model review cũng bỏ sót cách diễn đạt “vỏ ấm gốm” ở câu bổ sung. Qua review tự động, validator và ngưỡng cosine không bảo đảm câu tự nhiên hoặc đúng ngữ nghĩa toàn diện. Giữ nguyên ngưỡng 0.9, model, câu và nhãn; không sửa kết quả để làm số đo đẹp hơn.

**Việc còn lại để đánh giá chất lượng:** review độc lập nhãn (ghi rõ bất đồng và phiên bản nhãn), rồi so sánh embedding trên cùng bộ đánh giá và cùng ngưỡng, giữ báo cáo riêng cho từng cấu hình. Bộ câu/báo cáo hiện tại là mốc đối chiếu, không thay đổi hồi tố. Chưa tuyên bố hoàn tất nghiệm thu UC-01; các giới hạn vận hành như recovery sau crash và tải lớn cũng chưa được kiểm chứng.

Lượt bàn giao không đưa key, SQLite hoặc toàn bộ `.local` vào repo; không sửa output thật thành fixture đạt. Không chạy lại test/build/eval vì chỉ sửa tài liệu; kiểm tra whitespace bằng `git diff --check`.

Triển khai ngày 09/11/2026 trên `n2/b04-semantic-dedup`. Đối chiếu [UC-01](KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md) (tham chiếu đề PDF trang 8–9), [phân công B04](KiemTraDeTai/10-ke-hoach-phan-cong-5-nguoi.md), [B01](n2-b01-contracts.md) và [B03](n2-b03-prompt-generation.md). Contract B01 vẫn là đề xuất của nhóm; không sửa schema hoặc coi đã được duyệt.

Có service nhận embedding inject, tính cosine, loại trùng ổn định, kiểm lại B03, bổ sung hữu hạn và tạo phiên bản mới khi đạt. Hiện có adapter Upstage, CLI opt-in, review bổ sung và API/workspace SQLite B04 (chi tiết phần cuối). **Kiểm thử tự động dùng vector tổng hợp/client giả; đã ghi nhận một lượt thử thật do người dùng xác minh, chưa chứng nhận chất lượng ngữ nghĩa hoặc hoàn thành UC-01.** Không làm B05 hoặc thay cơ chế publish. Các đoạn ghi phạm vi/chưa tích hợp dưới đây giữ lịch sử từng lượt triển khai; mục “Phạm vi hiện hành” cập nhật các phần mở rộng mới.

## Thuật toán và nguồn dữ liệu

`backend.semantic_dedup.deduplicate_prompt_set` nhận BrandProfile/PromptSet snapshot. Kiểm B01 và readiness B03 trước khi gọi client. Không chấp nhận ID trùng, brand version/topic/persona sai, cờ brand sai, chỉ dẫn độc hại hoặc lỗi dữ liệu khác. Các lỗi có thể được lọc/bổ sung (thiếu câu, phân bố, tỷ lệ brand, text trùng) được giữ để kiểm sau lọc. Không đưa đáp án eval vào runtime.

Embedding của **text câu hỏi**, cùng thứ tự input, được client cung cấp. Vector phải là list số int/float (không bool), không rỗng, đúng số lượng, cùng chiều, hữu hạn và khác 0. Model provider/name/revision phải khớp cấu hình pin; chiều phải giữ nguyên qua các vòng. Response lỗi hoặc exception cho code/path an toàn, không đưa raw exception/request/key vào báo cáo. Không ép string thành số hoặc điền vector giả.

Chuẩn hóa bằng cách chia cho trị tuyệt đối lớn nhất trước tính norm để tránh overflow/underflow. Cosine dùng đầy đủ công thức `dot(a,b)/(norm(a)*norm(b))` với `math.fsum`; không dùng LLM hoặc so chuỗi thay embedding. Không thêm dependency. Clamp kết quả về [-1,1] chỉ để xử lý sai số số thực; quyết định không làm tròn/không cộng epsilon.

Ngưỡng cố định **0.9**: similarity >=0.9 thì bỏ, tập giữ phải có mọi cặp <0.9. Greedy theo thứ tự mảng đầu vào: gặp xung đột thì giữ câu đã giữ trước, bỏ câu đang xét. Mỗi quyết định ghi kept_id/dropped_id/similarity và vòng. Sau đó kiểm độc lập toàn bộ cặp trong tập giữ, ghi checked_pairs và max_similarity. Đây không phải phân cụm bắc cầu: A gần B, B gần C nhưng A không gần C thì có thể giữ A,C và bỏ B. Không hứa tối đa hóa số câu/độ phủ bằng greedy.

## Bổ sung và ngân sách

Sau mỗi lần lọc, gọi lại nguyên validator B03 trên tổng câu thực tế: ≥30; mỗi intent ≥15%; brand mention tính lại từ text/name/aliases, chỉ navigational và ≤10%; topic/persona và version B01 đúng. Không sửa cờ model hoặc luật để ép đạt.

Nếu chưa đạt, `backend.prompt_refill.plan_refill` tìm tổng N nhỏ nhất từ max(30, số đang giữ) đến 120 thỏa: mỗi intent cần ít nhất ceil(0.15×N), tổng số slot thiếu intent không vượt N−số giữ và số mention đang giữ ≤floor(0.1×N). Dùng số nguyên, không làm tròn tỷ lệ bằng float. Count cần sinh là N−số giữ; đã đủ 30 nhưng sai tỷ lệ vẫn có thể phải sinh thêm. Ví dụ 35 câu còn một commercial cần thêm 5 để thành 40 với 6 commercial; 30 câu có 4 mention cần thêm tối thiểu 10 câu không nhắc brand để thành 40. Nếu không có phương án trong trần 120 thì báo không đạt, không gọi generator vô ích.

`generate_refill_candidates` là hàm riêng, nhận count, deficits, câu đang giữ, ID đã dùng và client JSON inject. Schema output riêng chỉ có `prompts`, minItems=maxItems=count; không yêu cầu batch nhỏ có 30 câu hoặc mỗi intent tự nó ≥15%. Prompt truyền nguyên các câu giữ như **dữ liệu không tin cậy**, yêu cầu tránh lặp ý, minimum_by_intent và max_new_brand_mentions theo mẫu số N. Không thêm đáp án eval. Generator tập ban đầu `generate_prompts`, SYSTEM và validator B03 **không đổi**.

Ứng viên qua schema riêng rồi kiểm ID, topic/persona, cờ brand, injection và ràng buộc tập gộp bằng luật B03; text trùng có thể đi tiếp để kiểm embedding, không được tự chấp nhận. ID tái sử dụng (kể cả ID đã loại) hoặc batch sai số lượng/tỷ lệ bị từ chối, không tự ép kiểu/đổi ID. Gộp với tập giữ rồi **embedding và lọc lại toàn bộ**, không chỉ so nội bộ batch mới. Tập sau lọc luôn qua nguyên validator B03; nếu mới trùng tiếp hoặc tỷ lệ lại sai thì lập kế hoạch vòng còn lại, không coi đủ số câu là thành công.

`max_refills` là số nguyên 0–2, mặc định 2. Hàm bổ sung không có repair nội bộ: mỗi vòng chỉ một JSON call, tối đa hai calls, không nhân thành 2×3 calls. Với adapter hiện có, các JSON calls ấy có thể có tối đa 6 HTTP attempts vì transport retry; không tăng retry. Embedding không có retry trong orchestrator: tối đa 1+max_refills lời gọi embed nếu mỗi refill hợp lệ. Client embedding được inject phải tự công khai batching/retry/usage của nó; service không thể suy ra HTTP calls hay giá tiền từ abstraction calls.

Đây là budget B04 sau tập B03 đã tồn tại. Không bao gồm calls trước đó của B02/B03; N2/N5 phải cộng ngân sách toàn UC. Bổ sung dùng trần output min(12.000, max(1.200, 350×count)) token/call; count=1 yêu cầu tối đa 1.200. Trần hai vòng vẫn tối đa 24.000 trước transport retries, chưa biết input/cost/embedding tokens. Không gọi client trong lượt triển khai này ngoài stub/MockTransport.

Giới hạn hoạt động 120 prompt của B03 vẫn giữ: batch gộp vượt trần được báo candidate_limit_exceeded, không âm thầm cắt bớt để vượt test. Bổ sung có thể vẫn trùng hoặc không sửa được phân bố; hết giới hạn trả not_passed, không công bố tập hợp lệ. Embedding lỗi là failed và không tiếp tục sinh thêm.

## Interface và version

```python
from backend.semantic_dedup import deduplicate_prompt_set

result = deduplicate_prompt_set(
    input_set, brand_snapshot, authorized_embedding_client,
    embedding_model={"provider": "configured-provider", "name": "configured-model", "revision": "actual-revision"},
    generation_client=injected_b03_json_client,  # có thể None nếu không bổ sung
    max_refills=2,
)
```

Embedding client triển khai `embed(texts: list[str]) -> {vectors: list[list[number]], model:{provider,name,revision}, usage?:...}`. Thứ tự vectors phải khớp texts. Không có client mặc định hoặc đọc `.env`. Định danh model/revision do adapter tích hợp cung cấp trung thực, không bịa revision hoặc đổi model giữa vòng. Service pin metadata nhưng chưa xác thực được khai báo của một client bất kỳ; adapter thật cần kiểm index/identity từ provider.

Result có status `passed/not_passed/failed`, input_ref, proposed_ref, candidate_prompts, comparison_prompts và report. Chỉ `passed` có `prompt_set` B01 đầy đủ: cùng set ID, version=input+1, cùng brand ref/topics, ID và dữ kiện các câu giữ không đổi. Input được deep-copy và giữ nguyên version. Không tự lưu; N5 cần transaction/expected version để tránh hai request cùng ghi version kế tiếp.

`comparison_prompts` giữ mỗi ID từng được embedding thành công đúng một lần để đối chiếu cả câu bổ sung bị loại; `report.compared_count` đếm ID duy nhất, không cộng lặp các câu giữ được embedding lại. Bảng ghi tổng đối chiếu, giữ và loại; khi lọc intent/topic, bộ đếm ghi rõ các số trong bộ lọc. Không coi tổng dòng đối chiếu là kích thước PromptSet cuối. Batch lỗi/chưa được embedding thành công không bị gán thành câu đã loại.

Hai trạng thái còn lại có `prompt_set=null`. candidate_prompts chỉ là dữ liệu tạm từ vòng đã kiểm gần nhất; không dùng làm PromptSet đạt yêu cầu. Report giữ rules B03, lỗi còn lại, rounds/removals, model/origin, usage nhận được (null nếu không biết), số calls và pair summary. Nếu một vòng embedding sau bị lỗi, final_pairs là kiểm chứng vòng thành công gần nhất, không phải chứng nhận tập mới. Các lỗi generation trước có thể còn trong lịch sử dù vòng sau đạt. `semantic_quality=not_evaluated`; B03 report riêng vẫn ghi semantic_dedup=not_run vì B03 không thực hiện embedding.

## UI và demo offline

Tái sử dụng `PromptGenerationPanel` B03, thêm prop tùy chọn `deduplicate: SemanticDeduplicator`. N1/N5 inject callback `(brand, promptSet) => Promise<SemanticDedupResult>`; chưa có fetch/API/auth/storage mới. Bảng có lọc intent/topic, trạng thái giữ/bỏ; báo cáo liệt kê ID giữ/bỏ/cosine, lỗi sau lọc, model, số calls và version mới/chưa đạt. Câu bị loại ở các batch bổ sung được liệt kê trong report dù không có text ở bảng gốc. Component hủy nhận kết quả cũ khi thay input/callback/unmount.

```powershell
npm.cmd run dev:fe
# Mở /prompt-generation.html; chọn ca B04, điền chủ đề mẫu, xem tập mẫu, bấm kiểm B04.
```

Demo frontend đọc `data/runtime/semantic-dedup-demo.json`, được tạo từ kết quả service bằng `backend.semantic_dedup_demo.run_demo()`, không viết tay báo cáo đạt. Có ba ca: vector trực giao (kiểm cơ chế tạo version mới); ép hai vector bằng nhau, còn 29 và chưa đạt; **Loại trùng → bổ sung → đạt** (mặc định).

Ca thứ ba đi đúng đường B04 → `generate_refill_candidates` → JSON client giả → embedding lại → validator B03. Ban đầu 30 câu, ép p01/p02 cùng vector nên còn 29. Planner yêu cầu đúng **một ứng viên** informational mới, ID supplement-p02; embedding lại toàn bộ 30 câu. Chỉ sau khi mọi cặp cosine <0.9, bốn intent đúng tỷ lệ và brand 3/30, service mới tạo version 2 từ version 1. Client/vector giả chỉ nhận đúng input mẫu, không sinh nội dung cho đầu vào bất kỳ.

Số đếm ca này: **31 ID duy nhất đã đối chiếu = 30 giữ + một loại**, một lượt bổ sung một câu, hai embedding calls (30 và 30 vector), 435 cặp cuối. Không đếm việc embedding lại thành câu mới. **Không phải số đo similarity ngữ nghĩa thật**, kể cả ca passed. Không dùng fixture làm fallback cho lỗi provider.

```powershell
.venv\Scripts\python.exe -X utf8 -m backend.semantic_dedup_demo
.venv\Scripts\python.exe -m pytest backend/tests/test_semantic_dedup.py -q
npm.cmd test
npm.cmd run build
npm.cmd run eval
git diff --check
```

## Bàn giao và giới hạn

- Mới: `backend/semantic_dedup.py`, `backend/prompt_refill.py`, `backend/semantic_dedup_demo.py`, test B04, JSON demo và tài liệu này.
- Sửa: types, panel, demo của `src/features/prompt-generation/` và `docs/README.md`.
- Giữ nguyên: B01, service/CLI B03, provider dùng chung, dependency, API, SQLite và B05.
- N2/N4: chọn embedding model/revision, client có thứ tự/index đúng và chính sách retry/usage/riêng tư; chạy bộ ngữ nghĩa thật có gán nhãn độc lập. Một ngưỡng cosine không tự chứng minh hai câu tương đương về ý định.
- N1: ghép callback và QA trình duyệt rỗng/pending/passed/not_passed/error; lượt này typecheck/build, chưa kiểm tương tác trình duyệt tự động.
- N5: mapping lỗi, budget toàn UC, lưu version bất biến, quyền gọi dịch vụ, concurrency và không lưu candidate chưa đạt. Report nằm ngoài contract B01, chưa coi là hợp đồng API đã thống nhất.
- Các test vector giả chứng minh thuật toán/biên/budget/validation; không phải accuracy embedding, intent hay chất lượng model. Greedy không tối ưu coverage; vector/model thật có thể cần nhiều bổ sung hơn giới hạn và hệ thống phải báo không đạt.

## Kết quả kiểm tra lượt triển khai

- Test B04 riêng: **45 passed**, gồm biên dưới/đúng/trên 0.9, âm/đồng nhất, chain không bắc cầu, vector lỗi, pin model/chiều, version, kiểm B03 sau lọc, refill nhỏ/còn trùng/hết giới hạn, batch sai số lượng/tỷ lệ, đủ 30 nhưng sai intent/brand và fixture đồng bộ. Regression demo kiểm chuỗi 30→29→thêm 1→30 và bất biến 31=30+1.
- Toàn bộ `npm.cmd test` sau chuyển sang ứng viên theo số thiếu: **593 passed, 1 warning** Starlette/httpx. Một test biên đầu tiên đã phát hiện sai số norm gây cosine=0.8999999999999999 ở ca 0.9; đã sửa bằng đầy đủ thương cosine, không epsilon/nới ngưỡng, chạy lại đạt.
- `npm.cmd run build`: thành công (TypeScript + Vite). Chưa thực hiện QA tương tác trình duyệt.
- `npm.cmd run eval`: providerCalls=0, retrieval 6/6, claim guard 12/12, injection 5 TP +3 TN. Đây là eval fixture có sẵn, không phải đánh giá model embedding B04.
- `git diff --check`: không có lỗi whitespace (Git có cảnh báo LF/CRLF). Diff B01 và index rỗng: không sửa contract hoặc stage file.
- Không đọc `.env`, gọi provider thật, cài dependency, commit/push hoặc triển khai B05. Chưa có bằng chứng vector thật đánh giá đúng ngữ nghĩa trên prompt tiếng Việt.

## Adapter embedding và CLI thử có chủ đích (09/11/2026)

`backend/embedding_provider.py` dùng httpx sẵn có, POST cố định `https://api.upstage.ai/v1/embeddings`, model cố định `solar-embedding-2-query` cho mọi câu. Không dùng UPSTAGE_MODEL (đó là model chat), không trộn passage/query. Tài liệu chính thức: https://console.upstage.ai/api/embeddings và https://console.upstage.ai/docs/capabilities/embed. API cho phép tối đa 100 chuỗi/request; capability ghi Embedding 2 có 1.024 chiều và context 8k, trong khi API reference còn ghi giới hạn input 4.000 token. CLI không có tokenizer để chứng minh giới hạn token; dùng các câu hỏi ngắn, lỗi quá dài phải báo thất bại, không cắt nội dung hoặc tự retry.

Adapter kiểm model phản hồi đúng model yêu cầu, đủ index 0..n-1, không trùng/index bool, sắp vector theo input rồi dùng `unit_vectors` kiểm số chiều/hữu hạn/khác 0. Tập 1–100 câu chỉ một POST, 101–120 câu hai POST tuần tự; vượt 120 bị từ chối. Dừng ngay khi một batch lỗi, không dùng kết quả một phần. Không redirect/retry/fallback. Timeout mặc định 60 giây cho từng connect/read/write/pool; đây không phải tổng deadline toàn lượt. Proxy môi trường giữ hành vi mặc định httpx.

Model được ghi riêng ở requested_model/response_model mỗi request. Response model khác kỳ vọng bị từ chối, chỉ ghi missing_or_mismatch, không phát tán chuỗi upstream tùy ý. API không cung cấp snapshot revision trong phản hồi đã tài liệu hóa: `revision=null` nghĩa là không biết, không bịa snapshot. Service B04 và type UI cho phép null trong metadata riêng; B01 không thay đổi. Pin tên model không bảo đảm snapshot bất biến lâu dài.

`backend/semantic_dedup_trial.py` mặc định tắt mạng. Chỉ `--enable-provider` mới đọc đầu vào và tạo client; validate B01/B03 hoặc cấu trúc bộ cặp trước khi tạo client. Chỉ lấy UPSTAGE_API_KEY từ môi trường tiến trình, không nạp .env. `--check-config` chỉ báo key có/không, proxy có/không, endpoint/model/timeout/budget; không in giá trị key/proxy. CLI mặc định `--max-refills 0`: không tạo client chat hoặc sinh bổ sung. Có thể bật 1–2 vòng theo hướng dẫn mới bên dưới. Nếu lọc còn 29 hoặc sai tỷ lệ, trả not_passed, prompt_set=null. CLI inject client JSON hiện có khi bật bổ sung, dùng kế hoạch thiếu hụt và schema ứng viên riêng.

Hai đầu vào độc lập:
- A: `evals/b04-embedding-pairs.json`: sáu câu viết tay, năm nhãn kỳ vọng để review (cùng ý, liên quan nhưng khác ý, khác chủ đề). Nhãn chưa phải gold chuẩn độc lập. Chỉ mảng text gửi embedding; ID/nhãn không có trong payload. Sau nhận vector, lưu 15 cặp và label_review với mismatch theo ngưỡng 0.9; không ép A thành PromptSet 30 câu, không báo accuracy model.
- B: `data/runtime/b04-trial-brand.json` và `data/runtime/b04-trial-prompts.json` tách nguyên từ demo B03 có sẵn, có test đồng bộ. Đây là câu hỏi fixture viết sẵn, không phải model vừa sinh. Khi người dùng bật CLI, vector mới lấy từ API thật; tests vẫn MockTransport. Không lấy nhãn eval làm runtime input.

Chạy từ thư mục gốc repo trong PowerShell; key phải đã có trong môi trường tiến trình (không dán vào lệnh hoặc file tài liệu):

```powershell
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --check-config
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --enable-provider --pairs-file evals/b04-embedding-pairs.json --output .local/b04-pairs-result.json
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --enable-provider --brand-file data/runtime/b04-trial-brand.json --prompt-set-file data/runtime/b04-trial-prompts.json --max-refills 0 --output .local/b04-prompts-result.json
```

Chạy từng lệnh có chủ đích; lệnh A dùng một POST/6 câu, B một POST/30 câu, không tự nối các phép thử. Có thể chọn `--timeout 90` riêng lượt thử. Không có lệnh nào đọc .env. Kết quả chỉ cho ghi vào .local đã ignore; console chỉ trạng thái/số request/lỗi an toàn. File B chứa hồ sơ/tập câu đầu vào trong kết quả service: dữ liệu cục bộ có thể riêng tư, cần xem và che trước khi chia sẻ. Không lưu key, headers, request HTTP hay raw exception/body lỗi. Usage chỉ nhận số token không âm do provider trả, không tự suy diễn chi phí.

Đọc `pairs` để xem mọi cosine, kể cả dưới 0.9 (B có 435 cặp trước lọc). Đọc `dedup.report.rounds[].removed` để xem ID giữ/bỏ và điểm; `dedup.report.rules` cho điều kiện B03, `dedup.prompt_set` chỉ có khi đạt. `requests` ghi số POST thực tế, HTTP status, model, usage và mã lỗi; lỗi embedding trong service có thể là embedding_failed, chi tiết an toàn ở requests. A có `label_review[].mismatch`; điểm khác kỳ vọng không làm thay đổi ngưỡng. HTTP 200 và B03 passed chỉ chứng minh giao thức/quy tắc, không chứng minh chất lượng ngữ nghĩa.

File mới lượt nối thật: adapter, CLI, test MockTransport, bộ eval cặp, hai fixture đầu vào. File chỉnh: semantic_dedup.py (revision nullable), types.ts và tài liệu này. Không cần biến môi trường mới hay sửa .env.example: UPSTAGE_API_KEY đã có placeholder. Chưa gọi provider thật; chưa có kết quả semantic thực tế. Không thay generator/validator B03, B01 hoặc B05.

Kiểm chứng lượt nối adapter: 70 test B04/adapter passed; toàn repo `npm.cmd test` 618 passed, 1 warning Starlette/httpx; `npm.cmd run build` thành công; `npm.cmd run eval` providerCalls=0, retrieval 6/6, claim guard 12/12, injection 5 TP +3 TN. CLI không cờ trả disabled/request_count=0. `git diff --check` đạt (cảnh báo LF/CRLF); .local được Git ignore. Các số này là kiểm thử offline, không phải chất lượng embedding thật.

## CLI bổ sung thật có chủ đích

`--max-refills` nhận 0–2, mặc định 0. Khi >0, cần UPSTAGE_MODEL được đặt rõ trong môi trường tiến trình; CLI không tự chọn hoặc đổi model chat. UPSTAGE_BASE_URL mặc định https://api.upstage.ai/v1, phải là endpoint Upstage chuẩn; UPSTAGE_API_KEY dùng chung, không đọc .env. Kiểm đầu vào và cấu hình cả hai client trước request đầu tiên. Kiểm định cục bộ chỉ chứng minh cấu hình đủ/hợp lệ về cấu trúc, không xác minh quyền dùng model hay số dư tài khoản.

Giữ nguyên embedding query model; client chat là backend.provider.Client. Không sửa generator B03: vẫn gọi generate_refill_candidates với số thiếu, deficits và retained_prompts coi là dữ liệu không tin cậy. Mỗi vòng một JSON call, không có repair nội bộ. Ứng viên hợp lệ mới embedding lại toàn bộ tập đang giữ + ứng viên và kiểm validator B03. Hết budget chưa đạt: not_passed, prompt_set=null. Không sửa input/version cũ.

Budget trước request được in và lưu ở configuration:
- Embedding: tối đa 1+R calls, mỗi call tối đa 2 POST cho trần 120 câu; không retry, timeout mặc định 60 giây mỗi connect/read/write/pool, chọn riêng qua --timeout.
- Generation: tối đa R JSON calls; client hiện có tối đa 3 HTTP attempts/call, chỉ retry HTTP 429/502/503/504 với chờ 1 rồi 2 giây. Không retry timeout/connection, không tăng retry. Timeout chat giữ 120 giây cho từng pha; --timeout chỉ áp dụng embedding.
- Output token mỗi JSON call là min(12000,max(1200,350*count)); một câu tối đa 1200 token, hai vòng tối đa 24000 token output trước retry. Không phải trần input token/chi phí hay tổng deadline toàn UC.

requests/request_count giữ nghĩa request embedding thực tế. generation.call_count/calls ghi riêng JSON calls, usage trả về và lỗi code/http_status an toàn; dedup.report.generation ghi kế hoạch và lỗi validation ứng viên. transport_attempts=null nghĩa adapter chat hiện không cung cấp số HTTP attempts thực tế; không suy JSON calls bằng HTTP requests. Usage thiếu khi provider lỗi là chưa có số liệu, không phải 0 token. pair_rounds lưu mọi cặp theo đúng ID ở từng vòng embedding; pairs vẫn là bảng đầu vào ban đầu để so với lần thử trước. Không fallback fixture.

Thử nghiệm thật **do người dùng báo cáo**, không chạy lại trong lượt triển khai này: 30 câu, cosine(p13,p15)=0.906115, bỏ p15 còn 29. Review thủ công: p13 tìm tài liệu, p15 tìm đầu mối liên hệ — liên quan nhưng khác ý, có khả năng loại nhầm. Đây là quan sát một tập/model/lần thử, không kết luận chất lượng tổng quát. Giữ ngưỡng >=0.9 và nguyên câu; không chỉnh để làm kết quả đẹp.

PowerShell từ thư mục gốc repo, dùng UPSTAGE_MODEL và UPSTAGE_API_KEY đã cấu hình trong môi trường (không dán key vào lệnh):

```powershell
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --check-config --max-refills 1
$trialOutput = '.local/b04-refill-one-' + [guid]::NewGuid().ToString('N') + '.json'
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --enable-provider --brand-file data/runtime/b04-trial-brand.json --prompt-set-file data/runtime/b04-trial-prompts.json --max-refills 1 --output $trialOutput
$trialOutput
```

Tên file GUID mới giữ báo cáo cũ. Một vòng tối đa một JSON call (tối đa ba HTTP attempts), tối đa hai embedding calls; trường hợp 30→29→thêm1→30 là hai POST embedding. CLI chỉ sinh nếu còn thiếu, không buộc gọi chat nếu tập đã đạt. Câu đầu vào vẫn fixture viết sẵn; nếu tự bật CLI, embedding và câu bổ sung mới đến từ provider. Kiểm thử triển khai chỉ MockTransport, chưa chứng minh luồng refill thật hoặc đúng ngữ nghĩa.

Kiểm chứng bổ sung CLI: 77 test B04/adapter/CLI passed; toàn repo 625 passed, 1 warning Starlette/httpx (173,32 giây). Build thành công. Eval offline providerCalls=0, retrieval 6/6, claim guard 12/12, injection 5 TP +3 TN. git diff --check đạt, chỉ cảnh báo LF/CRLF. Các test mới dùng adapter thật với MockTransport cho cả embedding/chat: thêm một câu đạt, thêm còn trùng một/hai vòng, generation HTTP 400, cấu hình sai trước client, input bất biến và ID bảng cosine theo vòng. Không gọi API thật hoặc đọc .env. File thay đổi lượt này: semantic_dedup_trial.py, semantic_dedup.py (observer bảng cặp tùy chọn), test_embedding_provider.py, tài liệu B04; giữ nguyên prompt_refill.py, provider.py và B01/B03.

## Kết quả thử B04 thật do người dùng xác minh

Nguồn ghi nhận: kết quả và review thủ công do người dùng cung cấp sau lượt triển khai CLI. Không gọi lại API hoặc tự xác minh lại bằng provider trong lượt cập nhật tài liệu này. Các ghi chú “chưa thử thật” ở phần lịch sử triển khai phía trên mô tả thời điểm kiểm thử offline, trước kết quả dưới đây.

- Đầu vào là tập 30 câu viết sẵn; vector lấy từ embedding Upstage thật, không phải vector giả. Không coi 30 câu đầu vào là model vừa sinh.
- Lọc bỏ p15 vì cosine(p13,p15)=0.906115, còn 29 câu. Review thủ công: p13 tìm tài liệu, p15 tìm đầu mối liên hệ; khác mục tiêu điều hướng nên có khả năng loại nhầm dù vượt ngưỡng 0.9.
- Model chat sinh bổ sung p31. Tập cuối có 30 câu, version 2.
- Có hai embedding calls và một generation call. Không suy số generation calls thành số HTTP attempts.
- Kiểm tra 435 cặp trong tập cuối; max cosine=0.846523, không còn lỗi validator. Các giá trị cosine ở đây ghi theo độ chính xác người dùng cung cấp.
- p31 qua validator nhưng cách diễn đạt “vỏ ấm gốm” chưa tự nhiên theo review thủ công. Qua validator không đồng nghĩa chất lượng ngôn ngữ tốt hoặc mọi câu đều đúng ngữ nghĩa.

Kết quả này ghi nhận luồng lọc → bổ sung → kiểm lại đã chạy trên một tập cụ thể. Chưa chứng nhận chất lượng ngôn ngữ/ngữ nghĩa toàn diện, accuracy model hoặc hoàn thành nghiệm thu UC-01. Không đổi ngưỡng 0.9, sửa câu hay chỉnh kết quả chạy thật để thành mẫu đạt. Không đưa key, toàn bộ dữ liệu .local hoặc output thật vào fixture trong repo; chỉ bổ sung bản ghi tóm tắt này.

## Phạm vi hiện hành: eval, review bổ sung và workspace

### Bộ đánh giá lọc trùng

`evals/b04-semantic-review.json` có 30 cặp tiếng Việt trên trà, xe đạp, Git, nấu ăn, thư viện, du lịch, cây cảnh, nhiếp ảnh và học ngoại ngữ. Nhãn same_meaning là positive; related_distinct và different_topic là negative. Nhãn người/AI soạn ban đầu, cần review độc lập; không gọi là ground truth hoặc báo accuracy đáng tin từ nhãn này. Giữ nguyên câu p13/p15 và bike-1/bike-2: trường hợp sau từng bị bỏ sót theo báo cáo người dùng, không tự gán cosine chưa được cung cấp.

Tái sử dụng CLI pair mode, không tạo CLI trùng. Chỉ questions[].text gửi embedding; ID, expected_pairs và observations không vào payload hoặc runtime service. `label_review` xuất cosine, decision và mismatch cho từng cặp có nhãn; `evaluation` có TP/FP/FN/TN, precision=TP/(TP+FP), recall=TP/(TP+FN), mẫu số 0 trả null. `evaluation.disagreements` dành cho người review. `pairs` vẫn lưu mọi cặp trong danh sách câu (kể cả cặp không gán nhãn), không đưa các cặp không nhãn vào mẫu số đánh giá. Không đổi ngưỡng 0.9 hay câu/nhãn để khớp điểm.

```powershell
$evalOutput = '.local/b04-eval-' + [guid]::NewGuid().ToString('N') + '.json'
.venv\Scripts\python.exe -m backend.semantic_dedup_trial --enable-provider --pairs-file evals/b04-semantic-review.json --output $evalOutput
$evalOutput
```

Lệnh opt-in một embedding POST cho 29 câu, không generation/review; key có sẵn trong môi trường tiến trình. Chưa chạy bộ này bằng API thật trong lượt triển khai. Không ghi đè báo cáo hoặc sửa file .local lần trước.

### Review câu bổ sung

`backend/prompt_review.py` dùng JSON client hiện có, schema gồm một judgment cho mỗi ID và năm tiêu chí pass/fail/uncertain: intent, natural_clear, useful_on_topic, grounded_presuppositions, distinct_meaning. Prompt review mô tả tiêu chí chung, không cấm riêng cụm “vỏ ấm gốm”. Bản ghi p31 trong test được **tái dựng từ fragment người dùng báo cáo**, không phải chép nguyên candidate thật. Stub gán fail cho diễn đạt để kiểm gate; không chứng minh model sẽ tự phát hiện lỗi. Cả lỗi diễn đạt lẫn tiền giả định được yêu cầu trong rubric.

Thứ tự: schema/validator ứng viên → review → nếu accepted thì embedding cả tập giữ+ứng viên → validator B03 toàn tập. Report tách rules (mã), rounds/final_pairs (embedding), reviews/review_calls (model-assisted hoặc fixture). Chỉ mọi tiêu chí pass mới nhận batch; fail loại cả batch và sinh batch mới trong vòng còn lại; uncertain/schema lỗi/provider lỗi/mất client đều không nhận batch, cuối budget trả needs_review. Không tự nối lại câu hoặc nới validator. Phiên bản mới chỉ có khi tất cả gate đã đạt. Review không duyệt toàn bộ 30 câu đầu vào và không thay thẩm định độc lập.

Mỗi vòng bổ sung tối đa 1 generation call và 1 review call, không repair lồng. Budget hai vòng: tối đa 2+2 JSON calls; mỗi call qua retry sẵn có tối đa 3 HTTP attempts, nên tối đa 12 chat HTTP attempts. Review output min(4000,max(800,150×số ứng viên)), riêng generation giữ trần cũ 12000/call. Usage review được ghi riêng; input/cost không suy ra từ trần output. Nếu schema ứng viên sai, không gọi review. Nếu review fail, không embedding batch đó. Embedding tối đa 3 calls / 6 POST (trần 120 câu). CLI --check-config đã báo thêm budget review; không có key/headers trong report.

### API và lưu trữ

Main app đăng ký `/api/b04/config`, `/api/b04/inputs`, `/api/b04/runs`. GET yêu cầu đăng nhập; POST nhập/chạy chỉ writer/admin, reviewer chỉ xem. Dùng middleware auth/CSRF/giới hạn body hiện có; không mở route public mới. Factory `create_app(..., embedding_factory=...)` và ai_client inject để test; runtime entry point tạo adapter chỉ khi có key, theo cơ chế cấu hình backend sẵn có. Không thêm cơ chế đọc secret; không chạy entry point nạp .env trong tests.

Brand workspace cũ không được tự chuyển thành B01. POST inputs kiểm B01+readiness+B03 rồi lưu BrandProfile/PromptSet snapshot và nhãn user_supplied/authored_fixture. Cùng ID/version nhưng khác nội dung bị 409 (kể cả BrandProfile). Màn hình chọn phiên bản đã nhập hoặc phiên bản đầu ra hợp lệ. Nhãn nguồn do người nhập khai báo; không coi đó là chứng cứ model sinh.

`backend/api/prompt_dedup.py` dùng Store.connect SQLite hiện có, thêm hai bảng b04_inputs/b04_runs bằng CREATE TABLE IF NOT EXISTS, không xóa/sửa dữ liệu cũ. Run lưu input snapshot, config, source/version, báo cáo và origin. Pending ghi trước calls; final ghi một lần; không có API sửa/xóa báo cáo. Chỉ passed mới insert phiên bản PromptSet mới; lỗi/rejected/needs_review giữ candidate trong report, không đưa vào bảng tập hợp lệ. Nếu version đầu ra đã tồn tại, báo needs_review/output_version_conflict thay vì ghi đè. Không tự publish bài.

Chống double-submit: request_id theo user + fingerprint input/budget/config bằng ràng buộc SQLite và BEGIN IMMEDIATE. Cùng yêu cầu trả run đã có/pending, không gọi lại, kể cả request_id mới. Không giữ lock trong lúc gọi provider. UI khóa nút bằng ref và state; API vẫn kiểm độc lập. Hiện không có nút ép retry cùng fingerprint: đây là chủ ý tránh chi phí lặp. Pending còn lại sau crash cần người vận hành đối chiếu; chưa có job recovery, không tự chạy lại. Workspace dùng chung theo mô hình repo, không phải tenant isolation. Khối lượng input qua API chịu giới hạn 64 KiB của app.

### Mở màn hình và checklist

Khởi động theo repo: `npm.cmd run dev`, đăng nhập writer hoặc admin, chọn **Công cụ → Lọc trùng prompt** (`http://localhost:5173/#prompt-dedup`). Sau build/start có thể mở `http://localhost:3001/#prompt-dedup`. Entry point hiện có nạp cấu hình ứng dụng; mở trang/nhập JSON không gọi provider. Chỉ nút Bắt đầu B04 với checkbox đồng ý mới gửi request chạy. CLI đánh giá vẫn chỉ đọc môi trường tiến trình, không nạp .env.

Nhập JSON của `data/runtime/b04-trial-brand.json` và `data/runtime/b04-trial-prompts.json`, khai báo Fixture viết sẵn để thử nội dung mẫu; không gán chúng là model vừa sinh. Có thể nhập dữ liệu B01 riêng. Component PromptGenerationPanel dùng chế độ xem suppliedResult/suppliedDedup, không sao chép thuật toán hoặc gọi generator 30 câu. Hiển thị model, ngưỡng, budget, timeout/retry; empty/pending/error/not_passed/needs_review/passed và lịch sử báo cáo. Bảng review hiện hiển thị JSON tiêu chí có cấu trúc, chưa có màn hình người review sửa nhãn/duyệt lại.

Checklist trước khi thử thật:
- Xác nhận role, cấu hình model và nhãn nguồn dữ liệu; kiểm JSON và chọn đúng ID/version.
- Xem ngân sách generation/review/embedding; giữ ngưỡng 0.9; chủ động đồng ý gửi dữ liệu rồi chạy.
- Bấm lặp/tải lại phải trả cùng run, không tăng calls; tải lịch sử sau lỗi mạng.
- Kiểm kept/removed, từng review judgment và input/version cũ; candidate thất bại không xuất hiện như tập hợp lệ.
- Review thủ công bất đồng p13/p15, bike-1/bike-2 và cách diễn đạt câu bổ sung; không coi passed là chất lượng toàn diện.

File mới phần này: embedding_evaluation.py, prompt_review.py, api/prompt_dedup.py, tests/test_b04_workspace.py, evals/b04-semantic-review.json, src/pages/PromptDedup.tsx. File chỉnh: app/auth/__main__ để nối dependency/quyền, semantic_dedup + CLI + demo/tests/fixture để thêm review gate, App/types/PromptGenerationPanel để tái sử dụng bảng, tài liệu này. Không đổi contract B01, generator/validator B03, publish hoặc B05.

Kiểm chứng phạm vi mới: 90 test B04/CLI/API riêng passed, toàn repo `npm.cmd test` **638 passed, 1 warning** Starlette/httpx (64,58 giây); build TypeScript/Vite thành công. `npm.cmd run eval`: providerCalls=0, retrieval 6/6, claim guard 12/12, injection 5 TP +3 TN; số đo fixture, không phải model performance. `git diff --check` đạt (cảnh báo LF/CRLF). B01, backend/prompt_generation.py và provider.py không có diff. Không đọc .env, gọi provider thật, stage/commit/push trong lượt này.

Chưa kiểm chứng: đánh giá 30 cặp bằng embedding thật; chất lượng review model (đặc biệt wording/tiền giả định p31); tương tác trình duyệt của màn hình mới; recovery khi tiến trình crash và khả năng vận hành ở tải lớn. Luồng API→service→SQLite, phân quyền, idempotency đồng thời và review gate đã được test offline, không gọi đó là nghiệm thu toàn bộ B04/UC-01. Lần thử thật p31/version 2 được ghi trước khi thêm review gate, không sửa hoặc tái diễn giải là đã qua bước review mới.

Báo cáo reviews còn giữ candidates đã qua schema để người review đọc được câu bị chặn; đây là dữ liệu tạm trong báo cáo, không phải PromptSet được công nhận. Sau bổ sung này đã chạy lại toàn bộ: 638 passed, 1 warning (65,68 giây), build/eval thành công, git diff --check đạt. Fixture demo được tạo lại bằng service với review giả gắn origin=fixture, không sửa output thật.
