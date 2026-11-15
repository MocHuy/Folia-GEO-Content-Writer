# Domain 4: Chất lượng Biên tập & Vòng đời Bài viết (Editorial & Lifecycle)

**Thành viên Phụ trách Chính:** Lai Mộc Huy (`MocHuy`)

**Các Use Case Quản lý:**
- **UC-05:** Editor SEO-GEO độc lập
- **UC-09:** Lịch nội dung và bộ nhớ dài hạn (Lifecycle & Queue Management)

---

**Bàn giao N6** [N6.4 · Biên tập và vòng đời bài viết](../../project/n6-ban-giao-nghiep-vu.md) · [Báo cáo cá nhân](../../members/MocHuy/README.md)

Khi bàn giao UC-05 và UC-09, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |

## 1. Mục tiêu Nghiệp vụ của Domain

Domain này đóng vai trò là "Ban biên tập kiểm duyệt chất lượng" trước khi nội dung được đưa vào luồng phê duyệt:
1. **Editor Độc lập 15 Tiêu chí (UC-05):**
   - Vận hành như một Tác tử Độc lập (Independent Critic Agent), tách biệt hoàn toàn với Writer Agent.
   - Kiểm định bản thảo dựa trên **Checklist 15 tiêu chuẩn chất lượng SEO & GEO**:
     1. Tuân thủ mô hình Answer-First ở các tiêu đề phụ.
     2. Đầy đủ phần câu hỏi thường gặp (FAQ) có câu trả lời rõ ràng.
     3. Đầy đủ các bước hướng dẫn cụ thể (How-To steps) nếu bài dạng hướng dẫn.
     4. Tỷ lệ trùng lặp cụm 8 từ liên tiếp (8-gram repetition) dưới $5\%$.
     5. Độ dài bài viết nằm trong khoảng quy chuẩn (800 - 2.000 từ).
     6. Đúng cấu trúc phân cấp thẻ H1, H2, H3.
     7. Mật độ từ khóa mục tiêu tự nhiên, không nhồi nhét.
     8. Sự hiện diện của trích dẫn nguồn cho các phát biểu quan trọng.
     9. Không chứa từ ngữ cấm hoặc vi phạm hướng dẫn thương hiệu.
     10. Tính nhất quán trong đại từ xưng hô thương hiệu.
     11. Tỷ lệ đọc hiểu dễ tiếp cận (Readability score).
     12. Đoạn văn không quá dài (dưới 150 từ/đoạn).
     13. Tiêu đề H1 súc tích, hấp dẫn.
     14. Meta description gợi mở, chuẩn độ dài.
     15. Phân bổ các liên kết nội bộ/ngoài hợp lý.
   - Chấm điểm bài viết trên thang điểm 100. Đạt tối thiểu **80/100** mới đủ điều kiện gửi duyệt.
2. **Quản lý Vòng đời & Hàng đợi Bài viết (UC-09):**
   - Theo dõi trạng thái tiến trình của toàn bộ bài viết trong workspace: `draft` $\rightarrow$ `writing` $\rightarrow$ `checking` $\rightarrow$ `review` $\rightarrow$ `published` / `rejected`.
   - Tính toán các chỉ số thống kê hàng đợi (`queueTotals`) hiển thị trực quan cho người dùng.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/pages/Articles.tsx`<br>`src/pages/ArticleDetail.tsx`<br>`src/features/articles/EditorPanel.tsx` | Danh sách bài, bộ lọc theo trạng thái và báo cáo Editor |
| **API Endpoints** | `backend/api/articles.py`<br>`backend/api/workspace.py` | `POST /api/articles/{id}/editor`<br>`GET /api/workspace` (`queueTotals`) |
| **Core Logic** | `backend/agent/editor.py`<br>`backend/agent/validators.py`<br>`backend/agent/content.py` | Bộ quy tắc chấm điểm (rule engine), validator kiểm tra cú pháp và độ lặp từ, quản lý trạng thái bài |
| **Kiểm thử** | `backend/tests/test_editor_v2.py`<br>`backend/tests/test_n4_validation.py`<br>`backend/tests/test_backend.py` | Kiểm thử tính điểm độc lập, ngưỡng 80 điểm, phát hiện lỗi lặp 8-gram và chuyển đổi trạng thái bài |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

- **Bảng chấm điểm thực nghiệm đối chiếu trên 10 bài viết mẫu:** So sánh điểm số tự động của Editor Agent với kết quả đánh giá thủ công của con người để chứng minh tính khách quan và tin cậy của thuật toán chấm điểm.

