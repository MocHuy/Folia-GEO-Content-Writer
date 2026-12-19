# Task 1: Thêm giai đoạn tìm kiếm tự do

Ngày rà soát: 05/12/2026. Mốc so sánh: HEAD `5be876c`. Đây là tài liệu bàn giao mã đang có trong working tree; việc chia commit là đề xuất stage, chưa phải ba phiên bản đã được kiểm thử độc lập.

Cập nhật bàn giao: phần module đã lên commit `cf669ee`; phần nối workflow/API và giao diện được hoàn tất trong [commit bổ sung research](04-research-integration.md). Không coi commit đầu là toàn bộ luồng đã nối xong.

## Mục đích và hành vi

Tách tìm kiếm thành hai giai đoạn để giữ ranh giới yêu cầu UC-02 về nghiên cứu trong allowlist:

1. **Khám phá tự do:** tìm URL/domain ứng viên qua Tavily không giới hạn domain. Snippet chỉ là dữ liệu khám phá, không phải bằng chứng. Đánh giá domain mới qua DNS công khai, Google Safe Browsing, khả năng crawl, robots và điều kiện sử dụng; domain đạt điều kiện mới được thêm vào registry allowlist của tòa soạn.
2. **Nghiên cứu trong allowlist:** thực hiện lượt tìm kiếm mới với danh sách domain đã cập nhật, tải nội dung được phép, lọc độ liên quan và truy xuất bằng chứng. Có thể mở rộng truy vấn để bổ sung phần thiếu. Ngân sách thời gian truy xuất được tính sau bước đánh giá domain.

Luồng tự động và quyết định thủ công có điều kiện khác nhau. Luồng tự động ghi nhận điều khoản không tìm thấy là chưa rõ, không coi đó là giấy phép; cấm sử dụng rõ ràng được tôn trọng. Luồng duyệt thủ công yêu cầu căn cứ điều khoản và lý do quyết định. Domain bị chặn/lưu trữ không được tự động mở lại. Kiểm tra an toàn không hoàn tất thì không cấp quyền truy cập mới. Metadata không đủ căn cứ giữ giá trị chưa biết và tier C bảo thủ.

Việc đọc trang để đánh giá quyền truy cập là bước kiểm tra có bảo vệ, chưa cho phép sử dụng nội dung làm bằng chứng UC-02. Tách giai đoạn là cách triển khai để giữ ranh giới này; không thay cho việc đối chiếu rubric UC-02 khi nghiệm thu.

Lưu ý hiện trạng: `discovery.py` có `RESEARCH_DOMAIN_LIMIT = 15` tạm thời phục vụ thử local. Không mô tả hệ thống là đánh giá số domain vô hạn. Các đoạn cũ trong README domain nói chỉ hai domain hoặc không tìm lại sau discovery không phản ánh luồng cuối trong `research.py`.

## Cấu hình và hướng dẫn sử dụng

Thêm vào `.env` đang dùng của backend:

```dotenv
TAVILY_API_KEY=<tavily-key>
GOOGLE_SAFE_BROWSING_API_KEY=<google-safe-browsing-key>
```

Giữ cấu hình LLM hiện có để sinh truy vấn, phân loại và tổng hợp câu trả lời. Google key ở đây dùng cho **Safe Browsing**, không thay Tavily key hoặc LLM key. Nếu chưa có key/cần hỗ trợ, liên hệ **elainetran-24**. Không ghi key thật vào tài liệu, commit hoặc ảnh chụp log. Sau khi đổi env, khởi động lại backend; nếu chạy Docker, tạo lại container theo cấu hình dự án để nhận env mới.

1. Chọn tòa soạn, tạo/lưu nháp bài và nhập chủ đề. Có thể nhập từng câu hỏi mục tiêu trên một dòng.
2. Chọn tìm nguồn mới trên web rồi chạy bài. Xem hoạt động theo hai nhóm Khám phá nguồn và Nghiên cứu trong allowlist.
3. Theo dõi truy vấn, domain, kết quả kiểm tra và nguồn được chọn. Domain được phép không đồng nghĩa mọi URL của domain đều liên quan đến bài.
4. Với lỗi tạm thời, dùng thao tác thử lại khi giao diện cung cấp; domain bị chặn cần xử lý theo chính sách, không bỏ kiểm tra an toàn.
5. Có thể dừng nghiên cứu rồi Chạy tiếp từ tiến độ đã lưu. Khi hết ngân sách giai đoạn, kiểm tra thông báo trước khi tiếp tục.

API khám phá: `GET /api/research/discovery`, `POST /api/research/discovery/search`, `/assess`, `/decide`. Quyền quyết định domain được kiểm tra phía server.

## File thay đổi và lý do so với HEAD

Các đường dẫn dưới đây tính từ gốc repo. File mới được ghi rõ; file còn lại là file đã theo dõi có diff.

