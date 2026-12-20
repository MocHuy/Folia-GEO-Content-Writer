# Folia Frontend

Bản frontend để triển khai trên Vercel, lấy từ Folia commit `2f46aa4`. Build bằng Node.js 22 và `npm run build`. Kết quả nằm trong `dist`.

Cấu hình Vercel chuyển tiếp `/api` và `/preview` đến `FOLIA_API_ORIGIN`. Mặc định là `https://folia.pics` cho URL thử trên Vercel. Khi dùng `folia.pics` cho frontend, cấu hình origin HTTPS riêng của Azure trước khi đổi DNS để tránh chuyển tiếp vòng lặp.

FastAPI cần cho phép chính xác origin của URL thử nghiệm trong `ALLOWED_ORIGINS` để đăng nhập và ghi dữ liệu. Chuỗi kết nối PostgreSQL và API key được đặt ở backend.
