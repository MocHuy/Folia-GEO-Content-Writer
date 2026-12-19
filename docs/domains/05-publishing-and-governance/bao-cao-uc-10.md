# Báo cáo UC-10: Duyệt bài và xuất bản WordPress

Ngày kiểm tra: 16/11/2026. Phạm vi: API và giao diện với database thử nghiệm, WordPress `MockTransport`, không gọi CMS/model thật.

## Thay đổi

- Bổ sung kiểm thử cùng tài khoản sở hữu hai tòa soạn trong `test_solo_and_team_approval_with_wordpress_stub`: tòa B không đọc revision/audit/schema/submission/publication của bài A; không đọc, confirm, execute, reconcile hoặc cancel job A; không gửi bài A; không kế thừa kết nối WordPress A. Các yêu cầu đều bị chặn và số lần ghi CMS không tăng.
- Sửa fixture E2E dịch Origin cổng 5174 thành cổng local được backend cho phép (3001). Trước đó dịch thành 3101 nhưng proxy gửi Host cổng 5174, khiến backend trả 403. Chỉ sửa server thử nghiệm, giữ nguyên boundary runtime.
- Cập nhật selector mật khẩu chính xác để không chọn nhầm nút hiện mật khẩu; kiểm điều hướng hiện tại thay cho menu cũ; mở trang cộng tác qua route đang có; đợi đăng nhập chuyển trang hoàn tất. Nhãn dữ liệu mẫu được kiểm tại tab nội dung, nơi giao diện hiện hiển thị nó.

## Ma trận quyền đã đọc và kiểm thử

| Danh tính | Quyền hiện tại và giới hạn |
| --- | --- |
| Owner tòa soạn | Quản lý thành viên, thao tác nội dung/schema/publication; vẫn phải qua gate revision, báo cáo và xác nhận payload. |
| Writer | Tạo/sửa/gửi/rút bài; không được tự duyệt nội dung theo quyền writer. |
| Reviewer | Duyệt/trả sửa; thao tác CMS trong tòa soạn cần `canPublish`. |
| Thành viên được `canPublish` | Có thể thao tác schema/publication và xác nhận/thực thi/đối soát job theo authorization; các kiểm tra nghiệp vụ vẫn áp dụng. |
| Người không thuộc tòa soạn | Không đọc hoặc thay đổi dữ liệu tòa soạn; test API kiểm 404. |
| Tài khoản demo ngoài tòa soạn | Áp dụng role legacy writer/reviewer/admin; không lấy kết quả của tài khoản demo làm xác nhận chính sách cho Team. |

Đây là mô tả hành vi code đã rà, chưa phải biên bản thống nhất với Huy. Test hiện cho phép owner Solo tự duyệt; cần nhóm xác nhận chính sách và đối chiếu yêu cầu môn học trước khi nghiệm thu. Không suy ra mọi tài khoản có nhãn owner được phép vượt các gate.

## Bằng chứng và khả năng phục hồi

| Yêu cầu | Test/bằng chứng offline |
| --- | --- |
| Duyệt trước markup, xác nhận trước ghi CMS | `test_publication_v3.py`, `publishing.spec.ts` |
| Từ chối/rút bản gửi; thiếu nhãn AI, báo cáo thiếu/cũ | `test_n5_publication.py`, `publishing.spec.ts` |
| Domain/site sai, writer tự duyệt, bỏ bước xác nhận | `test_forbidden_site_and_direct_writer_admin_publish_are_denied` cùng test publication |
| Timeout sau ghi, restart, mất lease | Test publication/repository; trạng thái `uncertain` và đối soát chỉ đọc |
| Bấm lại, hai reviewer, payload đổi | Test duplicate execute, race confirmation, stale content và sai payloadHash |
| Draft/publish/update/slug/trash, CMS sửa hoặc bỏ markup | Test thao tác CMS và remote conflict/tampering |
| Cô lập hai tòa soạn | Test bổ sung ở `test_newsrooms.py`, E2E tạo hai tòa soạn và chặn người ngoài |
| Audit | Test publication kiểm actor, action, URL và không chứa token giả trong dữ liệu lưu; repository kiểm audit append-only |

`requestId`, scope và lease giới hạn cạnh tranh trong database thử nghiệm. Khi không biết CMS đã nhận ghi hay chưa, job giữ `uncertain`, không tự gửi lại. Những test này không chứng minh exactly-once tuyệt đối đối với dịch vụ bên ngoài.

## Kết quả chạy

- API publication/repository/newsrooms/preflight: 51 passed, 1 skipped trước khi bổ sung ca cô lập. Sau bổ sung, chạy riêng newsrooms: 4 passed, 1 skipped.
- E2E với Edge: **7/7 passed** (47.5 giây); WordPress giả lập, không có mạng thật trong các luồng đã kiểm.
- Toàn backend sau bổ sung: 992 passed, 1 skipped.
- `npm run build` và `npm run eval`: thành công; build có cảnh báo Node 22.11.0 thấp hơn yêu cầu Vite (22.12+). Có cảnh báo deprecation Starlette TestClient/httpx.

