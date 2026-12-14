# Không gian Làm việc: Võ Thị Xuân Quỳnh

- **GitHub Username:** `wuindapoet`
- **Domain Nghiệp vụ Chính:** **3. Authoring & Refresh**
- **Use Cases Phụ trách Chính:**
  - **UC-03:** Dàn ý và viết bài chuẩn GEO (Outline & Writing)
  - **UC-08:** Làm mới bài viết cũ (Content Refresh & Revision)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Agent Workflow Orchestrator:** [`backend/agent/workflow.py`](../../../backend/agent/workflow.py)

---

## Giao diện phụ trách

### UC08: nguồn riêng cho đề xuất làm mới, cập nhật 12/12/2026

- Writer mở bài đã đăng, chọn toàn bài/phần cần sửa, nhập yêu cầu và chọn tài liệu đã lưu hoặc URL mới.
  Giới hạn 8 nguồn bổ sung, gồm tối đa 5 URL. URL dùng quy định domain, redirect và robots của domain knowledge.
- Máy chủ chốt snapshot nguồn; nội dung, nguồn đang gắn, hash, phiên bản và phê duyệt của bài giữ nguyên trong lúc chờ.
  Nguồn riêng của bài khác không tự được lấy vào; nguồn bổ sung phải được chọn rõ và cùng tòa soạn.
- Reviewer xem diff, đoạn bằng chứng và danh sách nguồn bổ sung. Duyệt mới áp dụng nội dung/nguồn, lưu bản cũ,
  tăng phiên bản và đưa bài về trạng thái review. Từ chối giữ nguyên bài đã đăng.
- Có kiểm xung đột nội dung, bằng chứng, membership nguồn và đề xuất; kiểm lại quyền dùng nguồn khi duyệt.
  Snapshot nguồn cũ nằm trong lịch sử, không trộn chunk của hai snapshot. Khôi phục phiên bản khôi phục cả nguồn cũ.
- `backend/domains/authoring/refresh_sources.py` xử lý chọn snapshot, nguồn được phép, đọc URL và gắn nguồn sau duyệt.
  Các API adapter ở `backend/api/articles.py`, `backend/api/workspace.py` và router articles gọi module này.
  `backend/storage/publication_repository.py` lưu nguồn cùng revision để hỗ trợ khôi phục.
- `AIRefreshForm.tsx` bổ sung chọn nguồn và URL; `RefreshProposalPanel.tsx` hiển thị nguồn chờ duyệt.
- Sửa điều kiện hiển thị nút làm mới cho bài đã đăng có nguồn gốc khác AI, gồm bài nhập vào và bài mẫu;
  giữ nguyên nhãn nguồn gốc nội dung, không biến dữ liệu mẫu thành kết quả model thật.
- Fixture UC08 tạo lại snapshot sau khi đổi ID/URL. Test nguồn mới tại `backend/tests/authoring/test_refresh_sources.py`;
  bộ eval UC08 có 13 ca offline. Không dùng các kết quả này làm chỉ số chất lượng model thật.
- Kiểm tra backend: 54 ca UC08/revision đạt; 53 ca hồi quy nguồn và xuất bản đạt (hai nhóm có ca trùng).
  5 ca giao diện Chrome đạt, gồm chọn nguồn/URL, chờ reviewer, từ chối, sửa nhiều trường và báo cáo eval.
  Test toàn dự án: 1925 đạt, 31 lỗi, 3 bỏ qua; chín lỗi fixture UC08 trước đây đã được xử lý.
  Eval chung vẫn có ca MCP không đạt, UI lint vẫn còn hai lỗi comment có sẵn.

### UC03: chạy với nguồn đã lưu, cập nhật 11/12/2026

- Form tạo bài có lựa chọn tìm thêm trên web hoặc dùng kho nguồn đã lưu. Chế độ kho nguồn không yêu cầu cấu hình tìm kiếm web.
- Tạo bài trực tiếp dùng các nguồn thương hiệu dùng chung trong workspace; không tự lấy nguồn riêng của bài khác.
  Nguồn trùng, đoạn nguồn nghi vấn, nguồn chưa trích xuất đầy đủ hoặc không có đoạn trích không mở khóa nút tạo bài.
