# Đợt A — Baseline và hợp đồng bàn giao N6.5

Ngày: 15/11/2026. Nhánh: `feat/publishing-n6-acceptance`. Commit gốc: `cb8bfebac610cad42b83df4f667a6d9ae78d09c7`.

## Phạm vi đã thực hiện

A01: tạo nhánh riêng. Trước khi sửa, tracked tree sạch; chỉ TODO.md từ lượt lập kế hoạch còn untracked, đã giữ nguyên các đợt B–G. A02: đồng bộ npm theo lockfile, kiểm môi trường và chạy đủ bốn lệnh baseline. A03: rà đường gọi code. A04: sửa hai link N6, mô tả hai gate và ownership audit/lease; bổ sung bảng nơi gọi trong README domain. Chưa sửa code nghiệp vụ hoặc test trong đợt này.

A05: đã chuẩn bị bảng đề xuất dưới đây; chưa được các owner đồng thuận. Không tự ghi đã trao đổi, không gửi tin cho thành viên và chưa mở PR.

## Môi trường và baseline

Python 3.12.16, Node v22.23.4, Conda se373. `pip check`: không có dependency hỏng. `npm ci`: 58 packages, audit 59, zero vulnerabilities. Đây không thay thế kiểm tra PostgreSQL thực tế.

| Lệnh | Kết quả |
| --- | --- |
| npm test | PASS: 992 passed, 1 skipped, 1 cảnh báo; 169,57 giây |
| npm run build | PASS, TypeScript/Vite thành công |
| npm run eval | PASS, fixture offline; không phải chất lượng model |
| npm run test:e2e | FAIL: 7/7 test thất bại; phân nhóm bên dưới |

Log gốc trên máy: `.local/n6-a-baseline/{test,build,eval,test-e2e}.log`. E2E có screenshot/trace trong test-results và playwright-report; các đường này bị ignore. Không gọi provider/WordPress thật; không lấy số test từ đợt cũ làm baseline mới.

## Lỗi E2E đã tái hiện, cần sửa ở các đợt sau

1. newsrooms.spec.ts dòng 19, 62, 236: `getByLabel("Mật khẩu")` khớp cả input và nút Hiện mật khẩu; Playwright báo strict-mode violation. Đề xuất chọn input bằng ID hoặc exact label, sau đó chạy lại để lộ các bước tiếp theo. Đây là lỗi selector, chưa chứng minh luồng nghiệp vụ hỏng.
2. newsrooms.spec.ts dòng 102: không tìm được nút Cộng tác trong homeActions. Cần đối chiếu điều hướng mới với tiêu chí UI, không tự thêm lại nút chỉ để khớp test cũ.
3. publishing.spec.ts: ca sai mật khẩu nhận `Nguồn gửi không được phép.` thay vì lỗi tài khoản. Hai ca publication tiếp theo còn ở màn login. Cần rà Origin của fixture Vite 5174/backend 3101, middleware và proxy; đây là lỗi baseline trước luồng nghiệp vụ, chưa kết luận publish/reconciliation hỏng.

Chưa sửa các lỗi này trong đợt A. Ưu tiên xử lý harness Origin/selector trước khi chạy lại nghiệm thu UC-10 trong đợt D; giữ lại baseline lỗi làm đối chiếu regression.

## Đường gọi đã đối chiếu

- `backend/__main__.py` tạo client qua `provider.configured_client` → `llm/config.py` → `llm/client.py`; create_app nhận client inject.
- `backend/app.py` kiểm session, `X-Folio-Newsroom`, membership và chọn request.state.services. `NewsroomServices.get()` tạo Store/app theo tòa soạn (SQLite riêng hoặc PostgreSQL schema); không dùng một N5 instance chung cho mọi tòa soạn.
- `api/routers/__init__.py` đăng ký publications trước articles/fallback. `api/routers/publications.py` chọn services.n5 → N5API.dispatch.
- `N5API.content_gate` → evaluate_content_gate; `N5API.gate` → evaluate_publication_gate. Content binding không gắn schema; publication binding gắn schema và báo cáo. Router/dispatcher không phải lớp thay thế cho gate.
- Gate editorial thực hiện ở `domains/editorial/approval_gate.py`; `agent/content.py` vẫn là facade và có caller hiện tại. N3 boundary là `claim_report_boundary.attach_claim_report`; không có HTTP để browser tự gửi report đạt.
- `n5_schema.generate/generate_with_client/validate` sinh và kiểm dữ liệu. `n5_repository` giữ revision/record/audit/job/attempt/lease. `n5_wordpress.WordPressPosts` read/write/result; `wordpress.WordPressConnection` giữ OAuth.
- Frontend: `ArticleDetail.tsx` ghép `PublicationPanel.tsx`; API client mang newsroom context. Panel gọi submission/schema/publication và job confirm/execute/reconcile. Bản đồ file cũ/mới/nơi gọi đã điền trong README domain; chưa có căn cứ xóa wrapper nào.

