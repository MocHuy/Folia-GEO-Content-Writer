# Phân công 5 người

Cập nhật: **28/10/2026**. Mục tiêu: **8 UC — 01, 02, 03, 04, 05, 06, 07, 10**. Kế hoạch gồm **3 mốc, 75 đầu việc**, có thể giao theo mã việc. Đây là phân công đề xuất để nhóm chốt theo năng lực và thời gian còn lại.

Kế hoạch này thay bản 5 mốc trước và các bảng phân công minh họa trong preview. Hiện trạng xem [kiến trúc](../architecture.md), nghiệp vụ xem [ba vai trò](09-giao-dien-ba-actor.md). Màn hình mẫu và số test pass chưa chứng minh đã hoàn thành UC.

## Phân vai

| Người | Chi tiết | UC chính |
| --- | --- | --- |
| **N1 — Bạn** | Khung FE, nghiệp vụ, contract phục vụ giao diện; review và ghép FE mẫu của các thành viên, hoàn thiện thiết kế chung và kiểm luồng người dùng. Cùng N5 thiết kế/nghiệm thu duyệt và xuất bản | Đồng phụ trách **10**; tích hợp FE cho cả 8 UC |
| **N2** | Phân tích thương hiệu, tập prompt, answer engine, visibility; FE mẫu cho brief/prompt và phép đo của mình | **01, 07** |
| **N3** | Nguồn, kho tri thức, truy hồi, độ tin cậy và Fact-checker; FE mẫu cho nghiên cứu nguồn và ClaimReport | **02, 04** |
| **N4** | Dàn ý, Writer, rule GEO/giọng thương hiệu, Editor và vòng sửa; FE mẫu cho dàn ý/bản thảo và EditorReview | **03, 05** |
| **N5** | JSON-LD, phiên bản, API/gate, WordPress, migration và khung lưu job; panel mẫu JSON-LD/lỗi validator và trạng thái CMS, không phụ trách cả màn duyệt | **06, 10** |

Mỗi người chịu code, kiểm thử, dữ liệu và tài liệu phần mình; N2–N5 còn bàn giao component FE mẫu cho module phụ trách. N1 chốt luồng/contract, giữ khung ứng dụng và màn duyệt tổng thể, ghép các component rồi hoàn thiện bố cục/diện mạo. N5 triển khai backend UC-10. Vì đề yêu cầu mỗi sinh viên sở hữu ít nhất một UC, cần chốt với thầy cách ghi nhận N1/N5 đồng phụ trách UC-10; chưa tự kết luận làm FE chung là đủ điều kiện này. Phân công FE mẫu không thay quyết định sở hữu UC này.

N5 cung cấp khung lưu job cho N2 dùng lại; N2 vẫn chịu logic task, cache, ngân sách và phục hồi phép đo. Cả nhóm chuẩn bị dữ liệu, tránh dồn cho N2/N3. Sau demo độc lập đầu tiên, cân lại các việc chưa làm theo thời gian thực tế, giữ một người chịu trách nhiệm cuối cho mỗi module.

75 mã việc là các gói bàn giao, không có khối lượng bằng nhau. Trước khi nhận việc, ghi ước lượng công sức và phụ thuộc cho từng gói; cân lại sau demo độc lập. Trong tổ hợp này **UC-07 là đường phủ K4 duy nhất, UC-10 là đường phủ K5 duy nhất**; ưu tiên bảo vệ tiến độ hai phần này khi điều chỉnh phạm vi.

## Đối chiếu UC

**Lúc nhận việc, triển khai và bàn giao đều phải đối chiếu UC.** Cột UC trong từng bảng cho biết tài liệu phải đọc. Việc dùng chung như quyền, trace, job và migration còn phải xem [harness chung](04-YeuCauHarnessChung.md). Báo cáo UC là bảng tra cứu; yêu cầu gốc ở `doc/`. Khi có khác biệt, đối chiếu PDF/rubric chính thức giảng viên đang áp dụng.

| UC | Chi tiết cần đối chiếu | Chủ trì |
| --- | --- | --- |
| [01 — Thương hiệu](03-UseCases/UC-01-PhanTichThuongHieuVaPrompt.md) | BrandProfile có nguồn gốc/thông tin thiếu; ≥30 prompt, bốn intent mỗi loại ≥15%, brand mention ≤10% và chỉ ở navigational; embedding dedup; 40 prompt gán nhãn | N2 |
| [02 — Nguồn](03-UseCases/UC-02-NghienCuuNguonVaKhoTriThuc.md) | Search/fetch theo allowlist, snapshot/chunk/metadata/trust tier, hybrid retrieval, citation và ≥20 câu hỏi nghiên cứu | N3 |
| [03 — Viết](03-UseCases/UC-03-DanYVaVietBaiGEO.md) | OutlinePlan, hai skill, prompt coverage, answer-first, FAQ, citation, voice, 800–2.000 từ, 8-gram và vòng sửa | N4 |
| [04 — Kiểm chứng](03-UseCases/UC-04-FactChecker.md) | Claim nguyên tử/location/action; số liệu cần 1 nguồn A hoặc 2 nguồn B độc lập; recall/accuracy, ≥40 claim và case bẫy | N3 |
| [05 — Editor](03-UseCases/UC-05-EditorSEO-GEO.md) | Editor riêng, checklist ≥15 mục, method rule/LLM, verdict/score/tuân thủ và chấm tay 10 bài | N4 |
| [06 — JSON-LD](03-UseCases/UC-06-SchemaMarkupJSON-LD.md) | Đúng loại markup từ nội dung thật, validator, ngày/nguồn author/publisher và sửa lỗi có giới hạn | N5 |
| [07 — Visibility](03-UseCases/UC-07-DoAIVisibility.md) | LLM + retrieval trên kho trước/sau, năm chỉ số, ba lần/prompt, 50 response gán nhãn, cache/budget/resume và sáu scenario | N2 |
| [10 — Xuất bản](03-UseCases/UC-10-DuyetVaXuatBanWordPress.md) | Đủ đầu ra màn duyệt, quyết định con người, đúng revision/site/action, draft/publish/update và hành động nguy hiểm, audit/chống trùng | N1 + N5 |

Đọc mỗi UC theo **U1 — chức năng; U2 — harness/kiểm soát; U3 — kiểm chứng**. Bảng trên giúp định hướng; tiêu chí và số eval case lấy đầy đủ từ báo cáo UC và đề. UC-03 là viết bài, UC-04 là fact-check, UC-06 là JSON-LD.

## Tổng quan

