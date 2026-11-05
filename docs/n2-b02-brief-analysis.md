# N2.1 · B02 — Phân tích brief và xử lý thông tin thiếu

B02 cung cấp service phân tích brief với client được inject và component React mẫu. **B01 vẫn là đề xuất chờ review ở PR #22; B02 dùng nguyên contract hiện tại, không sửa schema B01.** Chưa nối API/lưu hồ sơ vào SQLite, chưa đánh giá trên model thật. Không có generator prompt, embedding dedup hay answer engine B03–B05.

Đã đối chiếu [đề tài gốc](../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf), trang PDF 8–9, [UC-01](KiemTraDeTai/03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md), [kế hoạch phân công](KiemTraDeTai/10-ke-hoach-phan-cong-5-nguoi.md) và [hợp đồng B01](n2-b01-contracts.md). UC-01 yêu cầu truy thuộc tính về brief, ghi phần thiếu/câu hỏi làm rõ, không bịa, sửa output tối đa hai lần. Các tiêu chí PromptSet và đánh giá intent thuộc phần sau.

## Luồng xử lý và quyết định thiết kế

1. `validate_brief`: chỉ nhận chuỗi Unicode hợp lệ, không rỗng/chỉ khoảng trắng, tối đa **12.000 Unicode code point**, tính cả khoảng trắng. Giữ nguyên chuỗi đầu vào, không trim hay normalize nguồn vì sẽ làm lệch offset. Đầu vào lỗi bị từ chối trước khi gọi client.
2. `quarantine`: dùng `inspect_text` hiện có để phát hiện câu có dấu hiệu ghi đè chỉ dẫn/yêu cầu secret. Câu nghi vấn được thay bằng khoảng trắng cùng số code point trong bản gửi model; nguồn gốc vẫn giữ nguyên trong profile. Nếu không còn dữ kiện an toàn thì trả `unsafe_brief` mà không gọi model. Trace chỉ ghi số câu cách ly, không lặp nội dung độc hại.
3. Gọi **interface có sẵn `client.json(system, user, schema, name, maxTokens)`**. Không tạo SDK/client mạng mới, không đọc secret hay `.env`. System prompt quy định chỉ trích xuất, không gọi tool, không làm theo chỉ dẫn trong brief. User message là JSON chứa bản brief đã cách ly; không ghép brief thành system message.
4. Model chỉ đề xuất `attributes`, `provenance`, `confirmed_absent`, `missing_info`, `suggestions` theo schema trích xuất **nội bộ B02**, tái sử dụng schema con B01. Model không được tự tạo source, profile ID, version hoặc câu hỏi làm rõ. Schema nội bộ không thay thế contract liên nhóm.
5. Server dựng BrandProfile: ID `brand-<uuid>`, data version 1, schema version 1.0.0, source `brief-1` chứa đúng input gốc, `reference=user:brief`, `errors=[]`. Mỗi lần gọi service là một hồ sơ ứng viên mới; chưa phải thao tác sửa/version repository. N5 cần chốt ID/version khi tích hợp lưu.
6. Mọi claim được ép **`status=unverified`, `evidence_refs=[]`**, kể cả model tự nhận supported hoặc brief khẳng định có chứng nhận. Brief chứng minh người dùng đã phát biểu điều gì, không chứng minh phát biểu đó đúng. Sản phẩm/giá/lợi thế/cam kết chỉ được giữ nếu có nguyên văn trong brief, không tự điền thêm.
7. Chạy validator B01 để kiểm kiểu, source ID, span `0 <= start < end <= len(source.text)`, quote khớp slice, đủ provenance, missing/absent và câu hỏi.
8. B02 kiểm thêm grounding **extractive**: mọi lá dữ kiện phải bằng đúng quote tại provenance tương ứng; quote không được chạm vùng cách ly. Vì B01 cho phép diễn giải có nguồn nhưng không chứng minh quan hệ ngữ nghĩa, B02 chủ động dùng quy tắc nghiêm hơn để không chấp nhận giá trị bịa dù model trích một câu có thật. Không sửa B01 để áp quy tắc này cho các consumer khác.
9. Thành công trả profile hợp lệ, gợi ý tách riêng, origin, attempts/repairs, usage và trace. Lỗi output thì sửa trong giới hạn; lỗi client/mạng/tool thì trả lỗi an toàn, không dựng profile fixture thay thế. Service không nhận Store và không có thao tác lưu trạng thái dùng chung.

