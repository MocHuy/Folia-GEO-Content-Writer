# Folio — GEO Content Studio

Phần Writer/GEO/Editor N4: [contract, demo offline và hướng dẫn tích hợp](docs/N4/README.md).

Đồ án SE373 hỗ trợ nghiên cứu nguồn, viết và duyệt nội dung cho thương hiệu. Frontend dùng React + TypeScript; backend dùng Python/FastAPI và SQLite.

## Cài đặt lần đầu

Yêu cầu **Python 3.12+** và **Node.js 22.12+**. Chạy trong thư mục gốc của repo bằng PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
npm install
```

Demo chạy được khi chưa có API key. Nếu cần dùng AI hoặc tích hợp, tạo `.env` theo [.env.example](.env.example), điền cấu hình rồi khởi động lại backend.

AI dùng `BASE_URL`, `API_KEY`, `MODEL` cho cả ứng dụng và runner N4. Backend trả danh sách model đã cấu hình cho FE; không cần sửa code theo tên model hoặc endpoint.

## Khởi động backend (BE)

Mở terminal thứ nhất:

```powershell
.\.venv\Scripts\python.exe -m backend
```

Lệnh này khởi động FastAPI bằng **Uvicorn** tại **http://127.0.0.1:3001**. `npm run dev:be` là lệnh tắt tương đương.

## Khởi động frontend (FE)

Mở terminal thứ hai, vẫn ở thư mục gốc repo:

```powershell
npm run dev:fe
```

Mở **[http://127.0.0.1:5173](http://127.0.0.1:5173)** để sử dụng ứng dụng. FE chuyển các yêu cầu API đến BE ở cổng 3001.

Các tài khoản demo đều có mật khẩu **`123`**:

| Tài khoản | Giao diện và quyền chính |
| --- | --- |
| `writer` | Tạo/sửa/chạy bài; đọc báo cáo và nguồn |
| `reviewer` | Hàng chờ duyệt; duyệt/trả bài, preview local |
| `admin` | Xem tài khoản; chỉnh thương hiệu và kết nối tích hợp |

Tài khoản cũ `user / 123` vẫn đăng nhập được với quyền writer. Đăng xuất để chuyển tài khoản. Mục **Xem trước giao diện** chỉ có khi chạy development; các thao tác ở đó dùng dữ liệu mẫu tách biệt.

## Chạy chung BE và FE

Thay cho hai terminal trên, có thể dùng một lệnh:

```powershell
npm run dev
```

Chỉ chọn một cách chạy. Nhấn **Ctrl+C** để dừng; nếu báo cổng 3001 hoặc 5173 đang được dùng, dừng phiên chạy cũ trước khi mở lại.

## Dữ liệu và kiểm tra

Dữ liệu lưu tại `.local/workspace.sqlite3`. File JSON cũ được nhập tự động một lần và giữ lại làm bản dự phòng. Ba vai trò có quyền thao tác được kiểm tra tại server nhưng vẫn dùng chung workspace local, chưa phân vùng dữ liệu theo tác giả. N5 có API snapshot gửi/rút/duyệt riêng; giao diện hiện tại chưa nối các API này. Nút duyệt cũ tạo preview local; xuất bản WordPress dùng API N5 và xác nhận đích riêng như hướng dẫn bên dưới.

```powershell
npm test
npm run build
npm run eval
```

Test và eval chạy offline. Eval nhỏ dùng dữ liệu mẫu, không phải phép đo chất lượng model.

Xem thêm: [Kiến trúc](docs/architecture.md) · [Vai trò người dùng](docs/KiemTraDeTai/actors.md) · [Tài liệu dự án](docs/README.md).

## Phần N5: phiên bản, JSON-LD và WordPress

Backend có API riêng cho revision, job bền vững, JSON-LD, gửi/rút/duyệt snapshot và xác nhận hành động WordPress. Giao diện hiện tại vẫn dùng luồng preview local; N1 cần nối các API mới. WordPress thật cần site allowlist, OAuth và đầu ra kiểm chứng/Editor đúng contract; không tự đăng khi viết xong.

Đọc [hướng dẫn N5 và checklist việc cần làm tay](docs/N5/README.md), [contract cho nhóm](docs/N5/contracts.md), [kết quả kiểm tra](docs/N5/validation.md). Demo offline không cần API key:

```powershell
conda activate se373
python -m backend.n5_demo
```

Đợt tiếp nối N5 có EditorReview v2 và API phân tích/lưu/kích hoạt BrandProfile của N2. Xem [hướng dẫn tích hợp 06/11](docs/N5/integration-2026-11-06.md); chạy `python -m backend.n5_integration_demo` để thử offline, `python -m backend.n5_preflight` để kiểm biến cấu hình WordPress mà không gọi mạng.

## Phần N3: thu thập nguồn, hybrid retrieval và kiểm chứng (Fact-checker)

Cấu phần N3 đảm bảo dữ liệu nghiên cứu, trích xuất bằng chứng bất biến và kiểm chứng thông tin trước khi duyệt:
- **N3.1**: Thu thập nguồn web an toàn, snapshot bất biến, chống trùng nội dung (`duplicateOf`), phân hạng tin cậy [Trust Tiers A/B/C](docs/N3/trust-tiers.md) và lưu sidecar raw HTML.
- **N3.2**: Truy xuất lai ghép [Hybrid Retrieval](docs/N3/hybrid-retrieval.md) kết hợp BM25 tiếng Việt và Vector Search (SQLite BLOB, Reciprocal Rank Fusion). Chi tiết xem [Báo cáo bàn giao N3.2](docs/N3/N3.2-handover-report.md).
- **N3.3**: Trích xuất khẳng định nguyên tử bảo đảm 100% recall số liệu, chính sách bằng chứng Policy v2 (1 nguồn Tier A hoặc 2 nguồn Tier B), và sinh [báo cáo kiểm chứng ClaimReport](contracts/n3-03/README.md).

Đọc toàn bộ chỉ mục và bản đồ điều hướng tại [Hướng dẫn N3 (N3.1, N3.2, N3.3)](docs/N3/INDEX.md) hoặc [Tài liệu N3.1](docs/N3/README.md). Chạy kiểm thử offline N3:

```powershell
conda activate se373
pytest backend/tests/test_source_snapshots.py backend/tests/test_retrieval_*.py backend/tests/test_factcheck_*.py
```

Máy này đã có env `se373` và `FOLIO_PYTHON` để npm dùng Python Conda. Trên máy khác, sau khi cài dependency trong env đang kích hoạt, có thể đặt `$env:FOLIO_PYTHON = (Get-Command python).Source` trước khi chạy các lệnh npm. Demo dùng workspace riêng trong `.local/n5-demo/`, WordPress/Editor giả có nhãn rõ và không gọi mạng.
