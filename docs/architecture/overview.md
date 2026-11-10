# Tổng quan Kiến trúc Hệ thống Folio GEO Agent

Tài liệu này cung cấp bức tranh toàn cảnh về kiến trúc hệ thống **Folio GEO Content Writer Agent** sau khi hoàn thành tích hợp toàn diện các khối tính năng N1–N5 và bộ adapter mô hình nội bộ **UIT LLM**.

---

## 1. Mục tiêu và Định vị Hệ thống

Folio là hệ thống Agentic AI hỗ trợ sáng tạo và kiểm duyệt nội dung tối ưu hóa cho công cụ tìm kiếm thế hệ mới (Generative Engine Optimization - GEO). Hệ thống vận hành theo nguyên tắc:
1. **Bảo toàn tính xác thực**: Không bịa đặt thông tin; mọi số liệu định lượng bắt buộc phải gắn với nguồn tin đáng tin cậy (Trust Tiers A/B/C).
2. **Quyền quyết định thuộc về con người (Human-in-the-loop)**: AI hỗ trợ lập dàn ý, viết nháp, phản biện fact-check và đề xuất gợi ý sửa đổi; việc duyệt xuất bản local hay đồng bộ lên CMS WordPress bắt buộc do biên tập viên xác nhận.
3. **Chống suy thoái dữ liệu (Immutable Audit Trail)**: Mọi snapshot nguồn web, phiên bản bài viết, phán quyết fact-check và nhật ký phê duyệt đều được lưu trữ bất biến trong SQLite.

---

## 2. Phân tách Trách nhiệm (Separation of Concerns)

| Tầng kiến trúc | Thư mục / File | Trách nhiệm chính |
|---|---|---|
| **API** (Giao tiếp HTTP) | `backend/app.py`, `backend/api/` | Định tuyến route, xác thực cookie phiên HttpOnly, giới hạn payload (64 KiB), serialize JSON an toàn |
| **Application** (Orchestration) | `backend/agent/workflow.py`, `backend/runtime.py` | Quản lý vòng đời bài viết, điều phối các agent qua từng stage, kiểm soát ngân sách lời gọi LLM |
| **Domain** (Business Logic) | `backend/agent/writer.py`, `backend/agent/editor.py`, `backend/agent/fact_checker.py`, `backend/agent/validators.py` | Kiểm tra luật SEO-GEO, phát hiện đạo văn n-gram, phán quyết claim theo chính sách bằng chứng, chấm điểm biên tập |
| **Infrastructure** (External Services) | `backend/llm/`, `backend/storage/`, `backend/research.py`, `backend/wordpress.py` | Kết nối UIT LLM (Gemma/Qwen), Upstage, Tavily Search, WordPress OAuth API, SQLite engine |
| **Frontend Features** (UI Nghiệp vụ) | `src/features/articles/`, `src/features/brand-brief/`, `src/features/prompt-generation/`, `src/pages/` | Giao diện tương tác người dùng theo từng mảng nghiệp vụ chuyên biệt |
| **Shared** (Dùng chung) | `backend/auth.py`, `src/types.ts`, `backend/contracts/` | RBAC phân quyền 3 vai trò, hệ thống TypeScript types, JSON Schema contracts |
| **Tests** (Kiểm chứng hành vi) | `backend/tests/`, `scripts/` | 892 unit/integration tests tự động (bao gồm 24 tests cho UIT LLM), bộ đánh giá offline evaluation suite (`npm run eval`) |

---

## 3. Đánh giá Cấu trúc Mã nguồn & Lộ trình Tái cấu trúc

Hiện tại, mã nguồn backend đang có một số module tập trung trực tiếp tại thư mục gốc `backend/` do lịch sử phát triển song song của 5 thành viên (N1–N5). Dưới đây là đánh giá khách quan và đề xuất chuẩn hóa theo Domain-Driven Design (DDD):

| Cấu trúc hiện tại | Vấn đề thực tế | Cấu trúc đề xuất | Lợi ích | Rủi ro di chuyển | Mức ưu tiên |
|---|---|---|---|---|---|
| Các module rải rác ở `backend/*.py` (`brand_brief.py`, `brief_analysis.py`, `prompt_generation.py`, `semantic_dedup.py`) | Khó phân biệt ranh giới giữa Domain logic và API adapter của từng thành viên | Gom thành `backend/domains/brand/` | Gom cụm module theo UC-01, dễ gán trách nhiệm bảo trì cho N2 | Có thể ảnh hưởng đường dẫn import trong các file test cũ | **Trung bình** (Nên tách PR riêng) |
| Module nghiên cứu nguồn nằm tại `backend/research.py`, `research_fetch.py`, `source_repository.py` | Tách biệt với thư mục `backend/retrieval/` dù cùng phục vụ UC-02 | Gom thành `backend/domains/research/` | Đóng gói toàn bộ vòng đời nguồn tin và retrieval vào một domain duy nhất | Ảnh hưởng đường dẫn cơ sở dữ liệu và import của N3 | **Thấp** (Hiện tại cấu trúc retrieval đã ổn định) |
| Module LLM Client ban đầu nằm lẫn trong `backend/provider.py` | Trộn lẫn giữa cấu hình gateway HTTP và luật validate schema | **Đã tái cấu trúc**: Tách ra `backend/llm/` (`config.py`, `client.py`, `cleaner.py`) | Độc lập provider UIT/Upstage, mở rộng model mới không sửa logic nghiệp vụ | Rủi ro rất thấp nhờ facade `configured_client` tương thích ngược | **Hoàn thành (P1)** |
| Luồng phê duyệt và WordPress nằm tại `backend/agent/content.py`, `backend/wordpress.py`, `backend/n5_wordpress.py` | Logic kiểm duyệt server gate nằm chung với tiện ích bài viết | Gom thành `backend/domains/publishing/` | Làm nổi bật cổng kiểm duyệt nghiêm ngặt của UC-10 | Cần kiểm tra kỹ lưỡng các route webhook/callback OAuth | **Thấp** (Nên giữ ổn định cho kỳ chấm điểm) |

---

## 4. Nguyên tắc Refactor Tối thiểu & An toàn

Để bảo vệ độ tin cậy tuyệt đối của codebase và không gây hồi quy (regression) trước khi nghiệm thu:
1. **Không di chuyển hàng loạt file**: Mọi thay đổi tái cấu trúc lớn được đưa vào danh sách kế hoạch PR tiếp theo, không thực hiện vội vã.
2. **Không thay đổi API contract hoặc Database Schema**: Các endpoint `/api/*` và bảng SQLite hiện hành được duy trì nguyên trạng.
3. **Bảo toàn kết quả kiểm thử**: Mọi chỉnh sửa phải luôn đảm bảo 892/892 tests pass, build pass và eval pass.