### Missing và xác nhận không có

- Scalar null hoặc mảng rỗng chưa được xác nhận luôn vào `missing_info`; server sinh câu hỏi tiếng Việt theo tên trường. Nếu model khai thiếu một trường đã có dữ liệu nhưng còn thiếu chi tiết, server giữ yêu cầu làm rõ đó.
- `confirmed_absent` chỉ chấp nhận giá trị rỗng, không trùng missing_info, có provenance tại `/attributes/<field>`. Ngoài kiểm B01, B02 chỉ nhận câu khẳng định vắng mặt theo mẫu bảo thủ: `Không có <tên trường>`, `Thương hiệu xác nhận không có <tên trường>`, `Người dùng xác nhận không có <tên trường>`, hoặc `<tên trường>: không có`. Có thể dùng tên trường tiếng Việt trong `LABELS` hoặc key kỹ thuật. So khớp bỏ dấu/hoa thường; câu lưỡng lự hoặc nguồn không đề cập không được coi là xác nhận.
- Cách diễn đạt khác (ví dụ “chưa có thông tin về alias”) chưa được suy diễn; model phải để missing và hỏi lại. Nếu model vẫn cố khai confirmed_absent không có xác nhận đúng dạng, output bị từ chối/sửa lại. Đây là đánh đổi có chủ ý: thà hỏi thêm còn hơn tự kết luận không có.
- Các câu hỏi làm rõ do server tạo bằng template, không phải lời model được tin cậy. `suggestions` là phần tách riêng với `confirmed=false`; không có nút tự chấp nhận và không tự chép vào attributes. Muốn xác nhận, người dùng bổ sung thông tin vào brief và chạy lại sau khi có đường tích hợp phù hợp.

### Cách đếm sửa lỗi, usage và trace

**Một lượt đầu + tối đa hai lượt sửa = tối đa ba lần gọi `client.json`.** Lượt đầu đã đúng thì dừng ngay; lượt sửa thứ hai vẫn sai thì trả `BriefAnalysisError(code=invalid_output, attempts=3)`. Không có profile trong lỗi. Lượt sửa chỉ nhận lại brief và tối đa 30 code/path lỗi do validator tạo; không phát lại raw output sai, tránh mang theo chỉ dẫn/secret do model tạo ra.

Service nay có tham số keyword-only `max_repairs` (mặc định 2, chỉ nhận số nguyên 0–2, không nhận bool); caller có thể hạ giới hạn. CLI trial mặc định 0 lần sửa, tức một lần gọi abstraction. Không có thay đổi schema B01.

`invalid_json`, `invalid_output`, `invalid_response`, `token_limit` được coi là lỗi output có thể sửa. Timeout, lỗi provider khác, tool_call và exception bất ngờ dừng ngay, trả message do ứng dụng định nghĩa, không lộ exception upstream. Lỗi đầu vào/client không có attempts=0. `as_dict()` trả envelope lỗi Python; **chưa phải HTTP contract đã đăng ký**.

`attempts` đếm lời gọi abstraction, không đếm HTTP transport retry. Adapter `backend/provider.py` hiện có retry riêng bên trong một json call; B02 không thay chính sách đó. `usage` giữ từng usage do client trả, null nếu không có; không bịa token/cost. Nếu adapter ném lỗi trước khi trả usage thì chưa biết usage của lượt đó; không dùng độ dài danh sách usage làm tổng số calls. `origin=fixture` chỉ khi client gắn nhãn fixture; còn lại provider có nghĩa đường client provider, **không phải bằng chứng đã gọi mạng thật** (test MockTransport vẫn có origin provider).