| File/nhóm file | Thay đổi và lý do |
| --- | --- |
| `.env.example` | Thêm placeholder `GOOGLE_SAFE_BROWSING_API_KEY`; chỉ lấy hunk này cho task 1, để lại DNS và provider failover. |
| `backend/domains/knowledge/discovery.py`, `research.py`, `research_fetch.py` | Đánh giá truy cập, tìm tự do rồi tìm giới hạn domain, kiểm tra URL và bóc tách nội dung trước retrieval. |
| `backend/domains/knowledge/research_events.py`, `research_answers.py`, `relevance.py`, `search_context.py`, `hybrid.py`, `source_audit.py` (mới) | Sự kiện công khai, sinh/mở rộng truy vấn, tổng hợp có trích dẫn, lọc liên quan, truy xuất và kiểm tra corpus. |
| `config/allowlist.json` (mới), `backend/domains/knowledge/source_retrieval.py`, `retrieval_service.py` | Policy mẫu và điều kiện dùng snapshot/chunk; không lấy snippet làm evidence. |
| `backend/domains/knowledge/retrieval/` (mới), `backend/domains/knowledge/retrieval/service.py`, `backend/domains/knowledge/retrieval/schemas.py`, `backend/domains/knowledge/research.py`, `backend/domains/knowledge/source_repository.py`, `backend/domains/knowledge/source_audit.py` | Chuyển implementation truy xuất sang domain và giữ facade tương thích; phải kèm module đích khi stage facade. Không lấy `__pycache__`. |
| `backend/domains/newsroom/scope.py` (mới) | Helper phạm vi mà research đã import; đưa sớm như dependency, nghiệp vụ chi tiết ở task 2. |
| `backend/agent/retrieval.py` | Export lại API snapshot/retrieval chuẩn của domain để các import cũ dùng chung ranh giới bằng chứng. |
| `backend/agent/run_budget.py`, `backend/domains/knowledge/article_categories.py` (mới), `backend/core/fixtures.py`, `backend/tools/demos/n4_demo.py` | Ngân sách giai đoạn, phân loại chủ đề trước research và fixture/reset tương ứng. |
| `backend/agent/context_manager.py` (mới, dùng chung) | Research gọi `compact_brand_summary`; chỉ stage phần phụ thuộc research cần dùng, giữ tối ưu payload Writer/Bé Mè ngoài phạm vi. |
| `backend/agent/workflow.py`, `backend/core/runtime.py`, `backend/api/articles.py`, `backend/api/views.py`, `backend/core/workflow_failures.py` | Tách hunk: nối research hai giai đoạn, event, checkpoint, dừng/chạy tiếp/thử lại và trạng thái ngân sách. Hunk nguồn theo bài dành task 2; thay đổi Writer/Bé Mè không tự động đưa vào task này. |
| `backend/app.py` | Chỉ lấy hunk gắn research client, lưu raw HTML và registry migration cùng dependency; bỏ hunk tạo dịch vụ đánh giá UC02/UC04 ở admin. `newsroom_id` dùng chung với task 2. |
| `backend/domains/knowledge/domain_registry_migration.py` (mới) | Khôi phục registry từ nguồn lịch sử đã lưu, giữ block/archive và dấu mốc migration; không tự tạo kết quả đánh giá an toàn. |
| `src/features/articles/ResearchDisclosure.tsx` (mới), `ArticleActivity.tsx`, `articleAgents.ts`, `state.ts`, `src/components.tsx` | Hiển thị từng giai đoạn, sự kiện nghiên cứu và trạng thái dừng/ngân sách. Các file rút gọn ở đây thuộc `src/features/articles/`. |
| `src/features/research/source-url.ts` (mới), `SourceDiscovery.tsx` | Chuẩn hóa URL nhập và thao tác khám phá/đánh giá. `SourceDiscovery.tsx` thuộc cùng thư mục research. |
| `src/features/articles/ArticleComposer.tsx`, `ArticleDetail.tsx`, `editorial-desk.css`, `src/types.ts` | Tách hunk câu hỏi mục tiêu, disclosure, dừng/chạy tiếp, kiểu sự kiện và CSS tương ứng; phạm vi nguồn dành task 2, quản lý/trích dẫn dành task 3. |
| `backend/tests/knowledge/test_source_discovery.py`, `test_research.py`, `test_crawl_pipeline.py`, `test_retrieval_provider.py`, `test_source_snapshots.py` | Cập nhật contract/policy/crawl/retrieval hiện hữu. Các test rút gọn trong bảng đều thuộc `backend/tests/`. |
| `backend/tests/knowledge/test_domain_registry_migration.py`, `test_research_auto_discovery.py`, `test_research_discovery_repairs.py`, `test_research_followups.py`, `test_research_query_generation.py`, `test_research_disclosure.py`, `test_research_controls.py`, `test_fast_selection.py`, `test_search_brand_context.py` (mới) | Test offline cho discovery, migration, query, coverage, event, resume và chọn evidence. |
| `tests/e2e/research-disclosure.config.ts`, `research-disclosure.spec.ts`, `fixtures/research-disclosure.tsx` (mới) | Fixture và kiểm tra giao diện hoạt động nghiên cứu. Các đường dẫn rút gọn cùng gốc `tests/e2e/`. |

## Stage và kiểm tra

Dùng `git add -- <file>` cho file mới thuần task; dùng `git add -p -- <file>` cho file trộn. Trong chế độ patch: `s` tách hunk, `e` chỉnh patch nếu hunk không tách tự động được, `y` nhận, `n` bỏ. Với file mới trộn như `context_manager.py`, dùng `git add -N -- <file>` trước rồi `git add -p`. Khi chỉnh patch, giữ các import/hàm mà phần được stage gọi tới.

Kiểm tra `git diff --cached` trước commit; không dùng kết quả test working tree để khẳng định index đã tách cũng chạy được. Test liên quan dùng provider stub, không đọc `.env` và không gọi dịch vụ thật. Sau khi tách patch cần kiểm tra từng trạng thái commit trong bản sao riêng. Lần cập nhật tài liệu này chưa thực hiện bước đó.

Commit message:

```text
feat(uc02): them search tu do truoc nghien cuu allowlist

Doc cach cau hinh va su dung: docs/members/elaine-tran-24/01-search-tu-do.md
```
