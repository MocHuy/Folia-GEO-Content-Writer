# Kiểm tra phần N1–N4 và các phụ thuộc N5

Ngày **05/11/2026**. Chỉ kiểm tra code, test và điểm tích hợp; không triển khai thay N1–N4, không merge nhánh, không đăng bài thật hoặc cập nhật issue.

> **Theo dõi 06/11:** hai khoảng trống N5 trong mục 6 đã được xử lý trên `codex/n5-integration`: EditorReview v2 giữ checklist và BrandProfile có API/version/activation. Xem [bàn giao mới](integration-2026-11-06.md). Nội dung audit bên dưới vẫn là bằng chứng ở thời điểm 05/11, không phải kết luận rằng hai phần đó hiện còn thiếu.

## Phạm vi đã xác minh

- Local: baseline `06ef394` cộng thay đổi N5 chưa commit trên `codex/n5-schema-publishing`.
- Đã đọc danh sách nhánh **trên GitHub** bằng `git ls-remote --heads origin`, rồi fetch hai nhánh N2 để đọc. `main` vẫn ở `06ef394`; `codex/n2-brand-visibility` ở `e34ea42`; `n2/b02-brief-analysis` ở `3572c24`.
- Chưa thấy nhánh riêng N1/N3/N4 trong repository này. Điều đó không chứng minh các bạn chưa làm trên máy cá nhân, fork hoặc nhánh chưa push.
- Export nhánh B02 vào workspace tách biệt `.local/review-n2-3572c248/`, không checkout/cherry-pick/merge vào N5. Test B01+B02 mới chạy: **100 passed trong 1,19 giây**, bằng stub/MockTransport.
- Các probe hiện trạng chạy trên SQLite riêng `.local/audit-n1-n4/45dfcbe010/workspace.sqlite3`. Bằng chứng ở `evidence.json` cùng thư mục; không đọc `.env` hay gọi model/search/CMS thật. Không nghiệm thu hình ảnh UI trong lượt này.

## Tóm tắt theo task trên bảng nhóm

| Người/task | Phần đã có | Phần còn thiếu/chưa được tích hợp |
| --- | --- | --- |
| N1.1 — Luồng nghiệp vụ/khung UI | Trang ba vai trò, login, danh sách, brand, nguồn và preview mẫu | Workflow snapshot thật; contract API mới; phân biệt quyết định nội dung với quyết định đích |
| N1.2 — Tạo/chỉnh sửa bài | Tạo draft/run; chọn engine/model/research mode; sửa/recheck bài AI | Chọn PromptSet/prompt mục tiêu đúng version, FAQ/steps annotation và revision/submission của N5 |
| N1.3 — Báo cáo/màn duyệt | Claim/source/evidence/trace, approve/reject local | EditorReview độc lập, JSON-LD thật, revision snapshot, target/site/action/payloadHash, trạng thái publication job và reconcile |
| N2.1 — Phân tích brief/hồ sơ | **Có code mới trên nhánh riêng:** B01 schemas/validators, B02 analyze_brief, provenance, missing_info, quarantine/repair và component demo | Chưa merge; chưa có HTTP endpoint/lưu profile; demo UI chưa nối model thật; cần adapter sang workspace brand và version/repository |
| N2.2 — Sinh/kiểm prompt | Có schema/validator PromptSet | Chưa thấy generator ≥30 prompt, semantic dedup/embedding và vòng bổ sung; có schema không có nghĩa đã có service sinh prompt |
| N2.3 — Answer engine/visibility | Có schema MeasurementConfig/Result với constraints | Chưa thấy engine LLM+retrieval, parser/tính năm chỉ số, batch trước/sau, cache/budget/resume bằng job repo. Runtime hiện vẫn keyword simulation |
| N3.1 — Thu thập nguồn | Tavily/fetch HTML/text, allowlist/robots/DNS/redirect/size, cache, snapshot/chunk/quote/offset | Trust tier và nhóm nguồn độc lập chưa được bảo toàn/áp dụng xuyên pipeline; chưa có đủ bộ dữ liệu nghiệm thu theo kế hoạch trong code đã xem |
| N3.2 — Truy hồi | BM25, loại chunk injection, ID snapshot ổn định | Chưa thấy embedding/vector index/hybrid retrieval; metadata trust cần bổ sung |
| N3.3 — Fact-checker | Tách unit/claim theo batch, schema IDs, LLM entailment, guards, retry/budget và report gắn hash | Chưa enforce số liệu cần 1 nguồn A hoặc 2 nguồn B độc lập; contract action keep/rewrite/remove và bộ đánh giá quy mô UC chưa đầy đủ |
| N4.1 — Dàn ý/bản thảo | Outline → writer, hai skill, nguồn có enum, normalize citation, một vòng sửa từ fact-check/validation | OutlinePlan/target prompt coverage đầy đủ và FAQ/steps structured output cho JSON-LD chưa được nối |
| N4.2 — GEO/trùng lặp | Rule cho từ cấm, citation, 800–2.000 từ, bảng | Chưa enforce FAQ ≥4, answer-first ≤60 từ, prompt coverage/voice đầy đủ; chưa thấy bộ kiểm 8-gram ≤5% |
| N4.3 — Editor | Có `review/score` do fact-check batch trả | **Chưa có Editor độc lập** ≥15 mục/4 nhóm, finding có vị trí, rubric rule/LLM và vòng Writer↔Editor; chưa gọi `attach_editor_review()` từ workflow |

