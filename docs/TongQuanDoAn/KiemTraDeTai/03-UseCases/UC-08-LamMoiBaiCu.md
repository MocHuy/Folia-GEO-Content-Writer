# UC-08 - Làm mới bài cũ

Ngày đối chiếu: 27/10/2026. Nguồn: [PDF đề tài, trang 15](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng kiến thức chính: **K3 - RAG; K5 - Workflow, human-in-the-loop**. PDF là bản nháp v1; rubric v3 được ưu tiên nếu có mâu thuẫn. Đây là đối chiếu hiện trạng, không quy đổi thành điểm UC.

## 1. Yêu cầu của đề

Đầu vào là **một bài đã đăng trên site thử nghiệm**. Agent phải:

1. Phát hiện số liệu quá ngưỡng tuổi do nhóm đặt (ví dụ 12 tháng), link hỏng, prompt mới chưa được trả lời và nội dung lệch brand voice hiện tại.
2. Truy hồi nguồn mới để đối chiếu.
3. Chọn `keep` (giữ nguyên), `patch` (sửa cục bộ) hoặc `rewrite` (viết lại qua UC-03/UC-04).
4. Sinh diff từng đoạn; mỗi thay đổi kèm lý do và nguồn.
5. Dừng chờ người duyệt diff; sau duyệt mới áp thay đổi và lưu phiên bản cũ.

Đề không đặt tên JSON Schema riêng cho UC này. Đầu ra bắt buộc về hành vi là quyết định nhánh, diff có căn cứ, điểm chờ duyệt và phiên bản có thể khôi phục. Không thể thay bằng một nút sửa văn bản thông thường.

## 2. Repo hiện có gì liên quan

| Thành phần | Bằng chứng | Giới hạn đối với UC-08 |
| --- | --- | --- |
| Sửa bài AI và lưu bản trước khi sửa | [ArticleAPI.action](../../../backend/api/articles.py) nhánh `edit` thêm vào `versions`, cập nhật nội dung, vô hiệu verification/approval rồi kiểm lại. | Chỉ áp dụng cho bài chưa đăng; điều kiện `status == published` chặn sửa. Đây là chỉnh sửa trực tiếp, chưa phải diff do agent đề xuất và chờ duyệt. |
| Truy hồi lại nguồn | Nhánh `recheck` trong [articles.py](../../../backend/api/articles.py) truy hồi nguồn web đã lưu; [retrieval.py](../../../backend/agent/retrieval.py) có BM25. | Không phát hiện dữ kiện lỗi thời hoặc link hỏng; chưa chọn keep/patch/rewrite và chưa so sánh nguồn cũ-mới. |
| Vô hiệu duyệt khi dữ liệu đổi | [content.py](../../../backend/agent/content.py) có content/evidence hash và version; [workspace.py](../../../backend/api/workspace.py) vô hiệu báo cáo khi brand đổi. | Giữ tính nhất quán của báo cáo, nhưng không phân tích bài lệch brand voice hay sinh đề xuất cập nhật. |
| Lưu state bền vững | [Store SQLite](../../../backend/storage/workspace.py) lưu articles/sources/metadata. | Có lưu danh sách `versions` nằm trong dữ liệu bài; chưa có API/UI restore một phiên bản hoặc workflow interrupt/resume để áp diff. |

Không thấy endpoint/workflow nhập bài WordPress đã đăng, kiểm tuổi số liệu, kiểm link, tính tỷ lệ đoạn đổi, duyệt diff hoặc cập nhật bài WordPress. [Kết nối WordPress](../../../backend/integrations/wordpress/connection.py) hiện chỉ OAuth và đọc site.

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu gốc | Trạng thái | Bằng chứng hiện tại và phần còn thiếu |
| --- | --- | --- | --- |
| 1 | Phát hiện ≥80% điểm lỗi thời cài sẵn trong 5 bài cũ. | **Chưa có** | Chưa có bộ 5 bài cũ/đáp án trong [evals](../../../evals/) và chưa có detector lỗi thời. Không có phép đo để xác nhận ngưỡng 80%. |
| 2 | Bài còn tốt chọn `keep`, không sửa vô cớ. | **Chưa có** | Chưa có quyết định ba nhánh hoặc kiểm thử bài tốt giữ nguyên. |
| 3 | `patch` thay đổi ≤30% số đoạn; vượt phải chuyển `rewrite` và giải thích. | **Chưa có** | Chưa có diff theo đoạn, bộ đếm tỷ lệ hoặc luật chuyển nhánh. |
| 4 | 100% thay đổi có lý do; thay đổi số liệu có nguồn hợp lệ. | **Chưa có** | Có kiểm chứng nội dung sau sửa, nhưng chưa có bản ghi thay đổi gắn lý do và evidence cho từng diff. Hai loại bằng chứng này cần được lưu riêng. |
| 5 | Chưa duyệt thì chưa áp; duyệt xong resume đúng điểm; phiên bản cũ khôi phục được. | **Chưa có cho UC-08** | `edit` hiện thay nội dung ngay rồi kiểm lại, và không nhận bài `published`. Mảng `versions` là nền tảng lưu lịch sử; chưa có đề xuất diff chờ duyệt, apply sau duyệt hay restore. |

**Kết quả:** chưa có tiêu chí nào trong 5 tiêu chí được đáp ứng trọn cho workflow làm mới bài đã đăng. Các thành phần lưu phiên bản, kiểm lại và hash có thể tái sử dụng, nhưng không chứng minh UC-08 đã được triển khai.

## 4. Eval case tối thiểu trong đề

| Case theo đề | Bằng chứng hiện có | Cần bổ sung |
| --- | --- | --- |
| Bài có số liệu cũ | Chưa thấy case UC-08. | Bài có mốc dữ liệu và đáp án vị trí lỗi thời; kiểm phát hiện và nguồn thay thế. |
| Bài có link hỏng | Chưa có link checker/bộ bài lỗi link. | Case link hỏng và phản ứng đề xuất patch có lý do. |
| Bài còn tốt, phải `keep` | Chưa có. | So trước-sau bằng hash để chứng minh không sửa vô cớ. |
| Bài lệch brand voice mới | Có test brand đổi làm mất hiệu lực báo cáo ở [test_backend.py](../../../backend/tests/core/test_backend.py), chưa phải case refresh. | Thay brand voice, xác định đúng đoạn lệch và chỉ đề xuất chỉnh có căn cứ. |
| Nguồn mới mâu thuẫn nguồn cũ | Fact-check có nền tảng verdict, chưa có case cập nhật bài. | Lưu cả hai nguồn, giải thích xung đột và chờ người duyệt diff. |

[test_backend.py](../../../backend/tests/core/test_backend.py) kiểm lưu bản trước edit và report bị vô hiệu; đây là kiểm tra cấu phần, không phải bộ 5 bài cũ đạt ≥80%. [eval.py](../../../backend/tools/evaluations/offline.py) chỉ là eval nhỏ offline trên fixture, không đo UC-08.

## 5. U1/U2/U3 và phần cần làm

- **U1 - Chức năng:** chưa có luồng refresh bài đã đăng; chỉnh sửa bài chưa đăng không thay thế được.
- **U2 - Harness:** có retrieval, kiểm chứng, version/hash và SQLite; còn thiếu detector, branch policy, diff có evidence, điểm chờ duyệt và restore.
- **U3 - Kiểm chứng:** chưa có bộ 5 bài lỗi thời, phép đo ≥80% và trace qua các nhánh/duyệt/resume.

Thứ tự triển khai hợp lý: chuẩn bị 5 bài cũ cùng đáp án riêng; xây phân tích lỗi thời và ba nhánh; tạo diff theo đoạn có lý do/nguồn; thêm pending proposal chỉ apply sau duyệt; hỗ trợ restore bản cũ; kiểm bài tốt giữ nguyên, patch ≤30%, rewrite qua fact-check và resume đúng điểm.

Báo cáo này dựa vào PDF/mã/dữ liệu; các kiểm thử cấu phần không thay thế eval UC-08. Kết quả baseline offline chung của lượt rà soát xem [mục lục mục 3](../03-DanhSachUseCase.md); không gọi provider để chấm UC này.
