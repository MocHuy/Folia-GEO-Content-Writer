# Domain 1: Thương hiệu và AI Visibility

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

| UC | Chức năng hiện có | Kiểm chứng và giới hạn |
| --- | --- | --- |
| UC-01 | Phân tích brief có provenance, lưu hồ sơ, sinh câu hỏi B03 và lọc trùng B04 trong tòa soạn. | Bộ 5 kịch bản: 15/15 (12/12/2026), 9/10 (18/12/2026), 9/10 rồi 5/5 ở bản cuối (22/12/2026). Bộ nhiều ngành: 11/12 và 6/8, chưa đo lại từ 18/12. 40 câu ý định: 40/40 (22/12/2026). Chưa chấm tay chất lượng câu hỏi. |
| UC-07 | LLM và retrieval trên hai kho Trước/Sau cố định; 5 chỉ số, batch, cache, ledger và tiếp tục. | Đo 30 câu trên mini-web: lượt nhắc 0,19 lên 0,77 (12/12/2026), 0,07 lên 1,14 (22/12/2026). Bộ 50 câu có nhãn: nhắc 50/50, trích dẫn 50/50, sắc thái 46/50. Sáu tình huống 6/6, chạy lại ngày 22/12/2026 vẫn 6/6. |

[Tóm tắt UC01](tom-tat-uc01.md) · [Báo cáo UC01](bao-cao-uc-01.md) · [Kiến trúc và chế độ lỗi UC01](kien-truc-uc01.md) · [Bảng hồi quy UC01](hoi-quy-uc01.md) · [Phiếu chấm tay UC01](cham-tay-uc01-20261212.md) · [Báo cáo UC07](bao-cao-uc-07.md) · [Kiến trúc và chế độ lỗi UC07](kien-truc-uc07.md) · [Bàn giao kỹ thuật](n61-handoff.md) · [Báo cáo cá nhân](../../members/donguit2006/README.md) · [Hướng dẫn eval](../../../evals/brand/README.md).

## Bản đồ mã nguồn

| Nhóm | Nơi xử lý | Trách nhiệm |
| --- | --- | --- |
| Hồ sơ | `backend/domains/brand/brand_brief.py`, `brief_analysis.py`, `brand_service.py`, `workspace_profile.py` | Trích dữ kiện, xác thực nguồn, thông tin thiếu và chiếu hồ sơ. API phân tích dùng luồng hai bước. |
| Lưu và HTTP | `backend/api/brand_profiles.py`, `backend/api/routers/brand.py` | Quyền, phiên bản, transaction và dùng hồ sơ đúng tòa soạn. Không tự kích hoạt hồ sơ chỉ vì phân tích thành công. |
| Câu hỏi | `backend/domains/brand/prompt_generation.py`, `prompt_intent.py`, `prompt_diversity.py` | Lập kế hoạch, sinh, kiểm ý định, kiểm luật và sửa có giới hạn. |
| Lọc trùng | `semantic_dedup.py`, `prompt_refill.py`, `prompt_review.py`, `prompt_pair_review.py`, `prompt_conflict_repair.py` trong cùng domain; `backend/api/prompt_dedup.py` | Embedding/cosine, rà cặp, sinh bù, xử lý câu bổ sung và lưu phiên bản. |
| UC07 | `backend/domains/brand/visibility.py`, `visibility_analysis.py`, `visibility_report.py`; `backend/api/visibility_jobs.py`, `visibility_reports.py`, `routers/visibility.py`; `backend/assets/skills/visibility-report/` | Engine, agent phân tích, agent báo cáo, thống kê, trạng thái tác vụ, ngân sách và API. |
| Eval | `acceptance.py`, `runner.py`, `scenarios.py`, `scenario_details.py` trong `backend/domains/brand/evaluation/` | Chấm đối chiếu và đọc trace. Nhãn trong `evals/brand/` không được đưa vào agent/retriever. |
| Giao diện | `src/pages/BrandWorkflow.tsx`, `src/features/brand-brief/`, `src/features/prompt-generation/`, `src/features/visibility/`, `src/features/admin/` | Hồ sơ, câu hỏi, lọc trùng, đo và đọc/chạy eval. |

Thuật toán của UC01 và UC07 chỉ nằm trong `backend/domains/brand/`; các facade cũ ở gốc `backend/` đã xóa. `backend/api/brand_profiles.py` vẫn là adapter HTTP/lưu trữ. Phép đếm từ khóa cũ (`POST /api/visibility`) đã xóa vì giao diện không còn dùng.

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

## Đối chiếu mức Giỏi (22/12/2026)

Mỗi tiêu chí U1, U2, U3 là 0,5 điểm. Mảng kiến thức chính: UC-01 là K1, UC-07 là K2, K4, K7. Cột "Yêu cầu" trích rubric khi có nguyên văn, còn lại là tóm tắt. "Bắt buộc" là đề và rubric yêu cầu; "Thêm" là phần làm vượt yêu cầu.

### UC-01

