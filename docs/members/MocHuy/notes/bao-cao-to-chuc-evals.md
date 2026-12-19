# Tổ chức thư mục evals

Thêm năm thư mục theo [phân công N6](../../../README.md#phân-công-n6). Mỗi thư mục ghi phạm vi UC để thành viên biết nơi đặt bộ đề mới. Khi một domain có nhiều bộ, có thể đặt theo mã UC, ví dụ `evals/editorial/uc-05/cases.json`. Đáp án mẫu chỉ dùng cho bộ chấm. Kết quả lần chạy nằm trong `.local/`.

## Đối chiếu bộ đề cũ

| File hoặc thư mục | Nơi đang dùng | Đề xuất |
| --- | --- | --- |
| [`gold.json`](../../../../evals/gold.json) | `npm run eval` đọc ca tìm nguồn, kiểm chứng và an toàn chung. | Giữ ở cấp `evals/` vì dùng chung. Nếu tách sau, giữ đủ ba nhóm ca và đối chiếu lại báo cáo. |
| [`n4.json`](../../../../evals/n4.json) | `npm run eval` kiểm luật bản thảo, kết quả hiện ở UC-03. | Có thể chuyển vào `authoring/` sau khi cập nhật bộ chạy. Giữ bộ này khi bổ sung bộ 10 bài UC-05. |
| [`retrieval_20_questions.json`](../../../../evals/retrieval_20_questions.json) | Test retrieval và script benchmark. | Có thể chuyển vào `knowledge/` sau khi cập nhật cả test và benchmark. |
| [`gold_factcheck_40.json`](../../../../evals/gold_factcheck_40.json) | Test kiểm chứng. | Có thể chuyển vào `knowledge/` sau khi cập nhật test. |
| [`b04-embedding-pairs.json`](../../../../evals/b04-embedding-pairs.json) và [`b04-semantic-review.json`](../../../../evals/b04-semantic-review.json) | Test embedding, test lọc trùng và ví dụ lệnh chạy thử B04. | Có thể chuyển vào `brand/` sau khi cập nhật test và hướng dẫn chạy. |
| [`brief-analysis/`](../../../../evals/brief-analysis/README.md) | Bộ chạy `backend.tools.evaluations.eval_briefs` có đường dẫn cố định tới `cases.json`. | Có thể chuyển cả thư mục vào `brand/` sau khi cập nhật bộ chạy và hướng dẫn. |

**Bàn giao N6.6** giữ toàn bộ file cũ trong đợt này. Khi có nơi thay thế, ghi đường dẫn cũ → mới, nơi gọi đã cập nhật và kết quả kiểm thử trước khi đề xuất bỏ đường dẫn cũ.
