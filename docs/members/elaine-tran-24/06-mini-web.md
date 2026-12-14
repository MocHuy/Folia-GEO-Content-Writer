# Hướng dẫn mini-web

## Chạy sau khi pull code

Từ thư mục gốc repository:

```powershell
docker compose up -d --build
```

Mở http://localhost:8801/. Nếu chỉ cần mini-web, chạy `docker compose up -d --build miniweb`. Xem log bằng `docker compose logs -f miniweb`; dừng bằng `docker compose stop miniweb`.

Dữ liệu đã có sẵn trong Git, gồm **73 trang web thật, 10 trang bẫy tự viết và 7 fixture hỗ trợ**. Không cần tải website, chạy builder hoặc tạo trang bẫy trước. Build Docker lần đầu vẫn cần tải image Python. Chạy cả stack vẫn cần `.env`, `POSTGRES_PASSWORD` và môi trường GPU theo cấu hình chung.

## Dữ liệu có sẵn và cách Docker dùng

| Đường dẫn trong repo | Nội dung |
|---|---|
| `data/mini-web-seed/snapshots/manifest.json` | URL gốc, thời điểm lấy và metadata |
| `data/mini-web-seed/snapshots/raw/` | HTML gốc để đối chiếu |
| `data/mini-web-seed/snapshots/cleaned/` | Nội dung đã trích xuất |
| `data/mini-web-seed/snapshots/pages/` | Trang đọc an toàn, gồm cả trang bẫy |
| `data/mini-web-seed/snapshots/robots/` | Bản ghi kiểm tra robots lúc thu thập |
| `data/mini-web-seed/snapshots/index.html` | Danh sách snapshot |
| `data/mini-web-seed/snapshots/fetch-report.json` | Kết quả và lỗi tải khi thu thập |
| `data/mini-web-seed/evaluator/labels.json` | Nhãn bẫy riêng, ngoài kho nguồn |

Đây là bộ snapshot mẫu cố định được commit, khoảng 33,6 MB. Dữ liệu đang chạy vẫn nằm trong `.local/` và được Git bỏ qua.

Docker chạy `scripts/start_mini_web.py`: khi chưa có manifest tại `.local/mini-web`, sao chép bộ mẫu vào đó. Khi chưa có nhãn, sao chép nhãn tương ứng vào `.local/mini-web-evaluator/labels.json`. Sau đó mở server bằng `scripts/review_mini_web.py`; `scripts/mini_web_ui.py` dựng giao diện. Không gọi model, search provider hoặc website nguồn. Các lần khởi động sau giữ dữ liệu đã có. Pull bộ mẫu mới không tự ghi đè dữ liệu cục bộ; muốn dùng bộ mới cần sao lưu và đổi tên hai thư mục cục bộ tương ứng trước khi khởi động lại.

Cột loại trang phân biệt trang web thật, trang bẫy và fixture. Trang bẫy đã được tạo sẵn từ dữ liệu tự viết, gồm tình huống prompt injection, số liệu sai, giả mạo nguồn và yêu cầu sao chép. Chúng không cần URL website thật để tải. Fixture và trang bẫy không tính vào số trang web thật.

Bấm tên bài để mở snapshot. URL website thật mở trang gốc; `miniweb.example` là địa chỉ mẫu và mở bản lưu. Ngày lấy là ngày snapshot, không phải ngày xuất bản. Trang web thật chỉ mô tả nguồn gốc, không xác nhận nội dung đúng.

Server phục vụ danh sách rà soát và trang đọc, không phục vụ manifest, HTML gốc, nội dung sạch hay file nhãn qua HTTP. Danh sách có nhãn kiểm thử nên chỉ dành cho người rà soát, không đưa vào agent/retriever. Nhãn không nằm trong manifest runtime.

## Thu thập thêm nguồn khi cần

Các script thu thập là công cụ của người bảo trì, không cần cho người chỉ chạy Docker. Danh sách URL có sẵn tại `config/mini_web_urls.json`; thêm đối tượng `{"url": "https://...", "topic": "..."}` vào đó. Domain phải được cho phép trong `config/allowlist.json`. `config/mini_web_topics.json` là ma trận chủ đề/domain/query cho chế độ lập kế hoạch và tìm kiếm tùy chọn.