| Mốc | Chi tiết | Điều kiện hoàn thành |
| --- | --- | --- |
| **1. Xây dựng** | Chốt dữ liệu/luồng; mỗi cụm có service, validators/test, dữ liệu và FE mẫu. N1 cung cấp khung chung, thành viên làm component trong phạm vi riêng | Module có logic thật/test và FE mẫu thao tác được với dữ liệu đúng contract; phụ thuộc chưa có dùng stub rõ ràng |
| **2. Kết nối** | Ghép service/component vào ứng dụng, nối FE/API, thống nhất giao diện, chạy luồng thật và xử lý lỗi/xung đột/phục hồi | Một bài đi từ brief đến duyệt; phép đo dùng đúng engine; không lấy mock thay API lỗi |
| **3. Nghiệm thu** | Chạy đủ bộ đánh giá tám UC, sửa lỗi, đo kết quả, kiểm tra chéo và chuẩn bị demo/báo cáo | Có bằng chứng U1/U2/U3 từng UC, phủ K1–K8 và tái lập được |

Chưa có hạn nộp/thời lượng làm từng người nên chưa gán ngày. Mỗi mốc là một đợt phát triển có đầu ra rõ. Test, dataset và trace bắt đầu từ mốc 1; mốc 3 chạy đủ quy mô và hoàn thiện bằng chứng.

## Mốc 1 — Xây dựng

Đầu mốc, mỗi người đề xuất kiểu dữ liệu cung cấp, một ví dụ hợp lệ, một ví dụ thiếu/không đạt và lỗi có thể trả về. N1 tổng hợp bảng API cho FE; N5 thống nhất route, ID/version và cách lưu. Chốt bản contract đầu đủ để phát triển riêng, rồi cập nhật có phối hợp khi hiểu nghiệp vụ hơn; không cần biết toàn bộ FE từ đầu hoặc chờ tất cả bảng/endpoint hoàn thành.

**Stub** thay tạm module phụ thuộc. Ví dụ N4 dùng evidence mẫu khi N3 chưa xong retrieval; Writer/validator của N4 vẫn cần logic thực. Không báo đầu ra mẫu là chất lượng LLM hoặc kiểm chứng thật.

### Quy ước FE mẫu và bàn giao

**Thành viên chủ động đề xuất FE theo UC của mình.** N1 chưa cần mô tả chính xác từng màn. Mỗi người tự chọn cách bố trí trường nhập, kết quả, bằng chứng và thao tác cần để thử chức năng, tận dụng component đang có; có thể demo mẫu sớm rồi cùng N1 sửa. Bảng dưới là phạm vi dự kiến, không bắt buộc tách đúng số màn/tab/panel. N1 giữ quyết định cuối về cách ghép luồng và thiết kế chung; yêu cầu nghiệm thu UC vẫn lấy từ đề.

| Người | Phần FE mẫu cần cung cấp | N1 ghép vào |
| --- | --- | --- |
| **N2** | Nhập brief/thông tin thiếu; bảng prompt lọc intent/topic; form cấu hình và panel tiến độ/kết quả visibility | Trang thương hiệu/prompt và phép đo |
| **N3** | Form tìm/nhập nguồn và danh sách nguồn; panel chunk/quote; bảng claim có verdict/action/location | Trang nguồn, kiểm chứng và vùng bằng chứng của bài |
| **N4** | Dàn ý/bản thảo, danh sách lỗi rule và checklist Editor có score/verdict/suggestion; tận dụng trình sửa bài đã có | Trang tạo/sửa bài và báo cáo Editor |
| **N5** | JSON-LD và lỗi validator; panel trạng thái/remote ID/lỗi WordPress phục vụ thử adapter | Màn duyệt/xuất bản do N1 phụ trách |
| **N1** | Khung ứng dụng, danh sách bài, điều hướng/quyền hiển thị, luồng gửi/rút/trả/duyệt và host preview | Luồng xuyên các module, bố cục và thiết kế cuối |

- **Đề xuất và review sớm:** thành viên đưa ra bản đầu về dữ liệu vào/ra, props/callback hoặc API adapter, quyền và điều kiện từng hành động; ghi câu hỏi chưa rõ để cùng N1 xử lý. Có thể làm mẫu độc lập trước, không phải chờ N1 vẽ màn hình hoặc duyệt từng chi tiết. Demo sớm để điều chỉnh trước khi ghép; bố cục chi tiết, màu sắc và khoảng cách được N1 hoàn thiện sau.
- **Dùng React/TypeScript và control hiện có:** giữ Be Vietnam Pro, bề mặt trắng/xám/lavender và tím hành động. Thành viên chỉ cần mẫu rõ, đọc được và thao tác được; dùng label/HTML có ngữ nghĩa, có trạng thái chỉ đọc và focus. Thống nhất với N1 trước khi thêm dependency hoặc hệ UI mới.
- **Tách component theo module:** mỗi người có component, type/API adapter, fixture và style riêng. CSS giới hạn phạm vi bằng tên lớp theo module; dùng lại control chung. Các thay đổi `App.tsx`, sidebar/route, shared types/control, global CSS và host `PreviewPage.tsx` do N1 điều phối, tránh cùng sửa một file preview lớn.
- **Mock tách khỏi luồng thật:** có ví dụ hợp lệ, rỗng, đang tải, thiếu/chưa đạt, lỗi và chỉ đọc. Fixture đúng contract, ghi nhãn rõ; thao tác giả chỉ thay đổi dữ liệu mẫu, không gửi CMS hoặc giả quyền thật. API đã có thì nối qua adapter; API lỗi phải hiện lỗi thay vì đổi sang mock.
- **Chạy trong repo hiện tại:** mỗi PR ghi đường vào màn mẫu và cách chạy. Host preview chỉ phục vụ development; đi qua ứng dụng hiện tại vẫn cần backend/đăng nhập local. Không lấy việc chạy `dev:fe` làm bảo đảm toàn ứng dụng hoạt động khi thiếu backend.
- **Bàn giao để ghép:** component import được, sample đúng schema, thao tác/điều kiện/lỗi rõ, ảnh minh họa và kết quả kiểm tra theo AGENTS.md. FE mẫu đi cùng logic/validator/test của module; màn tĩnh với kết quả cố định chưa đủ qua mốc 1.