| Tiêu chí | Yêu cầu | Cơ chế và code | Bằng chứng | Kết quả | Còn hạn chế |
| --- | --- | --- | --- | --- | --- |
| U1 (bắt buộc) | Chức năng chạy đúng đề: brief thành hồ sơ, sinh 30 câu, 4 ý định, kiểm trùng | `brief_analysis.py`, `prompt_generation.py`, `semantic_dedup.py`; cổng B04 trước UC-07 ở `visibility_jobs.passed_input` | `hoi-quy-uc01.md` mục 1, 2 | Model thật: 5 kịch bản 9/10 qua hai lượt ngày 22/12, 5/5 ở bản cuối; nhiều ngành 6/8 ngày 18/12 | Chấm tay chất lượng 30 câu chưa làm lại trên code cuối |
| U2, K1 (bắt buộc) | Harness đúng kỹ thuật cho mảng chính | Lập kế hoạch rồi sinh, kiểm luật B03, sửa có giới hạn theo dòng lỗi, lọc trùng và rà cặp, kể cả cặp chỉ khác tên sản phẩm | `kien-truc-uc01.md` bảng chế độ lỗi | Trace từng lượt sinh và sửa ở trang nghiệm thu | Tên đối thủ gọi tắt chưa được nhận |
| U3 (bắt buộc) | "Đủ ≥ 5 eval case có case biên, có số liệu đúng/sai, có trace; phân tích được case thất bại; có so sánh regression" | `npm run eval` (`uc01Replay`, không gọi model), nghiệm thu bằng model | `hoi-quy-uc01.md` mục 1 đến 6 | Replay 6/6, 58/58 lời gọi khớp bản ghi ngày 22/12; 5 kịch bản 5/5 ở bản cuối | Bộ kịch bản do nhóm soạn |
| Tổng quan chất lượng (thêm) | | Bảng Thống kê: ý định, nhắc tên, độ phủ chủ đề và chân dung, số câu bị loại, cặp chờ xác nhận, sẵn sàng cho UC-07 | `PromptGenerationPanel.tsx` | Số đọc từ bộ câu đã lưu | Không có điểm tổng hợp, có ghi đây là kiểm tra tự động |

### UC-07

| Tiêu chí | Yêu cầu | Cơ chế và code | Bằng chứng | Kết quả | Còn hạn chế |
| --- | --- | --- | --- | --- | --- |
| U1 (bắt buộc) | Đo Trước/Sau, 5 chỉ số, báo cáo | `visibility.py`, `visibility_jobs.py`, `visibility_report.py` | Bộ 50 câu nhãn, `npm run eval` | 50/50 nhắc và trích dẫn; sắc thái agent 44 đến 47/50 | Kho nguồn là mini-web đóng băng, không phải dịch vụ AI thật |
| K2 (bắt buộc) | Skill và công cụ có hợp đồng rõ, trace chứng minh agent chọn đúng | Skill `visibility-report`, 11 công cụ chỉ đọc có schema, giới hạn 5 giây, thử lại 2 lần; Agent nêu lý do chọn ở mỗi lượt | `kien-truc-uc07.md` mục 3, [trace viết báo cáo](../../traces/uc07/README.md) | Agent tự chọn đúng skill ở mọi lần chạy thử; công cụ gọi lại việc đã làm giảm từ 16/118 xuống 0/86 | |
| K4 (bắt buộc) | "Lưu task state và progress log; resume được sau khi tắt chương trình. Có chiến lược compaction, giữ đủ mục tiêu, ràng buộc, trạng thái, rủi ro đang mở" | Lưu từng vòng, lease, nén ngữ cảnh năm phần có kiểm | `test_visibility_process_kill.py`, `test_visibility_recovery.py`, `test_visibility_provider_failures.py`, `eval_visibility_harness`, `eval_visibility_resume` | Tắt tiến trình thật khi trả lời và khi phân tích, chạy tiếp không gọi lại; ngắt ở cả 16 lời gọi của một lần đo nhỏ, chạy tiếp được 16/16, 0 lời gọi lặp; 8/8 lần nén với model thật không mất thông tin | Thời gian trong test là đồng hồ giả, không phải thời gian phục hồi thật |
| K7 (bắt buộc) | "Có definition of done cho UC, có bộ kiểm tra tự động ... Đánh giá được chất lượng, chi phí, độ trễ; regression trước và sau cải tiến có số liệu" | Bộ kiểm báo cáo, bộ kiểm agent phân tích, definition of done mục 5 | `kien-truc-uc07.md` mục 5, 6, 7, 9 | Bảng chi phí, độ trễ; bộ mở rộng trước và sau bản 4; báo cáo thật trước và sau khi nâng harness ngày 22/12: còn cảnh báo 2/8 xuống 0/8, token giảm 24%; 30 câu đo lại trên code hiện tại | Bộ mở rộng và 4 tình huống báo cáo không phải bộ kiểm mù |
| U2 (bắt buộc) | "Đạt mức Giỏi của mọi mảng K chính gắn với UC" | Như ba dòng trên | | | |
| U3 (bắt buộc) | Như U3 của UC-01 | Bộ 50 câu, bộ 15 ca mở rộng, replay, harness 8 ca, 16 điểm ngắt | `evals/brand/README.md` | Code 12/15, code cùng agent 13 đến 14/15 | x06 "Hiền Trà" vẫn sai |
| Đọc chỉ số cùng nhau (thêm) | Câu hỏi của giảng viên ở buổi 1 | `signals`, `tone_evidence`, mục `readings` có kiểm | `test_visibility_signals.py`; chạy thật trên `94d4e224` | Báo cáo sạch sau một lần sửa, 64.708 token | Nguyên nhân do agent viết, code chỉ kiểm bằng chứng và số |
| Sắc thái chưa đánh giá (thêm) | | `null` thay cho trung tính mặc định, bản phân tích 7 | `test_visibility_jobs.py` | 42 lượt nhắc đã lưu đổi nhãn, số hiển thị không đổi | |
