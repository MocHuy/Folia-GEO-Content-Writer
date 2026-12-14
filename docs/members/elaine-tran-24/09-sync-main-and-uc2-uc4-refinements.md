# 09. Đồng bộ main và hoàn thiện UC2/UC4

Ngày 13/12/2026. Ghi nhận các thay đổi local được giữ lại trong đợt đồng bộ này. Đây không phải danh sách tính năng mới do thao tác pull tạo ra.

## Các bước đồng bộ

1. Lưu toàn bộ thay đổi tracked và untracked bằng stash `codex-backup-before-origin-main-2026-12-13`, hash `1fb4cb735fcd46f63412317c4362afd914ba2238`. Giữ nguyên stash dự phòng sau khi áp lại.
2. Fetch `origin/main`, fast-forward main từ `b39bb3a` lên `f4b049f`. Remote bổ sung bảo mật tài khoản, xử lý brief và hồ sơ thương hiệu, giao diện mobile, nguồn bài viết và các kiểm tra liên quan. Các file đã có trong commit remote không cần add lại.
3. Áp lại stash lên main mới. `backend/tests/knowledge/test_source_management.py` và `src/features/articles/ArticleDetail.tsx` gộp tự động. Chỉ `src/features/admin/AdminReports.tsx` có xung đột nội dung.
4. Người dùng đồng ý giữ component kết quả UC-01/UC-07 mới từ origin, thêm kết quả UC-04 local và cho nút tải lại cập nhật cả hai nguồn dữ liệu. Không thay thế toàn bộ file bằng một phía.
5. Chọn code tính năng và tài liệu này cho phạm vi git add. Giữ Docker, test cục bộ và báo cáo phụ ngoài index, không xóa các file đó. Không commit hoặc push trong đợt này.

## File code và lý do thay đổi

| File | Thay đổi và lý do |
|---|---|
| `backend/domains/knowledge/article_sources.py` | Lọc nguồn lịch sử theo trạng thái đang dùng và loại nguồn hồ sơ thương hiệu tổng hợp, tránh dùng nguồn đã bỏ hoặc nguồn không phải bằng chứng thật. |
| `backend/domains/knowledge/brand_knowledge.py` | Ngừng đưa hồ sơ thương hiệu tổng hợp vào kho bằng chứng; hồ sơ vẫn phục vụ ngữ cảnh biên tập. |
| `backend/domains/knowledge/source_scope.py` | Không coi `brand-profile` là tài liệu bằng chứng thương hiệu. |
| `backend/domains/knowledge/research.py` | Loại nguồn `brand-profile` và `brand.internal` khỏi danh sách nguồn thực dùng trong nghiên cứu. |
| `backend/domains/knowledge/hybrid.py` | Tách câu hỏi nhiều phần và phân bổ kết quả giữa các phần, giảm việc một ý chiếm hết các đoạn truy hồi. Không đọc nhãn eval. |
| `backend/domains/knowledge/research_answers.py` | Thêm yêu cầu marker trích dẫn trong câu trả lời và phản hồi lỗi validator cho lần sửa, giúp phát hiện citation thiếu hoặc không khớp. |
| `backend/domains/knowledge/source_retrieval.py` | Siết regex phát hiện yêu cầu lấy bí mật bằng ranh giới từ và câu, giảm nhận nhầm nội dung thông thường. |
| `backend/domains/knowledge/model_evaluation.py` | Chạy bộ UC2 đầy đủ thay cho tập demo rút gọn; ca thiếu bằng chứng kiểm thêm việc có nguồn ứng viên; đổi phiên bản suite để phân biệt báo cáo. |
| `backend/domains/knowledge/uc2_scenarios.py` | Ca không đủ bằng chứng truy hồi trên kho có nguồn thay vì kho rỗng; bỏ danh sách demo rút gọn. |
| `backend/domains/knowledge/factcheck_evaluation.py` | Tạo bài đại diện UC4 gồm năm ý dinh dưỡng, ghi rõ nguồn Tier B giả lập, giữ corpus đầy đủ và tránh dùng báo cáo cũ cho bài mẫu đã đổi. Nhãn chuẩn chỉ phục vụ evaluator. |
| `src/features/admin/AdminReports.tsx` | Gộp xung đột theo quyết định của người dùng: giữ UC-01/UC-07 từ origin, bổ sung kết quả UC-04 model đại diện và tải lại đồng bộ. |
| `src/features/admin/FactCheckEvaluation.tsx` | Hoàn thiện đọc bài, xem chi tiết claim và nối màn hình review của bộ UC4. |
| `src/features/admin/FactCheckCaseReview.tsx` | Thêm màn hình xem từng ca UC4 và đối chiếu kết quả với kỳ vọng dành cho người chấm. |
| `src/features/admin/factcheck-case-review.css` | Định kiểu màn hình review UC4 bằng token của Folia. |
| `src/features/admin/KnowledgeModelEvaluation.tsx` | Tổ chức UC2 theo từng ca và bước, hiển thị truy hồi, câu trả lời, lỗi citation và kết quả kiểm tra theo nhu cầu. |
| `src/features/admin/knowledge-evaluation.css` | Định kiểu giao diện các bước UC2, bảng kết quả và điều hướng ca. |
| `src/features/admin/admin.css` | Tăng độ đọc của bài mẫu UC4, nhấn claim và bố cục chi tiết bằng chứng. |
| `src/features/articles/ArticleDetail.tsx` | Đóng hộp yêu cầu tìm bằng chứng để quyết định sau; cho mở lại; tải trạng thái mới khi consent hết hạn. Đóng hộp không tự gửi quyết định từ chối. |
| `src/features/articles/ResearchDisclosure.tsx` | Đổi nhãn đầu thành “Mục tiêu” để phân biệt với các truy vấn thực tế. |
| `src/features/preview/PreviewPage.tsx` | Đồng bộ con số minh họa kiểm chứng thành 5/5 với bài mẫu đang trình bày. |