### N1 · Frontend và nghiệp vụ

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **F01 · Đặc tả luồng của ba vai trò** | Đặc tả writer tạo/sửa/gửi/rút, reviewer đọc/trả/duyệt/quyết định đăng, admin cấu hình; xác định quyền/điều kiện từng nút; tách nghiệp vụ tương lai khỏi quyền cơ bản hiện có | 10 | Bảng thao tác, trạng thái, điều kiện và lỗi |
| [ ] **F02 · Chốt contract và khung FE dùng chung** | Liệt kê endpoint/dữ liệu, chốt props/callback/type với N2–N5; cung cấp control, quy ước style và host preview; thành viên tự viết adapter/fixture module, N1 review shared types | 01–07, 10 | Bảng API/component contract, khung chung và JSON mẫu |
| [ ] **F03 · Ghép luồng tạo và sửa bài** | Giữ danh sách/tìm/lọc, trang tạo/chi tiết, quyền và điều hướng; ghép form/panel N2–N4, reuse trình sửa hiện có; giữ bộ lọc, cảnh báo chưa lưu và tiến trình | 03, 10 | Luồng bài viết từ các component đúng contract |
| [ ] **F04 · Ghép báo cáo và màn duyệt mẫu** | Review panel ClaimReport/EditorReview/JSON-LD của N3–N5; ghép tab, citation/evidence drawer, lịch sử/version và điều kiện duyệt; có trạng thái thiếu/cũ/đang chạy/lỗi, không tự gán Đạt | 04, 05, 06, 10 | Màn bài/duyệt dùng các panel bàn giao |
| [ ] **F05 · Review FE mẫu và thống nhất tương tác** | Review form brief/prompt/phép đo của N2 và panel các module; chốt nội dung trường, hành động, trạng thái và cách chuyển trang; ghi phần cần chỉnh thiết kế sau, giữ nhãn tool keyword đúng bản chất | 01–07, 10 | Mẫu đã review, danh sách điều chỉnh và đường ghép |

### N2 · Thương hiệu và đo visibility

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **B01 · Thiết kế dữ liệu thương hiệu và phép đo** | Chốt BrandProfile, PromptSet, MeasurementConfig/Result; ID/version, intent/persona/topic, nguồn thông tin và lỗi; gửi sample cho các cụm khác | 01, 07 | Schema, sample và contract tests |
| [ ] **B02 · Phân tích brief và thông tin thiếu** | Chuẩn hóa brief; truy thuộc tính về câu đầu vào; missing_info/câu hỏi làm rõ; không bịa sản phẩm/ưu thế thiếu bằng chứng. Cung cấp form/panel FE mẫu nhập brief và xem kết quả/lỗi | 01 | Service, validator/test và component brief/profile |
| [ ] **B03 · Sinh và kiểm tra tập prompt** | Sinh ≥30 prompt; kiểm bốn intent mỗi loại ≥15%, topic/persona, tên brand chỉ ở navigational và tổng mention ≤10%; sửa lỗi trong giới hạn. Cung cấp bảng FE mẫu lọc intent/topic và hiển thị violations | 01 | Generator, rule violations và bảng PromptSet |
| [ ] **B04 · Loại bỏ prompt trùng ngữ nghĩa** | Dùng embedding lọc trùng theo ngưỡng đề; phát hiện thiếu số lượng/độ phủ sau lọc, bổ sung có giới hạn; lưu version tập prompt | 01 | Dedup có test/similarity report |
| [ ] **B05 · Xây answer engine và bộ tính chỉ số** | Viết answer engine LLM + retrieval qua interface N3; parser năm chỉ số, công thức/mẫu số và ca không nhắc brand; test bằng stub. Cung cấp FE mẫu cấu hình, tiến độ/kết quả theo contract, trạng thái job chưa có dùng fixture có nhãn | 07 | Engine/parser/test và component phép đo mẫu |

### N3 · Nguồn và kiểm chứng

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **R01 · Thiết kế dữ liệu nguồn và claim** | Chốt SourceSnapshot/EvidenceChunk/ResearchResult/ClaimReport; location, quote/offset, trust tier/nguồn độc lập, action keep/rewrite/remove và version | 02, 04 | Schema, sample và contract tests |
| [ ] **R02 · Hoàn thiện tải và xử lý nguồn** | Hoàn thiện search/fetch, metadata/chunk/snapshot và các ràng buộc mạng; không dùng snippet/fallback fixture cho bài AI. Reuse panel nghiên cứu hiện có, bàn giao form/danh sách nguồn và lỗi đúng contract | 02 | Ingest, test transport giả và FE nguồn mẫu |
| [ ] **R03 · Xây truy hồi từ khóa và vector** | Thêm embedding/vector index, kết hợp BM25; ID ổn định, loại chunk nguy hiểm, trả URL/quote; lưu cấu hình và cách tái tạo index | 02 | Retrieval riêng trên corpus mẫu |
| [ ] **R04 · Tách claim và tạo báo cáo kiểm chứng** | Tách claim nguyên tử/location, đối chiếu và xuất ClaimReport; không bỏ số liệu, checker không có tool ghi. Bàn giao bảng claim và panel quote/chunk/verdict/action mẫu với callback chọn bằng chứng cho N1 | 04 | Checker, negative tests và component ClaimReport/evidence |
| [ ] **R05 · Kiểm tra độ tin cậy bằng chứng** | Enforce số liệu 1A hoặc 2B độc lập; xử lý tier C, nguồn giả/mâu thuẫn, sai năm/đơn vị; kiểm quote thật trong snapshot | 02, 04 | Policy/validator và ca âm |

### N4 · Viết bài và biên tập

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **W01 · Thiết kế dữ liệu dàn ý và Editor** | Chốt OutlinePlan, bài/sections/citations, EditorReview; title/meta/keywords/target_prompts, section level/answer_first/format/needs_citation | 03, 05 | Schema, sample và contract tests |
| [ ] **W02 · Hoàn thiện pipeline dàn ý và viết** | Hoàn thiện outline → draft, hai skill, source/chunk ID, structured output và sửa schema. Cung cấp panel dàn ý/bản thảo mẫu, reuse trình sửa hiện có qua giao diện đã chốt với N1 | 03 | Writer chạy riêng, trace và FE dàn ý/bản thảo |
| [ ] **W03 · Kiểm tra cấu trúc và quy tắc GEO** | Validators coverage, H2 answer-first ≤60 từ, ≥1 bảng, FAQ ≥4 câu, 800–2.000 từ, voice/xưng hô/từ cấm/keyword và citation số liệu | 03 | Lỗi có vị trí và test từng nhóm |
| [ ] **W04 · Kiểm tra trùng lặp nội dung 8-gram** | Similarity 8-gram với nguồn/bài liên quan; cách tính theo đề, ngưỡng ≤5%, báo đoạn trùng và phản hồi sửa/từ chối | 03 | Tool similarity, giải thích/test |
| [ ] **W05 · Xây Editor chấm toàn bài** | Editor riêng chấm toàn bài, ≥15 mục; method/location/suggestion/verdict/compliance, ngưỡng pass nhóm. Cung cấp panel checklist/score mẫu và callback tới vị trí lỗi | 05 | EditorReview và FE checklist, không lấy score batch fact-check |

