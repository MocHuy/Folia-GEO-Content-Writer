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

## File bàn giao

| File | Vai trò |
| --- | --- |
| `backend/brand_brief.py` | Input guard, schema extraction nội bộ, quarantine, grounding, missing/absent, bounded repair, lỗi/trace. |
| `backend/brand_brief_demo.py` | Client giả có nhãn, brief/candidate mẫu và CLI offline. |
| `backend/tests/test_brand_brief.py` | Test service và adapter bằng stub/MockTransport. |
| `data/runtime/brief-analysis-demo.json` | Kết quả fixture đã qua service/validator để component minh họa. |
| `src/features/brand-brief/types.ts` | View types cho B01 profile và kết quả B02; không thay Brand trong src/types.ts. |
| `src/features/brand-brief/BriefAnalysisPanel.tsx` | Component nhận callback phân tích, form/trạng thái/profile/nguồn/câu hỏi. |
| `src/features/brand-brief/brief-analysis.css` | Style có scope cho component. |
| `src/features/brand-brief/demo.tsx`, `brief-analysis.html` | Entry demo Vite riêng; không thêm navigation vào App. |
| `docs/n2-b02-brief-analysis.md`, `docs/README.md` | Hướng dẫn và liên kết bàn giao. |

## Kiểm chứng và giới hạn

Test B02 riêng: **32 passed**. Bao gồm input sai kiểu/rỗng/quá dài và đúng biên; brief đủ/thiếu, bảo toàn khoảng trắng/offset; quote/source/span sai và giá trị bịa; claim supported bị hạ về unverified; confirmed_absent rõ ràng/không rõ; output sai schema, sửa thành công ở lượt cuối hoặc dừng sau ba lượt; client/timeout/tool_call không lộ lỗi; injection chỉ dẫn/secret được cách ly và không được lấy làm dữ kiện; fixture đồng bộ; adapter thật với MockTransport, không có request mạng thật.

Kết quả hồi quy cuối ngày 05/11/2026:

- `npm.cmd test`: **202 passed, 1 warning** deprecation Starlette/httpx (50,10 giây), gồm baseline 170 và 32 test B02.
- `npm.cmd run build`: thành công, TypeScript + Vite. Component/demo thuộc phạm vi typecheck; bundle production mặc định vẫn giữ entry ứng dụng hiện hành.
- `npm.cmd run eval`: thành công; `providerCalls=0`, retrieval **6/6**, claim guard **12/12**, injection **5 TP + 3 TN**, không FP/FN. Đây là fixture offline, không phải chất lượng model.
- `git diff --check`: đạt. `git diff -- contracts backend/contracts` rỗng: không sửa B01.
- `npm.cmd run dev:fe` khởi động được; GET `/brief-analysis.html` trả **HTTP 200**. Đã dừng server dev sau kiểm tra; chạy lại lệnh trên để mở demo.

**QA giao diện:** browser host của công cụ không khả dụng; khi thử Chrome native, công cụ tự dừng vì không xác định được URL đủ tin cậy. Chưa thực hiện được kiểm tra tương tác/visual trong trình duyệt; không tuyên bố các trạng thái UI đã qua QA trực quan. TypeScript build đã kiểm component; N1 cần kiểm trạng thái rỗng/pending/success/error, sửa input, mở nguồn và màn hình hẹp khi ghép vào khung.

Giới hạn còn lại và quyết định cần nhóm thống nhất:

- **N1/N5:** route, quyền, request/response/error envelope, ID/version khi lưu, adapter từ BrandProfile sang Brand cũ, xác nhận dữ kiện trước khi ghi. B02 hiện không tự lưu; source chứa brief nguyên bản nên cần chính sách dữ liệu nhạy cảm trước khi chia sẻ/lưu.
- **N2/N3:** chính sách extractive nghiêm hơn B01 có thể bỏ lỡ diễn đạt cần chuẩn hóa; cần rubric/semantic review để kiểm gán đúng trường, xử lý phủ định/mâu thuẫn và độ đầy đủ. Bằng nhau với quote chứng minh có trong nguồn, không chứng minh đúng ngữ nghĩa hay đúng ngoài đời.
- **Cả nhóm:** câu xác nhận vắng mặt hỗ trợ còn bảo thủ; heuristic injection dùng lại từ repo không bảo đảm phát hiện mọi tấn công và có thể cách ly nhầm câu. Không gán pass test thành mức an toàn tuyệt đối.
- **N2/N4:** model/schema compatibility của provider thật, chất lượng tiếng Việt, token budget cho brief dài và usage của lượt thất bại chưa được kiểm bằng model thật. B02 dùng maxTokens 7.000; output dài bị token_limit có thể vẫn thất bại sau giới hạn sửa.
- Không có bộ đánh giá chất lượng model hoặc đầy đủ năm case nghiệm thu UC-01. Test fixture không chứng minh accuracy; B02 không hoàn thành UC-01 hay UC-07.

Không sửa B01, `doc/`, legacy, Store/migration, API route, secrets hoặc đáp án eval; không commit/push/merge/đóng issue.
