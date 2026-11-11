# Contract N5 cho N1–N4

Ngày 05/11/2026. API dưới đây đã được đăng ký ở backend, dùng cookie đăng nhập hiện tại. Mutation chỉ nhận localhost/origin hợp lệ và JSON ≤64 KiB. Không có endpoint để người dùng tự gửi báo cáo Editor “đạt”. Nguồn đáp án `evals/` không được đưa vào runtime.

**Cập nhật 06/11:** đã mở EditorReview v2 và thêm API phân tích/lưu/kích hoạt BrandProfile. Xem [bàn giao tích hợp mới](integration-2026-11-06.md) để biết endpoint, optimistic version/hash, migration và hướng dẫn WordPress.

## Luồng frontend/API cho N1

| Endpoint | Quyền | Body/đầu ra chính |
| --- | --- | --- |
| `GET /api/articles/:id/revisions` | Đã đăng nhập | `{currentRevisionId, items: ArticleRevision[]}` |
| `GET /api/articles/:id/revisions/:revisionId` | Đã đăng nhập | Bản nội dung/brand bất biến |
| `GET /api/brand/schema-profile` | Đã đăng nhập | Author/publisher đang cấu hình |
| `PUT /api/brand/schema-profile` | Admin | `{author, publisher}`; invalidates báo cáo và duyệt cũ |
| `POST /api/articles/:id/structure` | Writer | `{revisionId, faq: [{question,answer}], steps: [{name,text}]}`; khớp nguyên văn đoạn đang hiển thị, tạo revision mới, cần kiểm lại |
| `GET /api/articles/:id/schema` | Đã đăng nhập | SchemaResult, hoặc lý do chưa có |
| `POST /api/articles/:id/schema` | Writer | `{revisionId, mode?: "deterministic" | "ai", candidate?: object}`; mặc định offline, `ai` cần provider |
| `POST /api/articles/:id/submit` | Writer | `{revisionId}` → `{submissionId, revisionId, gateReasons}`; vẫn cho gửi để reviewer đọc lỗi |
| `GET /api/articles/:id/submission` | Đã đăng nhập | Current revision/submission/approval, gateReasons, immutable snapshots và decisions |
| `POST /api/articles/:id/withdraw` | Tác giả/writer | `{revisionId, submissionId}` |
| `POST /api/articles/:id/decide` | Reviewer | `{revisionId, submissionId, decision:"approve"|"reject", reason}`; reason 5–1.000 ký tự |
| `GET /api/wordpress/publication-config` | Đã đăng nhập | Site allowlist sẵn sàng, lỗi cấu hình, cờ fixture, ngưỡng Editor |
| `POST /api/articles/:id/publication` | Writer | PublishAction bên dưới → job có `payload`, `payloadHash`, `state` |
| `GET /api/articles/:id/publication` | Đã đăng nhập | Danh sách publication job/remote status của bài, dùng khi mở lại UI |
| `GET /api/publication-jobs/:jobId` | Đã đăng nhập | Job, kết quả, lỗi và attempts |
| `POST /api/publication-jobs/:jobId/confirm` | Reviewer | `{payloadHash, reason}`; quyết định đúng payload đã xem, không tự duyệt |
| `POST /api/publication-jobs/:jobId/cancel` | Reviewer | `{payloadHash, reason}`; chỉ `awaiting_approval`/`queued` |
| `POST /api/publication-jobs/:jobId/execute` | Writer/Reviewer | `{}`; chỉ queued, không bypass gate/confirmation; trả job |
| `POST /api/publication-jobs/:jobId/reconcile` | Reviewer | `{}`; read-only với WordPress, chỉ cho uncertain/lease hết hạn |
| `GET /api/articles/:id/audit` | Đã đăng nhập | Audit append-only, actor/revision/job/decision/URL |

Mọi POST tác động bài trong bảng cần `revisionId`; thiếu/sai trả **409**. Thiếu quyền **403**, thiếu đăng nhập **401**, JSON/contract sai **400**, chưa cấu hình **503**, lỗi provider/CMS **502**. `uncertain` là trạng thái nghiệp vụ trả HTTP 200, **không phải thành công xuất bản**. N1 phải đọc `state/result`, không chỉ kiểm HTTP.

