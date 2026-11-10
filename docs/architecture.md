# Kiến trúc hiện hành — Python/FastAPI

Cập nhật **05/11/2026** với backend N5; nền tài khoản/ba vai trò từ 28/10. Thiết kế sản phẩm và UC đề xuất nằm trong [bộ tài liệu trải nghiệm](phan-tich-de-tai-va-thiet-ke.md). [Mục lục docs](README.md) · [README dự án](../README.md).

## Backend N5 — bổ sung 05/11

**Tiếp nối 06/11:** `brand_profiles.py` tiếp nhận service B01/B02 đã có của N2, thêm API candidate/version/preview/activate. Bảng `n5_brand_profiles` bất biến giữ provenance/missing-info; activate và invalidation/report/audit commit cùng transaction, rollback cả RAM/SQLite khi lỗi. Editor boundary nhận checklist v2 đầy đủ và chặn summary v1 trên xuất bản thật. Chi tiết API và chính sách nâng cấp job: [tích hợp N5 06/11](N5/integration-2026-11-06.md).

`n5_repository.py` lưu revision/snapshot/decision bất biến, job/attempt/lease/checkpoint và audit append-only trong các bảng `n5_*`. Migration chỉ thêm bảng/index/trigger, backfill dữ liệu hiện có, không thay tài khoản/session. Store kiểm generation trước khi ghi để chặn tiến trình cũ ghi đè; vẫn hỗ trợ một backend worker cho workspace.

`n5_schema.py` sinh/kiểm tập con JSON-LD bằng JSON Schema và đối chiếu nội dung/brand/ngày. Mặc định offline; mode AI là thao tác chủ động qua provider inject, có tối đa hai vòng sửa. `n5_contracts.py` nhận EditorReview độc lập từ N4, chặn kết quả cũ. `n5_api.py` đăng ký luồng revision/schema/submit/withdraw/decide và publication jobs qua dispatcher, kiểm quyền ở server. Xem toàn bộ [contract API](N5/contracts.md).

`n5_wordpress.py` thêm adapter WordPress.com draft/publish/update/slug/trash. Hai biến allowlist `WORDPRESS_PUBLISH_SITE_ID`/`WORDPRESS_PUBLISH_SITE_URL` phải khớp site OAuth. Job công khai cần quyết định đúng snapshot rồi xác nhận đúng site/action/payload; lease và khóa site ngăn hai job gửi cùng lúc. Timeout/crash sau gửi → uncertain → đối soát read-only; không tự tạo lại khi chưa rõ kết quả. Kết quả remote nằm trong job riêng, không biến `published` local thành bằng chứng đăng thật.

Các API mới và adapter đã có test offline, chưa xác nhận với CMS/model thật. N1 cần nối UI; N2/N3/N4 cung cấp đầu vào thật theo contract. Hướng dẫn vận hành, bằng chứng và giới hạn nằm ở [N5](N5/README.md). Những bảng API dưới đây mô tả các route nền trước N5; endpoint N5 được quản lý tại contract liên kết, tránh lặp hai bảng.

## Luồng runtime

```text
React + TypeScript (src/)
  → FastAPI app factory (backend/app.py)
    → API dispatcher (backend/api/)
      → Store SQLite một tiến trình (backend/storage/)
      → fixture workflow (backend/demo.py)
      → AI workflow (backend/agent/workflow.py)
        → retrieval/BM25 (backend/agent/retrieval.py)
          → Tavily discovery + cache (backend/research.py)
          → public-page fetch/robots/extraction (backend/research_fetch.py)
        → outline/writing (backend/agent/writing.py)
        → batched verification (backend/agent/verification.py)
        → version, evidence và approval gate (backend/agent/content.py)
        → Upstage adapter (backend/provider.py), chỉ khi cấu hình
    → preview, Markdown export và static serving (backend/web.py)
```

`backend/__main__.py` là entry point tải `.env` và khởi động Uvicorn. Import app hoặc chạy test/eval không tự đọc `.env` hay khởi tạo provider mạng. `create_app()` nhận đường dẫn workspace và client AI để inject stub trong test. `backend/runtime.py` tick workflow qua một worker trong tiến trình; `backend/paths.py` giữ đường dẫn data/skills ổn định khi đổi vị trí module. Node vẫn phục vụ Vite và wrapper lệnh, không chạy agent.

