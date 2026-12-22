<div align="center">

# Đề tài 04 — GEO Content Writer Agent

**Folia · Tòa soạn nội dung GEO của Nhóm 19**

[Đề bài SE373](docs/TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf) · [Rubric đánh giá đồ án cuối kỳ v3](docs/TongQuanDoAn/2026-10-06_rubric_danh_gia_do_an_cuoi_ky.md.pdf)

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://reactjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL%2016-336791.svg?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![Vite](https://img.shields.io/badge/Vite-8-646CFF.svg?style=for-the-badge&logo=vite&logoColor=white)](https://vitejs.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

[Giới Thiệu](#gioi-thieu-overview) • [Mô Hình Vận Hành](#mo-hinh-van-hanh--cong-tac-how-it-works) • [Tính Năng Nổi Bật](#tinh-nang-noi-bat-key-features) • [Kiến Trúc Hệ Thống](#kien-truc-he-thong-system-architecture) • [Cấu Trúc Thư Mục](#cau-truc-du-an-project-structure) • [Cài Đặt & Khởi Chạy](#huong-dan-cai-dat-va-khoi-chay) • [Tài Khoản Thử Nghiệm](#tai-khoan-thu-nghiem-demo-accounts) • [Tổng Quan API](#tong-quan-api-api-overview) • [Kiểm Thử & Đánh Giá](#kiem-thu--danh-gia-testing--evaluation)

</div>

---

## Giới Thiệu (Overview)

Người dùng ngày càng tìm câu trả lời trên ChatGPT, Gemini, Perplexity hoặc Google AI Overviews. GEO (Generative Engine Optimization) hướng đến việc thương hiệu được AI nhắc đến (*mention*) và website được AI trích dẫn (*citation*). SEO vẫn là nền để hệ thống truy xuất web tìm thấy nội dung.

Folia hỗ trợ nghiên cứu nguồn, viết và kiểm chứng bài tiếng Việt theo thương hiệu, rồi đưa bản thảo vào luồng duyệt và xuất bản.

---

## Mô Hình Vận Hành & Cộng Tác (How It Works)

Folia hỗ trợ làm việc cá nhân và cộng tác trong cùng một tòa soạn.

### 1. Không Gian Tòa Soạn Của Bạn
- **Khởi tạo dễ dàng:** Sau khi đăng ký, bạn có thể tạo một Tòa soạn mới cho dự án hoặc thương hiệu của mình.
- **Sẵn sàng làm việc:** Ban đầu, đây là một không gian sạch sẽ để bạn đặt tên thương hiệu, chọn giọng văn mong muốn và liên kết với website WordPress.

### 2. Hai Cách Thức Làm Việc Phù Hợp Từng Giai Đoạn

```
[ BẠN KHỞI TẠO TÒA SOẠN ]
            │
   ┌────────┴────────┐
   ▼                 ▼
[ LÀM VIỆC CÁ NHÂN ]   [ LÀM VIỆC CÙNG ĐỒNG ĐỘI ]
  (Solo Creator)         (Team Collaboration)
   │                     │
 Trọn gói một người:     ├──> Mời bạn bè/đồng nghiệp bằng Username
 - Viết cùng AI          ├──> Không gian tự động đồng bộ sang trang chủ của họ
 - Kiểm tra thông tin    ├──> Bật chế độ kiểm duyệt để duyệt bài trước khi đăng
 - Tự duyệt & Xuất bản   └──> Góp ý sửa đổi nhẹ nhàng qua từng phiên bản (v1, v2)
```

#### A. Làm việc cá nhân (Solo Creator)
- Rất phù hợp cho các bạn sáng tạo nội dung độc lập hoặc startup nhỏ.
- Mọi khâu diễn ra liền mạch trong cùng một tài khoản:
  `AI gợi ý viết bài ──> Bạn kiểm tra đối chiếu nguồn ──> Bấm Duyệt để xuất bản lên WordPress`
- Nhanh gọn, không phát sinh thủ tục phân quyền phức tạp.

#### B. Làm việc cùng đồng đội (Team Collaboration)
- Khi dự án có thêm người viết hoặc cần duyệt bài cẩn thận hơn:
  1. **Mời cộng tác viên:** Bạn chỉ cần vào cài đặt, gõ `username` của bạn bè hoặc đồng nghiệp và chọn vai trò phù hợp: `writer` (người viết) hoặc `reviewer` (người duyệt).
  2. **Đồng bộ tự động:** Khi người được mời đăng nhập, họ sẽ thấy Tòa soạn này xuất hiện trên trang chủ của mình và có thể bấm vào để cùng làm việc ngay.
  3. **Phân vai rõ ràng:** Cộng tác viên viết bài (`writer`) có thể thoải mái nhờ AI viết, tra cứu tài liệu và nộp bản thảo. Các thông tin cấu hình nhạy cảm của website luôn được giữ an toàn.
  4. **Kiểm duyệt trước khi xuất bản:** Bài viết của thành viên sẽ được gửi vào hàng chờ. Người duyệt (`reviewer`) hoặc bạn sẽ vào đọc lại, đối chiếu bằng chứng và quyết định xuất bản.
  5. **Góp ý và cải thiện:** Nếu cần sửa đoạn nào, người duyệt có thể để lại lời nhắn nhỏ. Tác giả mở bài ra sửa và cập nhật phiên bản mới, giúp bài viết ngày càng hoàn thiện mà mạch văn vẫn mượt mà.

---

## Tính Năng Nổi Bật (Key Features)

Các chức năng được nhóm theo công việc trong tòa soạn. Quyền thao tác phụ thuộc vào vai trò của từng thành viên.

| Nhóm chức năng | Nội dung chính | Use case |
| --- | --- | --- |
| **Không gian làm việc và cộng tác** | Tạo tòa soạn riêng cho từng thương hiệu, tách dữ liệu bài viết, nguồn và cấu hình. Mời thành viên bằng tên tài khoản hoặc email, phân vai người viết, người duyệt và biên tập trưởng. | Nền tảng dùng chung |
| **Hồ sơ thương hiệu và câu hỏi khách hàng** | Phân tích hồ sơ tòa soạn hoặc brief để xác định giọng văn, độc giả, đối thủ và thông tin cần bổ sung. Sinh bộ 30 câu hỏi theo chủ đề, kiểm tra quy tắc và lọc trùng ngữ nghĩa trước khi dùng để lên nội dung. | UC-01 |
| **Nghiên cứu và quản lý nguồn** | Tìm kiếm, thu thập website và lưu tài liệu thành snapshot có nguồn gốc. Kết hợp truy xuất từ khóa và ngữ nghĩa, lọc theo phạm vi bài viết và chính sách nguồn của tòa soạn. | UC-02 |
| **Soạn thảo và biên tập GEO** | Tạo dàn ý, viết bản thảo theo cấu trúc Answer-First và FAQ, hỗ trợ chỉnh sửa nội dung. Editor đánh giá độc lập theo 15 tiêu chí SEO/GEO, trả điểm và góp ý tại vị trí cần sửa. | UC-03, UC-05 |
| **Kiểm chứng thông tin** | Trích xuất khẳng định trong bài và đối chiếu với bằng chứng. Hiển thị kết luận cùng trích đoạn, tài liệu gốc và cảnh báo khi chưa đủ căn cứ để người viết hoặc người duyệt kiểm tra. | UC-04 |
| **Lịch nội dung và cập nhật bài cũ** | Lập kế hoạch 4 tuần, theo dõi tiến độ từng bài và dùng lại ghi nhớ biên tập. Đề xuất cập nhật bài cũ theo dạng giữ nguyên, sửa một phần hoặc viết lại; xem thay đổi, duyệt đề xuất và khôi phục từ lịch sử phiên bản. | UC-08, UC-09 |
| **Duyệt bài và xuất bản WordPress** | Gửi duyệt, rút bản thảo hoặc trả bài kèm góp ý. Kiểm tra điều kiện duyệt trên máy chủ, sinh và kiểm tra JSON-LD từ nội dung đã duyệt, yêu cầu xác nhận trước khi gửi WordPress và đối soát khi tác vụ mất phản hồi. | UC-06, UC-10 |
| **Đo độ hiện diện AI** | Cho LLM trả lời cùng bộ câu hỏi trên hai kho nguồn trước/sau khi bổ sung bài viết. So sánh lượt nhắc, trích dẫn, thị phần nhắc, sắc thái và độ nổi bật của thương hiệu; xem báo cáo và tiếp tục lần đo bị gián đoạn. | UC-07 |
| **Quản trị và kết nối tác tử** | Quản lý tài khoản, phiên đăng nhập, hỗ trợ khôi phục và theo dõi nhật ký tác vụ, lỗi, sử dụng AI. Cung cấp công cụ và tài nguyên cho tác tử qua MCP; các công cụ dùng lại kiểm tra quyền và điều kiện nghiệp vụ hiện có. | Quản trị, UC-11 |

Xem [bản đồ use case](docs/architecture/use-case-map.md) để tra API và mã xử lý tương ứng.

---

## Kiến Trúc Hệ Thống (System Architecture)

Frontend React, TypeScript và Vite gọi API FastAPI qua phiên đăng nhập. Backend chạy workflow tác tử để nghiên cứu, viết và kiểm tra bài. Quy trình xuất bản WordPress kiểm tra điều kiện duyệt phía máy chủ. Docker Compose dùng PostgreSQL 16 cho dữ liệu ứng dụng. SQLite phục vụ nhiều kiểm thử và eval offline.

Xem [tài liệu kỹ thuật](docs/README.md) để tra bản đồ use case, điểm vào API và báo cáo bàn giao.

---

## Cấu Trúc Dự Án (Project Structure)

```text
nhom-19/
├── backend/                    # API, workflow tác tử và lưu trữ
│   ├── app.py                  # Lắp ghép ứng dụng FastAPI
│   ├── api/                    # HTTP handlers, routers và preview
│   ├── core/                   # Runtime, nhật ký vận hành và fixture
│   ├── security/               # Đăng nhập, tài khoản và bảo mật web
│   ├── agent/                  # Workflow và công cụ của tác tử
│   ├── assets/                 # Fonts, skills và hợp đồng JSON Schema
│   ├── domains/
│   │   ├── brand/              # Thương hiệu và AI Visibility
│   │   ├── knowledge/          # Kho tri thức và kiểm chứng
│   │   ├── authoring/          # Soạn thảo và làm mới bài
│   │   ├── editorial/          # Biên tập, lịch nội dung và bộ nhớ
│   │   ├── publishing/         # JSON-LD và xuất bản
│   │   └── newsroom/           # Tòa soạn, thành viên và phạm vi dữ liệu
│   ├── integrations/wordpress/ # OAuth và gửi bài WordPress
│   ├── llm/                    # Client, cấu hình và embeddings
│   ├── mcp_gateway/            # Server và client MCP qua stdio
│   ├── storage/                # Adapter PostgreSQL và SQLite
│   ├── tools/                  # Demo, trial, chẩn đoán và eval offline
│   └── tests/                  # Kiểm thử backend
├── src/                        # Frontend React và TypeScript
│   ├── App.tsx                 # Điều hướng và trạng thái chung
│   ├── features/               # Giao diện theo tính năng
│   │   ├── public/              # Giới thiệu và đăng nhập
│   │   ├── dashboard/          # Trang chủ, hồ sơ và danh sách tòa soạn
│   │   ├── articles/           # Danh sách và chi tiết bài viết
│   │   ├── newsrooms/members/  # Lời mời và quản lý thành viên
│   │   └── admin/              # Các màn hình quản trị
│   └── pages/                  # Các trang bổ trợ như kho nguồn và thương hiệu
├── docs/                       # Đề bài, kiến trúc và báo cáo bàn giao
├── evals/                      # Dữ liệu và ca đánh giá
├── tests/e2e/                  # Kiểm thử trình duyệt
├── data/                       # Fixture và snapshot mẫu được quản lý phiên bản
├── public/                     # Tài nguyên tĩnh của frontend
├── scripts/                    # Lệnh phát triển và công cụ kiểm thử
├── config/vite.config.ts       # Cấu hình Vite
├── deploy/                     # Compose, deploy/docker/Dockerfile.backend và triển khai production
├── .github/workflows/          # Kiểm thử tự động trên GitHub
├── docker-compose.yml          # Điểm vào Compose, nạp deploy/compose.dev.yml
└── README.md
```

Các deploy/docker/Dockerfile.backend nằm trong `deploy/docker/`, cấu hình dịch vụ trong `deploy/compose.dev.yml` và `deploy/compose.prod.yml`. File `docker-compose.yml` ở gốc nạp cấu hình phát triển để giữ nguyên lệnh `docker compose up`. Cấu hình Vite nằm trong `config/vite.config.ts`, Playwright trong `tests/e2e/playwright.config.ts`, quy tắc UI trong `docs/UI_RULES.md`.

Thư mục gốc giữ các điểm vào thông dụng: `package.json`, `package-lock.json`, `requirements.txt`, `tsconfig.json`, `index.html`, `docker-compose.yml`, `README.md` và `AGENTS.md`. File `.env`, `.env.production`, `.env.example` và các file cấu hình Git/Docker ẩn vẫn ở vị trí hiện tại. Cache TypeScript được ghi vào `.local/typescript/`, kết quả Playwright vào `.local/`.

Chi tiết cách đặt module, import và các lệnh Python nằm trong [hướng dẫn backend](backend/README.md). Tài nguyên agent và schema ở `backend/assets/`, minh chứng mẫu ở `docs/traces/`. [Dữ liệu mẫu](data/README.md) được giữ trong Git; dữ liệu sinh khi chạy nằm trong `.local/` đã được ignore.

---

## Hướng Dẫn Cài Đặt và Khởi Chạy

Chạy các lệnh tại thư mục gốc repo. Tạo `.env` nếu chưa có, giữ nguyên cấu hình đang dùng:

| Hệ điều hành | Lệnh tạo `.env` lần đầu |
| --- | --- |
| Linux | `cp .env.example .env` |
| macOS | `cp .env.example .env` |
| Windows (PowerShell) | `Copy-Item .env.example .env` |

Điền `POSTGRES_PASSWORD`; nếu database đã có dữ liệu, dùng lại mật khẩu hiện tại. API key chỉ cần khi sử dụng provider AI thật.

### Cách 1: Docker

Linux cài Docker Engine cùng Compose; macOS/Windows cài và mở Docker Desktop. Dùng bản Compose hỗ trợ [`include`](https://docs.docker.com/compose/how-tos/multiple-compose-files/include/).

Cả ba hệ điều hành dùng cùng lệnh:

```sh
docker compose up -d --build
```

Mở [http://localhost:5174](http://localhost:5174). API: [http://localhost:3002/api/health](http://localhost:3002/api/health). Lần đầu cần tải image và mô hình embedding, nên khởi động lâu hơn.

Dừng: `docker compose stop`. Khi sửa Python: `docker compose restart backend`. Khi đổi `.env`: `docker compose up -d backend`.

Để liên kết WordPress.com khi chạy Docker hoặc Vite, mở Folia tại `http://localhost:5174`. Trong [WordPress.com Applications](https://developer.wordpress.com/apps/), đặt Redirect URL của ứng dụng trùng chính xác với `WORDPRESS_REDIRECT_URI` trong `.env`, kể cả cổng và đường dẫn. Địa chỉ dùng khi phát triển là `http://localhost:5174/api/wordpress/callback`. Nếu WordPress báo `Mismatch in redirect_uri`, kiểm tra cả hai giá trị và Client ID rồi bắt đầu lại từ nút liên kết trong Folia.

### Cách 2: Chạy code cục bộ

Cài **Python 3.12**, **Node.js từ 22.12** và **PostgreSQL 16**. Tạo môi trường Python theo hệ điều hành:

**Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**macOS**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Đặt `DATABASE_URL` và `PGPASSWORD` trong `.env` theo PostgreSQL đang dùng. Nếu chạy database bằng `docker compose up -d postgres`, dùng `DATABASE_URL=postgresql://folio@127.0.0.1:5433/folio_db` và đặt `PGPASSWORD` giống `POSTGRES_PASSWORD`.

Sau đó chạy trên cả ba hệ điều hành:

```sh
npm ci
npm run dev
```

Mở [http://localhost:5174](http://localhost:5174); API ở cổng `3001`. Không cần kích hoạt `.venv`, script tự chọn Python theo hệ điều hành. Nếu chuyển từ Docker sang chạy cục bộ, dừng hai dịch vụ bằng `docker compose stop frontend backend` trước.

**Về macOS:** cấu hình Docker hiện có thể chạy trên Mac Intel và Apple Silicon; PyTorch 2.6 dùng trong image có [wheel CPU cho Linux x86_64 và ARM64](https://download.pytorch.org/whl/cpu/torch/). Ưu tiên [Docker Desktop cho Mac](https://docs.docker.com/desktop/setup/install/mac-install/); nếu chạy trực tiếp trên Apple Silicon, dùng Python ARM64. Embedding hiện dùng CPU trên Mac.


Xem thêm [hướng dẫn triển khai production](deploy/README.md).

---

## Tài khoản mặc định

Hệ thống được cấu hình sẵn 3 tài khoản mặc định phục vụ kiểm thử cục bộ:

Tài khoản mới dùng mật khẩu tối thiểu 8 ký tự, có chữ in hoa và ký tự đặc biệt, và nhận mã khôi phục một lần. Có đổi mật khẩu trong Hồ sơ,
khôi phục bằng mã và hỗ trợ cấp mã từ admin. Xem [luồng tài khoản và cấu hình HTTPS/domain](docs/architecture/authentication.md).

| Tài khoản | Mật khẩu | Vai trò và phạm vi nghiệp vụ |
| :--- | :--- | :--- |
| **`admin`** | `123` | Quản trị viên hệ thống: Quản lý toàn bộ tài khoản Reviewer/Writer, can thiệp xử lý sự cố kỹ thuật (kẹt job xuất bản, chẩn đoán AI), cấu hình nhận diện thương hiệu và kết nối an toàn WordPress |
| **`user`** | `123` | Cộng tác viên biên tập: Khởi tạo bài viết, sửa bản thảo, chạy trợ lý AI sinh nội dung, nộp bài sang hàng chờ duyệt |
| **`user2`** | `123` | Người kiểm duyệt / Chủ biên: Thẩm định hàng chờ, đối chiếu bằng chứng chỉ đọc, trả bài kèm lý do hoặc duyệt xuất bản WordPress |

*(Lưu ý về trải nghiệm 2 chế độ:*
- *Trong **Chế độ Cá nhân (Solo Mode)**: Người dùng có thể sử dụng một tài khoản duy nhất để vừa tạo bài, vừa tự đối chiếu và bấm duyệt xuất bản mà không bị cản trở bởi quy trình phân quyền.*
- *Trong **Chế độ Đội ngũ (Strict Team Mode)**: Đăng nhập tài khoản `user` để nộp bản thảo, sau đó mở phiên riêng đăng nhập `user2` để trải nghiệm quy trình thẩm định hai lớp độc lập).*

---

## Tổng Quan API (API Overview)

FastAPI tự động cung cấp tài liệu OpenAPI / Swagger UI tại đường dẫn `http://127.0.0.1:3001/docs`. Dưới đây là các nhóm endpoint chính:

| Nhóm Domain | Endpoint chính | Phương thức | Mô tả chức năng |
| :--- | :--- | :--- | :--- |
| **Hệ Thống & Xác Thực** | `/api/auth/login`<br>`/api/auth/logout`<br>`/api/auth/me`<br>`/api/admin/users` | POST<br>POST<br>GET<br>GET | Đăng nhập, đăng xuất, truy vấn thông tin phiên hiện tại và quản trị danh sách người dùng |
| **Soạn Thảo Bài Viết** | `/api/articles`<br>`/api/articles/{id}`<br>`/api/articles/{id}/run`<br>`/api/articles/{id}/submit`<br>`/api/articles/{id}/withdraw` | GET / POST<br>GET / PUT<br>POST<br>POST<br>POST | Quản lý danh sách bài viết, lưu nháp, kích hoạt AI viết bài, nộp duyệt và rút bản thảo |
| **Kiểm Chứng Dữ Liệu** | `/api/articles/{id}/recheck`<br>`/api/articles/{id}/editor` | POST<br>POST | Phân tích trích xuất khẳng định, đối chiếu kho bằng chứng và chấm điểm chất lượng biên tập |
| **Nghiên Cứu & RAG** | `/api/research/search`<br>`/api/research/fetch`<br>`/api/b04/runs` | POST<br>POST<br>POST | Tìm kiếm tài liệu web, thu thập snapshot nguồn bất biến và thực hiện lọc trùng prompt |
| **Xuất Bản WordPress** | `/api/articles/{id}/approve`<br>`/api/articles/{id}/reject`<br>`/api/publication-jobs/confirm` | POST<br>POST<br>POST | Phê duyệt bài viết, từ chối kèm lý do sửa đổi và thực hiện xuất bản tự động lên WordPress |

---

## Kiểm Thử & Đánh Giá (Testing & Evaluation)

### 1. Kiểm thử Unit Test & Integration Test

Toàn bộ hệ thống kiểm thử được thiết kế độc lập, không gọi mạng ngoài và không tiêu tốn quota LLM:

```bash
# 1. Kiểm thử backend bằng pytest và stub provider
npm test

# 2. Kiểm tra kiểu TypeScript
npm run typecheck

# 3. Kiểm tra tính toàn vẹn bản dựng (Build check)
npm run build
```

### 2. Đánh giá chất lượng Offline Eval

Đánh giá các tiêu chí trích xuất khẳng định và độ chính xác của quy trình biên tập với bộ fixture ngoại tuyến:

```bash
npm run eval
```

---

<div align="center">
  <sub>Đồ án môn học SE373 — Kiến trúc Phần mềm • <b>Nhóm 19</b> • Trường Đại học Công nghệ Thông tin (ĐHQG-HCM)</sub>
</div>
