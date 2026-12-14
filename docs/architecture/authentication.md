# Tài khoản, mật khẩu và phiên đăng nhập

## Quy trình sử dụng

- Đăng ký bằng email, Tên tài khoản, tên hiển thị và OTP gửi qua email. Mật khẩu mới tối thiểu 8 ký tự, có ít nhất một chữ in hoa và một ký tự
  đặc biệt như @, ! hoặc $. Khoảng trắng không tính là ký tự đặc biệt; không bắt buộc chữ số.
  Quy định áp dụng cả khi đổi/khôi phục mật khẩu, không áp dụng ngược cho đăng nhập tài khoản cũ.
  Máy chủ chặn các mẫu lặp và một danh sách nhỏ mật khẩu phổ biến,
  không gọi dịch vụ tra mật khẩu rò rỉ bên ngoài.
- Sau đăng ký, lưu năm mã khôi phục trước khi tiếp tục. Mã chỉ xuất hiện khi cấp; không lưu trong localStorage/sessionStorage.
- Trong Hồ sơ, mở Bảo mật tài khoản để đổi mật khẩu hoặc tạo lại bộ mã, có xác nhận mật khẩu hiện tại.
  Admin có nút Bảo mật tài khoản trên thanh quản trị để làm các thao tác này cho chính mình.
- Đổi mật khẩu kết thúc mọi phiên cũ và cấp cookie mới cho phiên đang thao tác.
- Quên mật khẩu: dùng tên tài khoản, một mã khôi phục và mật khẩu mới. Thao tác kết thúc mọi phiên của tài khoản,
  vô hiệu hóa toàn bộ mã cũ và hiển thị bộ mã thay thế. Sau đó đăng nhập lại.
- Không có mã: liên hệ admin để được xác minh qua kênh riêng. Trong Người dùng, admin chọn đúng tài khoản,
  nhập mật khẩu admin rồi cấp mã dùng một lần có hạn 15 phút. Mã này thay thế bộ mã của người dùng.
  Không được dùng đường hỗ trợ này để khôi phục tài khoản admin; admin cần mã dự phòng cá nhân.
- SMTP hiện gửi OTP đăng ký và lời mời cộng tác. Khôi phục mật khẩu dùng mã dự phòng hoặc trợ giúp admin, chưa gửi link khôi phục qua email.

Các tài khoản mặc định và mật khẩu của chúng được giữ nguyên theo yêu cầu. Không tự đặt lại mật khẩu khi khởi động.

Tên tài khoản mới dùng 1-30 ký tự a-z, A-Z, 0-9, `.` và `_`, không có khoảng trắng/dấu tiếng Việt,
không bắt đầu/kết thúc bằng `.` và không có `..`. Tên không phân biệt chữ hoa/thường.
Giao diện chỉ cảnh báo sau khi rời ô nhập và giá trị chưa hợp lệ hoặc đã bị sử dụng; cảnh báo hiển thị đầy đủ quy tắc.
Tài khoản theo quy tắc cũ vẫn đăng nhập và được mời vào tòa soạn bình thường.

## Lưu trữ và tương thích

`backend/security/account_security.py` quản lý chính sách, PBKDF2-SHA256 600.000 vòng, throttle và mã khôi phục.
`backend/security/auth.py` giữ account facade, cookie và các route. `backend/security/web_security.py` kiểm origin và yêu cầu HTTPS.

Salt ngẫu nhiên riêng cho từng tài khoản. Bảng `auth_password_meta` lưu số vòng hash; tài khoản cũ không có metadata
được kiểm với 260.000 vòng và nâng lên 600.000 khi đăng nhập đúng. Không thay thuật toán kiểm tra một cách làm mất
khả năng đăng nhập của tài khoản cũ. Session chỉ lưu hash token; mã khôi phục ngẫu nhiên 128 bit cũng chỉ lưu hash.
Mã cá nhân còn hiệu lực đến khi dùng/đổi bộ; mã hỗ trợ admin hết hạn sau 15 phút.

Schema bổ sung `auth_password_meta`, `auth_throttle`, `auth_recovery`, dùng cho SQLite và PostgreSQL.
SQL xuất dữ liệu SQLite sang PostgreSQL có schema tương ứng để giữ metadata và mã đã băm.
Mã dùng một lần được kiểm và thay thế trong cùng transaction để chống sử dụng đồng thời.

Throttle được lưu trong database, không mất khi restart: đăng nhập giới hạn năm lần sai mỗi tài khoản trong cửa sổ
15 phút và 30 lần sai mỗi IP; đăng ký giới hạn 30 yêu cầu mỗi IP/15 phút; khôi phục giới hạn năm yêu cầu mỗi
tài khoản và 30 mỗi IP/15 phút. HTTP 429 trả Retry-After và retryAfter để giao diện hướng dẫn chờ.
IP lấy từ ASGI client, không đọc trực tiếp header do trình duyệt tự gửi.

## Triển khai domain thật

Chỉ runtime `backend/__main__.py` đọc cấu hình môi trường; test không đọc `.env`.

```dotenv
PUBLIC_ORIGIN=https://folio.example.org
ALLOWED_ORIGINS=
TRUSTED_PROXY_IPS=127.0.0.1
```

- Thay domain ví dụ bằng domain thực. PUBLIC_ORIGIN không chứa path hoặc wildcard.
- Đặt TLS reverse proxy phía trước frontend/API, chuyển HTTP sang HTTPS; backend nằm trên loopback/mạng riêng.
- Proxy giữ Host, ghi đè X-Forwarded-Proto theo kết nối TLS và truyền client IP đúng cách.
- TRUSTED_PROXY_IPS chỉ chứa địa chỉ proxy thực sự tin cậy, không dùng `*`. Nếu proxy ở container khác,
  cấu hình địa chỉ/mạng proxy phù hợp thay vì để mặc định loopback.
- ALLOWED_ORIGINS là danh sách HTTPS origin chính xác, phân cách dấu phẩy, nếu có thêm frontend tin cậy.
  Đây là allowlist chống request khác nguồn, không tự bật CORS cho mọi website.
- Khi PUBLIC_ORIGIN là HTTPS, các thao tác ghi phải tới ứng dụng dưới scheme HTTPS đã được proxy tin cậy xác nhận.
  Cookie có Secure, HttpOnly, SameSite=Lax; phản hồi có HSTS và Cache-Control: no-store.
- Để trống PUBLIC_ORIGIN khi chạy localhost; các origin localhost hợp lệ vẫn hoạt động.

## Kiểm tra offline

`backend/tests/security/test_account_security.py` kiểm nâng hash cũ, salt riêng, mật khẩu yếu, throttle qua restart,
đổi mật khẩu/thu hồi phiên, mã khôi phục một lần và concurrent replay, quyền admin, hạn mã, origin và HTTPS.
`tests/e2e/account-security.spec.ts` kiểm đăng ký/lưu mã, đổi mật khẩu, khôi phục, thông báo 429 và admin cấp mã.
Các fixture tạo tài khoản mới của test khác dùng mật khẩu dài hơn; fixture mặc định `123` không đổi.
