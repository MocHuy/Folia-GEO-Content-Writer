# Domain 1: Thương hiệu và AI Visibility

**Phụ trách:** Đặng Bá Đông (`donguit2006`). UC-01 cập nhật 12/12/2026; phần còn lại cập nhật 02/12/2026 sau khi PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60) được merge vào `main` (`6d837ed`).

| UC | Chức năng hiện có | Kiểm chứng và giới hạn |
| --- | --- | --- |
| UC-01 | Phân tích brief có provenance, lưu hồ sơ, sinh câu hỏi B03 và lọc trùng B04 trong tòa soạn. | Ngày 12/12/2026, 3 lượt trên cùng bản code: bộ 5 kịch bản đạt 15/15 ca, bộ nhiều ngành và nhiều chủ đề đạt 11/12. Chưa chấm tay chất lượng câu; 40 câu ý định đạt 39/40, nhãn đã kiểm chéo. |
| UC-07 | LLM và retrieval trên hai kho Trước/Sau cố định; 5 chỉ số, batch, cache, ledger và tiếp tục. | Bộ 50 câu mẫu chấm ngày 12/12/2026: 50/50 nhắc, 50/50 trích dẫn, 45/50 sắc thái. Cùng ngày đo 30 câu trên mini-web (73 trang thật, 10 trang bẫy), 180/180 tác vụ: lượt nhắc 0,19 lên 0,77; sáu tình huống đạt 6/6. Nhãn 50 câu đã kiểm chéo. |

[Tóm tắt UC01](tom-tat-uc01.md) · [Báo cáo UC01](bao-cao-uc-01.md) · [Kiến trúc và chế độ lỗi UC01](kien-truc-uc01.md) · [Bảng hồi quy UC01](hoi-quy-uc01.md) · [Phiếu chấm tay UC01](cham-tay-uc01-20261212.md) · [Báo cáo UC07](bao-cao-uc-07.md) · [Kiến trúc và chế độ lỗi UC07](kien-truc-uc07.md) · [Bàn giao kỹ thuật](n61-handoff.md) · [Báo cáo cá nhân](../../members/donguit2006/README.md) · [Hướng dẫn eval](../../../evals/brand/README.md).

## Bản đồ mã nguồn

| Nhóm | Nơi xử lý | Trách nhiệm |
| --- | --- | --- |
| Hồ sơ | `backend/domains/brand/brand_brief.py`, `brief_analysis.py`, `brand_service.py`, `workspace_profile.py` | Trích dữ kiện, xác thực nguồn, thông tin thiếu và chiếu hồ sơ. API phân tích dùng luồng hai bước. |
| Lưu và HTTP | `backend/api/brand_profiles.py`, `backend/api/routers/brand.py` | Quyền, phiên bản, transaction và dùng hồ sơ đúng tòa soạn. Không tự kích hoạt hồ sơ chỉ vì phân tích thành công. |
| Câu hỏi | `backend/domains/brand/prompt_generation.py`, `prompt_intent.py`, `prompt_diversity.py` | Lập kế hoạch, sinh, kiểm ý định, kiểm luật và sửa có giới hạn. |
| Lọc trùng | `semantic_dedup.py`, `prompt_refill.py`, `prompt_review.py`, `prompt_pair_review.py`, `prompt_conflict_repair.py` trong cùng domain; `backend/api/prompt_dedup.py` | Embedding/cosine, rà cặp, sinh bù, xử lý câu bổ sung và lưu phiên bản. |
| UC07 | `backend/domains/brand/visibility.py`, `visibility_analysis.py`, `visibility_report.py`; `backend/api/visibility_jobs.py`, `visibility_reports.py`, `routers/visibility.py`; `backend/assets/skills/visibility-report/` | Engine, agent phân tích, agent báo cáo, thống kê, trạng thái tác vụ, ngân sách và API. |
| Eval | `backend/domains/brand/evaluation/acceptance.py`, `brand_acceptance_trial.py`, `brand_scenario_trial.py`, `brand_scenario_details.py` | Chấm đối chiếu và đọc trace. Nhãn trong `evals/brand/` không được đưa vào agent/retriever. |
| Giao diện | `src/pages/BrandWorkflow.tsx`, `src/features/brand-brief/`, `src/features/prompt-generation/`, `src/features/visibility/`, `src/features/admin/` | Hồ sơ, câu hỏi, lọc trùng, đo và đọc/chạy eval. |

Các module cũ như `backend/domains/brand/brand_brief.py`, `brief_analysis.py`, `prompt_generation.py`, `semantic_dedup.py`, `prompt_refill.py`, `prompt_review.py` giữ facade tương thích, không giữ bản sao thuật toán. `backend/api/brand_profiles.py` vẫn là adapter HTTP/lưu trữ. Phép đếm từ khóa cũ tại `backend/api/measurements.py` được giữ, không dùng thay phép đo UC07 mới.

## Những điều cần giữ khi bàn giao

- Tập B04 hoàn tất phải có mọi cặp cosine dưới 0,90 và qua kiểm luật B03. Không khôi phục ngoại lệ giữ cặp vượt ngưỡng.
- **Tạo bộ câu hỏi** nối sang B04 tự động; dữ liệu đang đề xuất và tập cuối phải phân biệt. Lỗi kỹ thuật có thể tiếp tục khi phù hợp, cặp cần người rà không tự được đổi thành đã xác nhận.
- Phép đo UC07 dùng snapshot nguồn/bài và cấu hình được cố định. Mini-web đọc từ `data/mini-web-seed/`; không gọi nguồn tự biên soạn là mini-web.
- Bộ 40/50 nhãn do AI hỗ trợ soạn, thành viên nhóm đã kiểm chéo ngày 12/12/2026. “Đạt ngưỡng chỉ số” khác “đủ điều kiện nghiệm thu UC”.
- Eval admin không có checkbox và không đặt trần tổng token. Job đo UC07 vẫn yêu cầu xác nhận và có ngân sách. Hai luồng này không thay thế nhau.
- Dữ liệu chạy thật, DB, history, ledger và trace thuộc `.local/` được Git bỏ qua; không xóa chúng như cache kiểm thử hoặc đưa lên Git mặc định.

## Kiểm tra và dữ liệu tạm

`npm test`, `npm run build`, `npm run eval` kiểm kỹ thuật; eval offline không gọi model. `npm run test:e2e:brand` chạy bộ giao diện tự chứa, không cần backend; `npm run test:e2e` chạy bộ trình duyệt toàn ứng dụng bằng fixture. Có thể đặt `E2E_BROWSER_CHANNEL=chrome` khi máy có Chrome phù hợp.

Ảnh/bundle của bộ giao diện nằm trong `.local/test-artifacts/brand-panels/`. `npm test` tạo thư mục pytest riêng dưới `.local/test-artifacts/`, dọn sau khi thành công và giữ lại khi lỗi. [Script nhập minh chứng](../../../scripts/import-brand-evidence.ps1) chỉ nhập gói đã có; xem [giới hạn của script](../../../evals/brand/README.md#docker-và-bàn-giao-minh-chứng).