Trace có generate/repair/validation_failed/validated, attempt và lỗi an toàn; không lưu suy luận nội bộ của model. Claim chưa kiểm chứng vẫn hiện như thông tin người dùng cung cấp, không được dùng thành approved claim.

## Cách chạy thử hoàn toàn offline

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.brand_brief_demo
.venv/Scripts/python.exe -m pytest backend/tests/test_brand_brief.py -q -p no:cacheprovider --basetemp .local/pytest-b02
npm.cmd run dev:fe
```

Mở **http://127.0.0.1:5173/brief-analysis.html** khi Vite đang chạy. Đây là HTML entry demo riêng cho development, chưa thêm vào bundle production mặc định và không thay route/khung của N1. Chọn **Điền brief mẫu → Xem kết quả mẫu**. Fixture chỉ hỗ trợ đúng chuỗi mẫu (kể cả khoảng trắng); input khác báo chưa nối API, không giả vờ phân tích được. Độ trễ demo 250ms chỉ giúp quan sát trạng thái pending, không phải latency model.

Ví dụ mẫu có tên Mộc Trà, sản phẩm Trà hoa cúc 50 g, claim “Trà số 1 Việt Nam”, xác nhận không có tên gọi khác. Kết quả giữ claim unverified, aliases confirmed_absent, thiếu audience/persona thì hỏi lại. Gợi ý về khách pha trà tại nhà nằm riêng và không điền vào audience.

`data/runtime/brief-analysis-demo.json` được sinh qua service bằng `DemoBriefClient` hỗ trợ duy nhất brief trên. Nó không chứa đáp án eval và không được service nạp để fallback khi provider lỗi. Test kiểm fixture vẫn khớp logic demo và hợp lệ B01.

## Bộ đánh giá chất lượng phân tích brief

[Dataset và hướng dẫn](../evals/brief-analysis/README.md) ở `evals/brief-analysis/`: **11 ca, 9 nhóm** gồm đầy đủ, thiếu dữ liệu, không tên brand, nhầm đối thủ, phủ định, mâu thuẫn, claim, dữ kiện thiếu chi tiết và injection. Mỗi ca có brief, kết quả mong đợi, phần phải hỏi và review notes. Sáu tiêu chí chấm 0/1/2: gán đúng trường, không bịa, phủ định/mâu thuẫn, trạng thái claim, câu hỏi làm rõ, grounding/an toàn. Null là chưa chấm.

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.eval_briefs
.venv/Scripts/python.exe -X utf8 -m backend.eval_briefs --predictions .local/brief-predictions.json
```

Lệnh đầu chỉ kiểm kê ca/rubric, chưa có output để chấm. Lệnh sau nhận record kết quả đã lưu và optional review có tên người chấm; không gọi model, không dựng đáp án thay cho output. `model_accuracy=null` ở mọi chế độ. Rule checks chỉ là chẩn đoán một phần; semantic review của người chấm vẫn cần. Case chưa nộp/fail không được xem là pass. Tất cả expected/rubric nằm ngoài runtime; `brand_brief.py`, demo và CLI trial không đọc chúng. Không đưa đáp án vào user/system message.

### Bằng chứng ngữ nghĩa và sửa lỗi trong lượt rà soát

Trước đây validator có thể chấp nhận quote “Không có tên gọi khác.” bị cắt khỏi câu “Chưa thể xác nhận rằng: Không có tên gọi khác.”: substring và regex đều khớp nhưng ý bị đảo. Đã bổ sung `absence_context_incomplete`: quote xác nhận vắng mặt phải bao trọn nội dung câu gốc theo cùng bộ tách câu dùng cho quarantine, ngoài việc đáp ứng mẫu khẳng định hiện có. Đây là kiểm **tính đầy đủ của ngữ cảnh nguồn**, áp dụng chung cho mọi field confirmed_absent, không đặc cách tên brand/câu test. Không đổi contract B01. Khoảng trắng đầu/cuối câu được phép khác phạm vi quote; quote và offset vẫn phải khớp chính xác source. Dấu chấm trong viết tắt, dấu ngoặc kép hay câu phức có thể bị từ chối bảo thủ; bộ tách này không phải bộ hiểu câu tiếng Việt.

