# Không gian Làm việc: Đặng Bá Đông

- **GitHub Username:** `donguit2006`
- **Domain Nghiệp vụ Chính:** **1. Brand & Visibility**
- **Use Cases Phụ trách Chính:**
  - **UC-01:** Phân tích thương hiệu và sinh tập prompt
  - **UC-07:** Đo lường khả năng hiển thị AI (AI Visibility)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Frontend UI Shell & Styling Layout:** [`src/styles.css`](../../../src/styles.css), [`src/WorkspaceNavigation.tsx`](../../../src/WorkspaceNavigation.tsx), [`src/pages/Articles.tsx`](../../../src/pages/Articles.tsx)

---

## Bàn giao N6.1

Phạm vi UC-01 và UC-07. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/01-brand-and-visibility/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-01 | | | |
| UC-07 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Brand Brief Analysis** | [`backend/brand_brief.py`](../../../backend/brand_brief.py) | Trích xuất hồ sơ thương hiệu (BrandProfile) từ tài liệu giới thiệu thô. |
| **Prompt Generation** | [`backend/prompt_generation.py`](../../../backend/prompt_generation.py) | Tự động sinh tối thiểu 30 prompt phân bổ đủ 4 ý định tìm kiếm (Informational, Commercial, Transactional, Navigational). |
| **Semantic Deduplication** | [`backend/semantic_dedup.py`](../../../backend/semantic_dedup.py) | Thuật toán vector embedding và Cosine Similarity loại bỏ prompt trùng lặp ($\ge 0.85$). |
| **Visibility Measurement** | [`backend/api/measurements.py`](../../../backend/api/measurements.py) | Phép đếm từ khóa trên bài đã đăng. |
| **Frontend Brand & Prompts** | [`src/pages/PromptDedup.tsx`](../../../src/pages/PromptDedup.tsx), [`src/pages/Brand.tsx`](../../../src/pages/Brand.tsx) | Màn hình phân tích brand, giao diện sinh và lọc trùng prompt. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu thuật toán Semantic Deduplication:** Giải thích cách thức chuyển hóa văn bản thành vector embedding và công thức Cosine Similarity để lọc các câu hỏi có ý nghĩa tương đương.
2. **Hiểu quy tắc phân bổ 4 search intents:** Giải thích tại sao một chiến lược nội dung GEO cần đủ 4 intent và tại sao thương hiệu chỉ nên xuất hiện trực tiếp ở nhóm Navigational ($\le 10\%$).
3. **Hiểu phạm vi UC-07:** Giải thích dữ liệu đầu vào của phép đếm từ khóa hiện có và phần cần thêm để đo câu trả lời AI trước và sau.

