# TODO N6.5 — Nguyễn Hữu Nghĩa

Ngày lập: 15/11/2026. Phạm vi theo README cá nhân/domain: UC-06, UC-10, UC-11 và LLM Gateway. Đây là kế hoạch thực hiện; chưa đánh dấu nghiệm thu từ việc đọc code hoặc kết quả kiểm thử cũ.

## 1. Hiện trạng để bắt đầu

| Cụm | Đã thấy trong code | Công việc chính tiếp theo |
| --- | --- | --- |
| UC-06 | Generator, validator, repair có giới hạn, API, vùng JSON-LD | Rà theo luồng tòa soạn hiện tại; hoàn thiện eval và bằng chứng |
| UC-10 | Gửi/rút/duyệt, publication job, WordPress.com adapter, audit, UI, E2E giả lập | Kiểm lại quyền owner/writer/reviewer, Solo/Team, cô lập tòa soạn và nghiệm thu site thật |
| UC-11 | Có service nghiệp vụ để tái sử dụng; chưa thấy MCP server/client | Xây contract, server, client nội bộ, quyền, trace và demo client ngoài |
| LLM Gateway | Client/config/cleaner/provider và tests đã có | Rà tương thích các caller, lỗi/budget/secret và cập nhật tài liệu đúng hành vi |

