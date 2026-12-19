# Ghi chú Docker, ngân sách AI và đồng bộ nhánh (UC-02 / UC-04)

Ghi chú vận hành được tách từ README cá nhân của `elaine-tran-24` để giữ trang tổng quan gọn gàng.

## 1. Phạm vi ngân sách gọi AI

- Workflow dùng trần tổng `maxRunCalls` (mặc định 24) và bộ đếm `runCallCount` cho Writer/Editor.
- Ngân sách riêng theo giai đoạn áp dụng cho UC-02 (discovery 30, metadata 90, research 120) và UC-04 (verification 60).
- File chính: `backend/agent/run_budget.py`, `backend/agent/workflow.py`, `backend/core/runtime.py`, `backend/api/articles.py`, `backend/tests/agent/test_budget_scope.py`.

## 2. Lưu ý khi chạy Docker

Chạy các lệnh tại thư mục gốc repo (nơi có `docker-compose.yml`):

- Compose mặc định yêu cầu GPU NVIDIA và đặt `EMBEDDING_DEVICE: cuda`. Kiểm tra GPU trong container bằng `docker compose exec -T backend nvidia-smi`.
- Máy chỉ có CPU cần bỏ khối `deploy.resources.reservations.devices` và đổi `EMBEDDING_DEVICE: cpu` cục bộ (không commit cấu hình riêng này).
- F2LLM tải model/tokenizer từ Hugging Face ở lần chạy đầu; cache lưu trong volume `HF_HOME`. Không chạy `docker compose down -v` nếu muốn giữ dữ liệu PostgreSQL và cache model.
- Điền cấu hình `.env` (PostgreSQL, API key LLM, `GOOGLE_SAFE_BROWSING_API_KEY`, và fallback theo [05-model-fallback.md](05-model-fallback.md)). Không commit `.env` hay key thật.
- Khi đổi `.env` hoặc Compose: `docker compose up -d --no-deps --force-recreate backend`. Khi đổi `requirements.txt` hoặc Dockerfile: `docker compose build backend`.
- Nếu chạy 2 bản clone song song trên cùng máy, cần tách `container_name` và cổng host cục bộ để tránh trùng cổng.

## 3. Kiểm tra dependency MCP và chạy test trong container

```powershell
docker compose exec -T backend python -c "from importlib.metadata import version; print(version('mcp'))"
```

Chạy test offline không truyền `.env` hoặc key thật:

```powershell
docker run --rm --network none --entrypoint python --mount "type=bind,source=$($PWD.Path),target=/app,readonly" --workdir /app <ten-image-backend> -m pytest backend/tests/security/test_auth_storage.py -q --tb=short -p no:cacheprovider --basetemp=/tmp/folio-auth-tests
```
