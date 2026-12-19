# Domain 4: Chất lượng Biên tập & Vòng đời Bài viết (Editorial & Lifecycle)

**Thành viên Phụ trách Chính:** Lai Mộc Huy (`MocHuy`)

**Các Use Case Quản lý:**
- **UC-05:** Editor SEO-GEO độc lập
- **UC-09:** Lịch nội dung và bộ nhớ dài hạn (Lifecycle & Queue Management)

---

**Bàn giao N6:** [Phân công N6](../../README.md#phân-công-n6) · [Báo cáo UC-05](bao-cao-uc-05.md) · [Báo cáo UC-09](bao-cao-uc-09.md) · [Hồ sơ cá nhân `MocHuy`](../../members/MocHuy/README.md)

Khi bàn giao UC-05 và UC-09, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |
| `backend/agent/editor.py` | `review_article`, rubric và schema nhận xét | [editor.py](../../../backend/domains/editorial/editor.py) xác định vị trí từ mã đoạn hoặc trích dẫn nguyên văn có đúng một chỗ khớp | Workflow, đánh giá model, demo và kiểm thử | Giữ bản cũ để đối chiếu. N6.6 rà sau khi ghép rồi có thể bỏ. |
| `backend/agent/validators.py` | `validate_article`, các luật kiểm bản thảo | [validators.py](../../../backend/domains/editorial/validators.py) tiếp quản bộ luật hiện tại | Workflow, API bài, bộ chạy offline, demo và kiểm thử | N6.6 rà sau khi ghép rồi có thể bỏ. |
| `backend/agent/similarity.py` | `compare_similarity`, phép so 8-gram | [similarity.py](../../../backend/domains/editorial/similarity.py) tiếp quản phép so trùng | Bộ luật domain và kiểm thử | N6.6 rà sau khi ghép rồi có thể bỏ. |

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
2. **Lịch nội dung và bộ nhớ thương hiệu (UC-09)** lập lịch 4 tuần từ bộ prompt UC-01, theo dõi checkpoint mỗi bài và dùng lại ghi nhớ biên tập. Xem [báo cáo UC-09](bao-cao-uc-09.md) để tra file, endpoint và bộ eval.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/features/articles/Articles.tsx`<br>`src/features/articles/ArticleDetail.tsx`<br>`src/features/articles/EditorPanel.tsx` | Danh sách bài, bộ lọc theo trạng thái và báo cáo Editor |
| **API Endpoints** | `backend/api/articles.py`<br>`backend/api/workspace.py` | `POST /api/articles/{id}/editor`<br>`GET /api/workspace` (`queueTotals`) |
| **Core Logic** | `backend/domains/editorial/editor.py`<br>`backend/domains/editorial/validators.py`<br>`backend/domains/editorial/similarity.py`<br>`backend/agent/content.py` | Rubric của Bé Cám, kiểm luật, so trùng lặp và quản lý trạng thái bài |
| **Kiểm thử** | `backend/tests/editorial/test_editor_v2.py`<br>`backend/tests/editorial/test_n4_validation.py`<br>`backend/tests/core/test_backend.py` | Kiểm thử tính điểm độc lập, ngưỡng 80 điểm, phát hiện lỗi lặp 8-gram và chuyển đổi trạng thái bài |

---

## 3. Đánh giá UC-05 và UC-09

[Báo cáo UC-05](bao-cao-uc-05.md) ghi bộ 10 bài lỗi và một bài đối chứng, cách đo phát hiện đúng vị trí và trạng thái nhãn chấm tay. [Báo cáo UC-09](bao-cao-uc-09.md#kiểm-chứng) ghi 8 ca offline, gồm tắt tiến trình giữa bài 3/8, và kịch bản ghi nhớ qua ba phiên với Bé Gạo.

