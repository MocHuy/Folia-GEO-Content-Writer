# Folia Frontend

Bản frontend để triển khai trên Vercel, lấy từ Folia commit `2f46aa4`. Build bằng Node.js 22 và `npm run build`. Kết quả nằm trong `dist`.

Cấu hình Vercel chuyển tiếp `/api` và `/preview` đến `FOLIA_API_ORIGIN`. Mặc định là `https://api.folia.pics`, nơi Caddy trên Azure tiếp nhận API và bản xem trước bài viết. Tên miền frontend và URL mặc định của ứng dụng là `https://folia.pics`.

FastAPI cần cho phép chính xác origin của URL thử nghiệm trong `ALLOWED_ORIGINS` để đăng nhập và ghi dữ liệu. Chuỗi kết nối PostgreSQL và API key được đặt ở backend.