File tài liệu thêm: chính file `09-sync-main-and-uc2-uc4-refinements.md`. Không xóa file code.

## Phạm vi không add

- `deploy/docker/Dockerfile.backend`, `docker-compose.yml`: thay đổi CUDA/GPU riêng của máy.
- Các thay đổi trong `backend/tests/` và các file E2E mới `tests/e2e/claim-review.config.ts`, `tests/e2e/claim-review.spec.ts`, `tests/e2e/fixtures/claim-review.tsx`: giữ cục bộ trong đợt chuẩn bị này. Không kết luận mọi test này đều thừa về mặt kỹ thuật.
- `docs/uc4-review-audit.md`, `docs/uc4-writer-revision.md`, `evals/knowledge/miniweb/UC2-CURATED.md`, `evals/knowledge/miniweb/previous-suite-audit.json`: ghi chú/báo cáo phụ, không phải phụ thuộc runtime mới.
- `.env`, `.local/`, file build, cache và báo cáo kiểm tra không thuộc phạm vi commit.

## Lệnh git add có chọn lọc

Cập nhật sau lần stage đầu: stage lại `backend/domains/knowledge/factcheck_evaluation.py`, `src/features/admin/FactCheckEvaluation.tsx`, `src/features/admin/FactCheckCaseReview.tsx` và `src/features/admin/factcheck-case-review.css` để lấy nội dung mới nhất. UI bổ sung lọc kết quả và bố cục báo cáo/vòng sửa; evaluator đổi bộ đại diện sang năm kịch bản: nguồn Tier A hỗ trợ, sai số liệu, sai đơn vị, nguồn mâu thuẫn và nguồn giả/gây hiểu nhầm. Ghi chú bộ mẫu dinh dưỡng/Tier B ở bảng trên mô tả phiên bản trước lần cập nhật này. File mới `docs/uc4-five-case-coverage.md` là tài liệu phụ và giữ ngoài index. Không có file code mới cần bổ sung vào danh sách lệnh dưới đây.

