# Đợt B — Rà soát LLM Gateway

Ngày: 15/11/2026. Phạm vi là cấu hình, hợp đồng `Client.json` và xử lý lỗi offline; không gọi provider thật, không đọc khóa thật và không chứng nhận chất lượng đầu ra của model.

## Cấu hình và điểm tích hợp

- Chat đi qua `configured_client` / `Client`: `LLM_PROVIDER`, `BASE_URL`, `API_KEY`, `MODEL`; các tùy chọn model, endpoint và giới hạn mô tả tại [cấu hình LLM](../../../architecture/llm-providers.md). `API_KEY` dùng chung cho các endpoint chat được cấu hình; chỉ khai báo endpoint tin cậy.
- Embedding Upstage dùng `UPSTAGE_API_KEY`, độc lập với khóa chat. Không dùng khóa này để tự cấu hình chat và ngược lại.
- CLI `backend.tools.trials.brief_trial`, `backend.tools.trials.prompt_trial`, `backend.tools.trials.semantic_dedup_trial` có cấu hình Upstage riêng trong môi trường tiến trình (`UPSTAGE_API_KEY`, `UPSTAGE_MODEL`, `UPSTAGE_BASE_URL` tùy lệnh); không mặc định chuyển sang bộ biến chat. Không giả định các CLI này tự đọc `.env`.
- Các caller và workflow giữ hợp đồng `Client.json(system, user, schema, name, maxTokens=...)`; hỗ trợ chuyển model qua registry và budget theo workflow. Rà code cùng các test tích hợp được liệt kê bên dưới; không suy diễn rằng mọi luồng N2/N3/N4/N5 đã được nghiệm thu đầu cuối.

Ví dụ cấu hình chat tối thiểu, điền trong môi trường riêng hoặc `.env` local được Git bỏ qua:

```dotenv
LLM_PROVIDER=uit
BASE_URL=<endpoint-chat-cua-nhom>
API_KEY=<khoa-chat-cua-ban>
MODEL=<ten-model-duoc-cap>
```

Thay các giá trị bằng cấu hình thực tế khi chạy thật; không commit hoặc gửi khóa. Chạy offline dưới đây không cần cấu hình này.

## Ma trận rà soát

| Tình huống | Kết quả và bằng chứng offline |
| --- | --- |
| Thiếu cấu hình, placeholder, URL/map model sai | `test_uit_llm_provider.py` kiểm cấu hình bị từ chối; không tạo client có cấu hình sai. |
| Model và endpoint | Test registry, model ngoài danh sách, chuyển model/endpoint và giữ cấu hình chung. |
| Chat và embedding | Test tách hai khóa trong `test_uit_llm_provider.py` và `test_embedding_provider.py`. |
| JSON/schema sai | Test validation, repair và schema compatibility; đầu ra sai không tự thành fixture thành công. |
| UIT không hỗ trợ `response_format` | Test retry có giới hạn bằng prompting, vẫn kiểm schema. Đây là retry định dạng, không phải fallback sang stub. |
| Timeout, 429 và 5xx | Test transport giả lập và HTTP error; 429/502/503/504 được retry có giới hạn, timeout được báo lỗi. |
| Reasoning, token và số lượt | Test tách reasoning, giới hạn token; rà code reserve budget trước từng request, kể cả retry. Số lượt và chính sách của từng workflow cần tiếp tục đối chiếu khi nghiệm thu tích hợp. |
| Secret | Test lỗi HTTP/diagnostic và CLI với secret giả; không kết luận tuyệt đối về mọi log hoặc provider thật. |
| Caller | Test schema/workflow integration, N4 live adapter, N5 schema, N2 prompt/brief và embedding bằng đầu vào/transport giả lập. |

Không phát hiện lỗi Gateway có thể tái hiện từ bộ kiểm thử đã chạy nên không thay đổi hành vi code. Đã sửa hai mô tả sai trong [tài liệu platform](../../../platform/llm-gateway.md): tự fallback sang stub và chữ ký `ai_client.generate`.

## Cách chạy lại trên PowerShell

Trong thư mục repo, sau `conda activate se373`:

```powershell
python -m pytest backend/tests/llm/test_uit_llm_provider.py backend/tests/llm/test_provider_diagnostics.py backend/tests/llm/test_provider_schema_compatibility.py backend/tests/llm/test_provider_schema_workflow_integration.py backend/tests/llm/test_provider_workflow_integration.py backend/tests/llm/test_embedding_provider.py backend/tests/tools/test_prompt_trial.py backend/tests/brand/test_brief_two_step.py backend/tests/tools/test_n4_live.py backend/tests/publishing/test_n5_schema.py -q --tb=short -p no:cacheprovider --basetemp .local/n6-b-tests
```

Kết quả lần chạy: **236 passed**, một cảnh báo deprecation của Starlette TestClient về `httpx`. Đây là kết quả offline với mock/fixture; chưa có bằng chứng kết nối, xác thực, giới hạn thực tế hoặc chất lượng model của provider. Không chạy lại lệnh demo thử thật nếu chưa có cấu hình và sự đồng ý cần thiết.
