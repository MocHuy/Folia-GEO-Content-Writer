# Folio — GEO Content Studio

Đồ án SE373 hỗ trợ nghiên cứu nguồn, viết và duyệt nội dung cho thương hiệu. Frontend dùng React + TypeScript; backend dùng Python/FastAPI và SQLite.

## Cài đặt lần đầu

Yêu cầu **Python 3.12+** và **Node.js 22.12+**. Chạy trong thư mục gốc của repo bằng PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
npm install
```

Demo chạy được khi chưa có API key. Nếu cần dùng AI hoặc tích hợp, tạo `.env` theo [.env.example](.env.example), điền cấu hình rồi khởi động lại backend.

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

Dữ liệu lưu tại `.local/workspace.sqlite3`. File JSON cũ được nhập tự động một lần và giữ lại làm bản dự phòng. Ba vai trò có quyền thao tác được kiểm tra tại server nhưng vẫn dùng chung workspace local; chưa có phân vùng dữ liệu theo tác giả hoặc quy trình snapshot gửi/rút duyệt đầy đủ. Bài đã duyệt chỉ có preview local, chưa đăng WordPress.

```powershell
npm test
npm run build
npm run eval
```

Test và eval chạy offline. Eval nhỏ dùng dữ liệu mẫu, không phải phép đo chất lượng model.

Xem thêm: [Kiến trúc](docs/architecture.md) · [Vai trò người dùng](docs/KiemTraDeTai/actors.md) · [Tài liệu dự án](docs/README.md).
