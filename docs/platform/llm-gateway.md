# Platform Foundation: Cổng Kết nối Mô hình Ngôn ngữ (LLM Gateway)

**Owner Kỹ thuật Chính:** Nguyễn Hữu Nghĩa (`huunghiac`)  
**Người Phối hợp:** Võ Thị Xuân Quỳnh (`wuindapoet`), Lai Mộc Huy (`MocHuy`)  
**Mã nguồn Triển khai:** [`backend/llm/client.py`](../../backend/llm/client.py), [`backend/llm/config.py`](../../backend/llm/config.py), [`backend/provider.py`](../../backend/provider.py)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

LLM Gateway đóng vai trò là tầng trừu tượng hóa duy nhất chịu trách nhiệm kết nối toàn bộ hệ thống Agent với các nhà cung cấp mô hình ngôn ngữ lớn bên ngoài. Gateway đảm bảo:
1. **Kết nối Nhà cung cấp Chính thức (UIT LLM Provider):** Hỗ trợ mô hình Gemma và Qwen thông qua giao thức chuẩn tương thích OpenAI (`/chat/completions`).
2. **Cơ chế Dự phòng (Offline Fallback & Stubs):** Khi chạy môi trường kiểm thử tự động hoặc demo không có mạng, Gateway tự động chuyển mạch sang các Stub Providers để thực thi các hợp đồng dữ liệu chuẩn mà không gây lỗi ứng dụng.
3. **Structured Output Enforcement:** Ép buộc định dạng phản hồi từ LLM tuân thủ nghiêm ngặt theo JSON Schema đã đăng ký, loại bỏ các hiện tượng sinh văn bản tự do ngoài quy cách.
4. **Quản trị Ngân sách & Giới hạn Token (Token Budget & Safety):**
   - Thiết lập `max_tokens` theo từng tác vụ.
   - Cơ chế Retry có số lần tối đa kèm xử lý lỗi an toàn (Safe Error Masking), không làm lộ API keys hoặc thông tin nội bộ hệ thống.

---

## 2. Các Module và Use Case Sử dụng

Toàn bộ các Domain nghiệp vụ đều gọi LLM thông qua Gateway này:
- **Domain 1 (Brand & Visibility):** UC-01 (Trích xuất BrandProfile và sinh Prompts), UC-07 (Đo lường AI Visibility).
- **Domain 2 (Knowledge & Verification):** UC-04 (Fact-Checker phân rã Claim).
- **Domain 3 (Authoring & Refresh):** UC-03 (Outline & Section Writing), UC-08 (Refresh).
- **Domain 4 (Editorial & Lifecycle):** UC-05 (Kiểm tra chất lượng văn phong).
- **Domain 5 (Publishing & Governance):** UC-06 (Sinh JSON-LD Schema).

---

## 3. Quy tắc Khi Sửa đổi hoặc Nâng cấp

- **Bất biến chữ ký gọi hàm:** Hàm `ai_client.generate(prompt, schema=...)` là interface chuẩn. Cấm thay đổi kiểu trả về nếu không có sự đồng thuận từ các Domain Owners.
- **Kiểm thử hợp đồng bắt buộc:** Sau khi cập nhật, phải chạy bộ kiểm thử:
  ```bash
  PYTHONPATH=. .venv/bin/pytest backend/tests/test_uit_llm_provider.py backend/tests/test_provider_*.py
  ```