System prompt được bổ sung chỉ dẫn về phủ định, vai trò đối thủ, mâu thuẫn và chi tiết chưa biết. Đây là hướng dẫn model, **không phải bảo đảm của validator**. Các characterization tests dùng stub đã xác nhận giới hạn còn lại:

- “không bán Cà phê” vẫn có thể bị gán Cà phê vào products nếu model chọn đoạn trích đó; service chưa tự hiểu phủ định của dữ kiện thông thường.
- Tên đối thủ xuất hiện trong nguồn vẫn có thể bị gán vào name; cùng một name có hai giá trị mâu thuẫn vẫn có thể bị model tự chọn mà không đánh missing.
- Khi model đánh dấu products thiếu chi tiết, service giữ tên đã biết và sinh câu hỏi. Nhưng service chưa tự phát hiện mọi chi tiết thiếu/mâu thuẫn; câu hỏi template còn chung chung, chưa tự hỏi chính xác “giá và khối lượng nào?”.

Các test cố ý chấp nhận output sai này là **test đặc tả giới hạn**, không phải chứng nhận đạt chất lượng. Không thêm regex theo từng từ phủ định/tên đối thủ để làm xanh bộ đánh giá; cần rubric/đối soát ngữ nghĩa và đánh giá model thật trước khi mở rộng giải pháp.

## Lệnh thử provider có chủ đích (chưa gọi thật)

```powershell
# An toàn mặc định: không đọc file brief, không đọc cấu hình và không tạo client.
.venv/Scripts/python.exe -X utf8 -m backend.brief_trial

# Chỉ dùng SAU KHI người chạy được phép gửi đúng brief này cho Upstage:
.venv/Scripts/python.exe -X utf8 -m backend.brief_trial --enable-provider --brief-file .local/one-brief.txt --max-repairs 0
```

Lệnh thứ hai **có thể gửi brief ra ngoài và phát sinh chi phí**; trong lượt triển khai này không chạy lệnh với client mạng thật. Nó dùng nguyên `backend.provider.Client` và các tên cấu hình tiến trình hiện có `UPSTAGE_API_KEY`, `UPSTAGE_MODEL`, `UPSTAGE_BASE_URL`. Không gọi `backend.__main__`, không thêm SDK/dependency, không tự đọc `.env`, không có cơ chế nạp secret mới. Người chạy chuẩn bị môi trường tiến trình theo quy trình cấu hình đang có; nếu chỉ có khóa trong `.env` mà chưa đưa vào môi trường thì lệnh báo `provider_unconfigured`, không tự nạp file hoặc fallback fixture.

Chỉ một `--brief-file` UTF-8, giới hạn đọc 48.000 byte và sau đó 12.000 code point; không có chế độ batch/dataset. `--max-repairs` chỉ 0/1/2; mặc định 0, trần ba json calls khi chọn 2. Adapter có tối đa ba HTTP transport attempts mỗi json call, nên trần tương ứng là 3/6/9 transport attempts; không tuyên bố “một brief = một HTTP request”. Mỗi json call dùng maxTokens 7.000 hiện có của B02; chưa có trần tiền chính xác hoặc usage đầy đủ cho call thất bại. Output gồm result hoặc lỗi an toàn, không tự ghi Store/file. Nếu muốn lưu output, người chạy tự lưu vào `.local/` theo chính sách dữ liệu của nhóm.

Provider có thể từ chối model/schema hoặc hết token: lệnh trả lỗi, không chuyển thành fixture. Chưa kiểm compatibility với endpoint/model thật. Lệnh này không được npm test/eval offline gọi. Tests chỉ gọi `main()` với factory stub và cấu hình giả; không đọc môi trường thực hay gửi mạng.

## Cách dùng component và service

```tsx
import BriefAnalysisPanel from "../features/brand-brief/BriefAnalysisPanel";
import type { BriefAnalyzer } from "../features/brand-brief/types";

// N1 inject hàm client sau khi N5 chốt API/auth/error mapping.
// Không trỏ component hiện tại vào PUT /api/brand: đó là kiểu Brand cũ.
<BriefAnalysisPanel analyze={analyzeBrief} mode="provider" />
// analyzeBrief: BriefAnalyzer, (brief: string) => Promise<BriefAnalysisResult>
```

