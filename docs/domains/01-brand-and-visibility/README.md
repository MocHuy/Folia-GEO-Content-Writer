# Domain 1: Chiến lược Thương hiệu & Đo lường Hiển thị (Brand & Visibility)

**Thành viên Phụ trách Chính:** Đặng Bá Đông (`donguit2006`)

**Các Use Case Quản lý:**
- **UC-01:** [Báo cáo tiến độ và kiểm chứng](./bao-cao-uc-01.md)
- **UC-07:** Đo lường khả năng hiển thị AI (AI Visibility)

---

**Bàn giao N6** [Phân công N6](../../README.md#phân-công-n6) · [Báo cáo cá nhân](../../members/donguit2006/README.md) · [Chi tiết bàn giao N6.1](./n61-handoff.md)

Khi bàn giao UC-01 và UC-07, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |
| `backend/brand_brief.py`, `backend/brief_analysis.py` | Analyzer một bước/hai bước, provenance và thông tin thiếu | `backend/domains/brand/brand_brief.py`, `brief_analysis.py` | API dùng phân tích hai bước; các đường import cũ dùng facade | Giữ facade và nguyên lựa chọn analyzer; xem [chi tiết bàn giao](./n61-handoff.md) |
| `backend/brand_profiles.py` | `checked_profile`, `projection` | `backend/domains/brand/brand_service.py` | Wrapper trong adapter khi save/analyze/preview/activate | Giữ HTTP, quyền, repository/transaction, audit và invalidation; chưa xóa file cũ |

## 1. Mục tiêu Nghiệp vụ của Domain

Domain này chịu trách nhiệm cho giai đoạn đầu và giai đoạn đánh giá cuối cùng trong vòng đời nội dung:
1. **Nghiên cứu & Định vị Thương hiệu (UC-01):**
   - Phân tích văn bản giới thiệu/brief của thương hiệu để trích xuất có cấu trúc: Tên thương hiệu, ngành hàng, giá trị cốt lõi, danh sách sản phẩm/dịch vụ, đối thủ cạnh tranh và các từ khóa cấm/hướng dẫn bắt buộc.
   - Tự động sinh ra một tập hợp tối thiểu **30+ prompts** phản ánh nhu cầu tìm kiếm của người dùng mục tiêu.
   - Phân bổ cân đối theo 4 loại ý định tìm kiếm (Search Intents): Informational ($\ge 15\%$), Commercial ($\ge 15\%$), Transactional ($\ge 15\%$), Navigational ($\ge 15\%$).
   - Đảm bảo tỷ lệ nhắc trực tiếp thương hiệu $\le 10\%$ và chỉ xuất hiện ở nhóm Navigational.
   - Ứng dụng mô hình nhúng (Embedding) và thuật toán Cosine Similarity để lọc trùng ngữ nghĩa (Semantic Deduplication), loại bỏ các prompt tương tự nhau với ngưỡng runtime hiện tại $\ge 0.9$.
2. **Đo lường Khả năng Hiển thị AI (UC-07):**
   - Đo lường mức độ xuất hiện và sắc thái thương hiệu (Brand Sentiment & Visibility Rate) khi các công cụ tìm kiếm AI thế hệ mới (Answer Engines) phản hồi các câu hỏi của người dùng.
   - So sánh trực quan chỉ số hiển thị của bài viết trước và sau khi tối ưu hóa GEO.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/pages/PromptDedup.tsx`<br>`src/pages/Brand.tsx` | Hồ sơ thương hiệu và danh sách prompt. Phần đo UC-07 hiện có điểm vào API. |
| **API Endpoints** | `backend/api/routers/brand.py`<br>`backend/api/routers/prompts.py`<br>`backend/api/routers/visibility.py` | `POST /api/brand-profiles/analyze`, `POST /api/b04/runs`, `POST /api/visibility` |
| **Nghiệp vụ hồ sơ trong domain** | `backend/domains/brand/brand_brief.py`<br>`backend/domains/brand/brief_analysis.py`<br>`backend/domains/brand/brand_service.py` | Trích xuất một bước/hai bước, provenance, thông tin thiếu, sanitize và projection. API hồ sơ gọi domain, không tự kích hoạt hồ sơ. |
| **Nghiệp vụ prompt trong domain** | `backend/domains/brand/prompt_generation.py`<br>`backend/domains/brand/semantic_dedup.py`<br>`backend/domains/brand/prompt_refill.py`<br>`backend/domains/brand/prompt_review.py` | Sinh và kiểm quy tắc B03; embedding/cosine lọc trùng, lập kế hoạch bổ sung và review hữu hạn B04. Adapter B04 giữ HTTP, quyền và lưu trữ. |
| **Facade cũ giữ tương thích** | `backend/brand_brief.py`, `backend/brief_analysis.py`<br>`backend/prompt_generation.py`, `backend/semantic_dedup.py`<br>`backend/prompt_refill.py`, `backend/prompt_review.py` | Alias tới implementation domain, không giữ bản sao thuật toán; CLI/demo và caller cũ tiếp tục dùng được. `backend/brand_profiles.py` giữ wrapper sanitize/projection và adapter HTTP/repository/activation. |
| **Phép đếm từ khóa hiện có** | `backend/api/measurements.py` | Luồng cũ đếm từ khóa trên bài đã đăng và ghi lịch sử đo. |
| **Kiểm thử** | `backend/tests/test_brand_brief.py`<br>`backend/tests/test_prompt_generation.py`<br>`backend/tests/test_semantic_dedup.py`<br>`backend/tests/test_brand_visibility_contract.py` | Kiểm thử định dạng structured schema, ngưỡng intent tối thiểu, thuật toán dedup và hợp đồng đo lường |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

Để nghiệm thu hoàn chỉnh:
- Chuẩn bị tập dataset mẫu gồm **40 prompts** được gán nhãn thủ công (Gold labels) chia đều cho 4 nhóm intent để chứng minh thuật toán phân loại và dedup đạt độ chính xác cao.
