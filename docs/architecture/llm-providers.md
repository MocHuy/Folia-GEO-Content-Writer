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
- **Thinking Mode & Cô lập Suy luận**:
  - Hỗ trợ bật/tắt thinking qua biến môi trường `UIT_LLM_QWEN_ENABLE_THINKING`.
  - Khi tắt: Client gửi tham số `chat_template_kwargs: {"enable_thinking": false}`.
  - Khi bật: Toàn bộ nội dung suy luận được cô lập triệt để:
    1. Trường `reasoning_content` độc lập trong cấu trúc response của message (nếu gateway trả về) bị loại bỏ hoàn toàn, không đưa vào `data` nghiệp vụ hay vết trace công khai.
    2. Các thẻ suy luận `<think>...</think>`, `<thought>...</thought>` hoặc thẻ mở chưa đóng trước khối JSON được bộ làm sạch `backend/llm/cleaner.py` bóc tách triệt để trước khi parse JSON.

### 2.3. Quy tắc chung của UIT Gateway
- **Token Limit**: Tối đa **32.768 token** cho mỗi request (**tổng input prompt + output completion**).
  - Do môi trường không tích hợp tokenizer trọng số nặng, client áp dụng giải thuật ước lượng bảo thủ (~1.8 ký tự/token cho văn bản đa ngữ Việt/Anh và cấu trúc JSON, cộng thêm overhead phân tách tin nhắn).
  - Nếu prompt vượt quá giới hạn tổng ngữ cảnh, client chủ động từ chối bằng lỗi `ProviderError(context_length_exceeded)` ngay lập tức mà không gửi request lãng phí ra mạng.
  - Client tự động co hẹp `max_tokens` yêu cầu để đảm bảo tổng `input + output + safety_reserve <= 32.768`.
- **Phạm vi mạng**: **Chỉ truy cập được trong mạng nội bộ UIT** (hoặc qua VPN nội bộ của trường).
- **Timeout**: Phía dịch vụ cho phép tối đa 20 phút. Phía ứng dụng đặt mặc định là 120s (có thể cấu hình qua `UIT_LLM_TIMEOUT`). Khi chạy ngoài mạng UIT, client ghi nhận lỗi rõ ràng: `Không kết nối được dịch vụ UIT LLM (chỉ truy cập được trong mạng nội bộ UIT); kiểm tra kết nối mạng.`.

---

## 3. Cấu hình Môi trường (`.env`) và Phân lập Credential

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

# Chế độ structured output: "json_object" (mặc định), "json_schema", hoặc "prompting"
UIT_LLM_RESPONSE_FORMAT=json_object

# Timeout đọc phản hồi (giây)
UIT_LLM_TIMEOUT=120
```

### Nguyên tắc Phân lập Định danh (Credential Isolation):
- Khi cấu hình `LLM_PROVIDER=uit`: Client **tuyệt đối không nhận hoặc gửi** khóa `UPSTAGE_API_KEY` sang UIT Gateway.
- Khi cấu hình `LLM_PROVIDER=upstage`: Client **tuyệt đối không nhận hoặc gửi** khóa `UIT_LLM_API_KEY` sang Upstage.
- Loại bỏ hoàn toàn silent fallback trong endpoint `/api/ai/test`: Khi người dùng truyền `model` không hợp lệ, backend trả mã lỗi 400 rõ ràng thay vì âm thầm chuyển về model mặc định.
- Che giấu an toàn thông tin nhạy cảm: Mọi exception hoặc log chẩn đoán đều được kiểm soát nghiêm ngặt, khóa API luôn được thay thế bằng nhãn `[REDACTED]`.

---

## 4. Xử lý Structured Output và Fallback có Giới hạn

Hệ thống GEO Content Writer Agent đòi hỏi tính toàn vẹn tuyệt đối về cấu trúc dữ liệu JSON Schema (bài viết, dàn ý, claim report, editor review). 

1. **Khả năng tương thích Gateway**: Hệ thống không giả định gateway đã hỗ trợ hoàn hảo `json_object` hay `json_schema`. Biến `UIT_LLM_RESPONSE_FORMAT` cho phép chuyển đổi giữa `json_object`, `json_schema` và `prompting`.
2. **Cơ chế Bounded Fallback**: Khi client gửi `response_format` nhưng gateway trả về HTTP 400 (do tham số chưa được hỗ trợ), client tự động loại bỏ `response_format` và thử lại ngay lập tức bằng JSON prompting trong system prompt.
3. **Schema Instruction Injection**: Schema JSON đầy đủ được chèn vào system prompt cùng chỉ dẫn nghiêm ngặt: `Chỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown`.
4. **Clean Code Fences & Think Tags**: Lớp cleaner tiền xử lý (`backend/llm/cleaner.py`) tự động loại bỏ markdown fences và think tags trước khi parse.
5. **Strict Schema Validation & Repair**: Backend luôn dùng `Draft202012Validator` đối soát ở tầng cuối. Nếu đầu ra sai schema, kích hoạt tối đa 2 vòng repair có kiểm soát bằng `repair_data()`.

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
Test suite bao gồm **24 ca kiểm thử chuyên biệt**, hoàn toàn offline qua `httpx.MockTransport`:
1. Định tuyến đúng URL và model mặc định cho Gemma và Qwen.
2. Chứng thực Bearer Token an toàn.
3. Bật/tắt thinking mode của Qwen đúng chuẩn `chat_template_kwargs`.
4. Chuyển đổi model linh hoạt bằng `client.for_model()`.
5. Bóc tách markdown code fence và `<think>`, `<thought>` tags.
6. Che giấu API key, không rò rỉ trong log hay HTTP errors.
7. Xử lý timeout và lỗi mất kết nối mạng nội bộ UIT.
8. Độc lập giữa Chat Key UIT và Upstage Embeddings.
9. Phân lập credential: UIT từ chối Upstage key, Upstage từ chối UIT key.
10. Phân vùng nghiêm ngặt khi cả 2 loại key cùng tồn tại trong môi trường.
11. Từ chối cấu hình khi base URL có định dạng hoặc scheme không hợp lệ.
12. Ngân sách token: Từ chối prompt vượt quá 32.768 token bằng mã `context_length_exceeded`.
13. Ngân sách token: Tự động co hẹp `max_tokens` của request không vượt trần 32.768.
14. Structured output fallback: Tự động thử lại khi gateway trả lỗi 400 không hỗ trợ `response_format`.
15. Cô lập trường `reasoning_content` và think tags khỏi kết quả nghiệp vụ.
16. Loại bỏ silent fallback tại `/api/ai/test` khi nhận model không hợp lệ (trả HTTP 400).
17. Mô phỏng luồng workflow repair đa bước: Thử lại thành công sau khi sửa lỗi schema.