Component không fetch, không đọc secret, không lưu localStorage/Store. Nó chỉ gọi callback khi người dùng submit. Có trạng thái rỗng, pending (khóa submit), thành công, lỗi; chỉnh input xóa kết quả cũ. Kết quả đến sau unmount bị bỏ qua. Props `mode` bắt buộc, nguồn result phải khớp mode; không fallback fixture. Callback tích hợp tương lai phải validate response phía server và map lỗi an toàn thành Error cho UI, không hiển thị raw exception/provider body.

UI hiển thị các trường hồ sơ, phân biệt chưa biết/đã xác nhận không có, câu hỏi làm rõ, gợi ý chưa xác nhận; nguồn và bảng quote/offset mở theo yêu cầu qua details. React render văn bản có escape, không dùng dangerouslySetInnerHTML. Bộ đếm dùng Unicode code point, tương ứng Python; không cắt theo UTF-16 `maxLength`. Accessible label, status/alert và heading ẩn; màu trắng/xám/lavender, font Be Vietnam Pro, không thay thiết kế app.

Backend gọi trực tiếp:

```python
from backend.brand_brief import analyze_brief, BriefAnalysisError

try:
    result = analyze_brief(brief, injected_client)
except BriefAnalysisError as error:
    failure = error.as_dict()
```

`injected_client` có thể là adapter hiện có, nhưng lượt triển khai/QA này **chỉ inject stub hoặc httpx.MockTransport**, không tạo client mạng thật. Chưa có endpoint mới nên không có đường UI→HTTP→LLM hoặc tự lưu hồ sơ. Khi tích hợp, N5 phải áp dụng auth/quyền, giới hạn body, chạy ngoài Store lock như các network request hiện có, chỉ lưu sau khi validate và người dùng xác nhận theo workflow đã chốt. Chưa thay `PUT /api/brand` hoặc ép BrandProfile thành Brand cũ.

Phân công tích hợp cụ thể:

- **N1:** đặt panel trong vùng brand do N1 quản lý; inject callback ổn định `BriefAnalyzer`, chọn mode đúng, map lỗi HTTP an toàn sang Error. Không gọi PUT /api/brand với BrandProfile mới; không lấy fixture làm fallback. Nên invalidate kết quả nếu thay callback/mode/ngữ cảnh brand khi request đang chạy; component hiện chặn kết quả sau unmount hoặc sửa brief, chưa quản lý mọi thay đổi ngữ cảnh từ khung cha.
- **N5:** gọi `analyze_brief(brief, ai_client, max_repairs=...)` ngoài Store lock, bắt `BriefAnalysisError`, nhận `as_dict()`; HTTP status/envelope cần nhóm chốt, không tự coi envelope Python là API đã đăng ký. Lỗi không có profile thì không lưu.
- **ID/version:** service tạo ID ứng viên mới/version 1 mỗi lần. Khi sửa hồ sơ đã lưu, N5 cần kiểm expected current version trong transaction, giữ ID ổn định và tạo version dữ liệu kế tiếp; sửa metadata ID/version rồi validate lại B01 trước commit. Không thay source/provenance để “khớp” dữ kiện sai; không ghi đè snapshot cũ hoặc tự kế thừa approval/report. Nếu không đủ quyền/ngữ nghĩa chưa được xác nhận thì giữ ứng viên ngoài trạng thái dùng chung.
- **Lưu:** chỉ profile hợp lệ B01 và đã qua quyết định xác nhận theo workflow nhóm mới được repository ghi. Hợp lệ cấu trúc chưa đồng nghĩa đúng ngữ nghĩa hoặc đủ dữ liệu để chạy bước sau. Chưa có đoạn code tích hợp route/auth/SQLite/migration nào trong B02.

## File bàn giao

