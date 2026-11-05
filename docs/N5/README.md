# N5 — phiên bản, JSON-LD và xuất bản

Triển khai ngày **05/11/2026** trên nhánh `codex/n5-schema-publishing`. Đây là hướng dẫn bàn giao backend cho N5/N1–N4. Kết quả offline kiểm tra logic và contract; chưa phải nghiệm thu WordPress/LLM thật hoặc hoàn thành cả tám UC của nhóm.

**Bổ sung 06/11:** [EditorReview v2, API/version BrandProfile và chuẩn bị WordPress](integration-2026-11-06.md) đã triển khai trên nhánh `codex/n5-integration`. Đây là phần tiếp nối baseline main `61d78fd`; xem tài liệu mới trước khi nối N2/N4.

Nếu bạn mới tập WordPress và chưa có site, đọc [các bước thực hành đầu tiên](wordpress-first-steps.md) rồi mới thiết lập OAuth.

Đã kiểm tra thêm code local và hai nhánh N2 trên GitHub: xem [báo cáo phụ thuộc N1–N4](dependency-audit.md). Báo cáo chỉ rõ phần đã có trên nhánh chưa merge, phần đang chặn N5 và hai contract N5 cần điều chỉnh khi tích hợp.

## Bắt đầu ở đây

Trong terminal tại thư mục gốc repo:

```powershell
conda activate se373
python -m backend.n5_demo
```

Demo không đọc `.env`, không gọi mạng, không sửa workspace đang dùng. Mỗi lần chạy tạo thư mục riêng `.local/n5-demo/<id>/`, gồm SQLite, `jsonld.json` và `evidence.json`. Bài viết, báo cáo Editor và WordPress đều được ghi rõ là fixture/stub.

Demo chứng minh một luồng: sinh JSON-LD → gửi duyệt → reviewer duyệt nội dung → lập yêu cầu xuất bản → chặn thực thi trước xác nhận → xác nhận đúng payload → giả lập WordPress đã nhận bài nhưng mất phản hồi → đối soát thành công. Có đúng một lần ghi WordPress giả và không có lời gọi mạng thật. Mở `evidence.json` theo đường dẫn lệnh in ra để đọc audit/decision/job.

## Đọc gì, theo thứ tự nào

| Thứ tự | Đọc | Điều cần giải thích được |
| --- | --- | --- |
| 1 | Tài liệu này và [hợp đồng tích hợp](contracts.md) | Ba task N5, đầu vào/đầu ra và ai cung cấp báo cáo |
| 2 | [`n5_repository.py`](../../backend/n5_repository.py), [`storage/workspace.py`](../../backend/storage/workspace.py) | Revision bất biến; transaction; chặn Store cũ ghi đè; job/lease/checkpoint/attempt |
| 3 | [`n5_schema.py`](../../backend/n5_schema.py), [`test_n5_schema.py`](../../backend/tests/test_n5_schema.py) | Bốn loại markup, dữ liệu từ đâu, FAQ nguyên văn, sửa tối đa hai lần |
| 4 | [`n5_api.py`](../../backend/n5_api.py), [`n5_contracts.py`](../../backend/n5_contracts.py) | Gửi/rút/duyệt đúng snapshot; Editor độc lập; quyết định xuất bản gắn payload |
| 5 | [`n5_wordpress.py`](../../backend/n5_wordpress.py), [`test_n5_publication.py`](../../backend/tests/test_n5_publication.py) | Chặn domain sai, chống trùng, lỗi mạng, đối soát và audit |
| 6 | [`n5_demo.py`](../../backend/n5_demo.py) và file bằng chứng vừa chạy | Tự trình bày được luồng hoàn chỉnh bằng fixture |

Không cần học hết mọi dòng ngay. Bắt đầu bằng ba câu: bản nào đã được duyệt, đang gửi đến đâu, làm sao biết lần gửi trước đã thành công?

## Đã triển khai

### N5.1 — nền phiên bản và job (`#19`)

- Thêm các bảng `n5_*` bằng migration cộng thêm; giữ nguyên bài, tài khoản, session và JSON gốc. Backfill bản hiện tại; các `versions` cũ được giữ nguyên và nhập vào lịch sử khi lưu. Bản lịch sử cũ thiếu brand/ngày không bị tự gán dữ kiện hiện tại.
- Revision chứa nội dung/FAQ/steps/brand, nhận dạng bằng article ID + content version/hash + brand hash. Có trigger SQL cấm sửa/xóa revision và hồ sơ quyết định. Các thay đổi trạng thái không sửa bản nội dung đã chụp.
- Snapshot gửi duyệt riêng lưu đầy đủ báo cáo và brand tại thời điểm gửi. Sửa nội dung, báo cáo, nguồn hoặc brand làm quyết định không còn khớp. Hai reviewer xác nhận một yêu cầu: chỉ một người chuyển trạng thái thành công.
- Job có payload bất biến, khóa đầu vào, trạng thái, attempt, lease/token, checkpoint/result/error và audit. N2 dùng trực tiếp repository để lưu từng task đo; không cần mở Store riêng hoặc tự viết lại lớp lưu job.
- Lease hết hạn: task thông thường có thể trở về hàng đợi; WordPress chuyển `uncertain`. Kết quả worker cũ bị từ chối. Job đã xong không bị chạy lại.
- Store kiểm `generation` trong transaction trước khi ghi; tiến trình giữ workspace cũ nhận 409, không ghi đè dữ liệu mới. Vẫn hỗ trợ một backend worker cho workspace; khi có xung đột giữa tiến trình cần khởi động lại backend.

