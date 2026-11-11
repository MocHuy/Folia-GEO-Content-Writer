# Domain 1: Chiến lược Thương hiệu & Đo lường Hiển thị (Brand & Visibility)

**Thành viên Phụ trách Chính:** Nguyễn Hữu Nghĩa (`huunghiac`)  
**Các Use Case Quản lý:**
- **UC-01:** Phân tích thương hiệu và sinh tập prompt
- **UC-07:** Đo lường khả năng hiển thị AI (AI Visibility)

---

## 1. Mục tiêu Nghiệp vụ của Domain

Domain này chịu trách nhiệm cho giai đoạn đầu và giai đoạn đánh giá cuối cùng trong vòng đời nội dung:
1. **Nghiên cứu & Định vị Thương hiệu (UC-01):**
   - Phân tích văn bản giới thiệu/brief của thương hiệu để trích xuất có cấu trúc: Tên thương hiệu, ngành hàng, giá trị cốt lõi, danh sách sản phẩm/dịch vụ, đối thủ cạnh tranh và các từ khóa cấm/hướng dẫn bắt buộc.
   - Tự động sinh ra một tập hợp tối thiểu **30+ prompts** phản ánh nhu cầu tìm kiếm của người dùng mục tiêu.
   - Phân bổ cân đối theo 4 loại ý định tìm kiếm (Search Intents): Informational ($\ge 15\%$), Commercial ($\ge 15\%$), Transactional ($\ge 15\%$), Navigational ($\ge 15\%$).
   - Đảm bảo tỷ lệ nhắc trực tiếp thương hiệu $\le 10\%$ và chỉ xuất hiện ở nhóm Navigational.
   - Ứng dụng mô hình nhúng (Embedding) và thuật toán Cosine Similarity để lọc trùng ngữ nghĩa (Semantic Deduplication), loại bỏ các prompt tương tự nhau với ngưỡng tương đồng $\ge 0.85$.
2. **Đo lường Khả năng Hiển thị AI (UC-07):**
   - Đo lường mức độ xuất hiện và sắc thái thương hiệu (Brand Sentiment & Visibility Rate) khi các công cụ tìm kiếm AI thế hệ mới (Answer Engines) phản hồi các câu hỏi của người dùng.
   - So sánh trực quan chỉ số hiển thị của bài viết trước và sau khi tối ưu hóa GEO.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/pages/PromptDedup.tsx`<br>`src/pages/Brand.tsx`<br>`src/pages/Visibility.tsx` | Màn hình nhập hồ sơ thương hiệu, danh sách prompt theo 4 intent, bảng kết quả đo lường visibility |
| **API Endpoints** | `backend/brand_profiles.py`<br>`backend/app.py` | `POST /api/brand-profiles/analyze`<br>`POST /api/b04/prompts/generate`<br>`POST /api/b04/prompts/dedup`<br>`POST /api/visibility` |
| **Core Logic** | `backend/brand_brief.py`<br>`backend/prompt_generation.py`<br>`backend/semantic_dedup.py`<br>`backend/api/measurements.py` | Phân tích thực thể qua LLM, thuật toán sinh prompt phân loại intent, tính cosine similarity qua vector embedding |
| **Kiểm thử** | `backend/tests/test_brand_brief.py`<br>`backend/tests/test_prompt_generation.py`<br>`backend/tests/test_semantic_dedup.py`<br>`backend/tests/test_brand_visibility_contract.py` | Kiểm thử định dạng structured schema, ngưỡng intent tối thiểu, thuật toán dedup và hợp đồng đo lường |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

Để nghiệm thu hoàn chỉnh:
- Chuẩn bị tập dataset mẫu gồm **40 prompts** được gán nhãn thủ công (Gold labels) chia đều cho 4 nhóm intent để chứng minh thuật toán phân loại và dedup đạt độ chính xác cao.

