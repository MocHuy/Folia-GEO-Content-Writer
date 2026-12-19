# Phần phụ trách UC03 và UC08

- **Thành viên:** Võ Thị Xuân Quỳnh.
- **Tài khoản GitHub:** `wuindapoet`.
- **Phân công:** N6.3, Soạn thảo và làm mới bài viết, issue #45.
- **Domain:** `backend/domains/authoring/`.
- **Ngày đối chiếu:** 16/12/2026.

Tài liệu này liệt kê phạm vi nghiệp vụ, phần việc đã thực hiện và các file cần nắm để trình bày. File liên quan có thể là thành phần dùng chung hoặc mã có sẵn được rà soát, không đồng nghĩa toàn bộ file do một thành viên viết mới.

## 1. UC03: Dàn ý và viết bài chuẩn GEO

### Mục tiêu và đầu ra

- Từ chủ đề, câu hỏi khách hàng, hồ sơ thương hiệu và nguồn tài liệu, lập dàn ý rồi tạo bản thảo có trích dẫn.
- Đầu ra là bản thảo để tiếp tục kiểm chứng và biên tập. Tạo bản thảo chưa phải xuất bản bài.

### Công việc phụ trách

- Rà soát luồng từ thao tác tạo bài trên web đến API, workflow, bước lập dàn ý và bước viết bài.
- Nắm cấu trúc dàn ý: tiêu đề, mô tả SEO, các mục nội dung, câu hỏi mục tiêu và yêu cầu nguồn cho từng mục.
- Nắm vai trò hai agent: **Bé Mè lập dàn ý**, **Bé Gạo viết bản thảo**.
- Theo dõi việc nạp skill `geo-outline` và `brand-voice` để định hướng cấu trúc trả lời và giọng thương hiệu.
- Rà soát cơ chế viết theo batch, thông thường hai mục mỗi batch khi bài có nhiều mục; kiểm đầu ra trước khi ghép bài.
- Kiểm soát cấu trúc JSON, tham chiếu source/chunk và cách xử lý khi model trả đầu ra không hợp lệ hoặc bị cắt.
- Cho phép dùng nguồn đã lưu mà không bắt buộc cấu hình tìm kiếm web; nếu cần nguồn riêng thì lưu nháp, gắn nguồn rồi chạy bài.
- Giới hạn nguồn đúng phạm vi bài và nguồn thương hiệu dùng chung, không tự lấy nguồn riêng của bài khác.
- Giữ điều kiện tối thiểu 30 câu hỏi khách hàng trước khi tạo bài và nguyên cụm từ khóa chính trong tiêu đề, mô tả SEO, H2 đầu.
- Kiểm tra một luồng dàn ý đến bản thảo và một ca lỗi đầu ra model giả lập, gồm thử lại bước/batch lỗi trong giới hạn.
- Xác định vai trò `n4_live.py`: runner chạy thử tích hợp và lưu trace, tiếp tục giữ để phục vụ kiểm tra.

### Luồng cần giải thích được

1. Người dùng nhập chủ đề, chọn mục đích, chế độ nguồn và hồ sơ thương hiệu.
2. Giao diện kiểm tra điều kiện tạo bài, gửi yêu cầu tạo hoặc chạy bài qua API.
3. Workflow chuẩn bị nguồn và ngữ cảnh, gọi Bé Mè lập dàn ý.
4. Bé Gạo viết theo từng nhóm mục, trả nội dung và tham chiếu nguồn đúng cấu trúc.
5. Hệ thống kiểm cấu trúc, trích dẫn và các luật của bản thảo; xử lý đầu ra lỗi theo giới hạn của workflow.
6. Bản thảo được chuyển sang luồng kiểm chứng và biên tập của các domain liên quan.

### File cần nắm