- Nếu cần gắn nguồn riêng, chọn **Lưu bản nháp**, mở phần nguồn của bài để gắn tài liệu, rồi chạy bài với kho nguồn.
- Giữ yêu cầu tối thiểu 30 câu hỏi khách hàng và nguyên cụm từ khóa trong tiêu đề, mô tả SEO và H2 đầu.
- `test_n4_writer.py` chuẩn bị snapshot hợp lệ và chạy test retry từ checkpoint sau nghiên cứu;
  chỉ tính lượt gọi dàn ý, tách khỏi lượt phân loại chủ đề. Kiểm đủ hai đầu ra lỗi và lần thứ ba thành công.
- Kiểm tra: 77 test writer đạt, gồm ca từ nguồn đã gắn đến dàn ý không dùng dịch vụ tìm kiếm web;
  6 ca giao diện composer đạt bằng Chrome với API giả lập, không gọi provider thật.

### Báo cáo eval UC08, cập nhật 11/12/2026

- Bổ sung `backend/tools/evaluations/eval_authoring.py` và nối vào `npm run eval` với 11 ca nghiệp vụ offline.
- Trang Quản trị → Đánh giá UC → UC-08 hiển thị số ca đạt, kỳ vọng và kết quả thực tế từ báo cáo,
  thay cho mục chưa có báo cáo. Chạy `npm run eval` rồi chọn **Tải lại**.
- Kiểm diff toàn bài/phần chọn, giữ bài khi chờ duyệt, quyền writer/reviewer, lịch sử phiên bản,
  từ chối, xung đột, đầu ra giả lập lỗi, thiếu bằng chứng và dấu hiệu nguồn cũ/liên kết lỗi.
- Kết quả dùng dữ liệu mẫu và model giả lập, không gọi provider. Không thay cho đánh giá AI thật
  hoặc nghiệm thu luồng đưa nguồn mới vào bài đã đăng. Chi tiết tại `evals/authoring/README.md`.

Màn hình bên trong tòa soạn và màn hình chi tiết từng bài viết. [Chi tiết tòa soạn](../../../src/features/articles/Articles.tsx) · [Chi tiết bài viết](../../../src/features/articles/ArticleDetail.tsx)

## Bàn giao N6.3

Phạm vi UC-03 và UC-08. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/03-authoring-and-refresh/README.md).