## Thành phần

| Thành phần | Trách nhiệm |
| --- | --- |
| `backend/app.py` | App factory, giới hạn request, middleware localhost/origin, dispatcher FastAPI và lifespan worker |
| `backend/api/articles.py` | Tạo bài, run/edit/recheck, reject/approve, export và kiểm gate server |
| `backend/api/workspace.py` | Health, workspace, brand, source và định tuyến API ổn định |
| `backend/api/measurements.py` | Mô phỏng thử từ khóa tất định, không phải visibility từ answer engine |
| `backend/api/views.py`, `errors.py` | View an toàn, rà approval cũ và lỗi API |
| `backend/storage/workspace.py` | Đọc/lưu state SQLite, nhập JSON cũ, lock trong tiến trình |
| `backend/auth.py` | Tài khoản writer/reviewer/admin, kiểm quyền thao tác, hash mật khẩu, phiên SQLite và cookie HttpOnly |
| `backend/storage/migration.py` | Nhận dạng workspace cũ, backup và migration; báo cáo/duyệt cũ bị vô hiệu |
| `backend/demo.py` | Workflow fixture deterministic có nhãn; không fallback sang fixture khi AI lỗi |
| `backend/runtime.py` | Tick, giới hạn trạng thái active và bỏ kết quả stale trước commit |
| `backend/agent/workflow.py` | Điều phối stage, giới hạn lời gọi và gọi provider qua client được inject |
| `backend/agent/schemas.py` | Contract output runtime; không đọc eval answer key |
| `backend/agent/writing.py`, `verification.py` | Chuẩn hóa draft, luật nội dung, tách claim theo batch và kiểm evidence |
| `backend/agent/retrieval.py`, `content.py`, `events.py` | Policy/corpus/retrieval, hash-version-approval invariant và trace |
| `backend/provider.py` | Adapter Upstage, timeout/response và xác thực JSON Schema |
| `backend/research.py`, `research_fetch.py` | Tavily, cache, tải trang qua allowlist/DNS công khai/robots, trích văn bản và snapshot |
| `backend/source_repository.py` | Snapshot bất biến (`source_snapshots`), log thu thập (`source_fetch_log`), trigger chặn sửa/xóa, lưu sidecar HTML thô (`.local/raw-snapshots/`) |
| `backend/source_audit.py` | Trình kiểm định corpus: đối soát quote offset, digest snapshotId, hash nội dung, quan hệ duplicate và domain allowlist |
| `backend/web.py` | Preview local/noindex, Markdown và static frontend |
| `backend/store.py` | Re-export tương thích cho store/demo API cũ |
| `backend/eval.py` | Eval offline; answer keys chỉ evaluator đọc |

## Contract API

