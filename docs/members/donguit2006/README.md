# Không gian Làm việc: Đặng Bá Đông

- **GitHub Username:** `donguit2006`
- **Domain Nghiệp vụ Chính:** **4. Editorial & Lifecycle**
- **Use Cases Phụ trách Chính:**
  - **UC-05:** Editor SEO-GEO độc lập (Editorial Critic Agent)
  - **UC-09:** Lịch nội dung và bộ nhớ dài hạn (Content Lifecycle & Queue)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Frontend UI Shell & Styling Layout:** [`src/styles/`](../../src/styles/), [`src/NotchedBottomBar.tsx`](../../src/NotchedBottomBar.tsx), [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx)

---

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Editor Agent Core** | [`backend/agent/editor.py`](../../backend/agent/editor.py) | Tác tử biên tập độc lập thực thi chấm điểm bản thảo theo checklist 15 tiêu chuẩn. |
| **Linting Validators** | [`backend/agent/validators.py`](../../backend/agent/validators.py) | Thuật toán kiểm tra trùng lặp cụm 8 từ liên tiếp (8-gram), cấu trúc Answer-First, FAQ, How-To. |
| **Lifecycle & Queue State** | [`backend/agent/content.py`](../../backend/agent/content.py), [`backend/storage/workspace.py`](../../backend/storage/workspace.py) | Quản lý chuyển đổi trạng thái bài viết (`draft`, `writing`, `review`, `published`) và tính toán `queueTotals`. |
| **Frontend Articles & Queue** | [`src/pages/Articles.tsx`](../../src/pages/Articles.tsx), [`src/pages/Home.tsx`](../../src/pages/Home.tsx) | Danh sách bài viết theo hàng đợi trạng thái, bộ lọc tìm kiếm và tổng quan workspace. |
| **Editor Inspector UI** | [`src/pages/ArticleDetail.tsx`](../../src/pages/ArticleDetail.tsx) (Editor Tab) | Panel hiển thị chi tiết 15 tiêu chí kiểm định, thanh điểm số tổng thể và cảnh báo vi phạm. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu 15 tiêu chí kiểm định SEO/GEO:** Nắm vững từng quy tắc kiểm duyệt, đặc biệt là thuật toán đếm chuỗi trùng lặp 8-gram để phát hiện dấu hiệu đạo văn hoặc lặp từ.
2. **Hiểu vai trò của Tác tử Độc lập (Independent Critic):** Giải thích tại sao Editor không thể là một phần trong prompt của Writer Agent mà bắt buộc phải chạy riêng biệt để đảm bảo tính khách quan.
3. **Hiểu quản trị hàng đợi trạng thái (State Lifecycle):** Giải thích cách tính toán `queueTotals` và mối liên kết giữa trạng thái bài viết với Server Approval Gate.

