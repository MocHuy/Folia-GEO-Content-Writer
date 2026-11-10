# Hướng dẫn và Kiến trúc LLM Provider: UIT LLM & Upstage

Tài liệu này đặc tả kiến trúc tích hợp nhà cung cấp mô hình ngôn ngữ lớn (LLM Provider), tập trung vào hai mô hình nội bộ của **Trường Đại học Công nghệ Thông tin (ĐHQG-HCM)** và khả năng tương thích ngược với **Upstage / OpenAI-compatible gateways**.

---

## 1. Tổng quan Kiến trúc (`backend/llm/`)

Hệ thống quản lý LLM được tách biệt thành package `backend/llm/` độc lập, vừa đảm bảo tính module hóa, vừa duy trì contract `Client.json()` tương thích 100% với toàn bộ workflow hiện hữu:

```text
[HTTP Endpoints / Workflows]
     │
     ▼
backend.provider.configured_client(config)
     │
     ▼
backend.llm.config.resolve_llm_config(config) ──► Nhận diện Provider (UIT / Upstage / Generic)
     │
     ▼
backend.llm.client.Client ──► Quản lý Multi-model, Endpoints, Timeout, Budget
     │
     ├── Gemma 4 (26B)   ──► https://llm.uit.edu.vn/gemma/v1/chat/completions
     └── Qwen 3.8 (27B)  ──► https://llm.uit.edu.vn/qwen/v1/chat/completions
```

### Các thành phần chính:
- **`backend/llm/config.py`**: Khai báo `ModelSpec`, giải quyết cấu hình môi trường qua `resolve_llm_config()`, quản lý danh sách models và tham số đặc thù.
- **`backend/llm/client.py`**: Lớp `Client` thực thi gọi HTTP bằng `httpx.Client`, quản lý retry lỗi mạng tạm thời, kiểm soát token budget, ánh xạ lỗi sang `ProviderError`.
- **`backend/llm/cleaner.py`**: Tiền xử lý kết quả thô từ mô hình: bóc tách thẻ suy luận `<think>...</think>`, loại bỏ markdown code fences (````json ... ````) trước khi đưa vào JSON parser.
- **`backend/provider.py`**: Facade tương thích giữ các hàm validator contract (`validate()`, `repair_data()`, `safe_schema_issues()`, `provider_request_schema()`).

---

## 2. Thông số hai mô hình UIT LLM

Hệ thống UIT cung cấp giao diện tương thích OpenAI API (`/chat/completions`, `/models`) với chứng thực Bearer Token:

### 2.1. Gemma 4 (26B)
- **Model ID**: `gemma-4-26b`
- **Base URL**: `https://llm.uit.edu.vn/gemma/v1`
- **Đặc tính**: Tốc độ phản hồi nhanh, tiêu thụ ít tài nguyên, phù hợp cho trích xuất thông tin ngắn, sinh tiêu đề/từ khóa, phân tích dàn ý cơ bản.
- **Thinking Mode**: Không áp dụng.

### 2.2. Qwen 3.8 (27B)
- **Model ID**: `qwen3.8-27b`
- **Base URL**: `https://llm.uit.edu.vn/qwen/v1`
- **Đặc tính**: Khả năng suy luận đa bước, lập luận logic phức tạp, phù hợp cho đối chiếu bằng chứng (Fact-checker) và kiểm tra biên tập toàn bài (Editor).
- **Thinking Mode**: Mặc định gateway bật thinking. Folio hỗ trợ cấu hình bật/tắt qua `UIT_LLM_QWEN_ENABLE_THINKING`.
  - Khi tắt thinking: Client gửi body JSON:
    ```json
    {
      "model": "qwen3.8-27b",
      "chat_template_kwargs": {
        "enable_thinking": false
      }
    }
    ```
  - Khi bật thinking: Client gửi `enable_thinking: true`. Khối suy luận `<think>...</think>` hoặc `reasoning_content` được bộ lọc `backend/llm/cleaner.py` tự động tách biệt, không đưa vào kết quả nghiệp vụ hoặc trace công khai.

### 2.3. Quy tắc chung của UIT Gateway
- **Token Limit**: Tối đa **32.768 token** cho mỗi request (tổng input + output). Client tự động kiểm soát và giới hạn `max_tokens` không vượt quá trần này.
- **Phạm vi mạng**: **Chỉ truy cập được trong mạng nội bộ UIT** (hoặc qua VPN nội bộ của trường).
- **Timeout**: Phía dịch vụ cho phép tối đa 20 phút. Phía ứng dụng đặt mặc định là 120s (có thể cấu hình qua `UIT_LLM_TIMEOUT`). Khi chạy ngoài mạng UIT, client ghi nhận lỗi rõ ràng: `Không kết nối được dịch vụ UIT LLM (chỉ truy cập được trong mạng nội bộ UIT)`.

