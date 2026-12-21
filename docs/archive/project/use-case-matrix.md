# Ma trận 11 use case

Xem [bản đồ use case](../architecture/use-case-map.md) để lần theo API và mã xử lý. [Bảng phân công N6](../README.md#phân-công-n6) dẫn tới tài liệu domain và báo cáo của từng thành viên.

| UC | Phụ trách | Trạng thái trong repo | Kiểm thử tham khảo |
| --- | --- | --- | --- |
| UC-01 · Phân tích thương hiệu và sinh prompt | Đông | Có B02/B03/B04 và eval; ngày 12/12/2026 đạt 15/15 ca của 5 kịch bản và 11/12 ca nhiều chủ đề; 40 câu ý định đạt 39/40, nhãn đã kiểm chéo; chất lượng câu hỏi chưa chấm tay. | [Báo cáo UC01](../domains/01-brand-and-visibility/bao-cao-uc-01.md), [test B04](../../backend/tests/brand/test_b04_workspace.py) |
| UC-02 · Nghiên cứu nguồn và kho tri thức | Dương | Có tìm, thu thập, lưu snapshot và truy xuất nguồn. | [Nghiên cứu](../../backend/tests/knowledge/test_research.py), [Snapshot](../../backend/tests/knowledge/test_source_snapshots.py), [Truy xuất](../../backend/tests/knowledge/test_retrieval_service.py) |
| UC-03 · Dàn ý và viết bài GEO | Quỳnh | Có luồng từ dàn ý đến bản thảo. | [Writer](../../backend/tests/agent/test_n4_writer.py), [Workflow](../../backend/tests/tools/test_n4_live.py) |
| UC-04 · Kiểm chứng thông tin | Dương | Có trích xuất khẳng định, kiểm chứng và báo cáo bằng chứng. | [Fact-checker](../../backend/tests/knowledge/test_factcheck_m1.py), [Báo cáo](../../backend/tests/agent/test_verification_contract.py) |
| UC-05 · Editor SEO–GEO | Huy | Có báo cáo chấm điểm và góp ý biên tập. | [Editor](../../backend/tests/editorial/test_editor_v2.py) |
| UC-06 · Schema markup JSON-LD | Nghĩa | Có sinh và kiểm tra JSON-LD sau duyệt nội dung. | [JSON-LD](../../backend/tests/publishing/test_n5_schema.py) |
| UC-07 · Đo AI Visibility | Đông | Có LLM + retrieval Trước/Sau, 5 chỉ số, cache/budget/resume; đã đo 30 câu trên mini-web (180/180 tác vụ) ngày 12/12/2026; agent phân tích khớp bộ đếm 175/180 câu trả lời, agent báo cáo đã chạy thật; nhãn 50 câu đã kiểm chéo. | [Báo cáo UC07](../domains/01-brand-and-visibility/bao-cao-uc-07.md), [test job](../../backend/tests/brand/test_visibility_jobs.py), [test eval](../../backend/tests/brand/test_brand_acceptance.py) |
| UC-08 · Làm mới bài cũ | Quỳnh | Có sửa, kiểm lại và xem phiên bản. Còn thiếu luồng làm mới bài đã đăng. | [Lưu phiên bản](../../backend/tests/storage/test_n5_repository.py) |
| UC-09 · Lịch nội dung và bộ nhớ dài hạn | Huy | Có trạng thái bài và rút gọn ngữ cảnh Writer. Còn thiếu lịch nhiều bài và bộ nhớ qua nhiều phiên. | [Tòa soạn](../../backend/tests/newsroom/test_newsrooms.py), [Ngữ cảnh Writer](../../backend/tests/agent/test_n4_writer.py) |
| UC-10 · Duyệt và xuất bản WordPress | Nghĩa | Có luồng duyệt, xác nhận và gửi. Kiểm thử trình duyệt dùng WordPress giả lập. | [Xuất bản](../../backend/tests/publishing/test_n5_publication.py), [Luồng trình duyệt](../../tests/e2e/publishing.spec.ts) |
| UC-11 · MCP Server | Nghĩa | Có MCP server/client qua `stdio`, 5 công cụ và 3 tài nguyên. Worker dùng MCP để tra kho nguồn; chưa chuyển toàn bộ workflow. | [MCP gateway](../../backend/tests/integrations/test_mcp_gateway.py), [bộ eval offline](../../evals/publishing/README.md) |

Các bài kiểm thử trên là điểm tham chiếu trong repo. Tiêu chí nghiệm thu nằm trong [yêu cầu từng use case](../TongQuanDoAn/KiemTraDeTai/03-UseCases/).
