# Bổ sung nối luồng nghiên cứu

Commit đầu `cf669ee` đã đưa các module tìm kiếm vào repo. Commit bổ sung này nối module với workflow/API và giao diện hoạt động để người dùng chạy được toàn bộ luồng.

## Thay đổi và lý do

- `backend/agent/workflow.py`: nối sinh truy vấn, discovery, research, chọn nguồn, tổng hợp, checkpoint và ngân sách theo giai đoạn. Chỉ nguồn được chọn mới gắn vào bài.
- `backend/runtime.py`, `backend/api/views.py`: lưu và trả sự kiện công khai, evidence đang được chọn và yêu cầu dừng; không trả checkpoint nội bộ.
- `backend/api/articles.py`: kiểm tra câu hỏi mục tiêu, dừng/chạy tiếp và thử lại domain lỗi tạm thời.
- `src/features/articles/ArticleComposer.tsx`, `ArticleActivity.tsx`, `ArticleDetail.tsx`, `articleAgents.ts`, `state.ts`, `editorial-desk.css`, `src/components.tsx`, `src/types.ts`: nhập câu hỏi, hiện tiến độ hai giai đoạn và trạng thái ngân sách/dừng. Các hunk về scope và quản lý nguồn đã được chia sang commit tương ứng.
- `src/features/research/SourceDiscovery.tsx`: đồng bộ thao tác khám phá nguồn với URL và policy hiện tại.

## Sử dụng

### Fallback dịch vụ AI

`backend/provider.py` tạo chuỗi provider chính, OpenAI tùy chọn rồi Upstage tùy chọn; `backend/llm/fallback.py` chuyển sang provider kế tiếp khi lỗi mạng, timeout, HTTP chuyển hướng (bao gồm 302), giới hạn dịch vụ hoặc output không hợp lệ. Lỗi request 400 và hết ngân sách workflow không kích hoạt fallback. Provider vừa lỗi được tạm bỏ qua 60 giây; các lần thử vẫn tính chung ngân sách và báo provider/model thực tế.

Để bật Upstage fallback, thêm key và tên model chat bạn được cấp vào `.env` backend:

```dotenv
UPSTAGE_API_KEY=<upstage-api-key>
UPSTAGE_BASE_URL=https://api.upstage.ai/v1
UPSTAGE_MODEL=<upstage-chat-model>
```

Thiếu key hoặc model thì Upstage không được thêm vào chuỗi. Không dùng lại UIT key cho Upstage. Key riêng chỉ gửi tới endpoint chính thức của provider, không theo redirect sang trang đăng nhập. `OPENAI_API_KEY` và `OPENAI_MODEL` là tùy chọn; để trống nếu muốn bỏ qua OpenAI. Sau khi sửa env, chạy `docker compose up -d --force-recreate backend` trong bản clone để container nhận cấu hình mới. Test fallback dùng `httpx.MockTransport`, không đọc `.env` hoặc gọi model thật.

Cấu hình `GOOGLE_SAFE_BROWSING_API_KEY`, Tavily và LLM theo [task search](01-search-tu-do.md). Chọn tòa soạn, mở bài, nhập câu hỏi mục tiêu rồi chạy tìm nguồn web. Xem hoạt động Khám phá nguồn và Nghiên cứu trong allowlist. Có thể dừng và chạy tiếp từ checkpoint; domain lỗi tạm thời chỉ thử lại khi có thao tác tương ứng.

## Kiểm tra và giới hạn

Nhóm scope và kiểm chứng chạy offline đã đạt 75 test trước khi chia commit; web build thành công. Đây là kết quả working tree, không phải bằng chứng mọi commit trung gian đã pass độc lập. Full test/eval còn bị chặn do môi trường thiếu `mcp` và test Bé Mè import `_KEY_COOLDOWNS` không có trong client hiện tại. UI lint còn báo một raw hex trong CSS quản lý nguồn.

Các lỗi thiếu snapshot/sai nguyên văn trích dẫn được sửa riêng trong commit UC04, không thay đổi cách tìm kiếm UC02. Khi cung cấp map snapshot, mọi chunk phải có snapshot tương ứng và quote phải khớp chính xác đoạn nội dung tại offsets. Test eval dùng snapshot giả lập tường minh, không gọi provider thật.

Commit UC04 kèm các module `fact_checker.py`, `claim_extraction.py`, `claim_report.py`, `evidence_policy.py`, `factcheck_policy.py`, `checker_retrieval.py` trong domain knowledge vì test lưu trữ tham chiếu checker của domain. Checker dùng index tạm, không ghi embeddings vào kho dùng chung. Bộ đánh giá admin, dataset và các luồng UC04 thử nghiệm khác vẫn ngoài phạm vi.