---

## 3. Cấu hình Môi trường (`.env`)

Để kích hoạt UIT LLM, khai báo các biến trong file `.env` (xem `.env.example`):

```dotenv
# Bật provider UIT
LLM_PROVIDER=uit

# Khóa API UIT (bảo mật, không commit lên git)
UIT_LLM_API_KEY=your_uit_api_key_here

# Mô hình mặc định (gemma-4-26b hoặc qwen3.8-27b)
UIT_LLM_DEFAULT_MODEL=gemma-4-26b

# Endpoints chính thức của UIT
UIT_LLM_GEMMA_BASE_URL=https://llm.uit.edu.vn/gemma/v1
UIT_LLM_QWEN_BASE_URL=https://llm.uit.edu.vn/qwen/v1

# Cấu hình suy luận Qwen (mặc định false để phản hồi nhanh và đúng JSON schema)
UIT_LLM_QWEN_ENABLE_THINKING=false

# Timeout đọc phản hồi (giây)
UIT_LLM_TIMEOUT=120
```

### Chuyển đổi linh hoạt giữa UIT và Upstage:
- Nếu đặt `LLM_PROVIDER=uit` hoặc có `UIT_LLM_API_KEY`: Hệ thống kích hoạt UIT LLM với 2 model `gemma-4-26b` và `qwen3.8-27b`.
- Nếu đặt `LLM_PROVIDER=upstage` hoặc chỉ có `UPSTAGE_API_KEY`: Hệ thống chuyển sang Upstage (`solar-mini4`, `solar-pro4`).

---

## 4. Xử lý Structured Output và Bảo vệ Contract

Hệ thống GEO Content Writer Agent đòi hỏi tính toàn vẹn tuyệt đối về cấu trúc dữ liệu JSON Schema (bài viết, dàn ý, claim report, editor review). 

1. **JSON Object Mode**: UIT Gateway nhận tham số `"response_format": {"type": "json_object"}`.
2. **Schema Instruction Injection**: Schema đầy đủ được inject vào system prompt cùng chỉ dẫn nghiêm ngặt: `Chỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown`.
3. **Clean Code Fences & Think Tags**: Ngay cả khi mô hình trả về markdown code block (````json ... ````) hoặc kèm `<think>`, lớp cleaner tiền xử lý đưa về chuỗi JSON chuẩn.
4. **Strict Schema Validation**: Luôn dùng `Draft202012Validator` đối soát ở backend. Tuyệt đối không cho phép dữ liệu sai lệch contract đi tiếp vào hệ thống.
5. **Bounded Repair**: Nếu JSON parse lỗi hoặc sai schema, kích hoạt tối đa 2 vòng repair có kiểm soát bằng `repair_data()`.

---

## 5. Tách biệt Độc lập Embedding Provider

> [!IMPORTANT]
> Tài liệu kỹ thuật của UIT Gateway chỉ xác nhận hỗ trợ endpoints Chat Completions (`/chat/completions`) và Models (`/models`). Không có endpoint tạo embeddings.

- Khóa `UIT_LLM_API_KEY` **tuyệt đối không được dùng** để gọi embedding của Upstage.
- Module `UpstageEmbeddings` trong `backend/embedding_provider.py` chỉ hoạt động khi có biến `UPSTAGE_API_KEY`.
- Nếu không có `UPSTAGE_API_KEY`, hệ thống báo trạng thái unconfigured cho embedding thay vì gây lỗi sập server (đã xử lý lỗi `key` NameError trong `backend/__main__.py`).

---

## 6. Kiểm thử và Xác minh

### Chạy Unit Test Offline (MockTransport)
```bash
pytest backend/tests/test_uit_llm_provider.py -v
```
Test suite bao gồm 14 ca kiểm thử chuyên biệt:
- Định tuyến đúng URL và model cho Gemma và Qwen.
- Chứng thực Bearer Token an toàn.
- Bật/tắt thinking mode của Qwen đúng chuẩn `chat_template_kwargs`.
- Chuyển đổi model linh hoạt bằng `client.for_model()`.
- Bóc tách markdown code fence và `<think>` tags.
- Che giấu API key, không rò rỉ trong log hay HTTP errors.
- Xử lý timeout và mạng nội bộ không truy cập được.
- Độc lập giữa Chat Key UIT và Upstage Embeddings.