Chạy tại thư mục gốc repo trong PowerShell. Không dùng `git add .` hoặc `git add -A`.

```powershell
$filesToStage = @(
  'backend/agent/verification.py'
  'backend/tests/test_verification_source_diversity.py'
  'backend/domains/knowledge/article_sources.py'
  'backend/domains/knowledge/brand_knowledge.py'
  'backend/domains/knowledge/factcheck_evaluation.py'
  'backend/domains/knowledge/hybrid.py'
  'backend/domains/knowledge/model_evaluation.py'
  'backend/domains/knowledge/research.py'
  'backend/domains/knowledge/research_answers.py'
  'backend/domains/knowledge/source_retrieval.py'
  'backend/domains/knowledge/source_scope.py'
  'backend/domains/knowledge/uc2_scenarios.py'
  'src/features/admin/AdminReports.tsx'
  'src/features/admin/FactCheckEvaluation.tsx'
  'src/features/admin/FactCheckCaseReview.tsx'
  'src/features/admin/KnowledgeModelEvaluation.tsx'
  'src/features/admin/admin.css'
  'src/features/admin/factcheck-case-review.css'
  'src/features/admin/knowledge-evaluation.css'
  'src/features/articles/ArticleDetail.tsx'
  'src/features/articles/ResearchDisclosure.tsx'
  'src/features/preview/PreviewPage.tsx'
  'docs/members/elaine-tran-24/09-sync-main-and-uc2-uc4-refinements.md'
)
git add -- $filesToStage
git diff --cached --stat
git diff --cached --check
```

## Kiểm tra

Chuẩn bị push: người dùng đã yêu cầu đưa cả `backend/tests/test_verification_source_diversity.py` vào staging. Test này kiểm bằng chứng phản bác không bị các đoạn cùng nguồn lấn hết vị trí ứng viên. `verification.py` ưu tiên đa dạng nguồn và bổ sung prompt đối chiếu khác ngôn ngữ, coi sai giá trị/đơn vị cùng điều kiện là bằng chứng bác bỏ. `FactCheckEvaluation.tsx` bỏ khối WriterHandoff cũ khỏi sidebar. Các test khác, Docker và báo cáo phụ vẫn ngoài staging. Chỉ chuẩn bị staging, chưa commit/push.

Cập nhật staging tiếp theo: thêm `backend/agent/verification.py` vì anchor chỉ nhận đoạn văn của unit hiện tại, tránh nhận nhầm trích dẫn từ context. Stage lại `FactCheckCaseReview.tsx` để nhãn hành động phản ánh nội dung thực tế đã gỡ/giữ và `admin.css` để highlight trong bài giữ kiểu chữ, xuống dòng đúng. Các test, Docker và tài liệu phụ tiếp tục nằm ngoài index.

- `npm run lint:ui`: đạt, 0 lỗi.
- `npm run build`: đạt; có cảnh báo bundle lớn hơn 500 kB. Lần đầu sandbox chặn tiến trình con của Vite (`spawn EPERM`); chạy lại với quyền thực thi ngoài sandbox đã đạt.
- `npm run eval`: đạt, `providerCalls: 0`. Lần đầu sandbox chặn pipe của tiến trình MCP (`WinError 5`); chạy lại ngoài sandbox đã đạt. Eval offline chỉ kiểm dữ liệu mẫu và hợp đồng, không phải số đo chất lượng AI.
- `git diff --cached --check`: đạt; không còn đường dẫn unmerged.
- `npm test`: chưa đạt xác nhận. Lần chạy trong sandbox đã dừng để chạy lại ngoài sandbox; lần chạy ngoài sandbox vẫn đang chạy và đã xuất hiện ca thất bại. Chưa có tổng kết hoặc danh sách lỗi cuối cùng. Không coi build/eval đạt là thay thế cho kết quả test đầy đủ; chưa sửa logic để xử lý các lỗi này.
