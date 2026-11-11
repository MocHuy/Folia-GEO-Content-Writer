# N5: duyệt nội dung → JSON-LD → WordPress

Cập nhật 11/11/2026. Panel **Duyệt và xuất bản** nằm trong chi tiết bài đã có nội dung và dừng xử lý. Luồng này dùng API N5; preview local cũ được giữ để tương thích nhưng không thay phép đăng WordPress.

## Thao tác theo vai trò

1. Admin cấu hình tác giả và publisher trong brand kit qua vùng JSON-LD trước khi tạo/kiểm tra bài. Publisher phải khớp tên thương hiệu. Đổi cấu hình này vô hiệu báo cáo/duyệt cũ.
2. Writer nhận verification hiện hành và Editor độc lập, rồi gửi đúng revision. Có thể rút phiên gửi. Đọc preview và các tab Kiểm tra/Biên tập/Nguồn trước khi quyết định.
3. Reviewer nhập nhận xét ít nhất 5 ký tự để duyệt nội dung hoặc trả sửa. Server kiểm lại nhãn AI, verification, Editor và revision. Chưa có markup không chặn bước duyệt nội dung.
4. Writer sinh/kiểm JSON-LD sau duyệt. Nút trong giao diện dùng generator xác định, không gọi model. API mode AI vẫn giữ giới hạn sửa và kiểm kết quả về muộn. Markup lỗi không thể xuất bản; thiếu author/publisher phải bổ sung dữ kiện, không tự bịa.
5. Writer chọn action, đúng site allowlist và remote ID khi cần. Lập yêu cầu không tự gửi CMS. Reviewer đọc action/revision/site/URL/payload hash rồi xác nhận hoặc hủy. Người tạo yêu cầu không tự xác nhận. Draft không cần quyết định publish; mọi lần gửi vẫn có thao tác rõ ràng.
6. Writer/reviewer chủ động gửi job đã xác nhận. Timeout hoặc nội dung CMS không khớp chuyển uncertain: chỉ reviewer đối soát bằng đọc. Không mở lại nút gửi khi uncertain; server tiếp tục giữ khóa đích.

Chưa có site vẫn duyệt nội dung/kiểm markup được; phần WordPress hiển thị lý do và khóa lập job. Fixture giữ nhãn và mặc định không được đăng thật. Job có trạng thái WordPress riêng; duyệt nội dung không tự đặt bài thành đã đăng.

## API và dữ liệu

- Content binding gắn nội dung/brand/evidence/verification/Editor, không gắn markup. Publication payload vẫn gắn đầy đủ tất cả artifact.
- `GET submission` thêm `contentApproved`, `contentGateReasons`; `gateReasons` vẫn là điều kiện publication, gồm JSON-LD.
- `POST schema` yêu cầu content approval hiện hành. Sinh markup giữ approval đó nhưng không thay payload đã xác nhận của job cũ.
- Policy mới `n5-content-then-schema-v3`: job cũ chưa chạy phải lập/xác nhận lại. Giữ nguyên lịch sử; uncertain cũ vẫn được đối soát chỉ đọc.
- Verification v1 chỉ giữ để đọc lịch sử. Gate hiện hành yêu cầu v2; bài AI không dùng bằng chứng fixture dù claim mẫu có verdict supported.

## N3 → N5

N3 gọi `FactCheckerService.check_and_attach(store, article_id)` hoặc `backend.claim_report_boundary.attach_claim_report` sau khi tính báo cáo. Không có endpoint để browser tự tạo báo cáo đạt.

Adapter kiểm JSON Schema N3, ID/version/hash (chuẩn hóa prefix sha256), policy, vị trí/quote, coverage và số liệu, summary/checks, chunk/source/snapshot/offset, an toàn nguồn và 1A/2B độc lập. Tier/domain lấy từ bank snapshot đang lưu, không tin tier do report khai. Không bỏ lỗi hoặc lấp bằng fixture.

Kết quả chuẩn hóa để UI/gate đọc; report gốc giữ trong immutable n5_records. Gắn report và vô hiệu artifact cũ cùng transaction; stale result bị từ chối. Workflow batch hiện có vẫn giữ thuật toán model của nó và đi qua policy snapshot/1A-2B chung ở gate. Helper không thay thế việc đánh giá chất lượng Fact-checker/retrieval.

## Kiểm thử

```powershell
conda activate se373
$env:FOLIO_PYTHON = (Get-Command python).Source
npm test
npm run build
npm run eval

# Cài Chromium một lần
npx playwright install chromium
$env:E2E_PYTHON = (Get-Command python).Source
npm run test:e2e

# Hoặc dùng Chrome đã cài thay cho Chromium bundled
$env:E2E_BROWSER_CHANNEL = "chrome"
npm run test:e2e
```

E2E chạy backend 3101/Vite 5174 và SQLite mới trong `.local/e2e/`, không dùng lại server hay database người dùng. Không nạp .env, không có AI/search client thật. WordPress dùng MockTransport timeout sau ghi. Browser chặn host ngoài localhost; fixture ASGI wrapper chuyển đúng Origin E2E sang origin local được backend cho phép, không nới cấu hình production. Bộ đếm calls chỉ có trong wrapper kiểm thử.

Các scenario: đăng nhập, search, chưa lưu, Ctrl+K, phân quyền/mobile; gửi/duyệt → markup → xác nhận → uncertain → reconcile đúng một write; trả sửa/rút và thiếu nhãn AI. CI cài Chromium và chạy E2E. Khi fail có ảnh/trace ở test-results và playwright-report. Ảnh QA thành công nằm ở `.local/e2e/`.

Backend đang chạy không có reload: Ctrl+C rồi chạy lại `python -m backend` trong terminal đã đặt biến môi trường. Vite tự nạp source mới; nếu xem giao diện tại 3001 thì chạy `npm run build` và tải lại trang. Panel gặp backend cũ sẽ báo cần restart.

Chưa nghiệm thu OAuth/site/noindex/JSON-LD trên WordPress thật hoặc chất lượng model. Tests/fixtures không chứng minh các phần live này.

## Kết quả kiểm tra đợt này

- `npm test`: 962 passed, một cảnh báo Starlette/httpx có sẵn, 149,22 giây.
- `npm run test:e2e`: 3 passed, 29,6 giây, dùng Chrome có sẵn.
- `npm run build`: thành công, 2032 modules.
- `npm run eval`: thành công, providerCalls=0; retrieval 6/6, claim guard 12/12, injection 5 TP/3 TN, Writer fixture 10/10.
- `python -m backend.n5_demo`: 409 trước xác nhận; uncertain sau mất phản hồi; succeeded sau đối soát; một write giả lập, hai read, zero network.
- Ảnh desktop/mobile được mở kiểm tra từ `.local/e2e/publication-complete.png` và `.local/e2e/publication-mobile.png`.

Test N3 trước đây cho phép bài gắn engine AI dùng toàn bộ corpus fixture sau khi sửa số liệu đã được cập nhật để kiểm rằng gate mới chặn trường hợp này. Các test adapter bổ sung kiểm nguồn web và 1A/2B thực sự trong snapshot, không thay nhãn fixture thành bằng chứng thật.