## Chạy lại

```powershell
conda activate se373
python -m pytest backend/tests/publishing/test_n5_publication.py backend/tests/publishing/test_publication_v3.py backend/tests/newsroom/test_newsrooms.py backend/tests/storage/test_n5_repository.py backend/tests/publishing/test_n5_preflight.py -q
$env:E2E_PYTHON = (Get-Command python).Source
$env:E2E_BROWSER_CHANNEL = "msedge"
npm run test:e2e
```

Server E2E dùng thư mục database tạm trong `.local/e2e`; giữ cổng 3101/5174 trống. Không dùng database người dùng. Nếu dùng Chromium, cần bản browser tương thích Playwright; lượt này dùng Edge cục bộ. Screenshot lỗi và trace ở `test-results`, HTML report ở `playwright-report`; ảnh hoàn tất publishing ở `.local/e2e/publication-complete.png` và `publication-mobile.png`. Các artifact là local, không commit dữ liệu runtime.

## Còn cần nghiệm thu

- Huy cùng nhóm chốt chính sách Solo/Team, quyền `canPublish` và ngoại lệ tự duyệt của owner.
- Dùng ClaimReport/Editor thật từ N3/N4, đúng revision/hash/policy, thay cho báo cáo fixture trong test.
- Chạy PostgreSQL/Docker và kiểm persistence/restart bằng cấu hình test riêng; test PostgreSQL hiện bị skip khi thiếu `FOLIO_TEST_POSTGRES_URL`.
- Site WordPress thử nghiệm: đã kiểm OAuth, tạo nháp, xác nhận và xuất bản công khai, audit ở lượt nghiệm thu bên dưới. Cập nhật bài, giữ JSON-LD nhúng và khôi phục sau mất phản hồi chưa kiểm trên site thật.

## Nghiệm thu trên WordPress.com, 14/12/2026

- Site `geofolia.wordpress.com`, ID site `258907904`. Chủ tòa soạn kết nối lại OAuth và thao tác với quyền `canPublish`.
- Bài Folia `055d05d0-e122-4495-b293-a6b4314b81bb`, bản 8: **Dấu hiệu đất trong chậu khô đủ để tưới nước cho cây**. Bản gửi `01733d05-5d6d-4672-b24d-4860f9702953` và quyết định duyệt `2db0aebd-3ff7-4ea2-b4a9-ea0c39636b18` không đổi. Folia giữ trạng thái `review`; trạng thái công khai thuộc WordPress.
- Job `draft` và `publish` đều `succeeded` trên cùng ID WordPress **12**. Chỉ lập yêu cầu công khai sau khi Folia đọc lại và xác minh bản nháp. Job `publish` chờ chủ tòa soạn xác nhận đúng đích và lý do, rồi bấm gửi riêng. Audit có người thao tác, thời điểm và URL.
- [Bài công khai](https://geofolia.wordpress.com/2026/12/14/folio-20d67beec74346240c214cda/): GET không đăng nhập trả HTTP 200, đúng tiêu đề, đủ 5 câu hỏi FAQ, có nhãn AI và marker trùng payload. Giữ bài công khai. Bản quay chỉ ẩn tài khoản Folia, không che thông tin tác giả trên WordPress. Theme hiện không hiện dòng tên tác giả dưới tiêu đề.
- `WORDPRESS_EMBED_JSONLD=false`: payload nháp và công khai đều không kèm JSON-LD. Folia vẫn kiểm gate và lưu JSON-LD hợp lệ (`schema-2fe0b66c4e1268a9714ae6fc32e9c1cca4181c1d9b4e2a150c72825f330704ca`). JSON-LD do WordPress tạo trong phần `head` của trang không phải JSON-LD gửi từ Folia.
- Video `.local/demo/uc10-demo.mp4`, phụ đề `.local/demo/uc10-demo.srt`, bằng chứng `.local/demo/uc10-result.json`. Video dài 2:05, 1440×900, phụ đề tiếng Việt in sẵn, không âm thanh. Đã cắt khoảng chờ; giữ hai lần bấm xác nhận công khai và kết quả thực. Các tệp nằm ngoài Git.
- Mất phản hồi, đối soát, từ chối nội dung và sai domain được kiểm bằng dữ liệu offline, không tái hiện lỗi trên bài thật. Eval UC-10 offline đạt 3/3, không gọi provider. Nhóm 71 test WordPress/xuất bản, build và lint UI đạt. `npm test` toàn repo: 2499 đạt, 7 lỗi, 3 bỏ qua; không tính là đạt toàn bộ.