Dùng môi trường `.venv` đã cài `requirements.txt`, từ thư mục repository:

```powershell
.venv\Scripts\python.exe scripts\build_mini_web.py --resume --urls-file config/mini_web_urls.json --output .local/mini-web --target 1000
.venv\Scripts\python.exe -m scripts.add_mini_web_cases --root .local/mini-web
.venv\Scripts\python.exe -m scripts.audit_mini_web
```

Target 1000 cho phép thử toàn bộ danh sách; builder bỏ qua URL đã thu thập hoặc đã ghi lỗi. Chỉ chạy bước thu thập khi chủ động muốn lấy nguồn mới. Kiểm tra nội dung sạch, HTML gốc, lỗi tải và `.local/mini-web-evaluator/audit.json` trước khi cập nhật bộ mẫu trong repo. Audit kho không phải điểm model. Đáp án eval luôn giữ ngoài đầu vào agent/retriever.

Hiện 73 nguồn web ghi `rights_status=pending_review`. Cần rà căn cứ tái phân phối trước khi push snapshot vào repo công khai; public access và robots cho tải không tự xác nhận quyền tái phân phối.

## File trong lần push mini-web

Đây là phạm vi dự kiến commit, chưa thực hiện commit hoặc push.

| Trạng thái so với main | File hoặc thư mục | Lý do |
|---|---|---|
| Thêm | `data/mini-web-seed/snapshots/` | Đóng gói snapshot thật, trang bẫy và fixture để chạy offline |
| Thêm | `data/mini-web-seed/evaluator/labels.json` | Giữ nhãn bẫy riêng ngoài kho nguồn |
| Thêm | `deploy/docker/Dockerfile.miniweb` | Image Python đóng gói bộ mẫu và server, không cài thư viện thu thập |
| Sửa | `docker-compose.yml` | Thêm service miniweb, bind hai thư mục runtime tự tạo, mở cổng 8801 |
| Thêm | `scripts/start_mini_web.py` | Sao chép mẫu khi chưa có dữ liệu rồi mở server |
| Thêm | `scripts/review_mini_web.py` | Server rà soát chỉ phục vụ trang đọc |
| Thêm | `scripts/mini_web_ui.py` | Dựng giao diện dùng chung |
| Thêm | `scripts/build_mini_web.py` | Công cụ bảo trì để thu thập snapshot mới |
| Thêm | `scripts/add_mini_web_cases.py` | Công cụ bảo trì tạo trang bẫy và fixture |
| Thêm | `scripts/audit_mini_web.py` | Kiểm số lượng và tính toàn vẹn |
| Thêm | `config/mini_web_urls.json` | Lưu danh sách URL nguồn để tái thu thập khi cần |
| Thêm | `config/mini_web_topics.json` | Ma trận chủ đề cho công cụ thu thập |
| Sửa | `config/allowlist.json` | Bổ sung domain cho nguồn được thu thập |
| Thêm | `backend/tests/tools/test_mini_web_startup.py` | Kiểm sao chép mẫu và giữ dữ liệu đã có, hoàn toàn offline |
| Thêm | `docs/members/elaine-tran-24/06-mini-web.md` | Hướng dẫn chạy và phạm vi commit |

Không xóa file trong lần chỉnh này. `scripts/merge_mini_web.py` và `scripts/mini_web_supplement.json` để ngoài commit vì luồng hiện tại không dùng. Danh sách URL nguồn tập trung tại `config/mini_web_urls.json`.

README chung, `backend/tests/test_live_verification.py`, `backend/domains/knowledge/source_credibility.py` và các thay đổi giao diện hoặc nghiệp vụ khác không thuộc commit mini-web. Không add toàn bộ `.local/`.

Kiểm thử: `.venv\Scripts\python.exe -m pytest backend/tests/tools/test_mini_web_startup.py -q`. Test dùng bộ mẫu đã commit và thư mục tạm, không đọc `.env` hoặc gọi mạng/provider.