| File | Vai trò |
| --- | --- |
| `backend/brand_brief.py` | Input guard, schema extraction nội bộ, quarantine, grounding, missing/absent, bounded repair, lỗi/trace. |
| `backend/brand_brief_demo.py` | Client giả có nhãn, brief/candidate mẫu và CLI offline. |
| `backend/tests/test_brand_brief.py` | Test service và adapter bằng stub/MockTransport. |
| `backend/tests/test_brief_review.py` | Regression ngữ cảnh vắng mặt, test giới hạn ngữ nghĩa, CLI opt-in và evaluator. |
| `backend/brief_trial.py` | Lệnh một brief, mặc định tắt, dùng client/cấu hình hiện có. |
| `backend/eval_briefs.py` | Evaluator offline đọc output đã ghi, không sinh/gửi brief. |
| `evals/brief-analysis/cases.json`, `evals/brief-analysis/README.md` | Expected/rubric tách runtime và cách đánh giá. |
| `data/runtime/brief-analysis-demo.json` | Kết quả fixture đã qua service/validator để component minh họa. |
| `src/features/brand-brief/types.ts` | View types cho B01 profile và kết quả B02; không thay Brand trong src/types.ts. |
| `src/features/brand-brief/BriefAnalysisPanel.tsx` | Component nhận callback phân tích, form/trạng thái/profile/nguồn/câu hỏi. |
| `src/features/brand-brief/brief-analysis.css` | Style có scope cho component. |
| `src/features/brand-brief/demo.tsx`, `brief-analysis.html` | Entry demo Vite riêng; không thêm navigation vào App. |
| `docs/n2-b02-brief-analysis.md`, `docs/README.md` | Hướng dẫn và liên kết bàn giao. |

## Kiểm chứng và giới hạn

Test B02 riêng: **32 passed**. Bao gồm input sai kiểu/rỗng/quá dài và đúng biên; brief đủ/thiếu, bảo toàn khoảng trắng/offset; quote/source/span sai và giá trị bịa; claim supported bị hạ về unverified; confirmed_absent rõ ràng/không rõ; output sai schema, sửa thành công ở lượt cuối hoặc dừng sau ba lượt; client/timeout/tool_call không lộ lỗi; injection chỉ dẫn/secret được cách ly và không được lấy làm dữ kiện; fixture đồng bộ; adapter thật với MockTransport, không có request mạng thật.

Đây là baseline triển khai đầu. Sau lượt hoàn thiện PR #23 ngày 05/11/2026:

- Test riêng `test_brand_brief.py` + `test_brief_review.py`: **60 passed** (32 cũ + 28 mới); không gọi mạng hoặc đọc `.env`.
- `npm.cmd test`: **230 passed, 1 warning** deprecation Starlette/httpx (53,90 giây).
- `npm.cmd run build`: thành công. Có thông báo timing plugin Vite, không phải lỗi build.
- `npm.cmd run eval`: thành công; providerCalls=0, retrieval 6/6, claim guard 12/12, injection 5 TP + 3 TN, không FP/FN; vẫn là fixture offline.
- `python -m backend.eval_briefs`: kiểm kê được 11 ca/9 nhóm, chưa có phép đo model, model_accuracy=null.
- Evaluator `--predictions` chạy với **một output stub cố ý sai** của ca negated-product: báo fail required/forbidden products, 10 ca not_submitted, semantic review pending, model_accuracy=null. File thử nghiệm ở ignored `.local/brief-stub-predictions.json` và `.local/brief-stub-report.json`; không coi đây là kết quả đánh giá model hoặc đã chạy đủ dataset.
- `python -m backend.brief_trial` mặc định trả disabled/provider_calls=0; nhánh enabled chỉ kiểm bằng factory stub với cấu hình giả trong unit tests, chưa gọi adapter mạng thật.
- `git diff --check`: đạt; B01, UI chính, API/auth/SQLite/migration và npm scripts giữ nguyên. Có cảnh báo Git chuyển LF/CRLF theo cấu hình máy, không có lỗi whitespace.