### N5.2 — JSON-LD (`#20`, UC-06)

- Tập con JSON Schema rõ ràng cho `Article`, `Organization`, `FAQPage` và `HowTo`. Không dùng validator đầu ra Writer để giả làm validator markup.
- `Article` và `Organization` bắt buộc; FAQ/steps chỉ xuất hiện khi có annotation khớp nguyên văn các đoạn hiển thị. Không đoán FAQ hay quy trình từ văn xuôi chưa được gắn cấu trúc.
- Author/publisher lấy từ `brand.schemaProfile`, không lấy username làm tác giả công khai. Ngày có múi giờ; `dateModified` từ lần thay đổi nội dung, không dùng thời điểm bấm duyệt. Chưa có ngày đăng thật thì không bịa `datePublished`.
- Không hỗ trợ `aggregateRating`/`review` trong tập con này; luôn loại/từ chối các trường đó. FAQ có ký tự đặc biệt vẫn serialize đúng; escape `<`, `>` và `&` để không thoát thẻ JSON-LD.
- Mặc định sinh và sửa offline từ dữ kiện nguồn. Có tối đa hai lần sửa. Thiếu dữ kiện thì trả lỗi, không tự tạo tác giả, FAQ hoặc ngày.
- `mode=ai` là đường gọi model **chủ động**: tối đa ba lần gọi JSON ở cấp ứng dụng, validator kiểm lại mọi kết quả; không fallback sang fixture khi provider lỗi. Adapter provider hiện có retry HTTP riêng. Đường này đã có test stub, chưa gọi model thật trong đợt triển khai.
- Markup hợp lệ được đưa vào payload WordPress và preview local nếu đã được duyệt local.

### N5.3 — WordPress và điều kiện xuất bản (`#21`, UC-10)

- Tận dụng kết nối OAuth WordPress.com sẵn có, thêm adapter tạo/cập nhật draft, publish, update, đổi slug và chuyển vào thùng rác. Không triển khai xóa vĩnh viễn.
- Chỉ gửi đến `public-api.wordpress.com` với đúng site ID và origin HTTPS cấu hình trước. Không nhận URL API tùy ý, không theo redirect, không trả token trong API/database/audit.
- Workflow mới tách **duyệt nội dung** với **xác nhận hành động xuất bản**. Cần kiểm chứng hiện hành, nhãn AI, EditorReview độc lập đạt ≥80/compliance, JSON-LD hợp lệ. Gate luôn kiểm tại backend.
- Writer lập yêu cầu; reviewer xác nhận đúng `payloadHash`, revision, báo cáo, site, remote ID/URL, action và trạng thái đích đã đọc. Admin cấu hình kết nối, không có quyền bỏ qua reviewer.
- Draft không cần quyết định xuất bản công khai, nhưng vẫn cần các artifact hợp lệ và thao tác API chủ động. Nội dung demo bị chặn mặc định; cờ fixture chỉ dành cho site thử bỏ được.
- Payload đã xác nhận giữ đúng snapshot cũ dù bản nháp local được sửa sau đó. Muốn dừng job đã xác nhận nhưng chưa chạy: reviewer gọi `cancel`. Rút bài local không tự hủy một hành động xuất bản riêng đã được xác nhận.
- Khóa theo site để bao phủ cả tạo mới theo slug và sửa bài theo remote ID. Tạo mới dùng slug ổn định. Timeout/crash sau gửi giữ khóa `uncertain`; chỉ đọc để đối soát marker + ID + nội dung + trạng thái + markup. **404 không tự cho phép tạo lại.**
- Audit có actor/thời gian/decision/revision/job/site/action/payload hash; kết quả job thành công có remote ID và URL. Không giữ lock workspace trong lời gọi model/WordPress.

## Bạn cần tự làm và phối hợp nhóm

