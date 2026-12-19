# Platform Foundation: Cổng Kết nối Mô hình Ngôn ngữ (LLM Gateway)

**Owner Kỹ thuật Chính:** Nguyễn Hữu Nghĩa (`huunghiac`)  
**Người Phối hợp:** Võ Thị Xuân Quỳnh (`wuindapoet`), Lai Mộc Huy (`MocHuy`)  
**Mã nguồn Triển khai:** [`backend/llm/client.py`](../../backend/llm/client.py), [`backend/llm/config.py`](../../backend/llm/config.py), [`backend/llm/provider.py`](../../backend/llm/provider.py)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

LLM Gateway đóng vai trò là tầng trừu tượng hóa duy nhất chịu trách nhiệm kết nối toàn bộ hệ thống Agent với các nhà cung cấp mô hình ngôn ngữ lớn bên ngoài. Gateway đảm bảo:
1. **Kết nối Nhà cung cấp Chính thức (UIT LLM Provider):** Hỗ trợ mô hình Gemma và Qwen thông qua giao thức chuẩn tương thích OpenAI (`/chat/completions`).
2. **Kiểm thử offline:** Tests/demo chủ động inject stub hoặc `MockTransport`. Cấu hình thiếu và lỗi provider được báo rõ, không tự chuyển thành kết quả fixture thành công.
3. **Structured output:** Yêu cầu JSON theo cấu hình provider và kiểm tra đầu ra bằng JSON Schema. Đầu ra sai bị báo lỗi; một số workflow có bước sửa lại trong giới hạn.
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

- **Hợp đồng gọi hàm:** `Client.json(system, user, schema, name, maxTokens=...)` là interface hiện tại. Giữ tương thích chữ ký và dữ liệu trả về khi thay đổi; phối hợp với Domain Owners nếu cần thay đổi contract.
- **Kiểm thử hợp đồng bắt buộc:** Sau khi cập nhật, phải chạy bộ kiểm thử:
  ```bash
  PYTHONPATH=. .venv/bin/pytest backend/tests/llm/test_uit_llm_provider.py backend/tests/llm/test_provider_*.py
  ```


## 4. Cấu hình và kết quả rà soát

Cấu hình chat dùng `LLM_PROVIDER`, `BASE_URL`, `MODEL` và `API_KEY`. Riêng chat Upstage tại endpoint HTTPS chính thức có thể dùng `UPSTAGE_API_KEY` thay `API_KEY`; embedding Upstage vẫn chỉ dùng `UPSTAGE_API_KEY`. Các CLI trial N2 vẫn sử dụng cấu hình Upstage riêng. Xem [cấu hình chi tiết](../architecture/llm-providers.md) và [kết quả rà soát offline đợt B](../members/huunghiac/notes/B-gateway.md). Không đưa khóa thật vào tài liệu hoặc Git.
