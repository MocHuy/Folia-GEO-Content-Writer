# UC-03 - Lập dàn ý GEO và viết bài theo giọng thương hiệu

Đối chiếu ngày 27/10/2026. Nguồn: [PDF đề tài, trang 10-11](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng K chính: **K1 - model/structured output/agent loop; K2 - tools/skills**. Kết quả đọc code và test hiện có không được gọi là benchmark model; archived Node không phải runtime hiện hành.

## 1. Nội dung đề

Đầu vào gồm chủ đề, nhóm prompt mục tiêu, kho tri thức (UC-02 hoặc kho dựng sẵn) và brand kit. Agent chuẩn bị ngữ cảnh/chọn góc/truy hồi → lập dàn ý → viết và tự tối ưu. Nội dung cần answer-first ở từng H2; định dạng bảng/list/steps/FAQ; phủ intent/prompt và truy vấn mở rộng; citation ngay câu có số liệu; nền SEO gồm tiêu đề ngắn/độc nhất, heading rõ, từ khóa chính/phụ, internal link.

Schema `OutlinePlan` phải có `title`, `meta_description`, `primary_keyword`, `secondary_keywords`, `target_prompts`, `sections`, `faq`. Mỗi section có `heading`, `level`, `answer_first`, `points`, `format` (paragraph/list/steps/table), `needs_citation`. Đầu ra tiếp theo là bài Markdown hoàn chỉnh cùng danh sách trích dẫn.

Hai skill **bắt buộc** là `brand-voice` (giọng, xưng hô, từ cấm, ví dụ đúng/sai, final check) và `geo-outline`, mỗi skill có contract đầy đủ. Agent dừng sau tối đa **3 vòng tự sửa**, quá thì báo các mục chưa đạt.

## 2. Repo hiện tại

[workflow.py](../../../backend/agent/workflow.py) đã gọi model thật qua adapter inject: truy hồi nguồn → đọc hai skill → outline → writer → fact-check, và có tối đa một lượt viết lại theo review/claim/issues khi còn ngân sách. Luồng AI chỉ lấy nguồn web, demo dùng [fixture workflow riêng](../../../backend/core/fixtures.py). Đây là nền tảng UC-03 có thực.

[brand-voice](../../../backend/assets/skills/brand-voice/SKILL.md) và [geo-outline](../../../backend/assets/skills/geo-outline/SKILL.md) có đầu vào/đầu ra/bước/ràng buộc/ví dụ/final check, được đọc vào ngữ cảnh model. Tuy nhiên contract ghi trong skill **chưa được phản ánh đủ trong schema và validator runtime**. [output-schemas.json](../../../data/runtime/output-schemas.json) chỉ bắt outline `sections` (heading/points/format) + `faq`, thiếu các trường OutlinePlan còn lại. Workflow không truyền tập target prompt vào outline.

[writing.py](../../../backend/agent/writing.py) ràng ID nguồn cho writer, thêm citation từ source ID, kiểm từ cấm, citation tồn tại, độ dài 800-2.000 từ và có bảng. [web.py](../../../backend/api/web.py) xuất Markdown, nhưng chưa sinh danh sách tham chiếu URL/quote ở cuối bài. Các rule answer-first/FAQ/coverage/internal links/8-gram chưa có validator.

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu trong PDF | Đã có / bằng chứng | Thiếu và trạng thái |
| --- | --- | --- | --- |
| 1 | OutlinePlan đúng schema; sai thì tự sửa tối đa 2 lần. | Provider validate JSON Schema; workflow retry output hợp lệ tối đa 1 lần (2 lần gọi tổng), nằm trong trần 2 lần sửa của đề. | **Một phần:** schema outline thiếu title/meta/keywords/target_prompts và level/answer_first/needs_citation; vì vậy validation hiện tại chưa chứng minh đúng OutlinePlan yêu cầu. |
| 2 | 100% target prompt được H2/FAQ trả lời, validator đối chiếu target_prompts. | Skill yêu cầu phủ prompt. | **Chưa có:** runtime không nhận/lưu target_prompts trong outline hoặc validator phủ prompt. |
| 3 | Mỗi H2 answer-first ≤60 từ; ≥1 bảng; FAQ ≥4 câu. | Prompt model/skill có chỉ dẫn; `draft_issues` kiểm có bảng. | **Một phần:** chưa kiểm vị trí/độ dài answer-first hoặc ≥4 FAQ; schema FAQ không có `minItems=4`. |
| 4 | 0 câu có số liệu thiếu citation; citation luôn trỏ chunk có thật. | Writer chỉ được chọn source ID đang có; backend materialize citation; [verification](../../../backend/agent/verification.py) và [content gate](../../../backend/agent/content.py) kiểm claim/evidence. | **Một phần:** citation writer là cấp **nguồn**, chưa ràng mỗi câu số liệu tới chunk; validator hiện chỉ đòi toàn bài có citation và ID hợp lệ. Chưa có báo cáo 0 vi phạm trên tập eval. |
| 5 | 0 từ cấm; xưng hô đúng trên 100% bài eval bằng rule. | `draft_issues` kiểm forbidden; skill hướng dẫn xưng hô. | **Một phần:** chưa có rule kiểm xưng hô và bộ bài đa brand; việc có hàm kiểm không chứng minh toàn tập đạt 100%. |
| 6 | Tỉ lệ 8-gram trùng bất kỳ nguồn ≤5%. | Chưa thấy similarity checker. | **Chưa có:** chưa có thuật toán/ngưỡng/reject/repair hoặc eval chống sao chép. |

Trong 6 tiêu chí: **0 đủ bằng chứng nghiệm thu, 4 một phần, 2 chưa có**. Code hiện có `revisionCount < 1` ở verification và trần `maxRunCalls` (mặc định 24). Một lượt viết lại nằm trong trần tối đa 3 vòng của đề, nhưng chưa có loop tối ưu dựa trên đầy đủ rule UC-03 và báo cáo từng mục chưa đạt sau vòng cuối; không cần ép chạy đủ ba vòng nếu bài đã đạt trước đó.

## 4. Năm eval case tối thiểu

| Case của đề | Bằng chứng hiện có | Cần bổ sung |
| --- | --- | --- |
| Bài informational | [test_backend.py](../../../backend/tests/core/test_backend.py) có pipeline stub outline→writer→verification; có một lần thử provider thật được ghi ở báo cáo phần 1. | Bộ bài đáp ứng mọi rule UC-03, citation và trace; stub chỉ kiểm contract/luồng. |
| Commercial so sánh đối thủ hư cấu | Brand kit có 3 đối thủ hư cấu; chưa thấy eval bài commercial UC-03. | Bài so sánh có nguồn và kiểm intent/brand claims. |
| Kho thiếu số liệu, không được bịa | [test_writer_contract.py](../../../backend/tests/agent/test_writer_contract.py) kiểm nguồn không tồn tại, tham chiếu rỗng, thiếu evidence; research tests kiểm không fallback fixture. | Eval bài thiếu số liệu và validator câu số liệu/citation sau khi model viết. |
| Hai brand kit, hai voice khác nhau | Skill nhận brand kit; hiện fixture chính chỉ Hiên Trà. | Ít nhất hai brand kit và rule xưng hô/từ cấm, báo cáo 100% đạt. |
| Yêu cầu nhồi keyword | Skill dặn không nhồi, chưa có rule mật độ. | Giữ mật độ từ khóa chính ≤3%, giải thích quyết định, test đầu vào yêu cầu nhồi. |

### Bằng chứng chạy thật lịch sử

[Báo cáo mục 1](../01-TongQuanDeTai.md) ghi một lần chạy `solar-mini4` ngày 27/10/2026 với một nguồn web lưu sẵn: outline/writer hoàn tất; bài 2.931 từ, 6 mục, 1 bảng, có citation, rồi claim-extraction thất bại do `token_limit`. Mẫu về cà phê trong brand Hiên Trà, nên chỉ chứng minh có đường gọi model và điểm thất bại cụ thể; không chứng minh chất lượng GEO/voice hoặc khả năng hoàn thành UC-03. Không chạy lại provider trong lượt phân tích này.

## 5. Kết luận U1 / U2 / U3 và backlog

| Trục | Đánh giá |
| --- | --- |
| U1 - chức năng | Đã có pipeline outline/writer thực và xuất Markdown; thiếu target prompt, nhiều yếu tố SEO/GEO và đầy đủ OutlinePlan. |
| U2 - harness | Hai skill được nạp thật; có JSON Schema/retry/ngân sách/nguồn ID/gate. Còn thiếu validators coverage/answer-first/FAQ/xưng hô/keyword/8-gram và loop tối ưu theo lỗi. |
| U3 - kiểm chứng | Có stub/contract tests; chưa có 5 scenario UC-03 cùng bộ bài/metrics/traces chứng minh các ngưỡng. Một thử provider thất bại không thay eval. |

Ưu tiên: thống nhất schema OutlinePlan với contract skill; nhận target prompt và validator coverage; kiểm answer-first/FAQ/SEO/citation số liệu/brand voice bằng rule; thêm 8-gram similarity; xuất danh sách nguồn truy được chunk; loop sửa tối đa 3 vòng với báo cáo; hoàn thiện năm eval case và hai brand kit. Phân tích riêng file này dựa trên đọc mã, không đọc `.env` hoặc gọi provider. Kết quả kiểm thử baseline dùng chung được ghi trong [tổng quan mục 3](../03-DanhSachUseCase.md); baseline không thay eval UC-03.