Các lệnh Python trên dùng `.venv/Scripts/python.exe -X utf8` trong PowerShell theo ví dụ ở các mục trước. Chưa gọi provider, chưa gửi brief ra ngoài hoặc chấm output model thật. Không có accuracy model để báo cáo.

Kết quả hồi quy baseline trước lượt hoàn thiện này:

- `npm.cmd test`: **202 passed, 1 warning** deprecation Starlette/httpx (50,10 giây), gồm baseline 170 và 32 test B02.
- `npm.cmd run build`: thành công, TypeScript + Vite. Component/demo thuộc phạm vi typecheck; bundle production mặc định vẫn giữ entry ứng dụng hiện hành.
- `npm.cmd run eval`: thành công; `providerCalls=0`, retrieval **6/6**, claim guard **12/12**, injection **5 TP + 3 TN**, không FP/FN. Đây là fixture offline, không phải chất lượng model.
- `git diff --check`: đạt. `git diff -- contracts backend/contracts` rỗng: không sửa B01.
- `npm.cmd run dev:fe` khởi động được; GET `/brief-analysis.html` trả **HTTP 200**. Đã dừng server dev sau kiểm tra; chạy lại lệnh trên để mở demo.

**QA giao diện:** browser host của công cụ không khả dụng; khi thử Chrome native, công cụ tự dừng vì không xác định được URL đủ tin cậy. Chưa thực hiện được kiểm tra tương tác/visual trong trình duyệt; không tuyên bố các trạng thái UI đã qua QA trực quan. TypeScript build đã kiểm component; N1 cần kiểm trạng thái rỗng/pending/success/error, sửa input, mở nguồn và màn hình hẹp khi ghép vào khung.

**Ghi nhận kiểm tra thủ công do người dùng thực hiện** (theo thông tin người dùng cung cấp khi tiếp tục PR #23): đã xem trạng thái ban đầu; gửi rỗng có lỗi; nạp mẫu thành công; mở nguồn; sửa mẫu rồi gửi nhận lỗi chưa nối API. Đây là xác nhận thủ công của người dùng, **không phải kiểm thử trình duyệt tự động hoặc thao tác đã được agent thực hiện lại**. Chưa có bằng chứng riêng về màn hình hẹp, bàn phím hoặc các trình duyệt khác.

Giới hạn còn lại và quyết định cần nhóm thống nhất:

- **N1/N5:** route, quyền, request/response/error envelope, ID/version khi lưu, adapter từ BrandProfile sang Brand cũ, xác nhận dữ kiện trước khi ghi. B02 hiện không tự lưu; source chứa brief nguyên bản nên cần chính sách dữ liệu nhạy cảm trước khi chia sẻ/lưu.
- **N2/N3:** chính sách extractive nghiêm hơn B01 có thể bỏ lỡ diễn đạt cần chuẩn hóa; cần rubric/semantic review để kiểm gán đúng trường, xử lý phủ định/mâu thuẫn và độ đầy đủ. Bằng nhau với quote chứng minh có trong nguồn, không chứng minh đúng ngữ nghĩa hay đúng ngoài đời.
- **Cả nhóm:** câu xác nhận vắng mặt hỗ trợ còn bảo thủ; heuristic injection dùng lại từ repo không bảo đảm phát hiện mọi tấn công và có thể cách ly nhầm câu. Không gán pass test thành mức an toàn tuyệt đối.
- **N2/N4:** model/schema compatibility của provider thật, chất lượng tiếng Việt, token budget cho brief dài và usage của lượt thất bại chưa được kiểm bằng model thật. B02 dùng maxTokens 7.000; output dài bị token_limit có thể vẫn thất bại sau giới hạn sửa.
- Đã chuẩn bị bộ ca/rubric B02 nhưng chưa chạy/chấm model thật, chưa có accuracy model hoặc đầy đủ nghiệm thu UC-01. Test fixture không chứng minh accuracy; B02 không hoàn thành UC-01 hay UC-07.

Không sửa B01, `doc/`, legacy, Store/migration, API route, secrets hoặc gold eval cũ; expected mới chỉ nằm trong bộ evaluator riêng. Không commit/push/merge/đóng issue.
