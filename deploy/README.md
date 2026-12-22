# Demo Folia trên một VM Linux

Yêu cầu: x86_64, Docker/Compose, 2 vCPU/8 GiB RAM để bắt đầu đo tải, SSD 64 GiB, DNS trỏ về IP VM. Cấu hình này chưa bảo đảm tải 25 người trước khi đo thực tế.

## Cấu hình và khởi tạo

1. Sao chép `deploy/.env.production.example` thành `.env.production`, đặt quyền `600`.
2. Điền `PUBLIC_DOMAIN` bằng hostname thật (không thêm `https://`), mật khẩu PostgreSQL ngẫu nhiên và mật khẩu admin mạnh. Giữ mật khẩu PostgreSQL ổn định khi dùng lại volume đã có.
3. Thêm cấu hình provider/search/email cần dùng từ `.env.example`. Các phép đo fixture phải giữ nhãn fixture; thiếu cấu hình AI không biến demo thành AI thật.
4. Chạy từ thư mục project:

```bash
docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml build
docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml up -d postgres
docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml run --rm backend python -m backend.security.production_auth
docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml up -d
docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml ps
```

Mặc định Azure user dùng `sudo docker` khi chưa có quyền socket. Chỉ bootstrap một lần đầu; chạy lại không đổi mật khẩu tài khoản admin đang có. Production không tạo tài khoản demo `admin/user/user2`; tài khoản demo dùng mật khẩu `123` còn tồn tại sẽ chặn startup.

Trong Azure NSG, giới hạn SSH 22 về IP quản trị và mở TCP 80/443 để Caddy xác minh domain và cấp chứng chỉ HTTPS. Backend và PostgreSQL không publish cổng. Proxy được backend tin cậy chỉ là IP Caddy `172.30.19.10` trong mạng Compose riêng. Nếu subnet này trùng mạng đang dùng, phải đổi đồng thời subnet, IP web và TRUSTED_PROXY_IPS.

## Liên kết WordPress.com theo tòa soạn

Quản trị viên Folia đăng ký ứng dụng tại [WordPress.com Applications](https://developer.wordpress.com/apps/). Đặt Redirect URL khớp chính xác với môi trường người dùng đang mở. Nếu mỗi ứng dụng chỉ cho khai báo một URL, đăng ký riêng từng môi trường và lưu đúng cặp Client ID và Client Secret ở máy chủ tương ứng.

| Môi trường | FOLIA_PUBLIC_URL | WORDPRESS_REDIRECT_URI |
| --- | --- | --- |
| Phát triển | `http://localhost:5174` | `http://localhost:5174/api/wordpress/callback` |
| Triển khai | `https://folia.pics` | `https://folia.pics/api/wordpress/callback` |

Đặt `WORDPRESS_ALLOW_ANY_SITE=true` để chủ tòa soạn chọn blog lúc cấp quyền. Không cần mã blog hay URL blog cố định. Giữ `WORDPRESS_CLIENT_SECRET` và khóa mã hóa riêng `FOLIA_CREDENTIAL_KEY` trên máy chủ. Giữ ổn định khóa mã hóa khi đổi ứng dụng OAuth. Nếu thay khóa, cần kết nối lại các website đã lưu.

Chạy `python -m backend.tools.diagnostics.wordpress_preflight --env-file .env.production` để kiểm tra cấu hình tĩnh. Khi đổi biến môi trường, tạo lại backend bằng Compose. Kiểm tra thực tế bằng tài khoản WordPress.com khác chủ ứng dụng. Từ cài đặt tòa soạn, chọn liên kết, chọn blog và chấp thuận. Sau khi quay lại, kiểm tra đúng website và đúng tòa soạn trước khi gửi bản nháp. Nếu gặp `Mismatch in redirect_uri`, so sánh cả cổng, giao thức, đường dẫn và dấu gạch chéo cuối URL với đăng ký của đúng Client ID.

## Dữ liệu và backup

PostgreSQL nằm trong volume `folia-prod_postgres_data` trên managed OS disk của VM. Runtime/model cache nằm trong `folia-prod_runtime_data`; chứng chỉ Caddy có volume riêng. Stop/Start VM hoặc tạo lại container giữ nguyên các volume. Không dùng `down -v` trên dữ liệu cần giữ. Xóa VM kèm OS disk cũng xóa dữ liệu trên ổ đó.

```bash
bash deploy/backup.sh
```

Tải bản `.local/backups/<thời gian>/postgres.dump` về máy khác. Đây là backup database nhất quán; không bao gồm model cache hoặc chứng chỉ Caddy. Chứng chỉ/cache có thể tạo lại. Nếu thêm file người dùng vào runtime volume, cần sao lưu riêng các file đó.

Kiểm tra khôi phục trên database thử nghiệm trước buổi báo cáo: dùng `pg_restore --no-owner --no-acl -U folia -d <database_thu_nghiem> < postgres.dump`, rồi xác minh tài khoản, bài viết và nguồn. Không restore đè database đang dùng để kiểm tra backup.

## Cập nhật và quay lại phiên bản trước

Sao lưu database và lưu lại commit/ID image đang chạy trước khi cập nhật. Build ảnh mới trước khi tạo lại container. Muốn quay lại, dùng source/image đã lưu của phiên bản trước, giữ nguyên volume và chạy lại Compose. Các thay đổi schema cần được kiểm tra tương thích; không coi đổi image là tự hoàn tác database.

Vòng xử lý nền hiện chạy trong tiến trình API: chỉ chạy một instance backend trong cấu hình này. Phải đánh giá phối hợp job/trạng thái trước khi tăng số worker/replica. Chạy thử đọc, lưu, đăng nhập và gửi job với 25 người trước demo; không gọi provider trong kiểm thử tải tự động.
