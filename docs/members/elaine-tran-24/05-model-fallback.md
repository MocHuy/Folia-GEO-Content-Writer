# Fallback model khi dịch vụ AI chính lỗi

Ngày cập nhật: 06/12/2026. Mốc so sánh: `f81cbc3`.

## Cấu hình để sử dụng

Phải tự điền key thật và tên model chat được cấp vào file `.env` của backend. Chỉ có tên biến trong `.env.example` thì fallback chưa hoạt động.

```dotenv
# Provider chính: giữ cấu hình hiện có của bạn.
LLM_PROVIDER=<primary-provider>
BASE_URL=<primary-api-base-url>
API_KEY=<primary-api-key>
MODEL=<primary-chat-model>

# Provider dự phòng.
UPSTAGE_API_KEY=<your-upstage-api-key>
UPSTAGE_BASE_URL=https://api.upstage.ai/v1
UPSTAGE_MODEL=<your-upstage-chat-model>
```

Thiếu `UPSTAGE_API_KEY` hoặc `UPSTAGE_MODEL` thì provider này không được thêm vào chuỗi. Key embedding không thay thế cấu hình model chat. Endpoint dự phòng chỉ nhận địa chỉ chính thức; không dùng key UIT gửi sang Upstage hoặc ngược lại.

OpenAI là tùy chọn: chỉ bật khi điền cả `OPENAI_API_KEY` và `OPENAI_MODEL`. Để trống hai biến này nếu muốn chuỗi provider chính → Upstage. Không cần bật OpenAI để dùng Upstage.

Sau khi đổi `.env`, chạy trong thư mục dự án:

```powershell
docker compose up -d --no-deps --force-recreate backend
```

Không commit `.env` hoặc key thật. Với bản test đang dùng, cấu hình Docker riêng vẫn giữ nguyên tên container và cổng đã đổi.

## Khi nào chuyển model

Chuỗi chạy lần lượt: provider chính, OpenAI nếu đã cấu hình, Upstage nếu đã cấu hình. Khi model chính lỗi HTTP 4xx (gồm 400, 401, 403, 404, 408, 413, 422, 429), HTTP 5xx, redirect 301/302/307/308, lỗi kết nối/timeout hoặc một số lỗi output, backend thử provider kế tiếp. Không tự theo redirect kèm key sang trang đăng nhập.

Provider lỗi được tạm bỏ qua 60 giây; các lời gọi sau có thể dùng provider dự phòng ngay trong thời gian này. Mọi retry/fallback vẫn tính trong ngân sách giai đoạn và kết quả ghi provider/model thực tế. Hết ngân sách workflow không kích hoạt thêm provider. Nếu tất cả provider đều lỗi thì bài vẫn báo lỗi; fallback không bảo đảm yêu cầu sai sẽ thành công.

Lỗi kiểm tra ngữ cảnh phát hiện trước khi gửi HTTP không thuộc điều kiện HTTP 4xx. Fallback chat cũng không sửa DNS Hugging Face hoặc tự thay model embedding.

## File thay đổi và lý do so với mốc

| File | Thay đổi | Lý do |
| --- | --- | --- |
| `backend/llm/provider.py` | Tạo các client độc lập, ghép chuỗi dự phòng khi có key và model. | Provider chính lỗi không làm dừng ngay nếu còn provider được cấu hình. |
| `backend/llm/fallback.py` | Thêm bộ điều phối fallback, nhận lỗi HTTP 4xx/5xx và redirect, cooldown, đếm request và giữ ngân sách. | Xử lý lỗi dịch vụ mà không trộn credentials hay vượt ngân sách workflow. |
| `backend/tests/llm/test_llm_failover.py` | Test offline bằng MockTransport cho thứ tự, 302, 4xx/429/5xx, key riêng, cooldown và hết ngân sách. | Kiểm tra logic mà không tốn API hoặc đọc key thật. |
| `.env.example` | Bổ sung hướng dẫn Upstage fallback và cấu hình OpenAI tùy chọn; giữ key/model là placeholder. | Người clone mới biết phải điền gì để bật fallback. |
| `docs/members/elaine-tran-24/05-model-fallback.md` | Tài liệu này. | Hướng dẫn cấu hình, sử dụng và phạm vi thay đổi. |
| `docs/members/elaine-tran-24/README.md` | Thêm liên kết tài liệu fallback. | Tìm được hướng dẫn từ trang bàn giao của thành viên. |

## Kiểm tra

18 test fallback offline đã pass trên bản test local, gồm các HTTP 400/401/403/404/408/413/422/429/499/500/503. Backend test đã nhận chuỗi `uit → Upstage`. Các test giả lập không chứng minh key/model thật của mọi người có quyền truy cập; mỗi người cần tự cấu hình tài khoản của mình.