| File | Vai trò trong phạm vi phụ trách |
| --- | --- |
| `src/features/articles/ArticleComposer.tsx` | Form tạo bài, chọn chế độ nguồn và điều kiện cho phép chạy. |
| `src/features/articles/ArticleDetail.tsx` | Hiển thị bài, thao tác chạy lại và nối các phần xử lý trong màn hình chi tiết. |
| `src/features/articles/ArticleEditor.tsx` | Chỉnh sửa nội dung bản thảo trên giao diện. |
| `backend/api/articles.py` | API tiếp nhận thao tác bài viết và gọi xử lý nghiệp vụ. |
| `backend/agent/workflow.py` | Điều phối các bước, trạng thái, giới hạn gọi và xử lý lỗi model. |
| `backend/agent/writer.py` | Lập dàn ý, viết theo batch và ghép bản thảo. |
| `backend/agent/writer_contracts.py` | Schema dàn ý, nội dung từng mục và trích dẫn. |
| `backend/assets/skills/geo-outline/SKILL.md` | Hướng dẫn cấu trúc dàn ý theo câu hỏi và yêu cầu nguồn. |
| `backend/assets/skills/brand-voice/SKILL.md` | Hướng dẫn giọng văn và ràng buộc thương hiệu. |
| `backend/domains/editorial/validators.py` | Bộ luật bản thảo dùng chung với domain editorial; cần hiểu để giải thích kết quả kiểm. |
| `backend/tools/trials/n4_live.py` | Chạy thử tích hợp với model và lưu kết quả/trace. |
| `backend/tests/agent/test_n4_writer.py` | Kiểm luồng viết, nguồn, checkpoint và xử lý đầu ra lỗi. |
| `backend/tests/agent/test_writer_contract.py` | Kiểm hợp đồng dữ liệu của Writer. |
| `tests/e2e/article-composer.spec.ts` | Kiểm giao diện tạo bài, chế độ nguồn và điều kiện trước khi chạy. |

### Điểm cần trình bày rõ

- UC03 được rà soát và cải thiện trên pipeline đã có; không nhận toàn bộ pipeline là phần viết mới.
- Các luật gồm độ dài 800 đến 2.000 từ, trả lời ngắn ở đầu H2, FAQ, phủ câu hỏi, từ khóa và trích dẫn. Cơ chế kiểm trùng cụm 8 từ dùng ngưỡng 5%.
- Tham chiếu nguồn hợp lệ chưa tự chứng minh nội dung đúng. Đánh giá tính đúng của khẳng định thuộc bước kiểm chứng tiếp theo.
- Logic Writer hiện vẫn có trong `backend/agent/`. Không trình bày rằng toàn bộ UC03 đã chuyển hết vào `backend/domains/authoring/`.

## 2. UC08: Làm mới bài viết cũ

### Mục tiêu và đầu ra

- Làm mới bài đã xuất bản khi cần bổ sung thông tin, thay nguồn hoặc sửa một phần/toàn bài.
- AI tạo đề xuất và diff để người có quyền reviewer quyết định trước khi áp dụng.
- Khi đề xuất thay đổi được chấp nhận, lưu bản cũ, tạo phiên bản mới và đưa về vòng kiểm chứng, duyệt lại.

### Công việc phụ trách

- Triển khai nghiệp vụ làm mới trong domain authoring và nối API với giao diện bài viết.
- Cho writer chọn toàn bài hoặc các vị trí cần sửa, nhập yêu cầu và tạo đề xuất làm mới bằng model đã cấu hình.
- Hỗ trợ nguồn đã lưu và URL bổ sung; chốt snapshot nguồn dành riêng cho đề xuất.
- Giữ nguyên nội dung, phiên bản và nguồn đang dùng của bài trong lúc chờ duyệt.
- Phân tích dấu hiệu cần cập nhật, tạo findings, lý do, bằng chứng và phân loại `keep`, `patch`, `rewrite`.
- Hiển thị diff trước/sau, nguồn bổ sung và bằng chứng để reviewer xem.
- Kiểm quyền trên server: writer gửi đề xuất; reviewer chấp nhận hoặc từ chối theo quyền trong tòa soạn. Owner có cả quyền viết và duyệt.
- Chỉ áp dụng đề xuất đã lưu trên server theo `proposalId`; kiểm phiên bản/hash, nguồn và hồ sơ thương hiệu để chặn đề xuất lỗi thời.
- Khi duyệt đề xuất có thay đổi: lưu snapshot bản cũ, áp dụng nội dung và nguồn được duyệt, tăng phiên bản, vô hiệu kết quả kiểm/phê duyệt cũ và đưa bài về `review`.
- Khi từ chối: không áp dụng nội dung hoặc nguồn bổ sung vào bài hiện tại.
- Cho xem lịch sử và khôi phục revision; khôi phục tạo một phiên bản mới cần kiểm lại, không xóa lịch sử cũ.
- Bổ sung kiểm thử nghiệp vụ, API, giao diện và báo cáo eval UC08.