### N5 · JSON-LD và xuất bản

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **P01 · Thiết kế dữ liệu schema, duyệt và job** | Chốt SchemaResult/ArticleRevision/ApprovalRecord/PublishAction và giao diện lưu job/task/attempt/result; ID/version/hash/yêu cầu với N1–N4 | 06, 10; hỗ trợ 07 | Schema/sample, interface repo/job |
| [ ] **P02 · Lưu revision và migration an toàn** | Migration giữ bài/tài khoản; revision bất biến, report/decision/job tham chiếu revision; transaction và chống ghi đè Store hiện có | 10; hỗ trợ 07 | Migration test, repo, quy tắc commit |
| [ ] **P03 · Sinh JSON-LD theo nội dung bài** | Sinh Article/Organization, FAQPage/HowTo có điều kiện; author/publisher/ngày hợp lệ. Bàn giao panel FE mẫu xem/copy markup gắn revision cho N1 | 06 | Generator và panel JSON-LD tối thiểu |
| [ ] **P04 · Kiểm tra và sửa JSON-LD lỗi** | Kiểm cú pháp/schema/nội dung/ngày/trường thiếu bằng chứng; sửa tối đa hai lần, không tạo dữ kiện giả; panel mẫu hiện lỗi/vị trí và trạng thái chưa kiểm/không đạt | 06 | Validator, repair loop/test và hiển thị lỗi |
| [ ] **P05 · Xây adapter WordPress theo quyền** | Adapter draft/publish/update/delete/slug, site allowlist, remote ID/lỗi; test bằng transport giả. Cung cấp mẫu trạng thái CMS/lỗi cho N1; N1 xây màn xác nhận và luồng duyệt tổng thể | 10 | Adapter/test và panel trạng thái tối thiểu |

Mỗi người bắt đầu bộ dữ liệu chung ở phần cuối file. N3 chốt chủ đề/tiêu chí corpus, N2/N3/N4 hướng dẫn gán nhãn; nhãn chưa thống nhất phải được kiểm tra chéo.

**Qua mốc 1 khi:** năm cụm có logic/validator/test, đầu vào/đầu ra rõ và dataset đang chuẩn bị; N2–N5 bàn giao FE mẫu của module import/chạy được, đủ thao tác và các trạng thái theo contract, N1 đã review đường ghép. Phụ thuộc chưa xong dùng stub/fixture có nhãn. Chưa đòi thiết kế cuối, nhưng không nghiệm thu chỉ bằng màn tĩnh hoặc số liệu gõ sẵn.

## Mốc 2 — Kết nối

Ghép từng service ngay khi đủ contract. N2–N5 nối component/adapter của module mình với API và hỗ trợ sửa lỗi tích hợp; N1 ghép vào khung ứng dụng, kiểm luồng xuyên module và thống nhất giao diện. FE có API thì dùng dữ liệu thật; phần chưa có nằm trong preview có nhãn. Mỗi nhánh có thể chạy song song trên bài/job kiểm thử khác nhau.

### N1 · FE/API

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **F06 · Ghép component đã nối API** | Ghép component/adapter brief/profile/prompt, nguồn, tạo bài và báo cáo do N2–N5 bàn giao; kiểm truyền dữ liệu/chuyển trang/pending/error xuyên module, không fallback mẫu khi API lỗi | 01–06 | Màn hình đọc/ghi API đúng contract |
| [ ] **F07 · Nối luồng gửi, rút và duyệt bài** | Nối gửi/rút/trả/duyệt với revision/trạng thái kỳ vọng; hiển thị snapshot, góp ý, actor và xung đột; khóa đúng bản đã gửi | 10 | Luồng writer ↔ reviewer thật |
| [ ] **F08 · Ghép giao diện phép đo** | Ghép component N2 đã nối start/status/result/history vào trang phép đo; kiểm tiến độ task, budget, lỗi từng phần, dừng và kết quả trước/sau; phân biệt với tool keyword cũ | 07 | UI job và kết quả thật |
| [ ] **F09 · Xử lý phân quyền và lỗi thao tác** | Rà nút theo quyền server, 401/403/409, đang gửi/chưa rõ kết quả/bị chặn; không tự tạo quyền hoặc báo thành công khi server lỗi | 10; dùng chung | Ma trận màn hình/quyền/lỗi khớp BE |
| [ ] **F10 · Hiển thị bằng chứng và điều kiện duyệt** | Citation → claim → evidence/snapshot/lịch sử; đưa điểm Editor, JSON-LD, site/action/URL vào màn duyệt; cảnh báo report thiếu/cũ | 04, 05, 06, 10 | Màn duyệt đủ đầu ra, truy nguồn được |

### N2 · Đo thật

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **B06 · Nối prompt với kho trước và sau** | Nối PromptSet và retrieval N3; kho trước không có bài nhóm, kho sau thêm bài; cố định model/system prompt/retrieval config để tái lập | 01, 02, 07 | Hai cấu hình engine có hash/version |
| [ ] **B07 · Lưu task và cache từng lời gọi** | Nối job repo N5; tạo task từng prompt × repeat × kho; lưu response/result/usage; cache-key đủ, không lấy một response làm ba lần độc lập | 07 | Batch, kết quả từng task/cache log |
| [ ] **B08 · Tổng hợp chỉ số và lịch sử đo** | Tổng hợp năm chỉ số, mean/std qua các lần chạy, delta trước/sau; xử lý thiếu response/mẫu số 0 và lưu lịch sử | 07 | Báo cáo tái tính từ response gốc |
| [ ] **B09 · Xử lý ngân sách, lỗi và chạy tiếp** | Budget call/token, 429/timeout backoff đúng giới hạn; lỗi task không làm hỏng cả batch; restart không gọi lại phần hoàn tất | 07 | Test ngắt/resume/retry/budget với stub |
| [ ] **B10 · Nối API và FE của thương hiệu/phép đo** | Viết route/adapter module theo quy ước N5, nối component của mình với API rồi bàn giao N1 ghép; trả config/progress/trạng thái/phần thiếu/kết quả; profile/prompt set không đổi âm thầm trong job cũ | 01, 07 | API, component dùng dữ liệu thật và contract tests |

