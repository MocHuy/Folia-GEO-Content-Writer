# N5 — bàn giao tích hợp ngày 06/11/2026

Đợt này xử lý hai khoảng trống N5 trong [audit 05/11](dependency-audit.md): EditorReview quá hẹp và BrandProfile N2 chưa có API/lưu phiên bản. Code được phát triển từ main `61d78fd` trên nhánh `codex/n5-integration`.

## Đã làm

### N4 → N5: EditorReview v2

- Nhận đầy đủ `items`, `rule_id`, `group`, `passed`, `method`, `location`, `message`, `suggestion`; giữ nguyên checklist và báo cáo gốc trong lịch sử bất biến.
- Kiểm ≥15 mục, rule ID không trùng, đủ bốn nhóm `seo/geo/brand/compliance`, có cả tiêu chí `rule` và `llm`. Hỗ trợ nhãn nhóm `SEO`, `GEO`, `Thương hiệu`, `Tuân thủ` để chuyển tiếp.
- Location phải tồn tại trong revision: `article`, `title`, `excerpt`, hoặc đường dẫn `content.0.heading`, `content.0.paragraphs.0`, `content.0.table.1.0`... Finding chưa đạt phải có message/suggestion.
- `verdict` nhận `pass/revise` (và `fail` để tương thích). `compliance` do backend tính từ nhóm tuân thủ; khai pass khi score <80 hoặc trượt tuân thủ bị từ chối. Không tự suy ra score bằng tỷ lệ pass: N4 chịu rubric và trọng số.
- Trường `method` tổng được chuẩn hóa `mixed`, riêng fixture giữ nhãn `fixture`. `issues` được tổng hợp có vị trí, giữ thêm issue gốc; không bỏ chi tiết để vừa summary.
- Giữ đọc/lưu summary v1 cũ; summary không có checklist **không mở gate xuất bản thật**. Fixture v1 chỉ cho luồng demo đã cho phép, luôn bị chặn trên bài `engine=ai`.
- PublishAction mới gắn `publicationPolicy=n5-publication-editor-v2`. Job cũ chưa chạy phải lập/xác nhận lại; không sửa payload đã được duyệt. Job cũ đã xong vẫn đọc được; job cũ uncertain vẫn được đối soát read-only hoặc cancel nếu còn queued.

Schema và fixture để N4 đọc: [`contracts/n5-editor-v2/`](../../contracts/n5-editor-v2/). Fixture chỉ minh họa cấu trúc; score/checklist trong đó không phải kết quả chấm thật. N4 gọi `attach_editor_review(store, article_id, report)` từ backend sau khi chạy Editor; không có HTTP endpoint cho người dùng tự gửi báo cáo “đạt”. API xuất bản kiểm lại contract, revision/hash và checklist.

### N2 → N5: phân tích, lưu và kích hoạt BrandProfile

Tái sử dụng **nguyên byte** service/contract B01/B02 từ nhánh N2 tại commit `9009ee19f3290bbb935fceca41e652c4b7f85285`: `backend/brand_brief.py`, `backend/contracts/`, demo B02, exported schemas/examples và hai file test B01/B02. Không nhập UI N2, engine visibility hoặc đáp án eval của nhánh đó. Các file N2 này được giữ để việc ghép nhánh sau có thể đối chiếu rõ nguồn.

[`brand_profiles.py`](../../backend/brand_profiles.py) bổ sung HTTP/persistence; không viết lại thuật toán phân tích brief:

| API | Quyền/hành vi |
| --- | --- |
| `GET /api/brand-profiles` | Đã đăng nhập; danh sách version và active ref/hash |
| `POST /api/brand-profiles/analyze` | Admin; `{brief}` hoặc `{brief,profileId,expectedVersion}`; dùng AI client đã cấu hình, lưu candidate, **không kích hoạt** |
| `POST /api/brand-profiles` | Admin; `{profile,expectedVersion}`; validate B01/provenance rồi lưu version bất biến |
| `GET /api/brand-profiles/:id/versions` | Đọc lịch sử đầy đủ |
| `GET /api/brand-profiles/:id/versions/:version` | Profile + origin, profileHash, actor/thời gian, analysis và bản nhập gốc |
| `GET /api/brand-profiles/:id/versions/:version/preview` | Projection cho workspace, blockers/canActivate và `baseBrandHash` |
| `POST /api/brand-profiles/:id/versions/:version/activate` | Admin; `{confirm:true,expectedBrandHash}`; quyết định rõ đúng version |

Profile mới dùng version 1 và `expectedVersion=0`; bản tiếp theo cùng ID dùng version N+1 và `expectedVersion=N`. Hai tác nhân lưu cùng bản: một bên nhận 409. Phân tích gọi provider bên ngoài Store lock, tối đa một lượt đầu + hai lượt sửa theo B02; source/usage/trace của B02 được giữ. Provider lỗi trả 502 với message/code an toàn, không fallback fixture. Chưa có key thì 503, không tự sinh hồ sơ giả.