| Endpoint | Hành vi |
| --- | --- |
| `GET /api/health`, `GET /api/workspace` | Health công khai; workspace cần đăng nhập |
| `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` | Đăng nhập, kiểm phiên, đăng xuất |
| `GET /api/admin/users` | Chỉ admin; username và vai trò từ SQLite, không trả hash/salt/session |
| `PUT /api/brand` | Cập nhật brand; vô hiệu báo cáo/duyệt gắn dữ liệu cũ |
| `POST /api/articles` | Tạo draft hoặc bắt đầu workflow; mode demo/AI được ghi rõ |
| `GET /api/articles/:id` | Bài, kiểm chứng và lý do chặn duyệt |
| `POST /api/articles/:id/run` | Khởi động lại workflow; không cam kết resume checkpoint |
| `POST /api/articles/:id/edit`, `/recheck` | Chỉ bài AI, cần provider, không đang chạy/đã đăng; report cũ bị vô hiệu và cần kiểm lại |
| `POST /api/articles/:id/approve` | Server kiểm trạng thái, disclosure, nội dung, version/hash, evidence và báo cáo trước khi đăng thử nghiệm local |
| `POST /api/articles/:id/reject` | Trả bài chờ duyệt với lý do; không tự hoàn thành vòng sửa |
| `GET /api/articles/:id/export` | Xuất Markdown |
| `GET /api/sources/:id` | Xem nguồn fixture hiện có |
| `POST /api/visibility` | Thử khớp từ khóa tất định; không gọi dịch vụ ngoài, không đo AI visibility |
| `POST /api/ai/test` | Gọi provider chỉ khi AI đã cấu hình và người dùng chủ động yêu cầu |
| `POST /api/research/search` | Tìm tối đa 5 URL qua Tavily, tải trang phù hợp và lưu nguồn web; không dùng snippet thay trang |
| `POST /api/research/fetch` | Nhập một URL HTTPS trong allowlist, tải và lưu/upsert snapshot; không cần khóa Tavily |
| `GET /api/wordpress` | Trạng thái cấu hình/kết nối và website; không trả token |
| `POST /api/wordpress/connect` | Tạo state và cookie HttpOnly 10 phút, trả URL cấp quyền một website WordPress.com |
| `GET /api/wordpress/callback` | Kiểm state/cookie, đổi code lấy token, đọc site rồi redirect về Thương hiệu |
| `POST /api/wordpress/disconnect` | Quên token tại Folio, hủy phiên cấp quyền đang chờ; không thu hồi quyền ở WordPress.com |
| `GET /preview/:id` | HTML escape/noindex của bài đã duyệt còn hợp lệ |

API hiện dùng dispatcher `/api/{path}` để giữ contract tương thích. CORS không mở rộng; mutation chỉ nhận host localhost và origin localhost được cho phép. Body JSON bị giới hạn 64 KiB. Errors API trả thông báo đã kiểm soát.

Các route OAuth được đăng ký trước dispatcher. `backend/wordpress.py` giữ token trong bộ nhớ của một tiến trình; không ghi workspace, không trả frontend. Mỗi phiên chỉ kết nối một website; khởi động lại cần cấp quyền lại. Redirect URI chỉ chấp nhận localhost/127.0.0.1 và phải khớp origin mở ứng dụng; state dùng một lần, gắn cookie và hết hạn sau 10 phút. Callback che query chứa code khỏi access log và đặt `Referrer-Policy: no-referrer`. Có transport injection cho test offline. Adapter gửi bài mới nằm trong `backend/n5_wordpress.py`, vận hành qua API N5 và site allowlist.

## Cấu hình tích hợp

### Nghiên cứu nguồn web (N3.1)

Thêm `TAVILY_API_KEY` vào `.env` theo [file cấu hình mẫu](../.env.example), rồi khởi động lại backend. Trong **Nguồn tài liệu**, dùng **Tìm trên web** để tìm và lưu tối đa 5 trang, hoặc **Nhập đường dẫn** để tải một URL. Nhập URL không cần khóa Tavily. `RESEARCH_ALLOWED_DOMAINS` chứa các hostname chính xác được phép tải; thêm hostname đích nếu trang chuyển hướng. Hiện hỗ trợ HTML/văn bản công khai, chưa đọc PDF hoặc trang cần đăng nhập/JavaScript. AI dùng `UPSTAGE_API_KEY` riêng; khi bật AI, nội dung được gửi tới provider đã cấu hình.

- **Bản lưu snapshot bất biến & Versioning**: Nguồn web được lưu toàn bộ văn bản bóc tách vào bảng append-only `source_snapshots`, bảo vệ bằng trigger SQLite. Khi trang thay đổi nội dung, một snapshot mới được tạo với phiên bản tăng dần; lịch sử được bảo toàn.
- **Bản lưu HTML thô**: HTML thô được lưu ngoài SQLite tại `.local/raw-snapshots/sha256_*.html`, kiểm tra bằng hash SHA-256; tuyệt đối không đưa vào SQLite hay prompt AI.
- **Độ tin cậy (Trust Tiers)**: Phân loại A (cơ quan chính phủ/thẩm quyền), B (báo chí/ngành), C (wikis/cộng đồng/blog). Cấu hình qua `RESEARCH_DOMAIN_TIERS`, mặc định domain chưa gán tier là C. Chi tiết tại [N3 Trust Tiers](N3/trust-tiers.md).
- **Khử trùng lặp (Deduplication)**: Phát hiện nội dung trùng lặp (`contentHash`) với ngưỡng tối thiểu 200 ký tự, gán `duplicateOf` trỏ về nguồn gốc và loại khỏi truy xuất retrieval (`retrievable_sources()`) để tránh lặp bằng chứng.
- **Giám sát crawler**: Bảng append-only `source_fetch_log` ghi nhận từng lần thử, thử lại (chia sẻ deadline 15s) và cache-hit (`stage: "cache"`, `outcome: "cache-hit"`). Thống kê domain và lỗi gần đây được tổng hợp qua `ResearchService.status()`.
- **Kiểm định corpus**: Module `backend/source_audit.py` cho phép đối soát toàn diện tính toàn vẹn của nguồn, quote offset, snapshot ID và deduplication.
Chi tiết thiết kế và hướng dẫn vận hành tại [N3 README](N3/README.md).

