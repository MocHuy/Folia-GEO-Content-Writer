# Không gian Làm việc: Đặng Bá Đông

- **GitHub Username:** `donguit2006`
- **Domain Nghiệp vụ Chính:** **1. Brand & Visibility**
- **Use Cases Phụ trách Chính:**
  - **UC-01:** Phân tích thương hiệu và sinh tập prompt
  - **UC-07:** Đo lường khả năng hiển thị AI (AI Visibility)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Frontend UI Shell & Styling Layout:** [`src/styles.css`](../../../src/styles.css), [`src/WorkspaceNavigation.tsx`](../../../src/WorkspaceNavigation.tsx), [`src/features/dashboard/`](../../../src/features/dashboard/)

---

## Giao diện phụ trách

Trang chủ sau đăng nhập và hồ sơ người dùng. [Trang chủ](../../../src/features/dashboard/WorkspaceHome.tsx) · [Hồ sơ](../../../src/features/dashboard/Profile.tsx)

## Bàn giao N6.1

- [Báo cáo UC01](../../domains/01-brand-and-visibility/bao-cao-uc-01.md)
- [Bản đồ nghiệp vụ và cách kiểm tra](../../domains/01-brand-and-visibility/n61-handoff.md)

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Brand Brief Analysis** | [`backend/domains/brand/brand_brief.py`](../../../backend/domains/brand/brand_brief.py), [`brief_analysis.py`](../../../backend/domains/brand/brief_analysis.py), [`brand_service.py`](../../../backend/domains/brand/brand_service.py) | Trích xuất hồ sơ, provenance, thông tin thiếu, sanitize và projection; file cũ giữ facade. |
| **Prompt Generation** | [`backend/domains/brand/prompt_generation.py`](../../../backend/domains/brand/prompt_generation.py) | Sinh tối thiểu 30 prompt đủ 4 intent; file `backend/prompt_generation.py` giữ facade. |
| **Semantic Deduplication** | [`backend/domains/brand/semantic_dedup.py`](../../../backend/domains/brand/semantic_dedup.py), `prompt_refill.py`, `prompt_review.py` cùng domain | Cosine lọc trùng ngưỡng runtime $\ge 0.9$, bổ sung/review và kiểm lại hữu hạn; file cũ giữ facade. |
| **Visibility Measurement** | [`backend/api/measurements.py`](../../../backend/api/measurements.py) | Thử nghiệm đếm từ khóa hiện có. |
| **Frontend Brand & Prompts** | [`src/pages/PromptDedup.tsx`](../../../src/pages/PromptDedup.tsx), [`src/pages/Brand.tsx`](../../../src/pages/Brand.tsx) | Màn hình phân tích brand, giao diện sinh và lọc trùng prompt. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu thuật toán Semantic Deduplication:** Giải thích cách thức chuyển hóa văn bản thành vector embedding và công thức Cosine Similarity để lọc các câu hỏi có ý nghĩa tương đương.
2. **Hiểu quy tắc phân bổ 4 search intents:** Giải thích tại sao một chiến lược nội dung GEO cần đủ 4 intent và tại sao thương hiệu chỉ nên xuất hiện trực tiếp ở nhóm Navigational ($\le 10\%$).
3. **Hiểu phạm vi UC-07:** Giải thích dữ liệu đầu vào của phép đếm từ khóa hiện có và phần cần thêm để đo câu trả lời AI trước và sau.