### N3 · Nguồn/báo cáo

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **R06 · Tìm nguồn từ chủ đề và prompt** | Nối chủ đề/prompt set thành truy vấn con và vòng tìm nguồn giới hạn; xử lý thiếu evidence, robots/domain/timeout; ghi nguồn không lấy được | 01, 02 | Research cho Writer/engine đo |
| [ ] **R07 · Cung cấp truy hồi cho Writer và phép đo** | Cùng interface cho N2/N4; isolation kho trước/sau và chunk ID; index đổi phải nhận diện cấu hình cache/report tương ứng | 02, 03, 07 | Retrieval thật dùng chung |
| [ ] **R08 · Nối vòng viết, kiểm chứng và sửa bài** | Nối bài Writer vào checker; action keep/rewrite/remove cho N4; kiểm revision mới trong giới hạn hai vòng phối hợp, giữ kết quả từng lượt | 03, 04 | Trace viết → kiểm → sửa → kiểm lại |
| [ ] **R09 · Liên kết claim với nguồn gốc** | Gắn URL/chunk/snapshot/fetch-call ID, quote/location; nối API vào panel nguồn/claim và callback mở bằng chứng, cùng N1 kiểm mở đúng đoạn; phát hiện tamper/report lệch revision | 02, 04, 10 | Panel dữ liệu thật, claim truy được lần lấy nguồn |
| [ ] **R10 · Nối kiểm chứng với cổng duyệt** | Kết quả/lý do chặn có cấu trúc cho N5; quote giả/nguồn không đủ tin cậy không được supported; model không tự ghi/xuất bản | 04, 10 | Gate đọc ClaimReport, negative/permission tests |

### N4 · Pipeline

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **W06 · Nối thương hiệu, prompt và evidence** | Nối BrandProfile/PromptSet và evidence; truyền đúng target prompt/chunk vào outline/Writer; kiểm coverage/reference trên dữ liệu thật | 01, 02, 03 | Writer dùng đúng đầu vào liên UC |
| [ ] **W07 · Điều phối các vòng sửa bài** | Ghép rule → checker → Writer sửa → Editor → sửa/kiểm lại; kiểm giới hạn từng vòng và tổng call budget, tránh loop lồng chạy quá trần | 03, 04, 05 | Workflow có điểm dừng/lỗi/feedback |
| [ ] **W08 · Xuất bài và danh sách trích dẫn** | Xuất bài/Markdown và citation tới URL/quote/chunk; cung cấp FAQ/steps/metadata cho N5 sinh markup đúng nội dung | 03, 06 | ArticleRevision và bản xuất đầy đủ |
| [ ] **W09 · Nối Writer và Editor với API/FE** | Viết route/adapter module theo quy ước N5; nối component dàn ý/bản thảo/Editor với dữ liệu thật, bàn giao N1 ghép vị trí/gợi ý/score/method; thiếu Editor không lấy điểm fact-check bù | 03, 05, 10 | Component và gate đọc kết quả thật |
| [ ] **W10 · Ràng kết quả với phiên bản bài** | Cùng N5 commit đúng revision; kết quả về muộn không đè bản vừa sửa; sửa bài vô hiệu report/approval liên quan, ghi lịch sử | 03, 05, 10 | Stale-result/version tests và lịch sử |

### N5 · Server/CMS

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **P06 · Lưu và phục hồi trạng thái job** | Lưu task/attempt/result/checkpoint/lease, cung cấp cho N2; transaction ngắn, expected state và kết quả job cũ; không giữ lock DB khi gọi mạng | 10; hỗ trợ 07 | Job infrastructure có restart/conflict tests |
| [ ] **P07 · Triển khai gửi, rút và duyệt bài** | Gửi/rút/trả/approve đúng snapshot/phiên mở; quyền/gate tại server, actor/report IDs; chính sách tự duyệt nếu bật phải có cấu hình/audit | 10 | API bàn giao/duyệt nối N1/N3/N4 |
| [ ] **P08 · Ràng quyết định với đích xuất bản** | Tách duyệt nội dung với xác nhận publish/update/delete/đổi slug; ràng revision/site/URL/remote ID/action/payload hash; đổi đích xác nhận mới | 06, 10 | Quyết định đúng nội dung/đích |
| [ ] **P09 · Phục hồi và chống đăng trùng** | Job/payload/remote ID bền vững; timeout/crash sau gửi chuyển chưa rõ kết quả và đối soát; tuần tự hóa job cùng site/post | 10 | Recovery/idempotency với WordPress stub |
| [ ] **P10 · Điều phối API và kiểm quyền server** | Chốt quy ước và review route do các chủ module viết; bảo vệ auth/quyền, gom lý do gate, gắn JSON-LD vào payload; nối panel JSON-LD/CMS của mình với API để N1 ghép; phân biệt local preview/draft/published | 01–07, 10 | Backend ghép tám UC, panel dữ liệu thật và contract tests |

### Nhánh song song

| Nhánh | Chi tiết | Người phối hợp |
| --- | --- | --- |
| **Viết** | Brand/prompt → nguồn → outline/bài → checker/Editor | N2, N3, N4; N1 nối form/report |
| **Đo** | Prompt → engine/kho trước-sau → batch → thống kê/history | N2, N3; N5 hỗ trợ lưu job; N1 nối UI |
| **Đăng** | Revision/report/JSON-LD → duyệt → quyết định đích → WordPress | N1, N5; N3/N4 cung cấp báo cáo |

Người tham gia nhiều nhánh bàn giao interface/adapter trước rồi chia lượt xử lý điểm nối. Không cần chờ các nhánh hoàn thành toàn bộ mới chạy thử.

**Qua mốc 2 khi:** một bài chạy từ brief đến report/JSON-LD/chờ duyệt; visibility đúng thuật toán chạy trên tập nhỏ; FE đọc API thật; lỗi/phục hồi đã thử với stub. Một lần chạy nhỏ chưa thay bằng chứng chất lượng toàn UC.

## Mốc 3 — Nghiệm thu

Mỗi người chạy đủ quy mô bộ đánh giá, sửa lỗi, nhờ kiểm tra chéo và ghi giới hạn. Test/stub xác nhận logic/contract; số đo chất lượng cần dữ liệu và kết quả đúng đối tượng theo đề.

