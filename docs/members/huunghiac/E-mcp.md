# Đợt E — Nền tảng MCP UC-11

Ngày: 16/11/2026. Đã có server/client MCP chạy được và MCP Inspector CLI bên ngoài đã kết nối thành công.

**Cập nhật tích hợp:** Worker tòa soạn gọi `kb_search` qua `GeoToolsClient` ở chế độ tra kho nguồn. Phiên MCP nội bộ dùng transport trong tiến trình, scope `read` và kiểm membership trước khi đọc. Server dùng store của tòa soạn mà backend đã mở, còn trace của bài lưu ID để đối chiếu với audit MCP. Kiểm thử tích hợp dùng SQLite và fixture. Còn cần kiểm PostgreSQL, ghép các điểm gọi tool khác, quay video và nghiệm thu CMS/model thật.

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
| `kb_search` | `query` | `agent.retrieval.retrieve`, đọc kho nguồn của tenant; kết quả BM25 hiện có |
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

Đây là command/args cho một server; tên trường bọc bên ngoài phụ thuộc ứng dụng client. Dùng `--demo` trước. Liệt kê năm tools và ba resources, đọc brand, gọi search, rồi gọi draft để thấy bị từ chối. Sau đó dùng demo scope `cms_draft` để kiểm nháp giả lập. Lưu màn hình/video và audit. Đã chạy MCP Inspector CLI chính thức 2.15.0 ngoài mã nhóm: tools/list trả 5 tools; resources/list trả 3 resources; resources/read brand thành công; kb_search tiếng Việt có kết quả; read gọi draft trả isError=true/forbidden (CLI exit 1 đúng kỳ vọng). Bằng chứng JSON lưu local tại `.local/mcp-inspector/{tools,resources,brand,search,denied}.json`. Chưa quay video hoặc thử giao diện GUI.

Có thể chạy lại Inspector trên cấu hình demo local đã tạo trong lượt này:

```powershell
$env:MCP_CLIENT_CONFIG_PATH = "$PWD/.local/mcp-inspector/client.json"
npx --yes @modelcontextprotocol/inspector@2.15.0 --cli --config .local/mcp-inspector/servers.json --server offline --method tools/list
```

File `servers.json` chứa `mcpServers.offline` với command/args demo như trên và `PYTHONIOENCODING=utf-8`; không chứa secret. Inspector báo 0 schema portability errors và 1 warning ở catalog. Nó cũng báo Node hiện tại chưa đạt engine yêu cầu; các smoke test CLI trên vẫn chạy được, chưa kiểm mọi tính năng của Inspector.

## Kết quả kiểm tra

- MCP: **11 passed**, qua protocol memory streams và stdio subprocess; sau khi thêm trace protocol chạy lại cả 11 bài, vẫn đạt.
- Toàn backend sau thêm MCP: **1003 passed, 1 skipped**; test PostgreSQL thiếu cấu hình vẫn skip.
- E2E Edge: **7/7 passed**. `npm run build` và `npm run eval` thành công; `pip check` không có dependency hỏng.
- Còn cảnh báo Starlette TestClient/httpx và Node 22.11.0 thấp hơn yêu cầu Vite (22.12+); build vẫn thành công trong lượt này.
- Đây là bằng chứng offline, không đo chất lượng model hoặc xác nhận WordPress thật.

## Bàn giao cho các bạn

- Dương/Quỳnh/Huy dùng `GeoToolsClient` và `connect(...)` để ghép đường gọi agent hiện tại. Không chỉ import adapter mà vẫn gọi hàm nghiệp vụ trực tiếp rồi đánh hoàn tất UC-11.
- Chốt host cấp principal/scope, lifecycle kết nối, tenant và cách dùng chung service OAuth trong backend; Editor/Fact-checker chỉ read/research.
- Khi ghép workflow, host cần cấp actor/run phù hợp và giữ audit ở tenant service đang dùng.
- Người dùng thử client ngoài và quay demo; nghiệm thu CMS thật làm sau ở đợt F.