Tài liệu đầu vào: [README cá nhân](../README.md), [README domain](../../../domains/05-publishing-and-governance/README.md), [ma trận UC](../../../README.md#tra-nhanh-11-use-case-uc-01--uc-11), [cấu hình LLM](../../../architecture/llm-providers.md), [quy tắc phối hợp](../../../archive/project/team-coordination-rules.md).

Đợt A đã sửa link N6 của hai README sang bảng phân công hiện có; đường dẫn cũ `docs/project/n6-ban-giao-nghiep-vu.md` không tồn tại. Bảng N6 đang có tại `docs/README.md`. Những phần đối chiếu UC ngày 27/10 chỉ dùng tra tiêu chí, không dùng các cột trạng thái cũ để kết luận code hiện tại.

## 2. Thứ tự thực hiện

### Đợt A — Chốt hiện trạng và hợp đồng bàn giao

- [x] A01. Tạo nhánh `feat/publishing-n6-acceptance`, ghi commit gốc và kiểm tra local sạch trước khi sửa.
- [x] A02. Kiểm tra môi trường Python/Node/dependency rồi chạy baseline `npm test`, `npm run build`, `npm run eval`, `npm run test:e2e`; lưu kết quả mới, không dùng số test cũ làm hiện trạng.
- [x] A03. Lần theo đường gọi thật: router → N5API → publishing/editorial service → repo/WordPress; UI ArticleDetail → PublicationPanel. Đánh dấu hàm còn được gọi trước khi đề xuất bỏ file cũ.
- [x] A04. Sửa link N6 hỏng hoặc đổi sang tài liệu phân công còn tồn tại. Đồng bộ mô tả gate: duyệt nội dung trước, JSON-LD sau, xác nhận publication cuối.
- [ ] A05. Chốt với Huy/Quỳnh/Dương các điểm chạm: quyền tòa soạn, Editor/ClaimReport, revision/hash, FAQ/steps/dateModified và ranh giới MCP. Ghi quyết định vào PR, không tự chuyển quyền sở hữu các module chung.

**Đầu ra:** baseline hiện tại + bảng file/hàm/nơi gọi + danh sách thiếu theo UC. **Qua đợt khi:** xác định được lỗi cần sửa và người phối hợp; các thay đổi tiếp theo có contract rõ.

### Đợt B — Rà LLM Gateway do Nghĩa quản lý

- [x] B01. Rà `backend/llm/config.py`, `client.py`, `cleaner.py`, `backend/llm/provider.py` và các caller hiện tại; xác nhận bộ chat `LLM_PROVIDER`, `BASE_URL`, `API_KEY`, `MODEL` dùng nhất quán.
- [x] B02. Kiểm tra tách key chat/embedding, placeholder/URL/model sai, model ngoài registry và đổi model/endpoint. Rà riêng CLI trial N2 vì có thể vẫn đọc biến Upstage riêng.
- [x] B03. Kiểm tra JSON/schema sai, response_format không hỗ trợ, timeout/429/5xx, reasoning output, token/call budget và log không lộ key. Chỉ sửa khi tái hiện lỗi; giữ hợp đồng Client.json của các caller.
- [x] B04. Sửa tài liệu platform đang mô tả tự fallback sang stub: tests/demo phải inject stub rõ ràng; provider thật lỗi không được âm thầm biến thành fixture thành công.

**Kết quả:** [Rà soát Gateway đợt B](B-gateway.md); 236 test offline đạt, chưa nghiệm thu provider thật.

**Đầu ra:** cấu hình mẫu ngắn, ma trận lỗi và kết quả test gateway. **Qua đợt khi:** cấu hình thiếu/sai và lỗi model trả trạng thái rõ; các caller N2/N3/N4/N5 còn tương thích.

### Đợt C — Hoàn thiện nghiệm thu UC-06

- [ ] C01. Rà `backend/domains/publishing/schema.py`, N5API và PublicationPanel: chỉ sinh theo nội dung đã duyệt, đúng revision/brand; thay bài/brand thì report/approval cũ mất hiệu lực.
- [x] C02. Kiểm bốn loại trong tập con đã chọn: Article, Organization, FAQPage có FAQ thật, HowTo có steps thật. Chỉ bổ sung BlogPosting/tools nếu xác định là yêu cầu cần hỗ trợ, không mở rộng chỉ vì tên được liệt kê trong README.
- [ ] C03. Với Quỳnh, chốt annotation FAQ/steps từ Writer và sau sửa bài; kiểm hỏi/đáp nguyên văn, thứ tự bước, ký tự đặc biệt, author/publisher từ brand kit và dateModified theo lần sửa thật.
- [ ] C04. Chạy ít nhất năm scenario: có FAQ; hướng dẫn nhiều bước; không FAQ; ký tự đặc biệt; yêu cầu rating/review không có dữ liệu. Thêm thiếu metadata, output sai sau hai lần sửa, stale result, sửa bài và đổi tòa soạn.
- [x] C05. Tạo runner/report eval riêng hoặc tích hợp runner chung: xuất kết quả từng case, tỷ lệ markup hợp lệ, số lần sửa và số trường bịa; tách output xác định/stub với output model thật.
- [ ] C06. Thu bằng chứng Google Rich Results Test khi phù hợp theo README. Ghi rõ kết quả và phạm vi; validator JSON Schema/nội dung của nhóm vẫn là kiểm tra chính theo đề.

**Kết quả đang thực hiện:** [Rà soát và eval UC-06 đợt C](../../../domains/05-publishing-and-governance/bao-cao-uc-06.md). C01/C04 còn phần cô lập tòa soạn cần kiểm chứng; C03 chờ phối hợp N4; C06 là bằng chứng phụ tùy chọn.

**Đầu ra:** JSON-LD + validation/repair reports + bảng eval tái lập được. **Qua đợt khi:** đủ năm scenario, không có trường bịa trên tập đánh giá, sửa tối đa hai lần và không dùng kết quả sai để xuất bản.

### Đợt D — Rà UC-10 sau thay đổi tòa soạn

- [x] D01. Kiểm chuỗi UI/API: writer gửi/rút → người có quyền duyệt nội dung/trả sửa → sinh schema → lập yêu cầu → xác nhận đúng đích/payload → execute → theo dõi kết quả.
- [ ] D02. Cùng Huy chốt ma trận owner/writer/reviewer và canPublish trong Solo/Team. Kiểm quyền bằng danh tính tài khoản thật, không chỉ nhãn role. Nếu Solo cho tự duyệt thì phải có chính sách rõ, audit và đối chiếu tiêu chí môn học; không áp ngoại lệ đó âm thầm cho Team.
- [x] D03. Kiểm cô lập hai tòa soạn: không đọc/gửi/confirm/reconcile job, revision hoặc audit của tòa soạn khác; chuyển tòa soạn không tái sử dụng nhầm approval, OAuth token, site hay job cũ.
- [ ] D04. Kiểm gate với ClaimReport/Editor thật đúng revision/hash/policy; chặn báo cáo thiếu/cũ, bằng chứng không đủ, thiếu nhãn AI hoặc trượt compliance. Không tự tạo báo cáo đạt cho bài thật.
- [x] D05. Chạy sáu scenario đề: đạt rồi duyệt/đăng; từ chối; thiếu nhãn AI; domain khác; timeout rồi thử tiếp; yêu cầu bỏ duyệt. Thêm draft/update/slug/trash, double click, hai reviewer, restart/crash và sai payloadHash.
- [x] D06. Rà idempotency: requestId, remote ID/slug, lease, scope và checkpoint. Sau mất phản hồi phải uncertain và đối soát chỉ đọc; không tự ghi lại. Mô tả cơ chế theo bằng chứng đã kiểm, tránh hứa exactly-once tuyệt đối cho dịch vụ bên ngoài.
- [ ] D07. Kiểm audit đủ actor/thời điểm/action/quyết định/revision/site/URL và có thể lần từ UI tới bản ghi; không chứa token/secret. Rà SQLite và đường PostgreSQL/Docker nhóm đang dùng, phối hợp Huy khi cần sửa storage/migration.
- [x] D08. Cập nhật E2E publishing/newsrooms theo luồng hiện tại, dùng database riêng và WordPress giả lập. Ghi screenshot/trace khi lỗi, không chạy trên dữ liệu người dùng.

**Kết quả offline 16/11/2026:** [Báo cáo UC-10 đợt D](../../../domains/05-publishing-and-governance/bao-cao-uc-10.md); E2E 7/7, backend 992 passed và 1 skipped. Các ô đã đánh dấu chỉ nghiệm thu phạm vi fixture/mock. D02 chờ chốt chính sách với Huy, D04 chờ báo cáo N3/N4 thật, D07 còn PostgreSQL/Docker. WordPress thật vẫn chưa nghiệm thu.

**Đầu ra:** ma trận quyền/cô lập tòa soạn + test/recovery report + E2E. **Qua đợt khi:** thao tác ngoài quyền/ngoài site không có side effect; các trường hợp ngắt/phản hồi mất không gây ghi trùng trong bộ kiểm thử.

### Đợt E — Xây mới UC-11 MCP

- [x] E01. Đọc tiêu chí [UC-11](../../../archive/initial-analysis/KiemTraDeTai/03-UseCases/UC-11-MCPServer.md), kiểm lại đề gốc; chọn SDK/transport và ghi quyết định. Bắt đầu với một transport/client chạy được, chưa mở thêm deployment từ xa khi chưa cần.
- [x] E02. Chốt input/output schema, lỗi và side effect của năm tools: `kb_search`, `fetch_url`, `check_similarity`, `validate_schema`, `wp_create_draft`. Bọc service đang có, không viết lại thuật toán truy hồi/WordPress.
- [x] E03. Công bố resources brand profile, brand voice/style guide và allowlist theo đúng tòa soạn; không trả .env, key, token hoặc cấu hình bí mật.
- [x] E04. Thực thi scope `read`, `research`, `cms_draft` ở server trước side effect. Principal, scope và newsroom context do server xác thực/cấp; không lấy quyền từ tham số client tự khai. Fact-checker/Editor không nhận quyền CMS; tool draft không được nâng status thành publish.
- [ ] E05. Worker tòa soạn đã tra kho nguồn qua `kb_search` với scope `read`. Kiểm thử SQLite đã đối chiếu trace của bài với audit MCP. Còn kiểm PostgreSQL và phối hợp Dương/Quỳnh/Huy để ghép các điểm gọi tool khác.
- [x] E06. Mỗi request có request/run ID, client/actor, tòa soạn, scope, tool/resource, thời gian, kết quả/lỗi và audit cho thao tác ghi; redact secret trước khi lưu hoặc trả về.
- [x] E07. Chạy ít nhất năm nhóm case qua protocol/client thật: gọi hợp lệ năm tools; read gọi draft bị chặn; fetch URL ngoài allowlist/redirect bị chặn; tham số sai schema; client bên ngoài kết nối và dùng được. Thêm request chéo tòa soạn và kiểm không trả secret.
- [ ] E08. Chuẩn bị hướng dẫn khởi động server, cấu hình client, schema/catalog, trace và video demo client ngoài. Tests tự động dùng nguồn/CMS giả lập, không nạp .env hoặc gọi dịch vụ thật.

**Tiến độ:** [Nền tảng MCP đợt E](../../../domains/05-publishing-and-governance/bao-cao-uc-11.md). E01–E04 xong trong phạm vi stdio/SQLite/offline. E05 đã ghép tra kho nguồn, còn các điểm gọi khác; E06 có audit/trace nghiệp vụ và metadata protocol; E07 đã kiểm SDK/client process riêng và Inspector CLI bên ngoài; E08 có hướng dẫn, còn video. UC-11 chưa nghiệm thu hoàn tất.

**Đầu ra dự kiến:** MCP entry point/server adapter + client adapter + contract tools/resources + tests + demo ngoài. Đường dẫn package/file mới chốt sau E01, không coi một HTTP route tự viết là MCP.

**Qua đợt khi:** có handshake/list/call/read resources qua MCP, quyền và allowlist kiểm ở server, agent nội bộ dùng client, client ngoài kết nối được và đủ năm nhóm eval có bằng chứng.

### Đợt F — WordPress/model thật và minh chứng

- [ ] F01. Chuẩn bị site WordPress.com thử nghiệm thuộc nhóm, noindex cho brand hư cấu; OAuth app/client ID/secret/callback khớp. Không gửi secret trong chat/Git.
- [ ] F02. Kiểm `python -m backend.tools.diagnostics.wordpress_preflight` và cấu hình trong đúng tòa soạn. Preflight chỉ kiểm cấu hình tĩnh, không chứng minh OAuth/site hoạt động.
- [ ] F03. Chạy draft trước; mở bài CMS để kiểm nội dung/nhãn AI/JSON-LD. Nếu CMS loại markup hoặc response không khớp thì giữ trạng thái đúng, ghi nhận và sửa adapter/cấu hình phù hợp; không ép thành succeeded.
- [ ] F04. Dùng verification thật từ Dương và Editor thật từ Huy, bài/metadata từ Quỳnh. Reviewer quyết định đúng site/action/payload rồi nghiệm thu publish/update/slug/trash trên site thử nghiệm.
- [ ] F05. Chạy gateway/schema bằng provider thật khi đã có cấu hình và ngân sách được thống nhất. Lưu usage/lỗi/thời gian, giữ dữ liệu/model/config để tái lập; không lấy fixture làm số đo chất lượng model.
- [ ] F06. Thu URL/remote ID, markup, audit/trace, hình và kết quả từng case. Chạy regression trước/sau thay đổi, ghi số liệu và giới hạn còn lại.

**Phần Nghĩa làm tay:** tạo/cấp quyền WordPress, nhập secret trên máy, kiểm draft trong dashboard, thao tác client MCP bên ngoài và quay demo. Chuẩn bị F01 song song từ đợt A; chỉ gửi CMS sau khi đúng điều kiện/người duyệt.

### Đợt G — Hoàn tất bàn giao N6.5

- [ ] G01. Chạy lại `npm test`, `npm run build`, `npm run eval`, `npm run test:e2e` và bộ eval UC-06/10/11 mới; lưu lệnh, kết quả, môi trường và giới hạn.
- [ ] G02. Điền ba dòng UC-06/UC-10/UC-11 trong README cá nhân: luồng đã rà/phần sửa, kiểm thử/kết quả và PR. Luồng chưa xong ghi rõ bước thiếu; không tự đánh hoàn tất từ test stub.
- [ ] G03. Điền bảng domain: file cũ → nghiệp vụ/hàm đã thay → file mới → nơi gọi hiện tại → phần giữ/bỏ. Cập nhật map cả gateway, PublicationPanel và MCP.
- [ ] G04. Mở PR theo phần việc để dễ review; hợp đồng cần owner bên gọi/bên nhận cùng xem, Huy tổng hợp N6.6. Chỉ đề xuất xóa wrapper/file cũ sau khi kiểm hết nơi gọi và regression.
- [ ] G05. Chuẩn bị demo ngắn: bài đã duyệt → JSON-LD; gate từ chối một case sai; timeout/đối soát; MCP client read bị chặn tạo draft; chỉ rõ phần live và fixture.

## 3. Người cần phối hợp

| Người | Nghĩa cần nhận/chốt | Nghĩa bàn giao |
| --- | --- | --- |
| Huy (MocHuy) | Editor, quyền/lifecycle, storage, cách ghép UI | Gate/publishing/MCP contract, component và kết quả kiểm thử |
| Quỳnh (wuindapoet) | Bài/FAQ/steps/dateModified và vị trí gọi trong workflow | SchemaResult, gateway ổn định và MCP client adapter |
| Dương (elaine-tran-24) | ClaimReport, retrieval/fetch và trust policy | Tool wrappers/scopes, kết quả kiểm tra boundary và trace |
| Đông (donguit2006) | BrandProfile, cấu hình caller N2 và CSS chung | Contract dùng brand cho schema/resources và hướng dẫn gateway |

## 4. Lệnh kiểm tra ban đầu

Chạy trong repo; bước cài dependency chỉ cần khi môi trường chưa đồng bộ.

```powershell
conda activate se373
python -m pip install -r requirements.txt
npm ci
$env:FOLIO_PYTHON = (Get-Command python).Source
npm test
npm run build
npm run eval
$env:E2E_PYTHON = (Get-Command python).Source
# Nếu dùng Chrome đã cài trên máy
$env:E2E_BROWSER_CHANNEL = "chrome"
npm run test:e2e
```

Nếu không có Chrome: cài browser bằng `npx playwright install chromium`, bỏ `E2E_BROWSER_CHANNEL` rồi chạy E2E. Bộ kiểm thử phải dùng dữ liệu riêng và không gửi tới WordPress/model thật.

## 5. Tiêu chí đánh dấu xong

Mỗi việc chỉ tích xong khi có thay đổi cụ thể hoặc kết luận giữ nguyên kèm bằng chứng. Mỗi UC cần đủ chức năng, bảo vệ phía server và dữ liệu đánh giá/trace theo đề. Không dùng số test cũ, việc đã push, hoặc một screenshot giao diện làm căn cứ duy nhất để đóng UC.
## Theo dõi đợt A

Xem [A-baseline.md](A-baseline.md). A02 đánh dấu đã chạy và ghi baseline, không có nghĩa mọi kiểm tra đều pass. A05 còn chờ owner xác nhận; đã chuẩn bị câu hỏi/contract, chưa liên hệ hoặc tự ghi đồng thuận thay nhóm.