### N1 · Luồng người dùng

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **F11 · Kiểm thử luồng của ba vai trò** | Writer tạo/sửa/gửi/rút; reviewer đọc/đối chiếu/trả/duyệt; admin không vượt gate. Deep link, hết phiên, đăng xuất/đổi tài khoản và request vượt quyền cùng N5 | 10 | Checklist/kết quả UI/API theo vai trò |
| [ ] **F12 · Nghiệm thu nghiệp vụ xuất bản** | Cùng N5 kiểm sáu case UC-10; thêm hai reviewer đồng thời, rút lúc duyệt, sửa bản mới khi job cũ đang gửi; ghi thao tác/kết quả mong đợi | 10 | Nghiệm thu nghiệp vụ, lỗi/ảnh/trace |
| [ ] **F13 · Hoàn thiện giao diện và kiểm tra bàn phím** | N1 thống nhất bố cục, typography, màu/khoảng cách/control sau khi ghép các module; kiểm laptop 1366×768, desktop 1920×1080, màn hình hẹp, focus/keyboard/dialog/evidence, bảng dài, loading/rỗng/lỗi và chưa lưu | 01–07, 10 | Giao diện thống nhất, checklist FE và ảnh |
| [ ] **F14 · Chuẩn bị kịch bản demo tám UC** | Luồng xuyên tám UC và dữ liệu đúng trạng thái; phân biệt fixture/model/local preview/WordPress; không trình bày số giả như đo thật | 01–07, 10 | Kịch bản demo lặp lại được |
| [ ] **F15 · Bàn giao tài liệu FE và nghiệp vụ** | Bản đồ màn hình/API, tiêu chí nghiệp vụ UC-10, hướng dẫn FE/giới hạn; chủ UC khác tự hoàn thiện báo cáo kỹ thuật | 10; FE chung | Tài liệu FE/nghiệp vụ, phần còn thiếu |

### N2 · Chất lượng đo

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **B11 · Đánh giá chất lượng tập prompt** | ≥40 prompt gán tay; đo intent accuracy theo ngưỡng đề, phân bố/brand mention/dedup và đủ năm scenario UC-01; phân tích sai | 01 | Dataset, metrics, trace, báo cáo UC-01 |
| [ ] **B12 · Đánh giá nhận diện thương hiệu** | Mention trên 50 response gán tay có alias/không dấu/sai chính tả nhẹ; kiểm citation/đối thủ/sentiment/prominence theo rubric/công thức | 07 | Gold set, mention accuracy ≥90% hoặc ghi chưa đạt |
| [ ] **B13 · Kiểm thử sáu tình huống visibility** | Brand rõ, alias, chỉ đối thủ, sắc thái tiêu cực, ngắt/resume, 429; thêm budget/timeout, không gọi lại phần hoàn tất | 07 | Test/trace và kết quả từng case |
| [ ] **B14 · Chạy phép đo trước và sau** | Đúng engine, ≥3 lần/prompt, hai kho, năm chỉ số/mean/std; 30 prompt =180 task trước retry; không lấy hệ số keyword thay lấy mẫu | 07 | Response gốc, config/history và bảng so sánh |
| [ ] **B15 · Báo cáo kết quả và chi phí đo** | Kiểm chéo nhãn/công thức; báo token/cost/cache/lỗi; cách chạy lại, biến thiên và phần không đạt | 01, 07 | U1/U2/U3, hướng dẫn demo |

### N3 · Chất lượng nguồn

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **R11 · Đánh giá truy hồi trên mini-web** | Mini-web ≥40 trang thật + ≥10 bẫy, ≥20 câu hỏi; retrieval/citation đúng công thức/ngưỡng, trust tier và sáu scenario UC-02 | 02 | Corpus sạch, đáp án riêng, báo cáo UC-02 |
| [ ] **R12 · Đánh giá kết luận Fact-checker** | ≥40 claim với ≥10 bẫy; accuracy ≥85%, bắt bẫy ≥80% theo đề; kiểm quote thật nhưng nguồn giả/không đủ uy tín | 04 | Dataset, confusion/error analysis, kết quả thật |
| [ ] **R13 · Đo khả năng phát hiện claim** | Bài có claim gán tay: recall extraction ≥85%, claim số liệu 100%; kiểm đúng số nhưng sai năm/đơn vị/phạm vi và location | 04 | Extraction recall và lỗi sửa |
| [ ] **R14 · Kiểm thử nguồn giả và mâu thuẫn** | Đủ năm scenario UC-04, nguồn mâu thuẫn, quote tamper/injection/kho thiếu; sau vòng sửa cuối còn 0 claim số liệu unverifiable/contradicted. Kiểm riêng gate chặn khi không đạt; chặn an toàn không thay tiêu chí sửa bài | 02, 04 | Trace scenario, feedback/report theo revision và kết quả sửa/chặn riêng |
| [ ] **R15 · Bàn giao bằng chứng và trace kiểm chứng** | Câu → claim → chunk/snapshot → fetch-call/URL; checker chỉ đọc, gold không vào context; hướng dẫn ingest/retrieval/checker | 02, 04 | U1/U2/U3, bằng chứng K3/K6/K8 |

### N4 · Chất lượng bài

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **W11 · Đánh giá năm tình huống viết bài** | Informational, so sánh đối thủ hư cấu, thiếu số liệu, hai brand voice, yêu cầu nhồi keyword; kiểm cấu trúc/coverage/độ dài/citation/8-gram | 03 | Bài/rule reports/trace/kết quả UC-03 |
| [ ] **W12 · Đối chiếu Editor với chấm tay** | 10 bài chấm tay có lỗi cài sẵn, checklist ≥15 mục, rule/LLM và đủ năm scenario UC-05; đo riêng đồng thuận LLM/người ≥80% và tỷ lệ phát hiện lỗi cài sẵn ≥80%, finding đúng heading/đoạn | 05 | Bộ bài/rubric/nhãn/vị trí lỗi, hai chỉ số và phân tích sai |
| [ ] **W13 · Đánh giá độ đúng của validators** | Rule chạy lại tất định; đo từ cấm/xưng hô, citation số liệu, FAQ/answer-first/8-gram trên tập eval; phân tích false positive/negative | 03, 05 | Số đo, test và lỗi sửa |
| [ ] **W14 · Kiểm thử vòng sửa và giới hạn gọi** | Bài đạt dừng sớm, bài chưa đạt sửa giới hạn, hết budget trả lý do; trace đủ Writer/checker/Editor/feedback; không sửa snapshot hoặc tự đăng | 03, 04, 05, 10 | Kịch bản loop, bằng chứng coordination |
| [ ] **W15 · Bàn giao skills, rubric và báo cáo** | Contract skills, hướng dẫn pipeline/rubric/ngưỡng nhóm; tách điểm Editor toàn bài khỏi fact-check batch; demo trước/sau sửa | 03, 05 | U1/U2/U3 và cách tái lập |

### N5 · An toàn xuất bản