Phân tích tiếp một profile dùng `profileId`/`expectedVersion` để giữ ID; service tạo ID tạm nhưng lớp lưu thay bằng ID/version đã đối chiếu. `POST analyze` trả nguyên envelope B02 cộng `saved` và `activated:false`, phù hợp callback của `BriefAnalysisPanel`. Việc này vẫn cần N1 nối giao diện vào endpoint.

API phân tích nhận brief tối đa 12.000 Unicode code point; dispatcher vẫn giới hạn body JSON 64 KiB. Các API mutation khác nhận JSON object, không nhận đường dẫn file. Không dùng service/gold eval làm runtime input.

### Dữ liệu và migration

- Thêm bảng `n5_brand_profiles`, không xóa/reset bài, nguồn, tài khoản, session hoặc database cũ. Trigger cấm UPDATE/DELETE profile version. Không tự chuyển brand flat cũ thành một hồ sơ có provenance giả.
- Raw profile, provenance, nguồn, missing/confirmed-absent và các version giữ riêng. `profileHash` dùng JSON canonical để không thay đổi do thứ tự key khi lưu/đọc.
- Khi nhập qua HTTP, mọi claim được chuẩn hóa về `unverified`/evidence refs rỗng. `submittedProfile` giữ đúng bản người dùng gửi để audit, không phải báo cáo fact-check. Bản do B02 sinh vốn đã dùng chính sách này.
- Chỉ kích hoạt khi đủ `name` (2–80), `description` (10–2.000), `audience` và `voice` (5–1.000 ký tự), các trường đó không còn được gắn missing, profile không có errors. Hồ sơ thiếu vẫn lưu/hiện câu hỏi được; không lấy dữ liệu thương hiệu cũ điền vào.
- Projection dùng nguyên văn product label, chưa biết price thì để chuỗi rỗng; không suy ra giá/tác giả/publisher. `approvedClaims` rỗng, claim đầu vào nằm trong `unverifiedClaims`. `profileRef`, missing-info, confirmed-absent và origin đi cùng brand; raw provenance tra được qua API phiên bản.
- Activate làm mất hiệu lực verification/Editor/schema/approval/submission cũ. Schema author/publisher cũ không kế thừa; admin cấu hình lại cho brand mới. Nguồn và snapshot lịch sử được giữ nguyên; nguồn fixture vẫn mang nhãn fixture, không trở thành web evidence.
- Activation, profile pointer, invalidation, workspace revision và audit nằm trong **cùng transaction**. Nếu lỗi commit, cả SQLite và state RAM được rollback. Không giữ DB lock qua lời gọi mạng.
- Sau khi đã dùng profile versioned, `PUT /api/brand` flat cũ trả 409, yêu cầu lưu/kích hoạt version mới để không sửa brand ngoài provenance/history. Workspace cũ chưa activate profile tiếp tục dùng API flat như trước.

## Bạn có thể chạy ngay

Từ thư mục `nhom-19`:

```powershell
conda activate se373
python -m backend.n5_integration_demo
python -m backend.n5_demo
python -m backend.n5_preflight
```

Demo thứ nhất minh họa B02 trả candidate còn thiếu → bị chặn activate → người dùng bổ sung clarification mẫu có nguồn → lưu version 2 → preview/xác nhận activate; không tự nâng claim thành supported. Demo thứ hai minh họa Editor **v2 fixture** → duyệt → WordPress stub timeout → đối soát, chỉ một write. Cả hai dùng workspace riêng `.local/`, không gọi mạng hay đọc `.env`.

Preflight là CLI được gọi chủ động; chỉ đọc cấu hình local và báo **tên biến còn thiếu**, không in secret hoặc gọi dịch vụ. Exit code 0 nghĩa cấu hình tĩnh hợp lệ; 2 nghĩa còn việc cấu hình. `liveVerified=false` luôn nhắc rằng chưa xác nhận quyền/site/markup thật. Tests gọi hàm preflight với mapping riêng, không đọc `.env`.

Máy này đã được tạo `.env` từ placeholder của `.env.example` vì trước đó chưa có file; `.env` bị Git ignore. Hiện thiếu bốn giá trị WordPress: client ID, client secret, publish site ID, publish site URL. Callback mẫu đã có.

## Kết quả kiểm tra đã chạy