1. **Đọc và chạy demo ở trên.** Ghi lại file bằng chứng; tập giải thích vì sao timeout không được gửi lại ngay. Đọc test sáu tình huống UC-10 và năm tình huống UC-06 trước khi báo cáo.
2. **Gửi contract cho N1–N4 để thống nhất.** N1 nối UI cho các endpoint mới; N2 dùng job repo và BrandProfile API; N3 cung cấp verification đúng bản; N4 cung cấp EditorReview v2 độc lập và annotation FAQ/steps. Không đổi `review` fact-check cũ thành EditorReview để vượt gate. Luồng N5 cố ý bị chặn nếu chưa có những đầu vào này.
3. **Chốt author/publisher thật hoặc dữ liệu demo được phép dùng.** Admin cấu hình qua `PUT /api/brand/schema-profile`. Đổi brand/profile làm báo cáo cũ mất hiệu lực; chạy kiểm lại và gửi duyệt lại.
4. **Tạo site WordPress.com thử nghiệm của nhóm**, hạn chế index/khán giả theo công cụ WordPress cung cấp. Đăng ký OAuth app và lấy site ID/URL. Chỉ dùng site có thể xóa dữ liệu demo, không dùng site đang kinh doanh.
5. **Điền `.env` trên máy**, không đưa secret vào Git/chat: `WORDPRESS_CLIENT_ID`, `WORDPRESS_CLIENT_SECRET`, `WORDPRESS_REDIRECT_URI`, `WORDPRESS_PUBLISH_SITE_ID`, `WORDPRESS_PUBLISH_SITE_URL`. Xem `.env.example`. Nếu dùng fixture minh họa trên site thử, chủ động đặt `WORDPRESS_ALLOW_FIXTURE_PUBLISH=true`; bài vẫn có nhãn mẫu. LLM thật cần `UPSTAGE_API_KEY` riêng nếu muốn thử `mode=ai`.
6. **Khởi động và kết nối bằng admin** tại đúng hostname callback (mặc định `http://localhost:5173`). Sau restart cần OAuth lại vì token chỉ ở bộ nhớ. Kiểm `GET /api/wordpress` và `GET /api/wordpress/publication-config`.
7. **Nghiệm thu tích hợp với N1:** tạo draft trước, mở trên WordPress kiểm văn bản/nhãn AI/JSON-LD được giữ, rồi reviewer duyệt đúng revision/site/action, xác nhận và execute. Kiểm tiếp update/slug/trash trên bài thử. Chụp UI, URL và audit; ghi ngày/site/phiên bản code. Chưa có UI N1 thì dùng API theo [contracts.md](contracts.md).
8. **Nhờ nhóm review phần bàn giao trên `main`** trước khi đóng nghiệm thu task. Code được đưa lên `main` theo yêu cầu; trạng thái GitHub issue/PR không tự cập nhật.

## Kiểm tra và giới hạn cần nói rõ

```powershell
conda activate se373
npm test
npm run build
npm run eval
python -m backend.n5_demo
```

Test/eval không đọc `.env`, không gọi provider/search/CMS thật. Bộ eval chung vẫn là fixture BM25/guards, không phải chất lượng LLM/GEO. Chi tiết bằng chứng đợt triển khai: [validation.md](validation.md).

- WordPress thật/OAuth thật và chất lượng model thật chưa được nghiệm thu trong đợt này. Không có secret/site của nhóm trong repo.
- Backend N5 và contract đã có; giao diện gửi/rút/duyệt đích/remote status thuộc N1 và chưa được nối tự động. N2/N3/N4 cần tích hợp đầu ra thật. `/approve` cũ và `status=published` cũ vẫn chỉ là **preview local**; WordPress status lấy từ publication job.
- WordPress có thể lọc `<script>` hoặc thay đổi HTML. Backend chỉ báo thành công khi nội dung/markup khớp; nếu không, giữ `uncertain`. Cần kiểm thực tế khả năng giữ JSON-LD của site/tài khoản và thống nhất plugin/kế hoạch tích hợp nếu bị lọc. Không tự hạ validator để hiện thành công.
- CMS không cung cấp transaction chung với SQLite. Kiểm expected state trước gửi phát hiện thay đổi đã xảy ra; không bảo đảm loại bỏ mọi race từ người sửa bài trực tiếp trên WordPress giữa lúc đọc và ghi. Nghiệm thu dùng site không có tác nhân sửa đồng thời.
- Trường hợp timeout rồi không tìm được kết quả được giữ khóa an toàn để điều tra, chưa có nút ép gửi lại. Không tuyên bố exactly-once tuyệt đối trên dịch vụ ngoài.
- UC-08 làm mới bài, quản trị nhiều workspace và nhiều backend worker nằm ngoài N5 đợt này. `dateModified` đã cập nhật theo `touch()` nhưng chưa chứng minh toàn UC-08. Nghiệm thu môn học cần nhóm đối chiếu rubric và số liệu thật; test pass không thay thế phần này.

## Nguồn kỹ thuật

Adapter dùng REST WordPress.com hiện có trong repo: [tạo bài](https://developer.wordpress.com/docs/api/1.1/post/sites/$site/posts/new/), [sửa bài](https://developer.wordpress.com/docs/api/1.1/post/sites/$site/posts/$post_ID/), [đọc theo slug](https://developer.wordpress.com/docs/api/1.1/get/sites/$site/posts/slug:$post_slug/). Tập con markup tham khảo [Article](https://schema.org/Article), [FAQPage](https://schema.org/FAQPage), [HowTo](https://schema.org/HowTo); không tuyên bố hỗ trợ toàn bộ schema.org hay bảo đảm rich results.
