# N6.1: Bàn giao Brand và Visibility

**Rà soát 02/12/2026**, theo code tích hợp `6d837ed`. Giữ đường import facade cho caller cũ; implementation nghiệp vụ nằm trong domain, còn quyền/HTTP/repository ở adapter.

| Nghiệp vụ | Implementation | Adapter/giao diện và tương thích |
| --- | --- | --- |
| Phân tích brief | `backend/domains/brand/brand_brief.py`, `brief_analysis.py` | API hồ sơ gọi phân tích hai bước, có provenance, thông tin thiếu và sửa hữu hạn. Facade một bước/hai bước cũ vẫn giữ. |
| Hồ sơ tòa soạn | `brand_service.py`, `workspace_profile.py` trong domain | `backend/api/brand_profiles.py` giữ quyền, phiên bản, transaction và kích hoạt; giao diện dùng lại hồ sơ đã lưu. |
| Website | `website_enrichment.py`, `backend/domains/knowledge/research.py`, `research_fetch.py` | Đọc trang phù hợp, giới hạn phạm vi, hiển thị nguồn để người dùng chọn trước khi lưu. |
| Sinh câu hỏi | `prompt_generation.py`, `prompt_intent.py`, `prompt_diversity.py` | API dùng đúng phiên bản hồ sơ; kiểm 30 câu, 4 intent và quy tắc nhắc thương hiệu. |
| Lọc/bổ sung | `semantic_dedup.py`, `prompt_refill.py`, `prompt_review.py`, `prompt_pair_review.py`, `prompt_conflict_repair.py` | `backend/api/prompt_dedup.py` giữ HTTP, quyền và snapshot. Tập hoàn tất không có cặp cosine từ 0,9 trở lên. |
| Đo UC07 | `backend/domains/brand/visibility.py` | `backend/api/visibility_jobs.py`, `backend/api/routers/visibility.py`; job theo tòa soạn, cố định nguồn, task/cache/ledger/resume. |
| Eval | `backend/domains/brand/evaluation/acceptance.py`, `brand_acceptance_trial.py`, `brand_scenario_trial.py`, `brand_scenario_details.py` | `src/features/admin/`; gold nằm riêng trong `evals/brand/`, không gửi cho agent. |
| Luồng UI | `src/pages/BrandWorkflow.tsx`, `src/features/brand-brief/`, `src/features/prompt-generation/`, `src/features/visibility/` | Hồ sơ → tạo câu hỏi → tự lọc trùng → đo. `src/pages/Brand.tsx` là trang hồ sơ/cài đặt, không phải nơi duy nhất của luồng B02. |
| Phép thử từ khóa cũ | `backend/api/measurements.py` | Giữ lịch sử/tương thích, không thay phép đo câu trả lời AI của UC07 mới. |

## Kiểm tra không gọi provider

Trong môi trường Python/Node đã cài dependency:

```powershell
npm test
npm run build
npm run eval
```

`npm run test:e2e:brand` dùng fixture giao diện tự chứa, không cần backend. `npm run test:e2e` chạy fixture backend và giao diện toàn ứng dụng. Các lệnh này không đọc `.env` để tạo client thật. Trên Windows có thể đặt `$env:E2E_BROWSER_CHANNEL = "chrome"` nếu dùng Chrome đã cài.

Mốc `4eaf148`: backend 1.334 đạt/1 bỏ qua, build/eval offline đạt; assertions trình duyệt 37 đạt/1 bỏ qua. Runner Windows còn vướng bước đóng tiến trình sau khi các ca xong; không ghi rằng lệnh Windows đã exit 0. GitHub của PR #60 báo hai check đạt theo ảnh người dùng cung cấp.

## Dữ liệu và vận hành

- Runtime/DB/trace/lịch sử thuộc `.local/`, secrets thuộc `.env`, đều không đưa vào commit mặc định. Cache kiểm thử khác với minh chứng đã trả phí.
- Docker named volume `/app/.local` khác thư mục `.local` trên máy. Chỉ copy gói dữ liệu cần bàn giao, không copy toàn bộ `.local` hoặc môi trường chứa secret.
- [Script nhập trial ban đầu](../../../scripts/import-brand-evidence.ps1) chỉ hỗ trợ các artifact nằm trong trial được chỉ định; không phải công cụ nhập mọi campaign admin. [Hướng dẫn chi tiết](../../../evals/brand/README.md#docker-và-bàn-giao-minh-chứng).
- Eval admin dùng **Bắt đầu chấm**, không checkbox, không trần tổng token; UC01 chạy 40 câu và 5 tình huống, UC07 chấm 50 câu mẫu. Phép đo trong tòa soạn có xác nhận/ngân sách riêng.
- Mini-web UC02 và bộ nhãn kiểm chéo vẫn là việc cần bàn giao; không tự biến nguồn kiểm soát/fixture thành nghiệm thu chính thức.

Đọc [UC01](bao-cao-uc-01.md), [UC07](bao-cao-uc-07.md) để biết kết quả theo từng lượt và phần chưa đạt.