| Kiểm tra | Kết quả ngày 06/11 |
| --- | --- |
| `npm test` | **271 passed**, một cảnh báo deprecation TestClient có sẵn; 118,44 giây |
| Phân bổ test | 141 baseline + 100 B01/B02 giữ từ N2 + 30 case N5 tích hợp mới (tính tham số hóa) |
| `npm run build` | TypeScript/Vite thành công, 2.012 modules |
| `npm run eval` | Thành công, providerCalls=0; fixture retrieval 6/6, claims 12/12, injection 5 TP/3 TN/0 FP/0 FN |
| Demo BrandProfile | Version 1 thiếu dữ kiện bị chặn; version 2 có clarification mẫu được activate, approvedClaims vẫn rỗng; zero network |
| Demo Editor v2/publication | Trước confirm HTTP 409, timeout → uncertain → reconcile succeeded; một write stub, hai read stub, zero network |
| Preflight trên máy này | Cấu hình chưa đủ, liệt kê đúng bốn biến còn thiếu; không in giá trị secret, liveVerified=false |

Test mới bao phủ checklist/provenance sai, report v1/v2, stale revision/expected version/hash, hai lần lưu tranh chấp khi model đang chạy, giữ nguyên reports gốc, quyền, HTTP size limit, thiếu provider, không fallback, migration/restart, profile SQL immutability và rollback activation cả state/audit. Job trước policy v2 không thể execute sau upgrade; test xác nhận không có write.

Bằng chứng local: `.local/n5-integration-demo/45ffd2d942a1/evidence.json` và `.local/n5-demo/aa7071d062cc/evidence.json`. Chạy lại tạo thư mục riêng khác ID. Đây là test logic/contract và fixture, không phải nghiệm thu chất lượng model, UI, OAuth hoặc WordPress thật.

## Phần bạn cần làm tay với WordPress

Bạn hiện chưa có site và đang học WordPress: bắt đầu bằng [hướng dẫn tạo site/lưu bài nháp](wordpress-first-steps.md). Các bước OAuth bên dưới dành cho sau khi bạn đã thao tác được trên site thử nghiệm.

1. Tạo site WordPress.com thử nghiệm của nhóm và đăng ký OAuth app trong [Applications Manager](https://developer.wordpress.com/apps/). OAuth cần client ID, client secret và redirect URI khớp đăng ký; xem [tài liệu chính thức](https://developer.wordpress.com/docs/api/oauth2/).
2. Điền client ID/secret trực tiếp vào `.env`, đặt callback development `http://localhost:5173/api/wordpress/callback`. Không gửi secret vào chat/Git.
3. Chạy `npm run dev`, mở **http://localhost:5173**, đăng nhập admin, vào Thương hiệu → WordPress → Kết nối. Chọn đúng site và cấp quyền.
4. Lấy `site.id` và `site.url` từ `GET /api/wordpress` bằng phiên admin, điền `WORDPRESS_PUBLISH_SITE_ID` và `WORDPRESS_PUBLISH_SITE_URL` trong `.env`. Nếu đã biết chính xác ID/URL, có thể điền từ bước 2.
5. Restart backend để đọc cấu hình mới; do token chỉ giữ trong bộ nhớ, kết nối OAuth lại sau restart. Chạy `python -m backend.n5_preflight` và kiểm `GET /api/wordpress/publication-config`.
6. Cấu hình author/publisher qua `/api/brand/schema-profile`; nhận verification thật từ N3 và Editor v2 thật từ N4. N1 nối màn review/confirm/job. Tạo draft thử, kiểm nhãn AI và `<script type="application/ld+json">` có được giữ; sau đó reviewer duyệt đúng snapshot và xác nhận đúng target/payload mới execute publish.
7. Giữ URL, audit, kết quả từng case; thử update/slug/trash trên site dùng để thử. Khi timeout/HTML bị thay đổi: giữ uncertain, đối soát; không ép gửi lại khi chưa rõ kết quả. Nếu dùng fixture trên site thử, chủ động bật cờ fixture và giữ nhãn mẫu; mặc định cờ tắt.

Phần này chưa có tài khoản/site/secret thật trong đợt triển khai, nên chưa thực hiện OAuth hoặc đăng thật. Không có thay đổi nào được gửi đến WordPress. Lệnh preflight có thể dùng trước khi có account để kiểm danh sách cần chuẩn bị.

## Các phần còn phụ thuộc nhóm

- N4 vẫn phải thực hiện Editor/rubric/judge/vòng sửa thật; contract v2 và fixture không thay thuật toán hoặc số đo chất lượng.
- N3 vẫn phải bổ sung trust tier, nguồn độc lập và policy số liệu 1A/2B; N5 chưa tự nâng report thiếu policy thành đạt tiêu chí môn học.
- N2 vẫn phụ trách generator prompt và engine/parser/batch visibility. Đợt này chỉ tích hợp service brief B01/B02 đã có.
- N1 nối UI vào API/profile/version/editor/publication; chưa có thay đổi giao diện hoặc visual QA trong đợt này.
- Kiểm thử WordPress/model thật, review chéo và nghiệm thu U1/U2/U3 còn cần dữ liệu/tài khoản và phối hợp nhóm.
