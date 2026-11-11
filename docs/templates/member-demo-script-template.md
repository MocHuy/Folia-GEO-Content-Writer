# Mẫu: Kịch bản Demo & Vấn đáp Bảo vệ (Member Demo Script Template)

> **Hướng dẫn:** Thành viên sử dụng file này để xây dựng kịch bản trình diễn độc lập 5-7 phút cho Use Case của mình trước hội đồng.

---

# Kịch bản Demo: [Họ và Tên Thành viên] — [Tên Vai trò Nghiệp vụ]

## 1. Thông số Thiết lập Môi trường Demo
- **Tài khoản đăng nhập demo:** `[writer / reviewer / admin]`
- **Dữ liệu chuẩn bị sẵn:** [Ví dụ: Tên thương hiệu mẫu, bài viết mẫu có sẵn]

---

## 2. Kịch bản Trình diễn Từng Bước (Step-by-Step Flow)

### Bước 1: [Tên thao tác, ví dụ: Nhập hồ sơ và kích hoạt Agent]
- **Thao tác trên giao diện:** [Mô tả nút bấm, ô nhập liệu]
- **Hiện tượng quan sát được:** [Thanh tiến trình, log hệ thống, thông báo]
- **Lời giải thích cho giảng viên:** 
  > *"Kính thưa thầy/cô, khi em bấm nút này, hệ thống sẽ gửi request POST tới endpoint... Ở phía backend, module... sẽ thực thi thuật toán... để..."*

### Bước 2: [Tên thao tác, ví dụ: Quan sát kết quả và phát hiện lỗi]
- **Thao tác trên giao diện:** ...
- **Hiện tượng quan sát được:** ...
- **Lời giải thích cho giảng viên:** ...

### Bước 3: [Tên thao tác, ví dụ: Kiểm tra trường hợp ngoại lệ (Edge Case Demo)]
- **Thao tác cố tình gây lỗi:** [Ví dụ: Cố tình nhập số liệu không có nguồn trích dẫn]
- **Phản ứng của hệ thống:** Hệ thống hiển thị cảnh báo, Server Gate lập tức chặn lại và không cho phép xuất bản.
- **Lời giải thích cho giảng viên:**
  > *"Đây là cơ chế kiểm soát an toàn của nhóm nhằm ngăn chặn hiện tượng AI bịa đặt thông tin (hallucination)..."*

---

## 3. Danh sách Câu hỏi Phản biện Giảng viên & Phương án Trả lời

1. **Giảng viên:** *"Tại sao hệ thống của em không gọi trực tiếp ChatGPT/OpenAI mà lại phải qua một tầng Agent phức tạp như vậy?"*
   - **Trả lời:** [Trình bày về tính kiểm chứng, trích dẫn nguồn, an toàn dữ liệu và tối ưu hóa GEO...]

2. **Giảng viên:** *"Nếu có 2 người cùng thao tác trên bài viết này cùng lúc thì điều gì sẽ xảy ra?"*
   - **Trả lời:** [Trình bày về cơ chế Optimistic Locking qua revisionId và thread-safe SQLite lock...]