Trang review phải hiển thị snapshot của submission, không dùng nội dung “latest” khác bản. Khi xác nhận xuất bản, cho xem `payload.action`, `revisionId`, site/target URL/remote ID, expected remote state và nội dung `payload.body`; gửi lại đúng `payloadHash`. Thay nội dung/đích/hành động → lập job mới và xác nhận lại. Chặn UI là hỗ trợ; server kiểm lại toàn bộ.

Profile ví dụ (admin xác minh dữ liệu trước khi dùng):

```json
{
  "author": {"@type": "Person", "name": "Tên tác giả đã được nhóm chốt"},
  "publisher": {"@type": "Organization", "name": "Tên thương hiệu khớp brand.name"}
}
```

`url` HTTPS là tùy chọn cho mỗi entity. Không cần bịa website khi chưa có. Sau cập nhật profile, chạy lại fact-check/Editor vì brand đã đổi.

Yêu cầu xuất bản mẫu:

```json
{
  "revisionId": "rev-...",
  "requestId": "n5-publish-unique-001",
  "action": "publish",
  "site": {"id": "77", "url": "https://your-team.wordpress.com"},
  "remoteId": "100"
}
```

- `requestId` dài 8–120 ký tự. Cùng key + cùng payload trả lại cùng job; cùng key + khác payload trả 409. Sau khi có job, retry/đối soát bằng **job ID**, không lập lại yêu cầu với key mới để tránh trạng thái không rõ.
- Action: `draft`, `publish`, `update`, `delete`, `slug`. `remoteId` là chuỗi số dương, bắt buộc cho update/delete/slug. Bỏ `remoteId` để tạo mới (draft/publish); slug mới được Folio tính ổn định theo article/site. Chỉ action slug nhận trường `slug` đổi tên theo regex ASCII.
- `draft` với remote ID chỉ được sửa bài đích đang draft. Update/slug yêu cầu bài đích đang publish. Delete chuyển vào trash. Payload luôn cho xem trước; slug/update cũng gửi nội dung snapshot đã duyệt.
- Public action cần content-decision approve hiện hành trước khi lập job, rồi reviewer confirm job. Content approve **không gọi WordPress**. Sau confirm cần execute riêng. Worker không tự đăng khi pipeline viết xong.
- Token WordPress chỉ trong bộ nhớ; backend restart → admin OAuth lại. Payload/job/audit không chứa token. Không đưa secret vào `requestId` hoặc trường nội dung.

## N3 — verification

Tiếp tục dùng `article.verification` và `article.claims` theo `agent/content.py`: đúng content version/hash/evidence hash, đủ batch, evidence ID/quote đúng snapshot, claim checked và supported. N5 gọi `reasons()` trực tiếp; chưa đủ nguồn không duyệt. Report phải được lưu trước khi writer submit; thay report sau submit cần submit mới.

## N4 — revision, cấu trúc bài và EditorReview

N4 giữ Writer/Editor độc lập. Trường `article.review` hiện có trong fact-check **không** tự trở thành EditorReview.

Contract xuất bản thật là **v2**: ≥15 checklist item có rule ID duy nhất, đủ bốn nhóm seo/geo/brand/compliance và phương pháp rule/llm. Xem [schema JSON](../../contracts/n5-editor-v2/EditorReview.schema.json) và [fixture có nhãn](../../contracts/n5-editor-v2/EditorReview.fixture.json). Dưới đây là hình dạng tích hợp, `editor_items`/score/verdict phải do Editor độc lập của N4 thực sự tính:

```python
from backend.n5_repository import revision_data
from backend.n5_contracts import attach_editor_review

# Chụp article/brand dưới store.lock trước khi gọi Editor, rồi thả lock khi gọi model.
revision_id = revision_data(article, brand)["revisionId"]
report = {
    "contractVersion": 2,
    "id": "editor-report-unique-id",
    "revisionId": revision_id,
    "contentHash": article["contentHash"],
    "score": 86,
    "verdict": "pass",
    "rubricVersion": "editor-rubric-v2",
    "items": editor_items  # ≥15 mục thật; không dùng fixture để chấm bài AI
}
attach_editor_review(store, article["id"], report)
```

