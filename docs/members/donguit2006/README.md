# Hồ sơ bàn giao: Đặng Bá Đông (`donguit2006`)

- **Phụ trách chính:** Domain 1 — Thương hiệu và AI Visibility (`UC-01`, `UC-07`)
- **Hạ tầng dùng chung:** Hệ thống giao diện nền, CSS dùng chung và bộ khung kiểm thử/đối chiếu đánh giá thương hiệu
- **Cập nhật đối chiếu:** 12/12/2026 (mốc PR [#60](https://github.com/se373agenticengineering/nhom-19/pull/60), commit `6d837ed` và mốc tích hợp `4eaf148`)

---

## 1. Báo cáo UC và kết quả kiểm thử

| Use case | Phạm vi đã triển khai | Kết quả kiểm thử (có phạm vi rõ ràng) | Báo cáo chuẩn |
| --- | --- | --- | --- |
| **UC-01** | Phân tích brief 2 bước có provenance (B02), lập kế hoạch sinh ≥ 30 câu hỏi theo 4 intent (B03), lọc trùng ngữ nghĩa cosine < 0,90 & rà cặp (B04) | Bộ 40 câu ý định đạt **39/40** (nhãn đã kiểm chéo); đợt 12/12/2026 mỗi ca 3 lượt: **15/15 ca** của 5 kịch bản theo đề và **11/12 ca** nhiều chủ đề | [Báo cáo UC-01](../../domains/01-brand-and-visibility/bao-cao-uc-01.md) |
| **UC-07** | Đo AI Visibility Trước/Sau bằng LLM + retrieval trên 2 kho cố định, 3 lượt/câu/kho, 5 chỉ số, cache, ngân sách, ledger và chạy tiếp | **50/50** lượt nhắc, **50/50** trích dẫn, **45/50** sắc thái trên bộ 50 câu mẫu; **6/6** tình huống kiểm soát; đo **30 câu (180/180 tác vụ)** trên mini-web thật (73 trang thật, 10 trang bẫy): tỷ lệ nhắc tăng từ **0,19 → 0,77** | [Báo cáo UC-07](../../domains/01-brand-and-visibility/bao-cao-uc-07.md) |

## 2. Đóng góp chính theo hạng mục

| Hạng mục | Mô tả phần việc | Mã nguồn chính |
| --- | --- | --- |
| **Hồ sơ thương hiệu (B02)** | Phân tích brief 2 bước, gắn nguồn gốc (provenance), hỏi làm rõ thông tin thiếu, bổ sung từ website và lưu phiên bản | [`backend/domains/brand/`](../../../backend/domains/brand/), [`backend/api/brand_profiles.py`](../../../backend/api/brand_profiles.py), [`src/features/brand-brief/`](../../../src/features/brand-brief/) |
| **Sinh & lọc trùng câu hỏi (B03/B04)** | Sinh 30+ câu theo 4 intent và tỷ lệ nhắc tên thương hiệu, lọc cosine, sinh bù, rà cặp và lưu bộ câu hỏi hoàn tất | [`backend/domains/brand/prompt_generation.py`](../../../backend/domains/brand/prompt_generation.py), [`semantic_dedup.py`](../../../backend/domains/brand/semantic_dedup.py), [`backend/api/prompt_dedup.py`](../../../backend/api/prompt_dedup.py), [`src/features/prompt-generation/`](../../../src/features/prompt-generation/) |
| **Đo AI Visibility (UC-07)** | Động cơ đo Trước/Sau, agent phân tích/báo cáo, 5 chỉ số, cache, ledger và chạy tiếp job bị dừng | [`backend/domains/brand/visibility.py`](../../../backend/domains/brand/visibility.py), [`backend/api/visibility_jobs.py`](../../../backend/api/visibility_jobs.py), [`src/features/visibility/`](../../../src/features/visibility/) |
| **Bộ đánh giá & minh chứng** | Bộ 40 câu intent, 50 câu trả lời mẫu, runner kịch bản, màn hình đọc trace và minh chứng mẫu trong `docs/traces/` | [`evals/brand/README.md`](../../../evals/brand/README.md), [`backend/domains/brand/evaluation/`](../../../backend/domains/brand/evaluation/), [`docs/traces/`](../../traces/README.md) |

> Ghi chú ranh giới: Trang chủ sau đăng nhập, hồ sơ và UI shell có nhiều thành viên cùng đóng góp ở các mốc tích hợp sau; không tính toàn bộ code ở các file dùng chung là phần việc riêng.

## 3. Mục lục tài liệu và ghi chú cá nhân

- **Tài liệu domain:** [Tổng quan Domain 1](../../domains/01-brand-and-visibility/README.md) · [Báo cáo UC-01](../../domains/01-brand-and-visibility/bao-cao-uc-01.md) · [Báo cáo UC-07](../../domains/01-brand-and-visibility/bao-cao-uc-07.md)
- **Phụ lục kỹ thuật & đánh giá trong Domain 1:** [Tóm tắt UC-01](../../domains/01-brand-and-visibility/tom-tat-uc01.md) · [Kiến trúc UC-01](../../domains/01-brand-and-visibility/kien-truc-uc01.md) · [Bảng hồi quy UC-01](../../domains/01-brand-and-visibility/hoi-quy-uc01.md) · [Chấm tay UC-01](../../domains/01-brand-and-visibility/cham-tay-uc01-20261212.md) · [Phiếu kiểm chéo 40 câu](../../domains/01-brand-and-visibility/phieu-kiem-cheo-40-cau.md) · [Kiến trúc UC-07](../../domains/01-brand-and-visibility/kien-truc-uc07.md) · [Bàn giao N6.1](../../domains/01-brand-and-visibility/n61-handoff.md)
- **Ghi chú cá nhân:** [Báo cáo tóm tắt N6.1](notes/n61-report.md)

## 4. Trọng tâm trình bày bảo vệ

- Phân biệt rõ: *provenance* khác với độ đầy đủ trích xuất; *nhãn intent khai báo* khác với mục đích thật của câu; *cosine dưới 0,90* không tự đồng nghĩa hai câu chắc chắn khác nhu cầu trả lời.
- Phân biệt rõ giữa eval bộ phân tích (50 câu mẫu) và phép đo Trước/Sau thực tế trên mini-web (30 câu, 180 tác vụ); khi báo điểm luôn nêu rõ bộ dữ liệu, trạng thái kiểm chéo nhãn và phạm vi kiểm soát.
