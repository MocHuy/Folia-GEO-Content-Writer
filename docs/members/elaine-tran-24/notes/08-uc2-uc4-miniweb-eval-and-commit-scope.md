# 08. Khôi phục eval UC2/UC4 và phạm vi đưa lên main

Ngày 13/12/2026. File này ghi phần khôi phục eval UC2/UC4 và giao diện eval.

## Công việc đã chỉnh

- Khôi phục eval 2 và eval 4.
- Lấy bộ câu hỏi và nguồn từ Miniweb.
- Chỉnh lại giao diện eval để chạy, xem kết quả và xem lại bài kiểm tra.
- Giữ phần đáp án của eval trong evaluator, không đưa vào luồng viết bài thật.

## Phạm vi commit

Mỗi commit kèm một file doc. Các file test mới, E2E và các file test không liên quan giữ ngoài commit.

Các JSON trong `evals/knowledge/miniweb/` liệt kê bên dưới là dữ liệu phụ thuộc của tính năng admin eval, cần commit để tránh lỗi thiếu dataset khi chạy ở máy khác. Chúng không phải file test runner. `data/mini-web-seed/snapshots/manifest.json` đã tracked và không sửa nên không cần add lại. `previous-suite-audit.json` và `UC2-CURATED.md` là báo cáo/tài liệu, không cần cho loader nên để ngoài.

`deploy/docker/Dockerfile.backend` chỉ đổi gói Torch CPU sang CUDA 12.6 và assertion CUDA. `docker-compose.yml` đổi EMBEDDING_DEVICE từ cpu sang cuda và yêu cầu một GPU NVIDIA. Cả hai giữ ở máy, không add vào commit: cấu hình main tiếp tục dùng CPU, không buộc thành viên phải có GPU.

Không xóa file. Không commit `.env`, `.local/`, báo cáo chạy hoặc secrets. Các commit chuẩn bị trên main cục bộ, chưa push remote.

## Ghi chú file không đưa vào commit

`deploy/docker/Dockerfile.backend` và `docker-compose.yml` không đưa vào commit vì chỉ đổi Torch CPU sang CUDA/GPU. Các báo cáo Markdown khác, test mới và E2E cũng giữ ngoài commit.

## Danh sách file của commit

| Trạng thái | File | Mục đích |
|---|---|---|
| Sửa | `backend/api/routers/admin.py` | Thêm endpoint trạng thái và khởi chạy eval UC2/UC4. |
| Sửa | `backend/app.py` | Khởi tạo các service/job đánh giá cho ứng dụng. |
| Sửa | `backend/paths.py` | Khai báo đường dẫn dataset Miniweb chỉ cho evaluator. |
| Thêm | `backend/domains/knowledge/eval_corpus.py` | Adapter đọc corpus UC2/UC4 từ Miniweb. |
| Thêm | `backend/domains/knowledge/eval_metrics.py` | Thêm metrics truy xuất, trả lời và kiểm hợp đồng nhiệm vụ. |
| Thêm | `backend/domains/knowledge/evaluation.py` | Thêm đánh giá knowledge offline/hybrid và policy fingerprint. |
| Thêm | `backend/domains/knowledge/evaluation_job.py` | Job đánh giá knowledge, giới hạn đồng thời và lưu report. |
| Thêm | `backend/domains/knowledge/factcheck_eval_dataset.py` | Đọc case/gold UC4 và tạo article input đã chiếu. |
| Thêm | `backend/domains/knowledge/factcheck_eval_metrics.py` | Tính metrics extraction, verdict và sửa claim ngoài runtime. |
| Thêm | `backend/domains/knowledge/factcheck_eval_workflow.py` | Replay workflow và các trạng thái vòng kiểm/sửa. |
| Thêm | `backend/domains/knowledge/factcheck_evaluation.py` | Điều phối track UC4, lịch sử và chế độ đọc bài. |
| Thêm | `backend/domains/knowledge/miniweb_eval_dataset.py` | Kiểm hash, offset, snapshot và tách projection runtime khỏi gold. |
| Thêm | `backend/domains/knowledge/model_evaluation.py` | Điều phối track UC2 fixture/model, so sánh và lịch sử. |
| Thêm | `backend/domains/knowledge/snapshot_eval_dataset.py` | Adapter dataset snapshot dùng chung cho evaluator. |
| Thêm | `backend/domains/knowledge/uc2_scenarios.py` | Kịch bản evaluator thiếu nguồn, injection, redirect và timeout. |
| Thêm | `evals/knowledge/miniweb/manifest-lock.json` | Khóa đường dẫn và hash snapshot/spec của bộ đánh giá. |
| Thêm | `evals/knowledge/miniweb/questions.public.json` | Projection câu hỏi công khai, không kèm đáp án. |
| Thêm | `evals/knowledge/miniweb/specs.json` | Định nghĩa nhãn và hợp đồng chấm bộ Miniweb. |
| Thêm | `evals/knowledge/miniweb/uc02.json` | Câu hỏi và gold truy xuất/trả lời chỉ cho evaluator UC2. |
| Thêm | `evals/knowledge/miniweb/uc04.json` | Case, reference evidence và gold chỉ cho evaluator UC4. |
| Sửa | `src/App.tsx` | Định tuyến chế độ đọc bài eval UC4 trong khu admin. |
| Sửa | `src/features/admin/AdminReports.tsx` | Nối báo cáo UC2/UC4 với trang đánh giá. |
| Sửa | `src/features/admin/AdminWorkspace.tsx` | Nối trang eval và route đọc bài UC4. |
| Thêm | `src/features/admin/FactCheckEvaluation.tsx` | Thêm giao diện chạy/xem eval UC4 và đọc bài. |
| Thêm | `src/features/admin/KnowledgeModelEvaluation.tsx` | Thêm giao diện chạy/xem và so sánh eval UC2. |
| Thêm | `src/features/admin/useFactCheckPlayback.ts` | Phát lại kết quả đã lưu, không tạo lượt gọi model mới. |
| Sửa | `src/features/admin/admin.css` | Định kiểu bảng, chi tiết và trang đọc eval. |
| Thêm | `docs/members/elaine-tran-24/08-uc2-uc4-miniweb-eval-and-commit-scope.md` | Ghi công việc, file thêm/sửa/xóa, mục đích và phạm vi của chính commit này. |

File xóa: không có.

## Kiểm tra

Lint UI, build và eval offline đã chạy đạt. Eval offline dùng dữ liệu mẫu, không phải điểm chất lượng mô hình.