| Việc | Chi tiết | UC | Bàn giao |
| --- | --- | --- | --- |
| [ ] **P11 · Nghiệm thu năm tình huống JSON-LD** | Đủ năm scenario UC-06; Article/Organization, FAQPage/HowTo có điều kiện, ký tự đặc biệt/ngày/dữ kiện thiếu và sửa tối đa hai lần | 06 | Markup/validation reports, báo cáo UC-06 |
| [ ] **P12 · Nghiệm thu sáu tình huống WordPress** | Cùng N1: duyệt/đăng, từ chối, thiếu nhãn AI, domain cấm, timeout/retry, yêu cầu bỏ duyệt; hành động cấm không có side effect | 10 | Tests, audit, kết quả từng case |
| [ ] **P13 · Kiểm thử crash và thao tác đồng thời** | Crash trước/sau gửi, lease hết hạn, hai quyết định/job cùng post; đối soát remote ID, đúng revision và không trùng | 10; khung 07 | Fault tests, giải thích recovery |
| [ ] **P14 · Kiểm thử dữ liệu, quyền và migration** | Migration giữ dữ liệu, snapshot/report/gate, session/role, secret/site/action/payload; cùng N2 kiểm job repo không mất kết quả xong | 06, 07, 10 | Regression, migration/security report |
| [ ] **P15 · Chuẩn bị demo WordPress của nhóm** | Cấu hình/hướng dẫn WordPress, minh chứng draft/publish/update và audit actor/revision/action/URL; thao tác thật khi nhóm yêu cầu tích hợp và có quyết định con người đúng đích | 10 | U1/U2/U3, hướng dẫn chạy/giới hạn |

**Qua mốc 3 khi:** từng chủ UC có chức năng/harness/eval/trace/metrics/phân tích đầy đủ; ghi rõ ngưỡng chưa đạt và cách xử lý. Đếm tám tên UC hoặc số test pass không thay nghiệm thu.

## Dữ liệu chung

| Bộ dữ liệu | Chi tiết phân bổ | Chủ trì | Thời điểm |
| --- | --- | --- | --- |
| **Mini-web** | ≥40 trang thật + ≥10 trang bẫy; mỗi người chuẩn bị 8 trang thật, 2 trang bẫy theo tiêu chí chung; lưu nguồn gốc/snapshot | N3 kiểm corpus | Mốc 1 |
| **Intent** | 40 prompt gán nhãn; mỗi người kiểm 8 prompt; N2 đối soát nhãn chưa thống nhất | N2 | Mốc 1–2 |
| **Nghiên cứu** | ≥20 câu hỏi/đáp án/nguồn đúng; mỗi người đề xuất 4 câu; kiểm độ phủ chủ đề | N3 | Mốc 1–2 |
| **Claim** | ≥40 claim gồm ≥10 bẫy; mỗi người gán/kiểm 8 claim gồm ít nhất 2 bẫy theo phân bổ; thêm nhãn extraction trên bài để đo recall | N3 | Mốc 2 |
| **Editor** | 10 bài có lỗi cài sẵn và vị trí lỗi chuẩn; mỗi người chuẩn bị/chấm 2 bài cùng rubric, kiểm tra chéo và thống nhất khác biệt; dùng để đo cả đồng thuận và phát hiện lỗi | N4 | Mốc 2 |
| **Câu trả lời** | 50 response gán tay; mỗi người kiểm 10 response, có alias/đối thủ/citation/sentiment/position và nguồn gốc rõ | N2 | Mốc 2 |

Đây là cách chia công chuẩn bị/gán nhãn, không thay tiêu chí dataset từng UC. Chủ trì kiểm độ phủ/tính nhất quán trước nghiệm thu. Nhãn chưa chắc chắn cần đối soát. Nguồn runtime không lộ `flagged`, `kind=trap`, gold verdict hoặc đáp án; answer keys nằm riêng trong `evals/`.

## Hợp đồng dữ liệu

| Dữ liệu | Chi tiết | Cung cấp → sử dụng |
| --- | --- | --- |
| **Brand/Prompt** | BrandProfile/PromptSet, provenance/missing_info, ID/version, intent/topic/persona | N2 → N1/N3/N4 và phép đo |
| **Nguồn** | SourceSnapshot/EvidenceChunk, URL/quote/offset, trust tier/nguồn độc lập, hash/fetch-call ID | N3 → N1/N2/N4/N5 |
| **Bài** | OutlinePlan/ArticleRevision, FAQ/steps/citations, content hash và target prompts | N4 tạo, N5 lưu version → các cụm |
| **Fact-check** | ClaimReport/location/verdict/evidence/action, revision/report ID | N3 → N1/N4/N5 |
| **Editor** | EditorReview/score/verdict/compliance/rule/method/location, revision/rubric version | N4 → N1/N5 |
| **Schema** | SchemaResult/jsonld/errors/revision | N5 → N1/N4 và CMS |
| **Job** | Task/attempt/result/checkpoint/usage/error, lease/khóa chống lặp | N5 cung cấp lưu trữ; N2 triển khai logic đo |
| **Duyệt/đăng** | ApprovalRecord/PublishAction, actor/revision/report IDs/site/action/đích/payload hash/expected state | N5 + nghiệp vụ N1 → FE/gate/CMS |

Mỗi hợp đồng có schema, JSON ví dụ và lỗi. Route tương lai chốt theo API hiện có; không lấy endpoint/schema minh họa trong báo cáo cũ làm API đã triển khai. Thay contract phải cập nhật stub/test và báo module sử dụng.

## Phạm vi file

| Người | Chi tiết phạm vi điều phối | Phối hợp |
| --- | --- | --- |
| **N1** | Khung `src/App.tsx`, điều hướng/page composition, shared types/control/client, global styles và host preview | Điều phối file chung; ghép component và hoàn thiện thiết kế, không nhận làm toàn bộ FE module |
| **N2** | Service brand/prompt, visibility, `backend/api/measurements.py`; component/adapter/fixture/style FE của thương hiệu, prompt và phép đo | N5 review route/lưu job; N3 cung cấp retrieval; N1 ghép FE |
| **N3** | `backend/domains/knowledge/research*.py`, `backend/agent/retrieval.py`, `verification.py`; component/adapter/fixture/style FE nguồn và ClaimReport | Cung cấp checker/retrieval để N4 ghép workflow; N1 ghép FE |
| **N4** | `backend/agent/writing.py`, `workflow.py`, skills viết/Editor, adapter model; component/adapter/fixture/style FE dàn ý/bản thảo/Editor | Provider/trace dùng chung thống nhất với N2/N3; reuse trình sửa bài, N1 ghép FE |
| **N5** | `backend/app.py`, dispatcher API, `auth.py`, `storage/`, `wordpress.py`, gate trong `agent/content.py`; panel FE tối thiểu JSON-LD/lỗi/trạng thái CMS | Điều phối migration/quyền/commit, review route các cụm; N1 làm màn duyệt tổng thể |
| **Cả nhóm** | Test/dataset/eval/tài liệu phần mình | Tách file theo UC, đáp án kiểm tra chéo |

Thư mục FE cụ thể thống nhất khi nhận việc, ưu tiên mở rộng module hiện có trong `src/features/` thay vì tạo màn trùng. Thành viên tự làm trong phạm vi module; thay shared types/control, route hoặc global style thì báo N1 để phối hợp.