### Luồng cần giải thích được

1. Writer mở một bài đã đăng và chọn **Làm mới bài viết**.
2. Chọn phạm vi, nhập yêu cầu, chọn nguồn đã lưu hoặc thêm URL cập nhật.
3. AI tạo bản sửa và diff. Server lưu thành đề xuất, chưa ghi đè bài đang dùng.
4. Reviewer xem nội dung trước/sau, lý do và bằng chứng.
5. Nếu từ chối, bài và nguồn hiện tại giữ nguyên.
6. Nếu chấp nhận đề xuất có thay đổi, hệ thống lưu bản cũ và tạo phiên bản mới ở trạng thái `review`.
7. Bản mới tiếp tục kiểm chứng và duyệt theo quy trình trước khi xuất bản lại.

Trường hợp kết quả là `keep`, xác nhận giữ nguyên không tạo phiên bản nội dung mới. Ngưỡng 30% là tỷ lệ số đoạn thân bài thay đổi trên tổng số đoạn thân bài, không phải phần trăm số từ. Chế độ làm mới toàn bài cũng có thể được phân loại là `rewrite` dù tỷ lệ thay đổi không vượt 30%.

### File cần nắm

| File | Vai trò trong phạm vi phụ trách |
| --- | --- |
| `backend/domains/authoring/ai_refresh.py` | Gọi model để tạo bản sửa theo phạm vi, kiểm đầu ra và tạo diff có trích dẫn. |
| `backend/domains/authoring/refresh_service.py` | Phân tích, phân loại, quản lý đề xuất, áp dụng/từ chối và khôi phục phiên bản. |
| `backend/domains/authoring/refresh_sources.py` | Chọn snapshot, chuẩn bị nguồn bổ sung, kiểm policy và áp dụng nguồn sau duyệt. |
| `backend/domains/authoring/__init__.py` | Điểm export các chức năng domain. |
| `backend/api/articles.py` | API tạo đề xuất, kiểm quyền/xung đột và gọi nghiệp vụ duyệt, từ chối, khôi phục. |
| `backend/api/workspace.py` | Điều phối đường gọi các action UC08 trong workspace. |
| `backend/api/routers/articles.py` | Khai báo HTTP router cho các thao tác bài viết và refresh. |
| `backend/security/auth.py` | Quyền gọi action; đây là phần tích hợp dùng chung với hệ thống tài khoản. |
| `backend/storage/publication_repository.py` | Lưu revision cùng thông tin nguồn/bằng chứng để khôi phục. |
| `src/features/articles/ArticleDetail.tsx` | Nút làm mới và tích hợp form, đề xuất, quyết định duyệt trong bài viết. |
| `src/features/articles/AIRefreshForm.tsx` | Chọn phạm vi, yêu cầu và nguồn cho đề xuất AI. |
| `src/features/articles/RefreshProposalPanel.tsx` | Hiển thị diff, findings, bằng chứng và thao tác duyệt/từ chối. |
| `src/features/articles/ArticleRevisions.tsx` | Xem và khôi phục phiên bản. |
| `src/features/articles/ArticleActivity.tsx` | Hiển thị hoạt động và liên kết lịch sử bài viết. |
| `src/features/articles/editorial-desk.css` | Bố cục các panel và phần đối chiếu nội dung. |
| `src/types.ts` | Kiểu dữ liệu đề xuất, findings và thay đổi. |
| `backend/tests/authoring/test_authoring_refresh.py` | Kiểm phân loại, duyệt/từ chối, xung đột và khôi phục. |
| `backend/tests/authoring/test_ai_refresh.py` | Kiểm bản sửa AI, phạm vi, đầu ra lỗi và quyền thao tác bằng model giả lập. |
| `backend/tests/authoring/test_refresh_sources.py` | Kiểm nguồn bổ sung, snapshot và tính bất biến khi chờ duyệt. |
| `backend/tests/authoring/test_refresh_evaluation.py` | Kiểm báo cáo đánh giá UC08. |
| `backend/tools/evaluations/eval_authoring.py` | Sinh kết quả các ca nghiệp vụ UC08 ngoại tuyến. |
| `tests/e2e/authoring-refresh.spec.ts` | Kiểm luồng giao diện writer gửi đề xuất và reviewer xử lý. |