Ví dụ là **hình dạng dữ liệu**, không phải kết quả Editor thật. Mỗi item có `rule_id/group/passed/method/location/message/suggestion`; verdict là `pass/revise`, `fail` cũng được nhận để chuyển tiếp. Backend tính compliance từ checklist, kiểm vị trí tồn tại, thêm issues có vị trí và giữ nguyên báo cáo gốc trong lịch sử. Score <80 hoặc trượt compliance không được khai pass. Hàm chặn stale output, vô hiệu submission/approval cũ. Summary v1 cũ vẫn đọc/lưu được nhưng không đủ mở gate xuất bản thật. Thay ngưỡng cần thống nhất policy/test với nhóm.

FAQ/steps là annotation của nội dung đã hiển thị:

```json
{
  "faq": [{"question": "Nguyên văn heading/câu hỏi trong bài?", "answer": "Nguyên văn đoạn trả lời trong bài."}],
  "steps": [{"name": "Nguyên văn tên bước", "text": "Nguyên văn đoạn hướng dẫn bước."}]
}
```

N4 có thể gán những trường này trước `touch(article)` trong workflow; hoặc writer gọi endpoint structure. Mỗi giá trị phải trùng một đoạn heading/paragraph/list/table đang hiển thị. Steps giữ thứ tự văn bản. Sửa annotation thay đổi content hash, cần kiểm chứng/Editor/schema/duyệt lại. Chưa có annotation thì không sinh FAQPage/HowTo.

## N2 — job repository dùng chung

`repo = store.n5`; không mở một Store khác rồi ghi toàn workspace. Không giữ `store.lock`/transaction DB trong lúc gọi model/search.

```python
job = repo.enqueue(kind="visibility", scope="visibility:measurement-001:prompt-01",
                   key="measurement-001:prompt-01:repeat-1",
                   payload={"promptId": "p01", "repeat": 1, "snapshotId": "corpus-before"},
                   actor="visibility-service", approved=True)
claimed = repo.claim(job["id"], "visibility-worker", lease_seconds=120)
token = claimed["leaseToken"]
# Gọi engine bên ngoài transaction. Logic ngân sách/cache/parser/metric thuộc N2.
repo.heartbeat(job["id"], token, checkpoint={"usage": {"calls": 1}}, lease_seconds=120)
repo.finish(job["id"], token, result={"responseId": "response-001", "usage": {"calls": 1}})
```

Checkpoint/result là JSON do N2 quản lý; lưu response/usage/error đúng task. Muốn dừng và tiếp tục một batch, `finish(... state="queued", checkpoint=...)`, lần sau `claim()` lấy checkpoint đã lưu. Dùng mỗi prompt/repeat một task key để không chạy lại kết quả xong. `recover()` đưa lease hết hạn của job thường về queued; N2 quyết định cache/budget và replay lời gọi đọc. Worker cũ không thể ghi kết quả sau lease hết hạn. Không dùng `kind="wordpress"` hoặc sửa scope/payload của job CMS từ service N2.

N2 chịu logic phép đo, repeat, resume scenario và đánh giá visibility; repository này cung cấp lưu trữ và điều phối lease, không tự sinh chỉ số.

## Dùng API thủ công khi N1 chưa nối UI

Khởi động `npm run dev`, chạy các lệnh dưới từ terminal khác. Không có lệnh đăng thật tự động trong ví dụ này:

```powershell
$n5base = 'http://localhost:3001/api'
$n5session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$n5login = @{username='writer';password='123'} | ConvertTo-Json
Invoke-RestMethod "$n5base/auth/login" -Method Post -WebSession $n5session -ContentType 'application/json' -Body $n5login
$n5revisions = Invoke-RestMethod "$n5base/articles/a1/revisions" -WebSession $n5session
$n5body = @{revisionId=$n5revisions.currentRevisionId;mode='deterministic'} | ConvertTo-Json
Invoke-RestMethod "$n5base/articles/a1/schema" -Method Post -WebSession $n5session -ContentType 'application/json' -Body $n5body
Invoke-RestMethod "$n5base/articles/a1/submission" -WebSession $n5session
```

`a1` là ID bài demo, thay bằng ID thật khi tích hợp. Gate có thể báo thiếu author/Editor/verification: đó là dữ kiện cần cung cấp, không phải lý do sửa database để bỏ qua. Luồng đầy đủ có trong `python -m backend.n5_demo` với site giả và các test publication.