Đây là trạng thái code đã đọc ở các SHA nêu trên, không phải đánh giá tiến độ cá nhân ngoài GitHub.

## Các phát hiện ưu tiên có bằng chứng

### 1. N4/N5: chưa có EditorReview thật để mở gate xuất bản

[`verification.py:96`](../../backend/agent/verification.py#L96) gán `a.review` và `a.score` từ mỗi batch fact-check. [`workflow.py`](../../backend/agent/workflow.py) kết thúc ở verification/review, không có bước Editor. Search nơi gọi `attach_editor_review` chỉ có helper N5, demo và tests.

Vì vậy score đang hiện trên UI không phải điểm Editor toàn bài. N5 tiếp tục chặn khi thiếu EditorReview độc lập. Không được sao chép score batch hoặc fixture thành báo cáo đạt.

**Bàn giao cần có:** N4 trả review của toàn revision; checklist ≥15 mục, ID/rubric/score/verdict/compliance, vị trí và feedback. N4 + N5 thống nhất contract đầy đủ trước khi ghép.

### 2. N1/N5: giao diện hiện chưa gọi luồng N5 thật

[`ArticleDetail.tsx:173`](../../src/pages/ArticleDetail.tsx#L173) gửi action approve/reject/run/recheck theo API cũ; thông báo approve nói rõ bản local. `src/types.ts` chưa có types SchemaResult/PublicationJob/submission N5. Preview dùng mock state ở [`PreviewPage.tsx:50`](../../src/features/preview/PreviewPage.tsx#L50), không phải snapshot SQLite.

Preview còn ghi `/submit-review` và `created_by`; API N5 hiện là `/submit`, dùng `submissionId/revisionId` và `createdBy`. Đây là lệch minh họa/contract, không phải endpoint N5 bị mất.

**Bàn giao cần có:** N1 nối [API N5](contracts.md), mở đúng submission snapshot, cho reviewer xem đầy đủ artifacts/target/payload và đọc `job.state/result`. N5 phối hợp kiểm quyền, lỗi stale/cancel/reconcile. Chưa lấy preview mẫu làm bằng chứng đã hoàn thành.

### 3. N3: policy 1A/2B chưa được enforce cho claim số liệu

[`retrieval.py:9`](../../backend/agent/retrieval.py#L9) whitelist source metadata không giữ `trustTier`/`independenceGroup`; [`assess_evidence:107`](../../backend/agent/retrieval.py#L107) xét nội dung/số liệu/phủ định nhưng không kiểm tier hoặc tính độc lập. `verification.py` dùng guard này.

Probe một claim số liệu khớp nguyên văn với **một nguồn gắn tier C** vẫn trả `supported`, `eligible=true`. Probe `snapshot(source)` làm mất cả trustTier và independenceGroup. Điều này chứng minh thiếu guard nguồn, không phải phép đo model accuracy. Thiếu policy này có thể khiến report supported chưa đạt tiêu chí môn học mà gate N5 chưa tự phát hiện được.

**Bàn giao cần có:** N3 bảo toàn tier/nguồn độc lập và áp chính sách tại checker trước khi báo supported. Kiểm âm một C, một B, hai B cùng nguồn; kiểm dương một A hoặc hai B độc lập. N5 nhận báo cáo/policy version đã kiểm và rà gate tương ứng.

### 4. N4: prompt có yêu cầu GEO nhưng validator chưa kiểm đủ

[`draft_issues:21`](../../backend/agent/writing.py#L21) không kiểm FAQ/answer-first/8-gram. Probe bài 911 từ, có bảng/citation nhưng **không FAQ và đoạn đầu rất dài** trả danh sách lỗi rỗng. Đây chỉ là probe validator, không tuyên bố toàn pipeline chắc chắn duyệt bài đó.

**Bàn giao cần có:** rule có vị trí cho FAQ/answer-first/prompt coverage, tool 8-gram và phản hồi sửa/từ chối có giới hạn. Rule/LLM subjectivity cần tách rõ.

### 5. N2: có contract và service brief, chưa có visibility thật

Nhánh [`3572c24/brand_brief.py`](https://github.com/se373agenticengineering/nhom-19/blob/3572c2484e0ad593542083efc8fe08220764a601/backend/brand_brief.py) có service thật được inject client, không phải chỉ mock JSON; cả B01+B02 có 100 test pass trong lượt audit này. Tuy nhiên cây diff không thêm endpoint hay thay `backend/api/measurements.py`.

[`measurements.py:9`](../../backend/api/measurements.py#L9) vẫn dùng 8 prompt cố định, baseline 0, nhân match với 3; UI [`Visibility.tsx`](../../src/pages/Visibility.tsx) ghi rõ không đo AI visibility. Schema có trường mean/std không thay engine/parser/calculator thật.

**Bàn giao cần có:** N2 giữ B01/B02 để review/integrate; tiếp tục B03–B05 và logic đo/job. N5 cung cấp persistence/lease, không tự tính hoặc bịa năm chỉ số thay N2.

### 6. N5 cũng có hai khoảng trống tích hợp cần sửa cùng nhóm

**N2 BrandProfile khác Brand cũ.** B01 là document có `attributes/provenance/sources/version`. `PUT /api/brand` hiện nhận các trường phẳng `name/tagline/...`. Probe gửi ví dụ BrandProfile hợp lệ của nhánh N2 vào API cũ trả **400**, yêu cầu `name`. Cần endpoint/service lưu profile và adapter có chủ đích; không làm mất provenance, missing_info hoặc biến claim unverified thành approved claim.

**N5 Editor contract hiện còn hẹp.** [`n5_contracts.py:11`](../../backend/n5_contracts.py#L11) hiện chỉ nhận summary với `issues` chuỗi, verdict `pass/fail`, method `rules/llm/fixture`, `additionalProperties=false`. UC-05 mô tả checklist `items`, verdict `pass/revise` và method từng item `rule/llm`. Probe thêm `items` vào summary hợp lệ bị validator N5 từ chối. Cần mở rộng/version contract hoặc một adapter giữ đầy đủ báo cáo gốc và chuẩn hóa summary cho gate; không yêu cầu N4 bỏ checklist để vừa schema N5.

Đợt N5 trước đã chứng minh logic bằng contract/stub hiện hành, **chưa chứng minh các điểm tích hợp này đã xong**. Phần này thuộc phối hợp N5 + N2/N4, không thể coi toàn bộ là việc người khác còn thiếu.

## Thứ tự phối hợp đề nghị

1. **N4 + N5:** chốt EditorReview đầy đủ và adapter; N4 triển khai Editor độc lập. N5 không tự bù báo cáo đạt.
2. **N3 + N5:** chốt trust tier/independent sources và policy version, kiểm số liệu 1A/2B trước khi nghiệm thu gate xuất bản.
3. **N1 + N5:** ghép submission/review/JSON-LD/publication API, sửa minh họa route/type lệch, kiểm UI với snapshot thật.
4. **N2 + N5:** review B01/B02 đang trên nhánh riêng, chốt lưu/version/endpoint cho BrandProfile, tích hợp UI qua callback. N2 tiếp tục prompt/engine/parser/batch; N5 nối job repo.
5. **Cả nhóm:** chạy đủ dataset và eval theo UC. Bộ eval chung hiện chỉ có **6 retrieval + 12 claim + 8 injection**, chưa thay được ≥20 câu hỏi nghiên cứu, ≥40 claim, 10 bài Editor hay 50 response visibility.

Có thể phát triển song song bằng stub đúng contract. Chỉ nghiệm thu liên thông khi có một bài thật đi qua Writer → Fact-check → Editor → JSON-LD → review snapshot → xác nhận đích → WordPress thử nghiệm, cùng trace/URL/audit. Phần code chưa push hoặc UI/model/site thật chưa được kiểm cần được ghi là chưa xác minh.
