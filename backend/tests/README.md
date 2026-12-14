# Kiểm thử backend

Các file kiểm thử được nhóm theo phần mã nguồn phụ trách:

```text
tests/
├── agent/          # Workflow, writer, verification và ngân sách
├── authoring/      # Soạn thảo, làm mới và xóa bài
├── brand/          # Brief, prompt, semantic dedup và AI Visibility
├── backend/assets/contracts/      # Schema và hợp đồng dữ liệu
├── core/           # Ứng dụng, vận hành và hiệu năng pipeline
├── editorial/      # Biên tập, phiên bản và lịch nội dung
├── integrations/   # WordPress và MCP
├── knowledge/      # Nguồn, crawl, retrieval và fact-check
├── llm/            # Provider, embeddings, fallback và chẩn đoán
├── newsroom/       # Tòa soạn, thành viên và phạm vi dữ liệu
├── publishing/     # Schema, duyệt và xuất bản
├── security/       # Đăng nhập, tài khoản và bảo mật production
├── storage/        # Repository và PostgreSQL
├── tools/          # CLI trial và môi trường mini-web
├── helpers/        # Helper writer và đường dẫn fixture
└── fixtures/       # Dữ liệu kiểm thử dùng chung
```

Chạy từ thư mục gốc dự án:

```sh
npm test
.venv/bin/python -m pytest backend/tests/knowledge -q
.venv/bin/python -m pytest backend/tests/security/test_account_security.py -q
```

`npm test` tự khám phá các thư mục con. Fixture chặn crawl trực tiếp nằm trong `backend/tests/conftest.py`; test provider dùng stub hoặc transport giả, không đọc `.env` hay gọi model/search provider. Các kiểm thử cần dịch vụ tùy chọn có thể được bỏ qua khi môi trường chưa được cấu hình.

Import helper bằng đường dẫn đầy đủ, ví dụ `backend.tests.helpers.writer`. Lấy tài nguyên dự án qua `backend.paths.ROOT`, lấy fixture qua `backend.tests.helpers.paths.FIXTURES`, để việc di chuyển file không thay đổi đường dẫn dữ liệu.
