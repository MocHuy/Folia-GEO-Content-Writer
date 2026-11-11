# Không gian Làm việc: Nguyễn Hữu Nghĩa

- **GitHub Username:** `huunghiac`
- **Domain Nghiệp vụ Chính:** **1. Brand & Visibility**
- **Use Cases Phụ trách Chính:**
  - **UC-01:** Phân tích thương hiệu và sinh tập prompt
  - **UC-07:** Đo lường khả năng hiển thị AI (AI Visibility)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **LLM Gateway & Client:** [`backend/llm/client.py`](../../backend/llm/client.py), [`backend/llm/config.py`](../../backend/llm/config.py), [`backend/provider.py`](../../backend/provider.py)

---

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Brand Brief Analysis** | [`backend/brand_brief.py`](../../backend/brand_brief.py) | Trích xuất hồ sơ thương hiệu (BrandProfile) từ tài liệu giới thiệu thô. |
| **Prompt Generation** | [`backend/prompt_generation.py`](../../backend/prompt_generation.py) | Tự động sinh tối thiểu 30 prompt phân bổ đủ 4 ý định tìm kiếm (Informational, Commercial, Transactional, Navigational). |
| **Semantic Deduplication** | [`backend/semantic_dedup.py`](../../backend/semantic_dedup.py) | Thuật toán vector embedding và Cosine Similarity loại bỏ prompt trùng lặp ($\ge 0.85$). |
| **Visibility Measurement** | [`backend/api/measurements.py`](../../backend/api/measurements.py) | Đo lường tỷ lệ xuất hiện của thương hiệu khi Answer Engine trả lời các câu hỏi. |
| **Frontend Brand & Prompts** | [`src/pages/PromptDedup.tsx`](../../src/pages/PromptDedup.tsx), [`src/pages/Brand.tsx`](../../src/pages/Brand.tsx) | Màn hình phân tích brand, giao diện sinh và lọc trùng prompt. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu thuật toán Semantic Deduplication:** Giải thích cách thức chuyển hóa văn bản thành vector embedding và công thức Cosine Similarity để lọc các câu hỏi có ý nghĩa tương đương.
2. **Hiểu quy tắc phân bổ 4 search intents:** Giải thích tại sao một chiến lược nội dung GEO cần đủ 4 intent và tại sao thương hiệu chỉ nên xuất hiện trực tiếp ở nhóm Navigational ($\le 10\%$).
3. **Hiểu cơ chế LLM Gateway:** Giải thích cách thức Gateway chuyển mạch giữa UIT LLM Provider (Gemma/Qwen) và các offline mock stubs.