Báo cáo cập nhật ngày 23/11/2026. UC-03 được rà soát trên pipeline đã có. Phần triển khai mới trong đợt này tập trung vào UC-08.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-03 | Tạo bài → workflow → outline → Writer. Giữ `n4_live.py` để chạy thử model và lưu trace. | `test_n4_writer.py` kiểm tra sinh bản thảo, retry batch bị cắt và dừng khi hết lượt. | — |
| UC-08 | Phân tích bài published → xem toàn bộ diff → duyệt đúng đề xuất → review. Có thể khôi phục revision đã chọn. | `python -m pytest backend/tests/authoring/test_authoring_refresh.py -q` kiểm tra ngưỡng 30%, tiêu đề/mở bài, duyệt, từ chối và khôi phục đúng hash. | — |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Writer Agent Core** | [`backend/agent/writer.py`](../../../backend/agent/writer.py) | Điều phối sinh dàn ý (OutlinePlan) và sinh nội dung hoàn chỉnh. |
| **Section Batching Pipeline** | [writer.py](../../../backend/agent/writer.py), [n4_live.py](../../../backend/tools/trials/n4_live.py) | Writer chia batch. Runner gọi lại Writer để kiểm tra tích hợp và lưu kết quả. |
| **Writing Contracts** | [`backend/agent/writer_contracts.py`](../../../backend/agent/writer_contracts.py) | Định nghĩa schema cho dàn ý, trích dẫn citation và section blocks. |
| **Workflow State Machine** | [`backend/agent/workflow.py`](../../../backend/agent/workflow.py) | Chuyển đổi trạng thái bài viết từ bản nháp qua các bước sinh nội dung và sửa đổi. |
| **Content Refresh** | [refresh_service.py](../../../backend/domains/authoring/refresh_service.py) | Phân tích, chuẩn bị diff, áp dụng đề xuất đã duyệt và khôi phục revision. |
| **Frontend Editor & Outline** | [`src/features/articles/ArticleEditor.tsx`](../../../src/features/articles/ArticleEditor.tsx), [`src/features/articles/ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx) | Màn hình soạn thảo trực quan, hiển thị tiến trình sinh bài và cấu trúc dàn ý. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu cơ chế Batching & Streaming:** Giải thích tại sao không nên yêu cầu LLM viết một bài 2.000 từ trong một lần gọi duy nhất và cách gom cụm context để mô hình giữ được mạch văn mạch lạc giữa các phần.
2. **Hiểu cấu trúc Answer-First cho GEO:** Giải thích tại sao đoạn mở đầu của mỗi mục H2/H3 phải trả lời trực diện câu hỏi của người dùng và cách đưa định dạng danh sách/bảng biểu vào bài.
3. **Hiểu cơ chế trích dẫn tự động (Citations):** Giải thích cách Writer Agent ràng buộc nội dung viết ra với danh sách `retrievableSources` để không bịa nguồn.

## 3. UC-03 – Dàn ý và viết bài GEO

- **Mục đích:** Người viết cung cấp chủ đề, câu hỏi mục tiêu, hồ sơ thương hiệu và nguồn tài liệu. Hệ thống lập dàn ý rồi viết bản thảo để tiếp tục kiểm chứng, biên tập.
- **Phần đã làm trong đợt N6.3:** Rà soát đường gọi từ thao tác tạo bài đến `workflow.py` và `writer.py`, chạy các test liên quan và xác định vai trò của `n4_live.py`.
- **Luồng trên web:** Nhập chủ đề → chọn mục đích và nguồn nghiên cứu → kiểm tra hồ sơ dùng cho bài → tạo bản thảo → theo dõi dàn ý, nội dung và kết quả kiểm tra.
- **Luồng backend:** `POST /api/articles` → workflow chuẩn bị nguồn/ngữ cảnh → `outline_article()` → `write_article()` theo batch → validator → kiểm chứng và biên tập.
- **Đầu ra:** Bản thảo gồm tiêu đề, mở bài, các section, bảng/list/FAQ tùy dàn ý và citation để người viết kiểm tra.
- **Ca lỗi đã kiểm thử:** Model trả đầu ra bị cắt ở một batch. Writer thử lại đúng batch đó và giữ phần đã viết thành công. Các test cũng kiểm tra schema, source/chunk và giới hạn lượt sửa.
- **Vai trò file cũ:** Giữ `backend/tools/trials/n4_live.py` để chạy thử model, lưu bản thảo và trace. `writer.py` thực hiện viết bài, `workflow.py` điều phối các bước.
- **Trạng thái:** Đã kiểm tra luồng dàn ý → bản thảo và ca lỗi đầu ra theo #45. Nghiệp vụ viết hiện vẫn nằm trong `backend/agent/`; việc chuyển đầy đủ về `backend/domains/authoring/` còn cần thực hiện khi bàn giao. Cần bổ sung đánh giá chất lượng trên đủ năm kịch bản của đề.

### File liên quan đến UC-03

- `backend/agent/writer.py` tạo dàn ý và viết từng nhóm section.
- `backend/agent/workflow.py` gọi Writer và chuyển bài sang kiểm chứng, biên tập.
- `backend/agent/writer_contracts.py` quy định cấu trúc dàn ý, section và citation.
- `backend/agent/validators.py` kiểm tra answer-first, FAQ, coverage, câu số liệu/citation và các quy tắc khác.
- `backend/tools/trials/n4_live.py` phục vụ chạy thử tích hợp với model.
- `src/features/articles/ArticleDetail.tsx`, `src/features/articles/ArticleEditor.tsx` hiển thị bài và hỗ trợ chỉnh sửa.
- Các file trên là thành phần đã có được rà soát trong đợt này. Danh sách file thực sự thay đổi nằm ở mục 5.

### Cách trình bày UC-03

- Dùng chủ đề ví dụ “Cách bảo quản trà thảo mộc sau khi mở túi”.
- Giải thích hồ sơ thương hiệu xác định độc giả và giọng văn, kho nguồn cung cấp tài liệu để viết và dẫn chứng.
- Khi provider và nguồn đã sẵn sàng, bắt đầu tạo bài và theo dõi nghiên cứu → dàn ý → viết → kiểm chứng → biên tập.
- Mở bản thảo để chỉ ra các mục nội dung, citation và nguồn.
- Bản localhost demo SQLite đang dùng chưa cấu hình AI và công cụ đọc nguồn. Có thể giới thiệu form/bài mẫu; chạy trọn luồng cần kết nối model và bổ sung nguồn hợp lệ.

## 4. UC-08 – Làm mới bài viết cũ

- **Mục đích:** Phân tích bài đã đăng, đề xuất nội dung cần cập nhật và cho reviewer xem trước khi áp dụng.
- **Phần triển khai mới:** Đưa nghiệp vụ refresh vào `backend/domains/authoring/refresh_service.py`, nối API, quyền thao tác, giao diện diff và lịch sử phiên bản.
- **Phân tích:** Writer chọn bài `published`, mở **Làm mới bài → Kiểm tra nội dung hiện tại → Phân tích làm mới**. Server truy hồi nguồn đã lưu, kiểm tra tuổi nguồn ở đoạn có số liệu, metadata link lỗi, prompt chưa xuất hiện trong bài và cụm từ bị cấm theo brand.
- **Chọn nhánh:** `keep` giữ bài, `patch` sửa cục bộ, `rewrite` cần người viết biên tập lại. Ngưỡng patch dùng số đoạn thân bài thay đổi chia tổng số đoạn thân bài. Sửa 3/10 đoạn được tính 30%, sửa 2/5 đoạn là 40% và chuyển rewrite.
- **AI chuẩn bị bản sửa:** Writer mở **Làm mới bài**, chọn toàn bài hoặc các phần cần cập nhật và nhập yêu cầu. AI viết lại các block trong phạm vi đó dựa vào nguồn đã lưu và hồ sơ thương hiệu. Server lưu diff có vị trí, trước/sau, lý do và citation/evidence. Reviewer xem rồi chấp nhận hoặc từ chối; writer không tự áp dụng đề xuất.
- **Dùng cá nhân:** Chủ tòa soạn (owner) tự tạo đề xuất và xác nhận trên cùng một tài khoản. Khi cộng tác, quyền thao tác tiếp tục theo membership của tòa soạn.
- **Duyệt:** Reviewer xem toàn bộ diff và gửi `proposalId`. Server kiểm tra mã đề xuất, phiên bản và hash nội dung gốc, rồi áp dụng đúng các thay đổi đã lưu.
- **Lưu kết quả:** Sau apply patch/rewrite, hệ thống lưu snapshot cũ, tăng phiên bản, vô hiệu verification/approval cũ và chuyển bài về `review` để kiểm tra, duyệt tiếp.
- **Từ chối:** Reviewer nhập lý do, bài vẫn giữ nội dung và số phiên bản hiện tại.
- **Khôi phục:** Writer chọn revision trong lịch sử. Nội dung revision được đưa vào một phiên bản mới ở trạng thái `review`.

### API đã nối

- `POST /api/articles/{id}/refresh` hỗ trợ phân tích và tạo bản sửa bằng AI. Body AI gồm `mode: "ai"`, `scope: "all"` hoặc `"selected"`, `locations`, `instruction`, `contentVersion`, `contentHash`. Luồng sửa tay trước đây vẫn nhận `proposalId`, `edits` và `reason`.
- `POST /api/articles/{id}/refresh-approve` nhận mã đề xuất để duyệt.
- `POST /api/articles/{id}/refresh-reject` nhận mã đề xuất và lý do từ chối.
- `POST /api/articles/{id}/refresh-restore` nhận `revisionId`.
- Các action dùng quyền membership hiện có. Writer gửi đề xuất/khôi phục, reviewer duyệt/từ chối, owner thực hiện theo quyền quản lý tòa soạn.

### Phần đã sửa sau rà soát

- Ràng buộc apply với đúng diff lưu trên server. Mã đề xuất cũ hết hiệu lực sau khi writer gửi bản sửa mới.
- Hiển thị toàn bộ thay đổi để reviewer xem được cả thay đổi thứ tư trở đi.
- Tính ngưỡng 30% theo số đoạn thân bài, tránh việc ô bảng làm giảm tỷ lệ thay đổi.
- Hỗ trợ apply ở `title` và `excerpt`.
- Bổ sung test khôi phục đúng nội dung/hash của revision được chọn và tạo phiên bản mới.

### Cách trình bày UC-08

- Writer mở bài đã xuất bản và phân tích. Giải thích nhánh hệ thống chọn theo dữ liệu thực tế của bài.
- Mở **Làm mới bài**, chọn phạm vi, nhập yêu cầu và tạo bản sửa. Mở các diff để xem kết quả trước khi xác nhận.
- Dùng cửa sổ khác đăng nhập reviewer, mở cùng bài và xem từng thay đổi trước/sau.
- Duyệt, kiểm tra nội dung mới và trạng thái `review`.
- Quay về writer, mở **Lịch sử → Phiên bản**, xem bản cũ và minh họa khôi phục.

### Phần còn cần hoàn thiện

- Kiểm tra link hiện dựa vào metadata fetch đã lưu. Cần thêm bước kiểm tra trực tiếp để xác nhận trạng thái hiện tại.
- AI hiện viết lại các block theo cấu trúc bài đang có, sử dụng adapter model và hai skill của Writer. Sau apply, bài về `review`; cần tiếp tục kiểm chứng UC-04 và duyệt xuất bản lại. Cần cấu hình model để chạy tích hợp thực tế.
- Cần đánh giá việc thay số liệu bằng dữ kiện mới có nguồn, đối chiếu nguồn cũ/mới và xử lý mâu thuẫn.
- Cần bộ năm bài cũ có đáp án lỗi thời riêng và phép đo tỷ lệ phát hiện ≥80%.

## 5. Các file đã thay đổi trong hai commit UC-08

| File | Phần đã thực hiện |
| --- | --- |
| `backend/domains/authoring/refresh_service.py` | File mới cho phân tích, chọn nhánh, diff, chuẩn bị rewrite, apply và restore. |
| `backend/domains/authoring/__init__.py` | Export hàm domain cho API. |
| `backend/api/articles.py` | Nhận request, kiểm mã đề xuất và gọi nghiệp vụ. |
| `backend/api/workspace.py` | Bổ sung action vào dispatcher. |
| `backend/api/routers/articles.py` | Cho phép các action refresh qua HTTP router. |
| `backend/security/auth.py` | Bổ sung quyền gọi các action UC-08. |
| `src/features/articles/ArticleDetail.tsx` | Nút phân tích, form rewrite, toàn bộ diff và duyệt/từ chối. |
| `src/types.ts` | Kiểu dữ liệu findings, changes và proposal. |
| `src/features/articles/ArticleActivity.tsx` | Truyền quyền và sự kiện khôi phục vào lịch sử. |
| `src/features/articles/ArticleRevisions.tsx` | Xem và khôi phục revision. |
| `src/features/articles/editorial-desk.css` | Trình bày panel và diff. |
| `backend/tests/authoring/test_authoring_refresh.py` | Test nghiệp vụ, ngưỡng 30%, metadata, duyệt và restore. |
| `tests/e2e/authoring-refresh.spec.ts` | Test writer gửi bốn thay đổi và reviewer duyệt đúng nội dung. |
| `scripts/e2e_server.py` | Điều chỉnh Origin trong môi trường test qua Vite proxy. |
| `docs/domains/03-authoring-and-refresh/README.md` | Bản đồ domain và mô tả luồng. |
| `docs/members/wuindapoet/README.md` | Báo cáo công việc và kiểm thử. |

## 6. Kết quả kiểm tra đã ghi nhận

- Lần rà ban đầu chạy bộ test liên quan UC-03 và UC-08 đạt **118 passed**.
- Sau sửa UC-08, bộ riêng đạt **8 passed**, gồm giữ nguyên, ngưỡng 30%/40%, title/excerpt, duyệt đúng proposal, rewrite, từ chối và restore.
- `npm test` đạt **1.000 passed, 1 skipped** tại lần chạy bản sửa.
- `npm run build` thành công.
- `npm run eval` thành công, `providerCalls: 0`. Kết quả thuộc bộ fixture offline của repo.
- E2E UC-08 đạt **1 passed trên Edge**. Test dùng hai tài khoản, kiểm tra bài giữ nguyên trước duyệt, reviewer đọc được thay đổi thứ tư và kết quả lưu khớp bản sửa.

Các lệnh chạy lại tại thư mục gốc repo:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/authoring/test_authoring_refresh.py -q
$env:PYTHONIOENCODING = 'utf-8'
npm test
npm run build
npm run eval
$env:E2E_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
$env:E2E_BROWSER_CHANNEL = 'msedge'
$env:E2E_REFRESH_AI = '1'
npm run test:e2e -- tests/e2e/authoring-refresh.spec.ts
```

## 7. Commit và bàn giao

- `6964af0` – `feat(authoring): implement UC-08 content refresh pipeline` đã push lên `main`.
- `1c127e6` – `fix(authoring): bind UC-08 approval to the reviewed diff` đã push lên nhánh `fix/uc08-refresh-review`.
- Nhánh riêng có phần gửi rewrite để review, apply đúng diff, ngưỡng patch, title/excerpt và kiểm thử bổ sung.
- Cần đối chiếu trạng thái PR/review/merge trên GitHub Project khi tổng hợp bàn giao. [So sánh nhánh](https://github.com/se373agenticengineering/nhom-19/compare/main...fix/uc08-refresh-review).

## 8. Nội dung có thể trình bày khi vấn đáp

- UC-03 dùng hồ sơ thương hiệu và nguồn để tạo dàn ý, viết theo batch. Giải thích retry batch lỗi và citation theo source/chunk.
- UC-08 bắt đầu từ bài đã đăng. Đi từ nút phân tích đến domain, giải thích keep/patch/rewrite và điểm reviewer duyệt diff.
- Khi writer gửi bản sửa mới, mã đề xuất đổi. Server tính lại hash nội dung gốc trước apply để phát hiện bài đã thay đổi.
- Khi apply hoặc restore, nội dung vào phiên bản mới và quay lại vòng kiểm tra. Đối chiếu trước/sau bằng nội dung, hash và số phiên bản.
- Phân biệt kết quả test offline, E2E dữ liệu mẫu và đánh giá chất lượng bài do model sinh trên bộ kịch bản của đề.

## 9. Bổ sung UC-08 ngày 23/11/2026

- `backend/domains/authoring/ai_refresh.py` tạo bản sửa qua model, chia batch, kiểm schema, phạm vi, source/chunk và số liệu trước khi tạo proposal.
- `src/features/articles/AIRefreshForm.tsx` có lựa chọn toàn bài/phần được chọn và yêu cầu cập nhật.
- Model chạy ngoài workspace lock. Server kiểm lại bài, nguồn, hồ sơ thương hiệu và proposal trước khi lưu kết quả để tránh ghi đè thay đổi đồng thời.
- `backend/tests/authoring/test_ai_refresh.py` kiểm cả hai phạm vi, owner tự tạo/duyệt, lỗi model giữ bài cũ, kết quả stale, citation và lựa chọn vị trí không hợp lệ.
- Ca trình duyệt bổ sung dùng `E2E_REFRESH_AI=1` để bật model giả lập rõ nhãn, kiểm chọn một phần → AI sinh diff → bài giữ nguyên trước chấp nhận → apply đúng phần đã chọn. Bộ test và eval chạy offline.
- Kết quả đợt này: bộ UC-08 đạt **17 passed**; lần chạy toàn backend đạt **1.005 passed, 1 skipped** trước khi bổ sung bốn ca bảo vệ source/phạm vi. Hai ca E2E trên Edge đạt **2 passed**, build và eval đạt. Model trong các test là stub offline; lượt chạy với provider thật cần thực hiện riêng khi có cấu hình và nguồn.

## 10. Tích hợp main và hoàn thiện giao diện ngày 24/11/2026

- Đã tích hợp main tại `8eae0ca` vào nhánh `fix/uc08-refresh-review`. Giữ cơ chế cộng tác, quyền membership, lịch nội dung, MCP và khu quản trị của main.
- Chuyển phần sửa màn hình bài viết và danh sách sang `src/features/articles/` theo cấu trúc mới. Không khôi phục lại các trang cũ trong `src/pages/`.
- Writer mở **Làm mới bài**, chọn phạm vi và gửi đề xuất. Nội dung bài đã đăng được giữ đến khi người có quyền duyệt chấp nhận đúng diff. Sau áp dụng, bài tạo phiên bản mới ở `review`, không tự xuất bản lại.
- Hồ sơ tòa soạn có tổng quan chủ sở hữu, quyền, số bài và nguồn; chia nhóm nhận diện, độc giả, giọng văn và ràng buộc. Giữ quyền sửa hồ sơ của main.
- Thông tin phụ của bài được thu gọn; đề xuất hiển thị hai cột hiện tại/đề xuất, tên vị trí dễ đọc và bằng chứng mở khi cần.
- Danh sách bài có sắp xếp dễ thấy, lọc khoảng ngày giờ cập nhật, lịch chọn ngày và giờ/phút. Escape và bấm ngoài đóng lịch; popup vừa màn hình desktop/mobile. Đây là lọc thời điểm cập nhật, tách biệt với lịch tạo nội dung UC-09.

| File giao diện/kiểm thử | Thay đổi |
| --- | --- |
| `src/features/articles/ArticleDetail.tsx` | Hộp thoại làm mới, thông tin bài, diff và nguồn đối chiếu. |
| `src/features/articles/AIRefreshForm.tsx` | Chọn làm mới toàn bài hoặc một phần và nhập yêu cầu cho AI. |
| `src/features/articles/Articles.tsx` | Bộ lọc ngày giờ và sắp xếp; giữ lịch nội dung của main. |
| `src/features/articles/DateTimeFilter.tsx` | Calendar và bộ chọn giờ/phút cho khoảng cập nhật. |
| `src/pages/Brand.tsx` | Tổng quan tòa soạn, nhóm hồ sơ và điều hướng tab bằng bàn phím. |
| `src/styles-controls.css` | Kiểu dropdown, calendar, hồ sơ và diff, có bố cục màn hình nhỏ. |
| `src/App.tsx`, `src/main.tsx`, `src/types.ts` | Nối dữ liệu tổng quan, stylesheet và metadata đề xuất AI vào app mới. |
| `tests/e2e/editorial-controls.spec.ts` | Kiểm tra lọc ngày giờ, sort, đóng popup, responsive, hồ sơ và trang bài. |
| `tests/e2e/authoring-refresh.spec.ts` | Kiểm tra gửi sửa tay/AI, bài giữ nguyên trước duyệt và áp dụng đúng diff. |

- Kiểm tra tích hợp: `npm test` đạt **1.046 passed, 1 skipped**; build đạt; eval offline đạt với `providerCalls: 0`; 4 E2E UC-08/giao diện và 9 E2E tòa soạn/xuất bản của main đạt trên Edge, dùng dữ liệu/provider giả lập. Môi trường Python cần cài lại `requirements.txt` để có dependency MCP mới của main. Trên PowerShell đặt `PYTHONIOENCODING=utf-8` khi chạy eval có tiếng Việt.

## 11. Phục hồi khi mất kết nối ở bước biên tập

- `backend/llm/client.py`: luồng có bộ đếm request được thử tối đa ba lần khi gặp lỗi mạng/timeout, chờ 2 rồi 5 giây. Mỗi lần thử đều qua bộ đếm ngân sách; không tạo retry ngoài kiểm soát cho client không có bộ đếm. Lỗi xác thực và lỗi schema không được xử lý như lỗi mạng.
- `backend/api/articles.py`: action `editor` dùng model mặc định hiện tại, ghi trace có số request trước khi tiếp tục. Chỉ đưa bước Editor vào hàng xử lý và đặt lại ngân sách; giữ nội dung, dàn ý, nguồn, claims, verification và phiên bản đã lưu.
- `src/features/articles/ArticleDetail.tsx`: bài thất bại ở Editor có nút **Tiếp tục biên tập** thay cho chạy lại toàn bài. Hint giải thích dữ liệu được giữ, nút bị khóa khi đang chạy hoặc đang sửa nội dung.
- `src/features/articles/state.ts`: lỗi kết nối/timeout được hiển thị là **Tạm dừng, chờ thử lại**. Trạng thái backend vẫn là `failed` để không thay contract và không tự chạy lại vô hạn.
- `src/types.ts`: bổ sung `writerContractVersion` đã có trong dữ liệu server để kiểm tra điều kiện tiếp tục.
- `backend/tests/editorial/test_editor_recovery.py`: kiểm tra phục hồi sau hai lỗi, chờ có giới hạn, đếm request, hết ngân sách, giữ checkpoint và quyền reviewer. `tests/e2e/editor-recovery.spec.ts` kiểm tra writer chỉ gọi Editor, không gọi chạy lại từ đầu, reviewer không có nút tiếp tục.
- Không tự duyệt hay xuất bản sau retry. Lỗi dịch vụ kéo dài vẫn cần người dùng thử lại sau khi kết nối ổn định. Kiểm thử dùng provider giả lập offline.
- Kết quả kiểm tra bản phục hồi: toàn backend **1.062 passed, 1 skipped**; E2E phục hồi Editor đạt trên Edge, hai ca E2E UC-08 đạt; build, eval offline và lint UI đạt. Backend Docker đã nạp bản sửa và health check HTTP 200. Chưa chạy tiếp bài thật hay gọi model thật trong đợt kiểm thử này.