### Điểm cần trình bày rõ

- Writer không ghi đè trực tiếp bài đã đăng bằng kết quả AI.
- Chấp nhận đề xuất làm mới chưa phải xuất bản lại; bản sửa phải đi tiếp qua kiểm chứng và duyệt.
- Các nguồn bổ sung chỉ được áp dụng vào bài khi đề xuất được chấp nhận.
- Phát hiện liên kết lỗi trong bộ phân tích dựa trên metadata đã lưu; không trình bày đó là phép kiểm mọi URL trực tiếp trên Internet.
- Đầu ra giả lập và số ca eval đạt chỉ chứng minh các điều kiện được kiểm trong bộ ca, không phải chất lượng AI thực tế.

## 3. Phần phối hợp với các thành viên khác

| Phần liên quan | Trách nhiệm của UC03/UC08 | Phần thuộc domain khác |
| --- | --- | --- |
| Hồ sơ thương hiệu | Dùng snapshot hồ sơ để lập dàn ý, viết và làm mới. | Tạo, quản lý và phân tích hồ sơ thuộc brand. |
| Nguồn và bằng chứng | Chọn nguồn đúng phạm vi, gắn citation, giữ snapshot nguồn của đề xuất. | Thu thập nguồn, policy URL và nghiệp vụ kiểm chứng thuộc knowledge. |
| Biên tập và duyệt | Tạo bản thảo/bản sửa, gửi vào vòng kiểm tra và tích hợp quyền reviewer cho đề xuất UC08. | Luật biên tập và vòng đời chung thuộc editorial. |
| Xuất bản | Bàn giao phiên bản cần kiểm và duyệt lại. | JSON-LD, WordPress, MCP và xuất bản thuộc publishing. |

## 4. Cách kiểm tra và bàn giao

- **UC03 thành công:** tạo dàn ý rồi có bản thảo, kiểm cấu trúc mục và nguồn trích dẫn.
- **UC03 lỗi:** model giả lập trả sai cấu trúc hoặc bị cắt; kiểm cơ chế thử lại và dừng đúng giới hạn.
- **UC08 chờ duyệt:** đối chiếu nội dung, phiên bản và nguồn trước/sau khi tạo đề xuất, bảo đảm chưa đổi bài.
- **UC08 duyệt:** kiểm diff được áp dụng đúng, có bản cũ và bản mới chuyển về `review`.
- **UC08 từ chối:** kiểm bài và nguồn không bị thay đổi.
- **UC08 xung đột:** sửa trạng thái nền trước khi duyệt, bảo đảm đề xuất cũ bị chặn ghi đè.
- **UC08 lịch sử:** xem bản cũ và khôi phục cùng thông tin nguồn tương ứng.
- Test/eval tự động dùng stub, không đọc `.env` hoặc gọi provider thật. Khi trình bày kết quả phải ghi rõ lần chạy và phạm vi bộ ca.
- Bàn giao gồm PR/kết quả chạy lại, báo cáo cá nhân, bản đồ domain và trạng thái sub-issue trên GitHub Project.

## 5. Câu giới thiệu khi trình bày

> Em phụ trách N6.3 với hai use case. UC03 nhận chủ đề, câu hỏi khách hàng, hồ sơ thương hiệu và nguồn để lập dàn ý rồi viết bản thảo có trích dẫn. Em rà soát luồng Writer, cách viết theo batch, kiểm cấu trúc và xử lý đầu ra lỗi, đồng thời sửa luồng sử dụng nguồn đã lưu. UC08 bắt đầu từ bài đã đăng: writer yêu cầu AI làm mới toàn bài hoặc một phần, hệ thống tạo đề xuất và diff để reviewer duyệt. Khi chờ hoặc bị từ chối, bài hiện tại giữ nguyên. Khi đề xuất có thay đổi được chấp nhận, hệ thống lưu bản cũ, tạo phiên bản mới và đưa về kiểm chứng, duyệt lại trước khi xuất bản.

Tài liệu đối chiếu: [Báo cáo cá nhân](../README.md), [Bản đồ domain](../../../domains/03-authoring-and-refresh/README.md).