### Kết nối WordPress.com

1. Tạo website thử nghiệm và đăng ký ứng dụng tại [WordPress.com Apps](https://developer.wordpress.com/apps/).
2. Khi chạy dev, đặt Redirect URL là `http://localhost:5173/api/wordpress/callback`.
3. Điền `WORDPRESS_CLIENT_ID`, `WORDPRESS_CLIENT_SECRET`, `WORDPRESS_REDIRECT_URI` vào `.env`, rồi khởi động lại backend.
4. Mở Folio tại `http://localhost:5173`, vào **Thương hiệu → WordPress → Kết nối WordPress**, chọn website và cấp quyền.

Khi chạy bản build bằng `npm start`, đổi callback thành `http://localhost:3001/api/wordpress/callback` ở cả WordPress và `.env`, rồi mở Folio cùng hostname đó. Khởi động lại backend cần kết nối WordPress lại. Giao diện kết nối vẫn chỉ OAuth/đọc site; gửi nháp/đăng/cập nhật dùng API N5 có xác nhận riêng. **Ngắt ở Folio** chỉ quên token; thu hồi quyền trong phần ứng dụng đã cấp quyền của WordPress.com. Kiểm thử OAuth/publish dùng transport giả, chưa xác nhận với tài khoản WordPress thật.

## Dữ liệu, an toàn và tính đúng

- `.local/workspace.sqlite3` là runtime state, bị ignore. SQLite nhập `.local/workspace.json` cũ một lần và giữ nguyên file gốc. Store có lock trong một tiến trình; nhiều Uvicorn worker hoặc nhiều tiến trình cùng ghi không được hỗ trợ.
- API yêu cầu cookie phiên HttpOnly, SameSite=Lax. Có `writer / 123`, `reviewer / 123`, `admin / 123`; giữ `user / 123` với quyền writer. Mật khẩu lưu PBKDF2 hash; seed chỉ bổ sung tài khoản thiếu, không reset tài khoản đã có. `health`, trang giới thiệu và preview bài đã duyệt công khai; OAuth callback cần phiên admin cùng nonce hợp lệ. Đây là workspace local dùng chung, chưa phù hợp triển khai công cộng.
- Server giới hạn tạo/sửa/chạy bài cho writer; duyệt/trả cho reviewer; cập nhật brand, kiểm kết nối AI và kết nối/ngắt WordPress cho admin. Research cho writer/admin, thử từ khóa cho writer/reviewer. Approval mới ghi username reviewer thật. Chưa lọc bài theo tác giả, hỗ trợ nhiều vai trò/tài khoản hoặc quản lý tạo/khóa/đổi quyền qua UI.
- `data/runtime/` chứa corpus/schema/demo fixture. `evals/` tách riêng; runtime agent/retriever không nhận answer key hay oracle fields.
- Nguồn và claim là dữ liệu không tin cậy. Model chọn trong tập evidence ứng viên; backend kiểm ID, snapshot, quote, nguồn và guard trước khi cho claim hỗ trợ.
- Hash nội dung, phiên bản, hash evidence và báo cáo gắn với approval. Khi thay nội dung, nguồn hoặc brand, báo cáo/duyệt không còn hợp lệ. `preview` chỉ hiển thị bản duyệt hiện hành.
- Runtime fixture và luật offline được gắn nhãn rõ. Không gọi workflow fixture như output LLM hoặc fact-check thật. Adapter không tự chuyển sang demo khi provider lỗi.
- AI có hai chế độ nguồn: `web` gọi Tavily trước outline/writer; `library` chỉ tìm trong nguồn `origin=web` đã lưu. Nguồn fixture chỉ phục vụ demo. Thất bại tìm/tải web không fallback sang fixture. Mạng chạy ngoài lock workspace; source và kết quả bài chỉ commit nếu bài chưa đổi trong lúc gọi.
- Tải trang chỉ HTTPS/443, hostname chính xác trong allowlist, kiểm lại từng redirect. DNS phải trả IP công khai; kết nối được ghim vào IP đã kiểm với Host/TLS SNI gốc. Không dùng proxy môi trường, cookie hay credentials. Robots được kiểm trước trang, tôn trọng crawl-delay/request-rate trong ngân sách 15 giây; giới hạn 1,5 MB và 24.000 ký tự văn bản. Script/chrome trang bị bỏ; chưa hỗ trợ PDF, JavaScript, paywall hay đăng nhập. Domain được phép không bảo đảm trang cho tải hoặc thông tin trong đó đúng.
- Search cache 15 phút, page cache 24 giờ, tối đa 100 mục, khóa cache gồm allowlist. Cache không chứa API key. Snapshot nguồn và bản evidence chọn cho bài được lưu riêng; khởi động lại không tạo lại mã chunk của evidence web đã chọn. Đoạn injection bị loại khỏi retrieval theo heuristic hiện có; đây không phải bảo đảm phát hiện mọi prompt injection.
- Schema writer giới hạn mã nguồn theo evidence của lần chạy; schema kiểm chứng giới hạn mã nội dung/khẳng định và số hàng theo từng batch. Server vẫn kiểm đủ/không trùng ID, trích dẫn nguyên văn và evidence của đúng claim. Đầu ra JSON/contract không hợp lệ được thử lại tối đa một lần, tính vào `maxRunCalls`; không hạ điều kiện duyệt. Nhãn claim không nhất quán được xử lý theo hướng giữ lại khẳng định để kiểm, không bỏ qua. Mảnh nội dung chỉ chứa citation không tạo đơn vị kiểm riêng.
- Lỗi runtime lưu `lastFailure` gồm stage/code/HTTP status và thông báo do ứng dụng định nghĩa; không lưu nguyên phản hồi lỗi upstream hoặc khóa API. HTTP 200 từ Upstage không bảo đảm đầu ra đáp ứng contract của ứng dụng.
- Test và eval dùng stub/fixture; không tải `.env`, gọi LLM hoặc search provider. `npm run eval` là bài eval nhỏ offline, không đại diện chất lượng model hoặc cỡ môn.

## Trạng thái kiểm tra và giới hạn

Ngày **27/10/2026**, `npm test` đạt **97 passed**, `npm run build` và `npm run eval` pass (`providerCalls=0`). Test mới kiểm API cần đăng nhập, sai mật khẩu, cookie, phiên sau restart, giả mạo/hết hạn/đăng xuất và nhập JSON sang SQLite. Kiểm tra trình duyệt với database demo riêng đã qua đăng nhập sai/đúng, mở danh sách bài, giữ phiên khi reload và đăng xuất. Workspace cục bộ đã nhập đủ 12 bài, giữ ID/tiêu đề và file JSON gốc; SQLite integrity check trả `ok`. Xem [phân tích actor](KiemTraDeTai/actors.md) cho phạm vi phân quyền tiếp theo.

Ngày 24/10/2026, `npm test` đạt **29 passed**, `npm run eval` hoàn tất (**providerCalls=0; 6/6 retrieval, 12/12 claim, 8/8 injection cases**) và `npm run build` pass. Chrome QA đạt 14/14 functional checks; 36 tổ hợp route/kích thước (9 route × 320/390/768/1280px) không tràn ngang; 0 page errors; UI stub checks đạt 4/4; ba keyboard smoke checks pass (tab bài, đóng dialog/khôi phục focus, đóng mobile menu). Đây là kết quả trên fixture/local workspace, không phải live model benchmark. Một cảnh báo dependency Starlette/httpx xuất hiện trong test, không làm test thất bại. Không có user study hoặc accessibility audit đầy đủ.

Ngày **26/10/2026**, bộ kiểm thử offline đạt **94 passed**; build và eval offline pass (`providerCalls=0`). Trước khi thêm web, đã kiểm tra thủ công bằng Solar Mini 4 sau khi người dùng cho phép gửi dữ liệu tới Upstage: writer trả bản thảo đúng contract; một vòng kiểm chứng trên bản sao riêng dùng nguồn mẫu hoàn tất **76/76 khẳng định**, chuyển `review` và không có lỗi xử lý. Đây không phải benchmark chất lượng: cả 76 khẳng định chưa đủ bằng chứng, bản thảo 499 từ và thiếu citation, nên server vẫn chặn duyệt. Vòng kiểm chứng dùng bản nháp đã có và tắt vòng viết lại tự động để kiểm tra riêng phần xác minh; không ghi đè bài gốc hoặc đăng bài. Chưa xác nhận chất lượng toàn bộ luồng tự viết lại với nguồn thật.

**Đã có Tavily search và tải URL.** Đã tải thật [How To Brew Coffee — Coffee Association of Canada](https://coffeeassoc.com/how-to-brew-coffee/) và tạo snapshot/chunk. Một số domain chặn robots/trình thu thập được báo lỗi, không vượt chặn. Người dùng chưa có khóa Tavily nên search chỉ được kiểm tra bằng transport giả; chưa xác nhận kết nối Tavily thật hoặc recall trên web. Search hiện dùng một query chủ đề+từ khóa; khi BM25 không có kết quả từ những trang đã tải, model tạo cặp truy vấn Việt/Anh để thử truy hồi lại. Bước này tính vào ngân sách AI, chưa phải lập kế hoạch nhiều lượt tìm web bằng agent và chưa hoàn thành bộ 40 trang/eval quy mô UC-02. Xem [cấu hình nguồn web](#nghiên-cứu-nguồn-web).

Chưa có hybrid retrieval quy mô yêu cầu môn, nhiều worker/user, queue hoặc distributed lock, xuất bản/cập nhật WordPress, Editor độc lập đủ checklist, JSON-LD, lịch/memory dài hạn, MCP hay answer-engine visibility thật. Thử nghiệm từ khóa không thay cho UC-07. Lịch sử Node cũ nằm trong [archive](archive/ai-testing-node-2026-10-19.md), không phải kết quả runtime hiện tại.


QA bổ sung phần web ngày 26/10/2026: Chrome với backend/HTTP giả đã qua tìm nguồn, nhập URL, cache/upsert, lỗi domain, lưu nháp AI chọn kho web, trạng thái thiếu khóa, 3 kích thước (1440/1280/390), 0 page errors. Đã gọi Solar Mini 4 thủ công trên bản sao dùng trang Coffee Association of Canada thật: mở rộng từ khóa Việt/Anh → outline → writer, 3 lượt gọi, bản nháp 580 từ với 7 đoạn có citation. Đây chỉ là kiểm tra tích hợp đầu vào/đầu ra; chưa chạy lại toàn bộ fact-check của bản nháp này và chưa đạt yêu cầu độ dài, không duyệt hay xuất bản.


## Kiểm tra ngày 28/10/2026 — đăng nhập ba vai trò

`npm test`: **102 passed**, một cảnh báo deprecation Starlette/httpx. Có kiểm mật khẩu, quyền API của từng vai trò, bỏ qua role giả trong request, không lộ credential ở danh sách tài khoản, giữ credential khi restart, hiệu lực đổi quyền và danh tính reviewer trên approval. `npm run eval` chạy offline với `providerCalls=0`; đây vẫn là fixture nhỏ, không đo chất lượng model.

Đã kiểm trình duyệt đăng nhập writer/reviewer/admin, reviewer không có nút tạo/sửa và không duyệt được bài chưa đạt gate, admin xem danh sách thật và giữ phiên khi reload. Đã chỉnh bố cục tìm kiếm/bảng tài khoản ở màn hình nhỏ. Không xuất bản WordPress hay gọi provider trong QA.
