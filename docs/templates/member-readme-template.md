# Mẫu: Hướng dẫn Cá nhân & Phạm vi Phụ trách (Member README Template)

> **Hướng dẫn:** Thành viên sao chép nội dung này vào file `docs/members/<username>/README.md` và cập nhật thông tin tương ứng.

---

# Không gian Làm việc: [Họ và Tên Thành viên]

- **GitHub Username:** `[username]`
- **Domain Nghiệp vụ Chính:** `[Tên Domain]`
- **Use Cases Phụ trách Chính:** `[Ví dụ: UC-01, UC-07]`
- **Shared Modules Quản lý / Sử dụng:** `[Ví dụ: LLM Gateway]`

---

## 1. Phạm vi Trách nhiệm Cụ thể

### Use Cases Sở hữu Chính (Primary Ownership)
- **UC-[X]: [Tên Use Case]:**
  - Trách nhiệm: [Mô tả ngắn gọn trách nhiệm từ giao diện, API, logic backend đến dữ liệu]
  - Điểm cần hoàn thiện trước khi bảo vệ: [Liệt kê các việc còn lại]

### Phối hợp Kỹ thuật (Supporting Ownership)
- Phối hợp với ai: [Tên thành viên]
- Phạm vi hỗ trợ: [Ví dụ: Cung cấp API retrieval, nhận dữ liệu dàn ý...]

---

## 2. Bản đồ Học tập & Đọc Mã nguồn (Learning Roadmap)

Để giải thích lưu loát trước hội đồng giảng viên, thành viên cần đọc mã nguồn theo thứ tự sau:

1. **Bước 1 — Hiểu Hợp đồng Dữ liệu:**
   - Đọc file: `[Đường dẫn file contract liên quan]`
   - Mục tiêu: Nắm rõ cấu trúc dữ liệu đầu vào và đầu ra.
2. **Bước 2 — Hiểu Logic Nghiệp vụ:**
   - Đọc file: `[Đường dẫn file backend logic]`
   - Thuật toán cốt lõi cần giải thích: `[Tên thuật toán / cơ chế]`
3. **Bước 3 — Hiểu Giao tiếp API & State:**
   - Đọc file: `[Đường dẫn file API dispatcher / Frontend component]`
4. **Bước 4 — Hiểu Kiểm thử:**
   - Đọc và chạy file test: `[Đường dẫn file test]`

---

## 3. Bộ Câu hỏi Giảng viên Thường Hỏi & Chuẩn bị Trả lời

1. **Câu hỏi 1:** Tại sao em lại thiết kế thuật toán/luồng xử lý như thế này mà không dùng cách đơn giản hơn?
   - *Gợi ý trả lời:* [Chuẩn bị luận điểm kỹ thuật]
2. **Câu hỏi 2:** Trong trường hợp dữ liệu đầu vào bị lỗi hoặc mô hình AI bị ngắt kết nối thì module của em xử lý thế nào?
   - *Gợi ý trả lời:* [Giải thích cơ chế fallback / validation]

