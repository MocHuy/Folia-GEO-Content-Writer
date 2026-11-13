<div align="center">

# Folio — AI-Powered GEO Editorial Desk & Content Studio

**Nền tảng Tối ưu hóa Tìm kiếm Tạo sinh (Generative Engine Optimization - GEO) và Tòa soạn Biên tập Nội dung Tích hợp Trợ lý AI Đa Tác tử (Multi-Agent System).**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://reactjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL%2016-336791.svg?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![AI Gateway](https://img.shields.io/badge/UIT_LLM-Gemma%20%7C%20Qwen-8E75C2.svg?style=for-the-badge&logo=google&logoColor=white)](https://uit.edu.vn)
[![Vite](https://img.shields.io/badge/Vite-6.0-646CFF.svg?style=for-the-badge&logo=vite&logoColor=white)](https://vitejs.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

[Giới Thiệu](#gioi-thieu-overview) • [Mô Hình Vận Hành](#mo-hinh-van-hanh--cong-tac-how-it-works) • [Tính Năng Nổi Bật](#tinh-nang-noi-bat-key-features) • [Kiến Trúc Hệ Thống](#kien-truc-he-thong-system-architecture) • [Cấu Trúc Thư Mục](#cau-truc-du-an-project-structure) • [Cài Đặt & Khởi Chạy](#huong-dan-cai-dat-va-khoi-chay) • [Tài Khoản Thử Nghiệm](#tai-khoan-thu-nghiem-demo-accounts) • [Tổng Quan API](#tong-quan-api-api-overview) • [Kiểm Thử & Đánh Giá](#kiem-thu--danh-gia-testing--evaluation)

</div>

---

## Giới Thiệu (Overview)

**Folio** là nền tảng tòa soạn biên tập thông minh hỗ trợ doanh nghiệp và nhà sáng tạo nội dung tối ưu hóa khả năng hiện diện trên các công cụ tìm kiếm trí tuệ nhân tạo thế hệ mới (Generative Engine Optimization - GEO) như **Google AI Overviews**, **ChatGPT Search**, và **Perplexity AI**.

Khi hành vi tìm kiếm của người dùng dịch chuyển từ việc bấm vào danh sách liên kết truyền thống sang nhận câu trả lời tổng hợp trực tiếp từ mô hình ngôn ngữ lớn (LLM), các phương pháp SEO truyền thống dần bộc lộ hạn chế. Folio giải quyết bài toán này thông qua hệ thống Multi-Agent cộng tác kết hợp mô hình Tòa soạn linh hoạt:

- **Nghiên cứu tài liệu đa nguồn (Hybrid RAG):** Kết hợp tìm kiếm từ khóa BM25 tiếng Việt và tìm kiếm ngữ nghĩa Dense Vector, tự động phân hạng nguồn tin cậy (Trust Tiers A/B/C) và chống trùng lặp dữ liệu.
- **Tạo nội dung chuẩn cấu trúc GEO:** Tự động tạo dàn ý và bản thảo với cấu trúc trực diện (Answer-First), danh mục câu hỏi thường gặp (FAQ), bảng dữ liệu so sánh và thẻ dữ liệu cấu trúc JSON-LD (Schema.org).
- **Hệ thống kiểm chứng độc lập (Fact-Checking Pipeline):** Trích xuất khẳng định nguyên tử, đối chiếu từng câu với kho bằng chứng có trích dẫn nguồn nhằm triệt tiêu hiện tượng ảo giác (AI Hallucination).
- **Mô hình Tòa soạn linh hoạt (Flexible Publication Model):** Mỗi tài khoản đều có thể tự tạo không gian làm việc riêng để bắt đầu ngay. Hệ thống hỗ trợ chuyển đổi mượt mà giữa **Chế độ Cá nhân (Solo Mode)** giúp một người làm trọn vẹn từ viết đến đăng, và **Chế độ Đội ngũ (Team Collaboration)** cho phép mời đồng đội qua tên tài khoản để cùng cộng tác.
- **Vòng lặp góp ý & Hoàn thiện bản thảo (Revision & Feedback Loop):** Lưu giữ các phiên bản bài viết rõ ràng, cho phép người duyệt để lại lời nhắn góp ý để người viết tinh chỉnh bài ngày càng hoàn thiện hơn.

---

## Mô Hình Vận Hành & Cộng Tác (How It Works)

Folio được thiết kế theo hướng tinh gọn và thân thiện, giúp bạn bắt đầu viết bài nhanh chóng khi làm việc một mình, và dễ dàng mở rộng khi có thêm đồng đội:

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

### 1. Quản Trị Tòa Soạn & Cơ Chế Cộng Tác (Editorial Workspace & Collaboration)

- **Không gian xuất bản độc lập:** Khởi tạo và quản lý Tòa soạn theo từng thương hiệu, tách biệt kho dữ liệu bài viết, tài liệu tham khảo và cấu hình xuất bản.
- **Mời cộng tác viên theo tên người dùng:** Chủ tòa soạn dễ dàng mời thành viên khác cùng tham gia tác nghiệp thông qua tên tài khoản (`username`) với vai trò tương ứng (`writer` hoặc `reviewer`).
- **Chuyển đổi quy chế kiểm duyệt:**
  - **Chế độ Cá nhân (Solo Mode):** Không áp đặt rào cản phân quyền, tác giả vừa chỉ đạo AI viết bài vừa có quyền phê duyệt xuất bản thẳng lên WordPress.
  - **Chế độ Đội ngũ (Strict Team Mode):** Kích hoạt cổng kiểm duyệt nghiêm ngặt trên máy chủ (Approval Gate), tách bạch nghĩa vụ giữa người soạn thảo và người phê duyệt.

### 2. Dành Cho Người Tạo Nội Dung & Cộng Tác Viên (Writer Experience)

- **Trợ lý lập kế hoạch nội dung:** Phân tích hồ sơ nhận diện thương hiệu (Brand Voice, thông điệp cốt lõi, từ khóa cấm) và sinh 30 prompt tìm kiếm định hướng nội dung (UC-01).
- **Rà soát & Lọc trùng prompt (Prompt Dedup):** Thuật toán đối chiếu khoảng cách ngữ nghĩa nhằm loại bỏ các câu hỏi trùng lặp trước khi bắt đầu tạo bài viết (UC-07).
- **Không gian soạn thảo cộng tác cùng AI:**
  - Soạn thảo bản thảo tự do hoặc yêu cầu AI tạo nháp nhanh theo cấu trúc GEO (UC-03).
  - Tự động sinh cấu trúc dữ liệu JSON-LD Schema (Article, FAQPage) sẵn sàng nhúng vào website (UC-06).
  - Bảng cảnh báo kiểm chứng: Hiển thị danh sách các câu khẳng định chưa đủ nguồn dẫn để tác giả bổ sung trước khi nộp duyệt (UC-04).
- **Quản lý vòng đời bản thảo:** Nộp bản thảo sang hàng chờ duyệt (tự động cố định snapshot phiên bản), chủ động rút lại bài để chỉnh sửa khi cần, tiếp nhận góp ý chi tiết từ người duyệt để nâng cấp phiên bản (UC-10).

### 3. Dành Cho Người Kiểm Duyệt & Chủ Biên (Reviewer Experience)

- **Hàng chờ thẩm định chuyên dụng (Review Queue):** Phân loại và sắp xếp bản thảo theo thời gian nộp, tác giả và mức độ rủi ro thông tin.
- **Giao diện đối chiếu hai màn hình (Inspection Split-Screen):**
  - **Khung bản thảo chỉ đọc (Read-only Snapshot):** Khóa cứng nội dung bản thảo đã nộp để bảo toàn tính toàn vẹn, highlight trực quan các câu khẳng định đã được kiểm chứng.
  - **Bảng bằng chứng thực tế:** Bấm vào từng câu để hiển thị trích đoạn nguyên văn từ tài liệu gốc, tên miền nguồn và thời gian thu thập.
- **Báo cáo thẩm định chất lượng (Editor Critique):** AI Editor tự động chấm điểm và đánh giá bản thảo dựa trên 15 tiêu chí chất lượng nội dung khắt khe (UC-05).
- **Quyết định xuất bản an toàn:**
  - Yêu cầu sửa đổi (Reject): Nhập phản hồi cụ thể kèm lý do gửi ngược lại cho tác giả để yêu cầu nâng cấp bản thảo.
  - Phê duyệt & Đăng bài (Approve & Publish): Ký duyệt số hóa và kích hoạt tiến trình tự động xuất bản lên CMS WordPress (UC-10).

### 4. Dành Cho Quản Trị Viên & Vận Hành Kỹ Thuật (Admin & Operations)

- **Quản trị toàn diện tài khoản & Phân quyền (User Management & RBAC):** Cấp phát tài khoản, phân định vai trò (`writer`, `reviewer`), thu hồi phiên làm việc tức thời khi có rủi ro bảo mật và hỗ trợ khôi phục tài khoản.
- **Xử lý sự cố & Cứu hộ tác vụ (System Troubleshooting & Recovery):**
  - Giám sát và can thiệp sửa chữa khi tiến trình xuất bản WordPress gặp sự cố mạng hoặc lỗi kết nối (cơ chế `reconcile` và chạy lại tác vụ thất bại).
  - Kiểm thử và chẩn đoán đường truyền đến cổng AI Gateway (`/api/ai/test`), chủ động xử lý khi LLM bị gián đoạn hoặc vượt ngưỡng hạn ngạch.
  - Phân tích nhật ký kiểm toán bất biến (Audit Trail) để điều tra và xử lý triệt để các xung đột dữ liệu hoặc cảnh báo sai lệch.
- **Quản lý tích hợp WordPress an toàn:** Kết nối thông qua Application Password / OAuth 2.0, bảo mật toàn bộ thông tin xác thực tách biệt khỏi kho dữ liệu bài viết.
- **Bảo toàn nhận diện thương hiệu (Brand Voice):** Độc quyền thiết lập bộ quy chuẩn thương hiệu, đối tượng độc giả và danh mục từ khóa cấm kỵ nhằm bảo đảm nội dung do AI sinh ra luôn chuẩn mực.

---

## Kiến Trúc Hệ Thống (System Architecture)

Hệ thống được xây dựng theo kiến trúc phân tầng (Layered Clean Architecture) kết hợp mô hình Hướng miền nghiệp vụ (Domain-Driven Design), phân tách thành 5 Domain độc lập:

```
[ FRONTEND CLIENT ]
(React 18 + TypeScript + Vite)
         │
         │ RESTful API / Session Cookies
         ▼
[ FASTAPI COMPOSITION ROOT ] (backend/app.py)
         │
         ├── routers/system.py              ──> Domain 1: System Admin & Access Control (UC-09)
         ├── routers/article_production.py  ──> Domain 2: Article Production & State Machine (UC-03, UC-05, UC-06)
         ├── routers/fact_checking.py       ──> Domain 3: Claim Verification & Evidence Checking (UC-04)
         ├── routers/research_rag.py        ──> Domain 4: Research RAG & Knowledge Base (UC-01, UC-02, UC-07)
         └── routers/wordpress_publishing.py──> Domain 5: WordPress Integration & Publishing (UC-10)
         │
         ▼
[ AGENTIC CORE & RAG PIPELINE ]
(UIT LLM Gateway: Gemma 2 / Qwen 2.5 • Hybrid Retrieval: BM25 + Vector RRF)
         │
         ▼
[ DATA ACCESS LAYER / STORAGE ABSTRACTION ]
(WorkspaceStoreProtocol / Storage Factory)
         │
         └── Database: PostgreSQL 16 (17 Tables, 12 PL/pgSQL Triggers, Concurrency Control)
         │
         ▼
[ EXTERNAL SERVICES ]
(WordPress REST API • Web Knowledge Fetcher • UIT LLM Service)
```

### Bảng Công Nghệ Sử Dụng (Tech Stack)

| Thành phần | Công nghệ / Thư viện | Vai trò |
| :--- | :--- | :--- |
| **Frontend** | React 18, TypeScript 5, Vite 6, Lucide Icons | Giao diện quản trị tòa soạn, bảng kiểm chứng và tương tác bản thảo |
| **Backend Framework**| Python 3.11+, FastAPI 0.115+, Uvicorn | API Gateway, Dependency Injection, định tuyến Domain Routers |
| **AI / LLM** | UIT LLM Gateway (Gemma 2, Qwen 2.5), httpx | Sinh dàn ý, biên soạn bài viết, phân tích khẳng định, chấm điểm biên tập |
| **RAG & Search** | BM25, Dense Vector Embeddings, RRF | Thuật toán truy xuất lai ghép tài liệu tiếng Việt |
| **Cơ sở dữ liệu** | PostgreSQL 16 | Lưu trữ workspace, bảng nháp, snapshot bằng chứng, phiên bản bài viết |
| **Bảo mật & Phân quyền**| PBKDF2-HMAC-SHA256, Session Cookies, RBAC | Xác thực người dùng, bảo vệ máy chủ, ngăn chặn truy cập trái phép |
| **Tích hợp CMS** | WordPress REST API Client | Xuất bản bài viết tự động theo luồng công việc đã duyệt |

---

## Cấu Trúc Dự Án (Project Structure)

```
nhom-19/
├── backend/                             # Mã nguồn Backend (Python/FastAPI)
│   ├── api/                             # Tầng giao tiếp API & Routing
│   │   ├── routers/                     # Domain Routers (FastAPI APIRouter)
│   │   │   ├── system.py                # Router Quản trị & Xác thực
│   │   │   ├── article_production.py    # Router Soạn thảo & Bản thảo
│   │   │   ├── fact_checking.py         # Router Kiểm chứng & Bằng chứng
│   │   │   ├── research_rag.py          # Router Nghiên cứu & Tài liệu
│   │   │   └── wordpress_publishing.py  # Router Xuất bản WordPress
│   │   └── errors.py                    # Xử lý ngoại lệ chuẩn hóa
│   ├── domains/                         # 5 Gói Domain nghiệp vụ (DDD)
│   │   ├── system_admin/                # Quản trị hệ thống, RBAC & Approval Gate
│   │   ├── article_production/          # Máy trạng thái bài viết & Editor Critique
│   │   ├── fact_checking/               # Phân tích khẳng định & Đối chiếu nguồn
│   │   ├── research_rag/                # Tìm kiếm lai ghép BM25 + Vector
│   │   └── wordpress_publishing/        # Quản lý tác vụ xuất bản WordPress
│   ├── storage/                         # Data Access Layer & Database Adapters
│   │   ├── interfaces/                  # Storage Protocols (WorkspaceStoreProtocol)
│   │   ├── workspace.py                 # Workspace Data Store triển khai chính
│   │   ├── postgres_schema.py           # PostgreSQL DDL Schema (17 bảng & triggers)
│   │   ├── export_to_postgres.py        # Công cụ kết xuất và khởi tạo dữ liệu PostgreSQL
│   │   └── factory.py                   # Storage Factory khởi tạo bộ lưu trữ
│   ├── llm/                             # Tích hợp UIT LLM Gateway & Hợp đồng AI
│   ├── tests/                           # Bộ kiểm thử Unit Test & Integration Test Backend
│   ├── app.py                           # Application Composition Root
│   └── __main__.py                      # Điểm khởi chạy Backend server
├── src/                                 # Mã nguồn Frontend (React + TypeScript)
│   ├── components/                      # Các thành phần giao diện tái sử dụng
│   ├── features/                        # Các tính năng giao diện chuyên sâu
│   │   └── preview/                     # Mẫu tương tác thẩm định & Xem trước
│   ├── pages/                           # Các trang chức năng chính
│   │   ├── Articles.tsx                 # Quản lý danh sách & Hàng chờ duyệt
│   │   ├── ArticleDetail.tsx            # Chi tiết bài viết & Đối chiếu kiểm chứng
│   │   ├── Knowledge.tsx                # Quản lý kho nguồn tài liệu
│   │   ├── Brand.tsx                    # Hồ sơ thương hiệu & Cài đặt
│   │   ├── Users.tsx                    # Danh sách người dùng
│   │   └── Login.tsx                    # Đăng nhập hệ thống
│   ├── api.ts                           # API Client kết nối Backend
│   ├── auth.ts                          # Phân quyền & Định nghĩa vai trò
│   └── App.tsx                          # Điều phối Routing & Trạng thái ứng dụng
├── docs/                                # Tài liệu thiết kế & Báo cáo kỹ thuật
│   ├── architecture/                    # Thiết kế kiến trúc phân tầng & lộ trình refactor
│   └── TongQuanDoAn/                    # Yêu cầu đề tài, diễn giải 11 Use Case & Tiêu chí
├── evals/                               # Bộ dữ liệu đánh giá Offline Eval
├── scripts/                             # Scripts tiện ích & init database
│   └── init_postgres.sql                # DDL tham khảo từ cấu hình Docker cũ
├── Dockerfile                           # Đóng gói Backend container
├── Dockerfile.frontend                  # Đóng gói Frontend container
├── docker-compose.yml                   # Điều phối toàn bộ dịch vụ (DB + BE + FE)
├── requirements.txt                     # Danh sách thư viện Python
├── package.json                         # Cấu hình dự án Node.js / Frontend
└── README.md                            # Tài liệu hướng dẫn sử dụng
```

---

## Hướng Dẫn Cài Đặt và Khởi Chạy

Dự án hỗ trợ 2 hình thức khởi chạy: **Chạy tự động bằng Docker (Khuyến nghị)** hoặc **Chạy thủ công cục bộ**.

---

### Phương Án 1: Khởi Chạy Trọn Gói Bằng Docker (Khuyến nghị)

Đây là phương thức nhanh nhất. Bạn **không cần cài đặt Python, Node.js hay PostgreSQL trên máy tính**. Docker sẽ tự động thiết lập toàn bộ 3 dịch vụ:

- **Database:** PostgreSQL 16 tại cổng `5432`. Backend tự tạo schema khi khởi động và lưu dữ liệu trong volume `folio_pgdata`.
- **Backend:** FastAPI Server tại cổng `3001`.
- **Frontend:** React + Vite tại cổng `5173`.

#### 1. Yêu cầu môi trường
- Đã cài đặt **Docker Desktop** (trên Windows/macOS) hoặc **Docker Engine & Docker Compose** (trên Linux).

#### 2. Khởi chạy
Mở terminal tại thư mục gốc. Tạo `.env` từ `.env.example` nếu chưa có. Điền `POSTGRES_PASSWORD` bằng mật khẩu đang dùng nếu volume PostgreSQL đã tồn tại.

```bash
docker compose config --quiet
docker compose up -d --build
```

- Truy cập giao diện ứng dụng: **[http://localhost:5173](http://localhost:5173)**
- Kiểm tra API: **[http://localhost:3001/api/health](http://localhost:3001/api/health)**
- Kết nối trực tiếp cơ sở dữ liệu: `127.0.0.1:5432`, user `folio`, database `folio_db`. Dùng mật khẩu trong `.env`.

Vite tự cập nhật khi sửa mã nguồn frontend. Sau khi sửa mã Python, chạy `docker compose restart backend`. Sau khi sửa biến trong `.env`, chạy `docker compose up -d backend` để nạp cấu hình mới. Xem [kết nối WordPress.com và giao diện Hiên Trà](docs/wordpress-hien-tra.md).

Lần khởi động đầu tiên trên database trống sẽ tạo dữ liệu demo. Nếu cần chuyển dữ liệu từ `.local/workspace.sqlite3`, chạy các lệnh sau trước khi khởi động backend lần đầu trên volume mới:

```bash
docker compose up -d --wait postgres
.venv/bin/python -m backend.storage.export_to_postgres
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U folio -d folio_db < .local/workspace_postgres_dump.sql
docker compose up --build
```

File SQL chứa dữ liệu workspace và thông tin xác thực đã băm. Giữ file trong `.local/`. HTML thu thập ở bản SQLite cũ có thể nằm trong các file riêng dưới `.local/raw-snapshots/`; lệnh xuất SQL chỉ chuyển dữ liệu trong database.

#### 3. Dừng ứng dụng
Khi không sử dụng nữa:

```bash
docker compose stop
```

---

### Phương Án 2: Khởi Chạy Thủ Công Cục Bộ (Không dùng Docker)

Dành cho các thành viên muốn chạy trực tiếp bằng trình thông dịch trên máy cá nhân:

#### 1. Yêu cầu môi trường
- **Python:** Phiên bản `3.11` trở lên.
- **Node.js:** Phiên bản `20.0` trở lên (Khuyến nghị `22.x`).
- **npm:** Phiên bản `10.x` trở lên.
- **PostgreSQL:** Một database PostgreSQL mà backend có quyền tạo bảng và ghi dữ liệu.

#### 2. Cài đặt các gói phụ thuộc
```bash
# 1. Khởi tạo môi trường ảo Python
python -m venv .venv

# 2. Kích hoạt môi trường ảo
# Trên Linux/macOS:
source .venv/bin/activate
# Trên Windows (Command Prompt / PowerShell):
# .venv\Scripts\activate

# 3. Cài đặt thư viện Python
pip install -r requirements.txt

# 4. Cài đặt các gói phụ thuộc Frontend
npm install
```

#### 3. Cấu hình biến môi trường
```bash
cp .env.example .env
```
Đặt `DATABASE_URL` trong `.env` theo database của bạn. API key là tùy chọn khi chạy demo.

#### 4. Khởi chạy đồng thời Backend và Frontend
Tại thư mục gốc, chạy lệnh:

```bash
npm run dev
```

Hệ thống sẽ khởi động song song:
- **Backend FastAPI:** `http://127.0.0.1:3001`
- **Frontend Vite:** `http://127.0.0.1:5173`

Mở trình duyệt truy cập: **[http://127.0.0.1:5173](http://127.0.0.1:5173)**.

---

### Phương Án 3: Chạy Kết Hợp (PostgreSQL Docker + Code Cục Bộ)

Nếu bạn muốn chạy database PostgreSQL bằng Docker nhưng muốn chạy code ngoài máy thật để debug nhanh:

```bash
# 1. Bật riêng cơ sở dữ liệu PostgreSQL chạy ngầm
docker compose up -d postgres

# 2. Khởi chạy ứng dụng ngoài máy thật
# Đặt DATABASE_URL và PGPASSWORD cục bộ theo .env.example.
docker compose stop frontend backend
npm run dev
```

---

## Tài khoản mặc định

Hệ thống được cấu hình sẵn 3 tài khoản mặc định phục vụ kiểm thử cục bộ:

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
# 1. Chạy toàn bộ 899+ ca kiểm thử Backend (Python unittest/pytest)
pytest backend/tests/

# 2. Kiểm thử Frontend và Type Checking
npm test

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
