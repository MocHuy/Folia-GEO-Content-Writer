# N6.1 — Bàn giao Brand và Visibility

| Nghiệp vụ | Nơi xử lý | Tương thích và lưu trữ |
| --- | --- | --- |
| Phân tích brief | `backend/domains/brand/brand_brief.py`, `brief_analysis.py` | Module cũ giữ đường import. API hồ sơ giữ phân tích một bước; CLI/demo dùng hai bước. |
| Chuẩn hóa hồ sơ | `backend/domains/brand/brand_service.py` | `brand_profiles.py` giữ quyền, lưu phiên bản và kích hoạt. |
| Sinh và lọc câu hỏi | `backend/domains/brand/prompt_generation.py`, `semantic_dedup.py`, `prompt_refill.py`, `prompt_review.py` | Module cũ giữ đường import. Adapter B04 giữ quyền và lưu kết quả. |
| Đếm từ khóa | `backend/api/measurements.py` | Giữ toàn bộ thuật toán và cập nhật lịch sử ở file cũ. |

## Kiểm tra offline

Chạy các test domain hồ sơ, pipeline prompt và hợp đồng Brand Visibility.

```powershell
$env:FOLIO_OFFLINE_TEST = "1"
$env:PYTHON_DOTENV_DISABLED = "1"
python -m pytest backend/tests/test_brand_domain.py backend/tests/test_brand_prompt_domain.py backend/tests/test_brand_visibility_contract.py -q
```

UC-07 hiện có phép đếm từ khóa. Đo câu trả lời AI trước và sau tối ưu là phần việc tiếp theo.