## Contract và câu hỏi cần owner xác nhận (A05 còn mở)

| Điểm chạm | Đề xuất dựa trên code | Owner cần xác nhận | Điều kiện chốt |
| --- | --- | --- | --- |
| Quyền/identity | actor dùng danh tính tài khoản; kiểm owner, writer/reviewer, canPublish và tòa soạn ở server | Huy + Nghĩa | Ma trận quyền và test chéo tòa soạn được review |
| Tự duyệt | Code cho owner ngoại lệ self-review; confirm cùng actor còn phụ thuộc canPublish. Chưa thấy đây là bằng chứng một mode strict riêng | Huy + Nghĩa | Ghi chính sách Solo/Team và đối chiếu đề; không gọi mọi owner flow là two-person approval |
| ClaimReport | Giữ report gốc, kiểm policy v2/revision/hash/quote/snapshot và 1A/2B; normalize qua backend boundary | Dương + Nghĩa | Ví dụ hợp lệ/thiếu/cũ và test boundary thống nhất |
| EditorReview | Đọc checklist độc lập đúng revision/hash; nội dung đạt rồi mới sinh markup | Huy + Nghĩa | Rubric/version, vị trí finding và ngưỡng pass được review |
| Bài/metadata | FAQ/steps phải lấy từ phần hiển thị; author/publisher từ brand kit; sửa bài làm đổi revision/dateModified và vô hiệu artifact liên quan | Quỳnh + Nghĩa | Sample trước/sau sửa và test stale result |
| MCP | Bọc service hiện tại; server kiểm principal/scope/newsroom; draft không nâng thành publish | Dương + Quỳnh + Huy + Nghĩa | Chốt tools/resources/schema và đường agent chuyển sang MCP client |
| Gateway | Dùng hợp đồng Client.json; chat key tách embedding; test inject stub, không fallback fixture khi provider thật lỗi | Quỳnh + Huy + Nghĩa; Đông rà caller N2 | Caller/error/budget contract được review trước khi đổi |

Đây là đề xuất chờ review, chưa phải cam kết của các owner. Người dùng có thể gửi bảng này cho nhóm; sau khi có phản hồi, ghi ngày/người/PR/quyết định vào đây và mới tích A05.

## Backlog chuyển tiếp

- UC-06: đã có engine/API; đợt C cần bộ eval, metadata sau sửa, bằng chứng thực thi và Rich Results bổ sung khi phù hợp.
- UC-10: ưu tiên sửa baseline E2E, rà quyền owner/canPublish và isolation, rồi nghiệm thu WordPress thật. Không suy từ lỗi login của test thành lỗi CMS.
- UC-11: chưa có MCP server/client/dependency; cần E01–E08. Có helper retrieval hoặc HTTP route chưa đủ UC-11.
- Gateway: tài liệu platform nói tự fallback stub còn mâu thuẫn cấu hình/hướng dẫn provider; đưa B04 xử lý.
- PostgreSQL/Docker và OAuth/site/model thật chưa chạy ở đợt A.

## Việc sửa tài liệu

Hai README dùng link `docs/README.md#phân-công-n6` thay tài liệu N6 bị thiếu. README cá nhân phân biệt gate nội dung và gate publication; lease thuộc repo; tên bảng là n5_audit. README domain bỏ cam kết exactly-once tuyệt đối và có bảng giữ wrapper theo caller. Các thay đổi chỉ phản ánh code đã đọc, không làm chứng cứ nghiệm thu các UC.