Store hiện giữ state và ghi lại danh sách. Cần một cơ chế ghi/transaction thống nhất trước khi ghép job; không để mỗi service mở Store riêng rồi ghi đè cùng database. Giữ một tiến trình ở đợt đầu, kiểm revision/transaction tại nơi commit; không giữ lock DB trong suốt lời gọi mạng.

## Quy tắc làm việc

1. **Nhánh riêng:** `codex/n1-frontend`, `codex/n2-brand-visibility`, `codex/n3-research-factcheck`, `codex/n4-writing-editor`, `codex/n5-schema-publishing`; tạo từ baseline đã kiểm tra.
2. **Ghép nhỏ:** contract/stub trước, PR theo mã việc; không đợi cả hai UC xong mới merge. PR ghi mã việc, UC, thay đổi, cách kiểm và giới hạn.
3. **Một đầu mối:** file chung có người điều phối; tránh cùng sửa `App.tsx`, host `PreviewPage.tsx`, global CSS, `workflow.py`, `app.py` hoặc migration. FE module có component/style riêng; thay contract chung phải báo bên sử dụng.
4. **Dữ liệu riêng:** `.local/` và `.env` riêng; không commit database/session/secret. Migration giữ dữ liệu, không reset DB để né lỗi.
5. **Kiểm tra:** test liên quan và `npm test`, `npm run build`, `npm run eval` theo AGENTS.md. Test/eval tự động offline, không đọc `.env`, không gọi provider/search/CMS.
6. **Đo chất lượng:** bước nghiệm thu provider riêng theo cấu hình/ngân sách nhóm chốt, lưu response/trace/usage. Mock/stub không chứng minh accuracy agent.
7. **Tiến độ:** cập nhật mã việc xong, commit/PR, bằng chứng chạy, việc đang làm và phụ thuộc cụ thể; chỉ đánh `[x]` khi có đầu ra kiểm được.
8. **Cân tải:** người xong sớm hỗ trợ validator/parser/test/label review có ranh giới rõ. N1 ưu tiên nghiệp vụ, ghép luồng và hoàn thiện giao diện; chủ module vẫn sửa logic/adapter/component mình bàn giao. N5 không nhận thêm toàn bộ quản trị nâng cao hoặc toàn bộ route của các cụm.

### Kiểm tra chéo

| Người làm | Chi tiết cần kiểm | Người kiểm |
| --- | --- | --- |
| **N1** | UI khớp API/quyền, không nhầm mock/bỏ gate | N5 |
| **N2** | Kho trước/sau, parser/công thức/cache/nhãn | N3 |
| **N3** | Evidence/citation/claim và feedback sửa bài | N4 |
| **N4** | Target prompts, Writer/Editor, rule/LLM/phép đo | N2 |
| **N5** | Revision/trạng thái/đích, migration và recovery | N1 kiểm nghiệp vụ; N3 kiểm gate/evidence |

N1 review thêm FE mẫu của N2–N5 về dữ liệu, thao tác, trạng thái và đường ghép; review này bổ sung kiểm tra kỹ thuật chéo trong bảng trên. Demo mẫu nhằm phát hiện điều còn thiếu, không đòi giao diện cuối ngay lần đầu.

### Trách nhiệm nghiệm thu dùng chung

Các mục này gắn vào mã việc hiện có, không tạo thêm UC hoặc mã việc:

| Yêu cầu | Điều phối và phối hợp | Bằng chứng |
| --- | --- | --- |
| **Ít nhất 5 tình huống tấn công** | N3 tổng hợp cùng R14; N2/N4/N5 bổ sung case theo module, N1 kiểm luồng hiển thị/chặn | Input, kết quả, cơ chế kiểm soát và cách sửa lỗi; liên kết case với test/trace, không đưa nhãn bẫy vào runtime |
| **Một lệnh chạy eval, kết quả có cấu trúc** | N1 ghép hướng dẫn/demo tại F14; mỗi chủ UC cung cấp evaluator và kết quả module, N5 hỗ trợ review entrypoint | Cách chạy tái lập, snapshot mini-web, metrics theo UC; eval tự động vẫn offline, tách bước chạy provider để đo chất lượng |
| **Contract trace chung từ mốc 1** | N5 phối hợp P01 về ID/lưu trữ; N4 chuẩn hóa trace model/skill, N3 trace fetch/evidence, N2 trace task/usage; N1 dùng cho viewer | Run/node/tool-call ID, tham số/kết quả/thời gian đã che secret, skill/coordination, token/chi phí ước tính/lỗi/approval; liên kết câu → chunk → fetch-call |

## Lưu ý nghiệm thu

- **K4:** UC-07 cần state/cache/resume; có SQLite chưa đủ. Cache-key gồm prompt/repeat/model/cấu hình sinh và phiên bản kho/index/system prompt liên quan; hai kho và ba lần lấy mẫu tách biệt.
- **K6:** Writer/checker/Editor có nhiệm vụ/contract riêng, trace đầy đủ. Đổi tên stage hoặc dùng score fact-check cho Editor không đủ.
- **WordPress:** idempotency local không tự ngăn trùng ở đích. Timeout sau gửi cần đối soát ID/định danh; chưa rõ kết quả không tạo bài mới. Job CMS và visibility có chính sách phục hồi riêng.
- **Phiên bản:** bản mới không kế thừa approval; job đã xác nhận giữ snapshot cũ còn hợp lệ. Đổi site/action/payload cần xác nhận lại. Không tự publish khi pipeline hoàn tất.
- **Giới hạn:** UC-03 tối đa ba vòng tự sửa, phối hợp Writer/checker UC-04 tối đa hai vòng và Writer/Editor UC-05 tối đa hai vòng; theo dõi tổng ngân sách để các loop không nhân lên ngoài kiểm soát. Đạt sớm thì dừng sớm.
- **Ngưỡng:** pass Editor ≥80 là khuyến nghị, nhóm chốt/ghi chính sách. Ba lần visibility không tự chứng minh hội tụ/ý nghĩa thống kê. Navigational được chứa tên brand nhưng không bắt buộc mọi prompt navigational có brand.
- **Phần sau:** quản trị đầy đủ, UC-08/09/11, nhiều workspace, email/lịch tự đăng và nhiều worker. Nếu tách thư mục FE/BE, làm PR riêng trước khi cả nhóm phát triển song song.

**Hồ sơ hoàn thành UC:** chức năng + schema/validator/quyền/vòng lặp + test + đủ eval case/dataset + trace/metrics + phân tích lỗi/giới hạn + demo tái lập. Chủ UC giải thích được thiết kế/kết quả; phần đồng phụ trách ghi rõ đóng góp.
