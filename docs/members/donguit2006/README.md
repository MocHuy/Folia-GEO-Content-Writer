# Đặng Bá Đông: phần việc và báo cáo

**GitHub:** `donguit2006`. **Phụ trách chính:** Domain 1, UC-01 và UC-07. Cập nhật kết quả ngày 12/12/2026; lần rà code trước qua PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60), commit `6d837ed`.

## Báo cáo để đọc và trình bày

- [UC01: chức năng, lượt 40 câu và năm tình huống](../../domains/01-brand-and-visibility/bao-cao-uc-01.md).
- [UC07: phép đo, công thức và giới hạn minh chứng](../../domains/01-brand-and-visibility/bao-cao-uc-07.md).
- [Tóm tắt N6.1](n61-report.md), [bàn giao kỹ thuật](../../domains/01-brand-and-visibility/n61-handoff.md), [cách chạy/đọc eval](../../../evals/brand/README.md).

## Phần đã triển khai

| Phần việc | Nội dung | Mã chính |
| --- | --- | --- |
| Hồ sơ B02 | Nhập brief, phân tích hai bước, provenance, làm rõ thông tin thiếu, bổ sung website có chọn lọc và lưu phiên bản. | `backend/domains/brand/`, `backend/api/brand_profiles.py`, `src/features/brand-brief/` |
| Câu hỏi B03/B04 | Lập kế hoạch 30 câu, kiểm 4 intent và tỷ lệ nhắc tên, lọc cosine, sinh bù/rà cặp, lưu tập hoàn tất. | `prompt_generation.py`, `semantic_dedup.py`, `backend/api/prompt_dedup.py`, `src/features/prompt-generation/` |
| Đo UC07 | LLM và retrieval trên hai kho, 3 lượt/câu/kho, 5 chỉ số, nguồn cố định, cache, ledger và tiếp tục. | `backend/domains/brand/visibility.py`, `backend/api/visibility_jobs.py`, `src/features/visibility/` |
| Eval | Bộ 40 câu intent, 50 câu trả lời mẫu, runner tình huống và giao diện đối chiếu/trace. | `evals/brand/`, `backend/domains/brand/evaluation/acceptance.py và runner.py`, `backend/domains/brand/evaluation/scenarios.py và scenario_details.py`, `src/features/admin/` |

Trang chủ sau đăng nhập, hồ sơ và UI shell là khu vực có tham gia trước đây. Các file dùng chung hiện còn chứa thay đổi của thành viên khác; không coi toàn bộ code tại đó là đóng góp riêng. Mốc tích hợp cuối cùng đã giữ sidebar/onboarding và giao diện biên tập mới của nhóm.

## Kết quả có thể báo cáo

- 40 câu ý định, 12/12/2026: **39/40**, nhãn còn chờ kiểm chéo.
- UC01, 12/12/2026, mỗi ca 3 lượt: **15/15** ca của 5 tình huống theo đề và **11/12** ca nhiều chủ đề. Đo trước các chỗ sửa cuối ngày; mẫu nhỏ nên không phải cam kết lượt nào cũng đạt.
- Checkpoint UC07 được đối chiếu: **50/50 lượt nhắc**, **50/50 trích dẫn**, **49/50 sắc thái** trên 50 câu biên soạn. Chưa phải kết quả đo mini-web.
- UC07 có **6/6 tình huống trên nguồn kiểm soát**. Đã nhận mini-web từ UC02 (73 trang thật, 10 trang bẫy) và nối vào phép đo; chưa đo bằng model thật trên đó, còn cần kiểm chéo nhãn.
- Mốc tích hợp `4eaf148`: toàn repo 1.334 test backend đạt, 1 bỏ qua; build và eval offline đạt. Con số toàn repo không phải số test do cá nhân viết, không phải điểm chất lượng model.

## Chuẩn bị bảo vệ

Giải thích được: provenance khác với tính đầy đủ của trích xuất; nhãn intent khai báo khác với mục đích thật của câu; cosine dưới ngưỡng khác với hai câu chắc chắn khác nhu cầu trả lời; eval bộ phân tích khác với phép đo Trước/Sau. Khi trình bày điểm, nêu dataset/lượt chạy, nhãn đã được duyệt hay chưa, nguồn thật hay mô phỏng và phần chưa nghiệm thu.
