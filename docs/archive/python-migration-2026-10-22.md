# Chuyển backend sang Python — 22/10/2026

Frontend React/TypeScript giữ nguyên. Runtime backend chuyển sang `backend/` (FastAPI, Python 3.12), gồm API, store, workflow demo/AI, retrieval, kiểm chứng, schema validation và eval. Không dùng Node bridge để thực hiện agent. Node chỉ chạy Vite và wrapper lệnh phát triển.

API giữ các đường `/api/health`, `/api/workspace`, `/api/brand`, `/api/articles`, `/api/articles/:id/{run,edit,recheck,approve,reject,export}`, `/api/sources/:id`, `/api/visibility`, `/api/ai/test`, `/preview/:id`.

Mã trước chuyển đổi ở `legacy/node-backend/` để đối chiếu; không được dùng kết quả test cũ làm bằng chứng cho Python. Các tài liệu phân tích trước ngày chuyển có đường dẫn `server/` là ảnh chụp kiến trúc cũ. Ánh xạ hiện tại: HTTP → `backend/app.py`; store/demo → `backend/store.py`; provider → `backend/provider.py`; retrieval/security → `backend/agent/retrieval.py`; version/approval → `backend/agent/content.py`; extraction/entailment/AI orchestration → `backend/agent/workflow.py`.

Hash Python dùng cách serialize mới. Vì vậy workspace cũ được sao lưu trước migration và báo cáo/duyệt cũ bị hủy hiệu lực; không cố tái sử dụng quyết định đã ký theo hash Node. Workspace mới vẫn có demo fixture được đánh dấu rõ.

Các lớp bảo vệ giữ lại: chiếu trường nguồn để bỏ oracle, untrusted-data policy, tool read-only, batch không âm thầm cắt claim, forced numeric fallback, evidence IDs theo ứng viên, quote do backend lấy, guards số liệu/phủ định + LLM entailment, nội dung/nguồn gắn hash, server approval gate. Nguồn thiếu hoặc schema sai thì không tự cho duyệt.

Phần AI chưa được gọi provider thật trong lượt chuyển đổi. Kiểm tra bằng stub có phân tách với eval offline. Trữ JSON/checkpoint vẫn là một tiến trình local, không phải cơ chế distributed resume chính xác một lần.

## Kiểm tra sau chuyển đổi

- `npm test`: 29 kiểm thử Python qua, gồm API, migration/backup, workflow restart, provider contract, extraction nhiều batch, budget, đường AI từ outline đến review bằng stub và preview escape/noindex.
- `npm run eval`: retrieval 6/6, guard claim 12/12, injection TP=5/TN=3/FP=0/FN=0; providerCalls=0. Chỉ là tập fixture nhỏ.
- `npm run build`: React/TypeScript + Vite qua.
- Uvicorn chạy thật trên 127.0.0.1:3014 với workspace riêng `.local/python-review/workspace.json` và không cấu hình provider: health/frontend 200, bài thiếu bằng chứng duyệt 409, bài mẫu đủ điều kiện duyệt 200, preview 200, trả 8 nguồn.
- Không chạy lại model thật; không đọc `.env` trong các kiểm tra. Pytest hiện có cảnh báo deprecation từ Starlette/httpx TestClient; tests vẫn qua.
