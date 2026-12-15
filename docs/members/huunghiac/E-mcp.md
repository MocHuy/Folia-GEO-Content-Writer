# Đợt E — Nền tảng MCP UC-11

Ngày: 16/11/2026. Đã có server/client MCP chạy được và MCP Inspector CLI bên ngoài đã kết nối thành công.

**Cập nhật tích hợp:** Worker tòa soạn gọi `kb_search` qua `GeoToolsClient` ở chế độ tra kho nguồn. Phiên MCP nội bộ dùng transport trong tiến trình, scope `read` và kiểm membership trước khi đọc. Server dùng store của tòa soạn mà backend đã mở, còn trace của bài lưu ID để đối chiếu với audit MCP. Kiểm thử tích hợp dùng SQLite, dữ liệu mẫu và model stub. Phạm vi còn thiếu được ghi ở cuối kịch bản demo.

## Quyết định và nguồn yêu cầu

Đã đối chiếu PDF đề tài trong `docs/TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf`, trang PDF 17–18, cùng [bảng UC-11](../../TongQuanDoAn/KiemTraDeTai/03-UseCases/UC-11-MCPServer.md). Yêu cầu là năm tools, ba resources, scopes và kiểm tra phía server; agent phải dùng MCP client và cần demo client ngoài.

Dùng [Python SDK chính thức](https://github.com/modelcontextprotocol/python-sdk), cố định `mcp==1.30.0` trong `requirements.txt`; dùng API v1 `Server`, `ClientSession`, transport `stdio` và handshake initialize. Đây là lựa chọn tương thích đã chạy test, không khẳng định là SDK mới nhất. SDK 2.x thay đổi API/protocol, nên nâng major cần rà lại riêng. Không tự viết HTTP route rồi gọi đó là MCP.

## Mã nguồn và contract

| File | Chức năng |
| --- | --- |
| `backend/mcp_gateway/boundary.py` | Schema input/output/resource, host grant, quyền, chọn tenant, giới hạn dữ liệu, che secret và audit |
| `backend/mcp_gateway/server.py` | Đăng ký tools/resources qua SDK, JSON structured result, stdio |
| `backend/mcp_gateway/runtime.py` | Cấp service theo config host; sandbox demo tách biệt |
| `backend/mcp_gateway/client.py` | Adapter ClientSession để các owner ghép vào agent |
| `backend/mcp_gateway/demo.py` | Client SDK chạy tiến trình server riêng để kiểm protocol |
| `scripts/mcp_server.py` | Launcher đường dẫn tuyệt đối cho client ngoài |
| `backend/assets/contracts/mcp-v1/tools.json` | Input/output JSON Schema cho năm tools |
| `backend/assets/contracts/mcp-v1/resources.json` | JSON Schema của ba resources |
| `backend/tests/integrations/test_mcp_gateway.py` | Kiểm protocol, scope, URL/redirect, schema, tenant, secret, membership và stdio |

| Tool | Input bắt buộc | Service bên dưới và side effect |
| --- | --- | --- |
| `kb_search` | `query`; tùy chọn `articleId` | BM25 trên nguồn thuộc bài nếu có `articleId`, chỉ đọc nguồn thương hiệu dùng chung nếu không có. Không xem bản ghi `brand-profile` là nguồn bằng chứng. |
| `fetch_url` | `url` | `ResearchService.fetch`/`PageFetcher`, kiểm allowlist/redirect/IP/robots; có thể ghi cache, snapshot và fetch log |
| `check_similarity` | `articleId` | `agent.similarity.compare_similarity`, đọc bài và corpus của tenant; hiện là 8-gram, chưa embedding |
| `validate_schema` | `articleId`, `revisionId`, `document` | `n5_schema.validate`, so với bài và brand đang lưu; không lưu schema vào bài |
| `wp_create_draft` | `articleId`, `revisionId`, `requestId` | `N5API` tạo và execute job action=draft; giữ gate/hash/idempotency, không nhận status/action/site từ client |

Không nhận `actor`, `scopes`, `newsroom`, dữ liệu brand, site, remoteId hoặc body CMS trong tool arguments. Input cấm thuộc tính ngoài schema. Result tool có `ok`, `requestId`, `data`, `error`; lỗi chỉ có code an toàn (`forbidden`, `invalid_arguments`, `conflict`, `not_found`, `unconfigured`, `operation_failed`...), không trả exception/provider body. Cấu hình thiếu không tự thành fixture thành công.

Resource URI cố định theo tenant: `folia://<newsroomId>/brand`, `/style-guide`, `/allowlist`. Chỉ trả whitelist trường công khai, không serialize nguyên cấu hình/brand/store. Style gồm tone, pronouns, sentenceLength và forbidden khi có. Resource tòa soạn khác bị từ chối. Fetch output gắn `untrusted=true`; nguồn không được coi là lệnh.

## Scope, danh tính và giới hạn

- `read` cho search, similarity, validate và resources; `research` thêm fetch; `cms_draft` thêm draft. Host phải cấp rõ từng scope, luôn có `read`.
- Fact-checker/Editor không nhận `cms_draft`; cấu hình vi phạm bị từ chối lúc tạo principal.
- `stdio` tin cậy tài khoản hệ điều hành và host khởi chạy process. File grant là cấu hình quản trị local, **không phải đăng nhập từ xa hoặc OAuth**. Người có toàn quyền máy và file/database không nằm ngoài trust boundary này.
- Config host trỏ đến một tài khoản đang tồn tại và membership của đúng tòa soạn. Server kiểm lại membership khi đọc resource hoặc gọi tool; quyền N5/`canPublish` vẫn kiểm trước side effect. Client không thể tự khai quyền bằng arguments.
- Mỗi tool call/resource read và catalog có audit trong `n5_audit`: actor, timestamp, requestId, runId, client, newsroomId, scopes, method, target, outcome. Lớp stream còn ghi metadata vào/ra của protocol, gồm initialize, notifications, phản hồi/lỗi SDK; không ghi payload. Đây là trace tương quan request/run, chưa có telemetry hiệu năng. Nội dung thô và secret không ghi vào audit MCP.
- Cấu hình runtime hiện hỗ trợ grant cho SQLite. Nhánh PostgreSQL, transport HTTP/OAuth, request cancellation và deployment nhiều client còn cần thiết kế/kiểm riêng.

## Cách chạy offline ngay

Tại repo:

```powershell
conda activate se373
python -m pip install -r requirements.txt
python -m backend.mcp_gateway.demo
python -m pytest backend/tests/integrations/test_mcp_gateway.py -q
```

Demo tự khởi chạy tiến trình MCP server qua SDK, initialize, list tools/resources, đọc resource, search và chứng minh read không gọi draft. Tất cả dữ liệu và transport nguồn/CMS là fixture. Bài test khác gọi thành công cả năm tools, kiểm draft lặp chỉ ghi một lần, chặn URL/redirect ngoài allowlist, input thừa/sai, ID chéo tenant, secret và thu hồi membership.

Demo dùng helper trong `backend/tests` rõ ràng; không được dùng helper này để cấu hình bài thật. Nó tạo database riêng dưới `.local/mcp-demo`, không đọc `.env`, không gọi network thật.

## Cấu hình host với database local

Tạo file bị Git bỏ qua `.local/mcp/host.json`; ví dụ sau dùng giá trị cần tự thay:

```json
{
  "database": "../workspace.sqlite3",
  "actor": "ten-tai-khoan",
  "newsroom": "ID-toa-soan-32-ky-tu",
  "client": "fact-checker-host",
  "scopes": ["read", "research"],
  "agent": "fact-checker"
}
```

Đường database tương đối với file grant; phải là SQLite có sẵn, tài khoản đã đăng ký và thuộc tòa soạn. Không điền token/API key vào grant. Chạy bằng `python scripts/mcp_server.py --config .local/mcp/host.json`. Stdout dành riêng cho protocol, không in log tùy ý vào đó.

**Giới hạn CMS quan trọng:** OAuth token WordPress hiện nằm trong RAM của backend. Process stdio độc lập không kế thừa token từ backend đang mở, nên draft live sẽ báo chưa cấu hình/kết nối. `Boundary` cho phép host inject đúng tenant service đang kết nối; ghép phần này cần phối hợp Huy. Không đưa token vào resource hay tự đọc lại secret từ file để lách giới hạn.

## Client bên ngoài và việc quay demo

Dùng ứng dụng có hỗ trợ MCP stdio. Cấu hình executable Python trong env se373 và arguments bằng launcher tuyệt đối, ví dụ:

```json
{
  "command": "C:\\Users\\nguye\\anaconda3\\envs\\se373\\python.exe",
  "args": [
    "C:\\Users\\nguye\\Desktop\\subject\\SE373\\DoAn\\nhom-19\\scripts\\mcp_server.py",
    "--demo",
    "--scope",
    "read"
  ]
}
```

### Cảnh 1 (0:00 đến 0:45): Inspector CLI kết nối qua `stdio`

Lời mở: “MCP Inspector là client bên ngoài. Giao thức, kiểm quyền và audit chạy thật. Kho nguồn, trang web tải về và WordPress dùng dữ liệu mẫu; không gọi model, website hay CMS thật.”

Chạy PowerShell tại repo. Cấu hình local `servers.json` có `offline` (scope `read`) và `offline-research` (scope `read` + `research`, agent `editor`). Cả hai chạy launcher với `--demo`, không chứa secret.

```powershell
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$cfg = (Resolve-Path '.local/mcp-inspector/servers.json').Path
function Invoke-FoliaMcp {
    npx --yes @modelcontextprotocol/inspector@2.15.0 --cli --config $cfg @args
}
Invoke-FoliaMcp --server offline --method tools/list
Invoke-FoliaMcp --server offline --method resources/list
Invoke-FoliaMcp --server offline --method resources/read --uri folia://offline-demo/brand
$search = Invoke-FoliaMcp --server offline --method tools/call --tool-name kb_search --tool-arg 'query=trà' --tool-arg 'articleId=a1' | ConvertFrom-Json
$search.structuredContent.data.chunks[0] | Select-Object sourceId, quote | Format-List
```

Hiện `inputSchema` và `outputSchema` trong catalog; schema resource nằm trong `backend/assets/contracts/mcp-v1/resources.json`, không phải trường của `resources/list`. Lượt kiểm ngày 14/12/2026: 5 tools, 3 resources, `brand` trả hồ sơ Hiên Trà, `kb_search` trả 8 đoạn. Inspector báo 0 lỗi và 1 cảnh báo tương thích schema. Chưa thử GUI.

Cài Inspector trước khi quay. Nếu `npx --offline` báo `ENOTCACHED`, dùng launcher Inspector 2.15.0 đã cài trên máy demo. Hàm thay thế dưới đây không cần gọi npm registry:

```powershell
$inspector = 'C:/Users/nguye/AppData/Local/npm-cache/_npx/b07e2997c50ce20b/node_modules/@modelcontextprotocol/inspector/clients/launcher/build/index.js'
function Invoke-FoliaMcp {
    node $inspector --cli --config $cfg @args
}
```

### Cảnh 2 (0:45 đến 1:25): Server từ chối thao tác không hợp lệ

```powershell
Invoke-FoliaMcp --server offline --method tools/call --tool-name wp_create_draft --tool-arg 'articleId=a1' --tool-arg 'revisionId=old' --tool-arg 'requestId=demo-denied'
Invoke-FoliaMcp --server offline --method tools/call --tool-name kb_search --tool-arg 'query=42'
Invoke-FoliaMcp --server offline-research --method tools/call --tool-name fetch_url --tool-arg 'url=https://en.wikipedia.org/tea'
Invoke-FoliaMcp --server offline-research --method tools/call --tool-name fetch_url --tool-arg 'url=https://blocked.example/page'
Invoke-FoliaMcp --server offline-research --method tools/call --tool-name fetch_url --tool-arg 'url=https://en.wikipedia.org/redirect'
```

Giữ trên màn hình `isError` và `structuredContent.error.code`: `forbidden` cho draft, `invalid_arguments` cho số `42`, `operation_failed` cho URL cấm và redirect sang domain cấm. URL hợp lệ trả `ok: true` và `untrusted: true`. Bản Inspector chạy lại trả exit `5` khi tool báo `isError: true`; đây là kết quả mong đợi. Bằng chứng JSON trong `.local/mcp-inspector/`: `recheck-*.json`, `fetch-allowed.json`, `fetch-denied.json`, `fetch-redirect.json`, `invalid.json`, `editor-draft-denied.json`.

### Cảnh 3 (1:25 đến 2:25): Nháp giả lập và audit worker

Dùng Python đã cài `requirements.txt`, không dùng cấu hình tòa soạn thật:

```powershell
python -m pytest backend/tests/integrations/test_mcp_gateway.py -qs -p no:cacheprovider
```

Quay hai khối JSON do test in ra. Khối worker cho thấy trace `mcpRequestId`/`mcpRunId` khớp audit `requestId`/`runId`, `target: kb_search`, scope `read`. Khối MCP memory stream cho thấy kết quả `fetch_url`, `check_similarity` (8-gram, không phải kết luận đạo văn), `validate_schema` (JSON-LD hợp lệ) và `wp_create_draft`. Hai lần gọi dùng cùng khóa chống trùng `requestId` trong input, cùng job ID và `stubWrites: [1, 1]`. ID request của giao thức khác nhau, nhưng dùng chung `runId` trong audit. Hai lệnh Inspector CLI riêng không chứng minh retry vì mỗi lệnh khởi chạy sandbox mới.


### Bảng đối chiếu cuối video (2:25 đến 2:45)

| Tiêu chí UC-11 | Bằng chứng | Kết quả offline |
| --- | --- | --- |
| 1. Interface và schema | `tools/list`, `resources/list`, `resources/read`; hai file JSON trong `backend/assets/contracts/mcp-v1/` | 5 tools, 3 resources; test gọi hợp lệ cả 5 tools và đọc cả 3 resources. |
| 2. `read` không tạo draft | Inspector gọi `wp_create_draft`; test dùng revision hợp lệ và kiểm số lần ghi | `forbidden`, không ghi. Host từ chối cấp `cms_draft` cho Editor/Fact-checker. |
| 3. Server chặn domain ngoài allowlist | Inspector gọi trực tiếp với URL cấm và URL redirect sang domain cấm | URL hợp lệ được đọc, hai ca cấm trả `isError: true`. |
| 4. Trace và audit | Audit của hai lần gọi draft; test kiểm `initialize`, list, read và call | Khớp ID giao thức với audit. Trace bài và audit cũng khớp ở ca worker gọi `kb_search`. |
| 5. Tool/resource không lộ secret | `test_scope_invalid_args_cross_room_stale_and_secret_boundary` | Ba resource, kết quả `kb_search` và audit không chứa các secret mẫu đã kiểm; không dùng secret thật để demo. |
| Client ngoài và agent nội bộ | Inspector CLI qua `stdio`; worker tra kho qua `GeoToolsClient` trên memory transport | Chứng minh hai đường gọi riêng biệt. Không chứng minh toàn bộ workflow đã chuyển sang MCP. |

### Phạm vi còn lại

- Web research và nghiên cứu bổ sung vẫn gọi `ResearchService` trực tiếp. Writer còn chạy kiểm tra similarity trong validator nội bộ. Cần ghép các đường gọi này nếu nghiệm thu yêu cầu toàn bộ tool tương ứng đi qua MCP. Không đưa đường khám phá domain tùy ý vào `fetch_url` hoặc nới allowlist để ghép nhanh.
- `validate_schema` và `wp_create_draft` đã có MCP contract. Luồng JSON-LD và xuất bản từ giao diện vẫn thuộc N5; không biến thao tác N5 thành thao tác tự động của agent. Luồng WordPress thật và bài UC-10 không thuộc demo offline này.
- Video `C:/Users/nguye/Desktop/subject/SE373/DoAn/nhom-19/.local/demo/uc11-demo.mp4`: **2:45**, 1440×900, phụ đề tiếng Việt in sẵn, không âm thanh. Video trình bày trích đoạn từ kết quả MCP Inspector CLI 2.15.0 và pytest chạy khi dựng, không phải bản ghi terminal trực tiếp. Phụ đề `.srt`, bằng chứng `uc11-result.json` và log `uc11-record-test.log` nằm cùng thư mục. Artifact không vào Git. Không gọi WordPress thật, không sửa bài UC-10.
- Kết quả ngày 14/12/2026: **12/12 test MCP đạt**; `npm run lint:ui`, `npm run build`, `npm run eval` đạt. Eval dùng fixture, không phải phép đo chất lượng model. Vite cảnh báo Node 22.11.0 thấp hơn 22.12+ và chunk lớn. `npm test` toàn repo lúc đó: **2500 đạt, 6 lỗi, 3 bỏ qua**.
- Sau khi gộp `origin/main` (`de49d30`) ở commit `48f251b`, chạy lại `npm test`: **2512 đạt, 3 bỏ qua, 1 cảnh báo**, mã thoát `0`. Sáu lỗi của lần chạy trước không còn xuất hiện.
- Kiểm tra lại khi quay video tổng quan: `backend/tests/integrations/test_mcp_gateway.py` có **12 test đạt**. Bốn lệnh Inspector offline trả 5 tool, 3 resource, hồ sơ mẫu Hiên Trà và 8 đoạn từ `kb_search`. `npm run eval` đạt, không gọi provider. Kết quả này không phải phép đo chất lượng model.

## Bàn giao cho các bạn

- Khi ghép workflow, giữ actor/membership, scope và audit trong đúng tenant. Editor/Fact-checker chỉ được cấp `read`/`research`.
- Tạo draft qua service N5 đã kết nối trong tiến trình backend nếu cần tích hợp thật. Không chuyển token WordPress vào grant, tool arguments hoặc resource. Giữ kiểm duyệt phía server.
