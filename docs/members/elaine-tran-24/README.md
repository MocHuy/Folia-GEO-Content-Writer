# Không gian Làm việc: Trần Ánh Dương

- **GitHub Username:** `elaine-tran-24`
- **Domain Nghiệp vụ Chính:** **2. Knowledge & Verification**
- **Use Cases Phụ trách Chính:**
  - **UC-02:** Nghiên cứu nguồn và kho tri thức (RAG)
  - **UC-04:** Fact-checker (Kiểm chứng sự thật)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Hybrid Retrieval Engine:** [`backend/domains/knowledge/retrieval/`](../../backend/domains/knowledge/retrieval/)

---


## Phạm vi ngân sách gọi AI

`main` chưa có `backend/agent/run_budget.py`; workflow dùng trần tổng `maxRunCalls` (mặc định 24) và bộ đếm `runCallCount`.

Ngân sách riêng chỉ áp dụng UC2 (discovery 30, metadata 90, research 120) và UC4 (verification 60). Writer/Editor dùng lại trần tổng trên main, không còn trần writing riêng 50. Retry/fallback vẫn tính mỗi request thật; lượt UC2/UC4 vẫn tăng bộ đếm tổng như trước, nên có thể làm Writer/Editor chạm trần. Không tự nâng trần của các UC khác.

File sửa cho phần này: `backend/agent/run_budget.py` bỏ ngân sách writing; `backend/agent/workflow.py` khôi phục kiểm tra trần và hành vi review của main cho Writer/Editor; `backend/core/runtime.py` chỉ tạm dừng theo ngân sách riêng UC2/UC4; `backend/api/articles.py` chỉ tăng ngân sách giai đoạn thuộc UC2/UC4 khi tiếp tục. Test regression nằm trong `backend/tests/agent/test_budget_scope.py`.

Kiểm tra offline: 105 passed, 3 failed trong nhóm ngân sách, research controls, fallback, provider workflow và Writer. Ba lỗi Writer thuộc `test_outline_repairs_at_most_twice_and_records_trace`, đã tái hiện với workflow HEAD trước sửa ngân sách; chưa được sửa trong lần này.

## Lưu ý khi chạy Docker

Chạy các lệnh dưới đây tại thư mục gốc repo, nơi có `docker-compose.yml`.

- Compose hiện yêu cầu GPU NVIDIA và đặt `EMBEDDING_DEVICE: cuda`. Máy cần driver NVIDIA và Docker có quyền sử dụng GPU; có thể kiểm tra bằng `docker compose exec -T backend nvidia-smi` khi backend đã chạy.
- Máy chỉ có CPU cần chỉnh cấu hình Compose cục bộ: bỏ khối `backend.deploy.resources.reservations.devices` yêu cầu NVIDIA và đổi `backend.environment.EMBEDDING_DEVICE` thành `cpu`. Chỉ đổi `.env` là chưa đủ vì giá trị trong Compose được ưu tiên. Image hiện vẫn cài PyTorch bản CUDA nên tải nặng dù chạy CPU; không đổi sang wheel CPU khi còn assertion `torch.version.cuda` trong Dockerfile.
- F2LLM cần tải model/tokenizer từ Hugging Face lần đầu. Cài xong Torch chưa có nghĩa model đã được tải. Lỗi `Failed to resolve huggingface.co` là lỗi DNS/mạng của container; kiểm tra kết nối trước khi thử lại. Cache nằm trong volume runtime qua `HF_HOME`; không xóa volume để sửa lỗi tải model.
- Điền mật khẩu PostgreSQL và các key/model cần dùng trong `.env`. Để bật chat fallback, phải điền cả key lẫn chat model theo [hướng dẫn fallback](05-model-fallback.md). Không commit `.env` hoặc key thật.
- Khi đổi `.env` hoặc cấu hình Compose, tạo lại backend bằng `docker compose up -d --no-deps --force-recreate backend`. Khi đổi `requirements.txt` hoặc deploy/docker/Dockerfile.backend, cần build lại image.
- Nếu chạy hai bản clone cùng lúc, tên project khác nhau chưa đủ tránh trùng `container_name` và cổng host. Bản test cục bộ dùng tên `folio-test-*`, cổng PostgreSQL `5433`, backend `3002`, frontend `5174`; đây là cấu hình test riêng, không phải cổng mặc định của repo. Không đưa các thay đổi riêng này vào commit tính năng.
- Không chạy `docker compose down -v` nếu muốn giữ dữ liệu PostgreSQL và cache model, vì tùy chọn `-v` xóa các volume do Compose quản lý.

### Kiểm tra dependency MCP và chạy test

`requirements.txt` đã có `mcp==1.30.0`. Image backend dùng Python 3.11; MCP cần Python từ 3.10. Thiếu `mcp` trong venv trên máy không đồng nghĩa container cũng thiếu.

```powershell
docker compose exec -T backend python -c "from importlib.metadata import version; print(version('mcp'))"
```

Nếu container chưa có dependency sau khi pull code:

```powershell
docker compose build backend
docker compose up -d --no-deps --force-recreate backend
```

Để chạy test offline với dependency của image, mount repo vào container tạm để nạp cả fixture trong `backend/tests/conftest.py`. Không truyền `.env` hoặc các key thật vào container test:

```powershell
docker run --rm --network none --entrypoint python --mount "type=bind,source=$($PWD.Path),target=/app,readonly" --workdir /app nhom-19-test-backend -m pytest backend/tests/security/test_auth_storage.py -q --tb=short -p no:cacheprovider --basetemp=/tmp/folio-auth-tests
```

Lệnh trên dùng tên image của bản clone test. Nếu tên image khác, xem cột IMAGE trong `docker compose images` và thay `nhom-19-test-backend` tương ứng. Có thể thay đường dẫn test bằng bộ test cần kiểm tra. Cài đủ MCP chỉ giải quyết lỗi import; không tự sửa các assertion đang thất bại ở test hồ sơ thương hiệu hoặc visibility.

### Phạm vi ghi chú lần này

Chỉ bổ sung README này để người nhận biết điều kiện chạy Docker, tránh xung đột giữa hai clone và kiểm tra dependency trước khi test. Không thay đổi deploy/docker/Dockerfile.backend, Compose, dependency hay hành vi UC trong lần cập nhật tài liệu này.

## Cập nhật UC-02 ngày 05/12/2026

Ba task được bàn giao theo thứ tự commit, đối chiếu với HEAD `5be876c` (`repair source workflow and add free search tool, fix uc2`):

1. [Thêm giai đoạn tìm kiếm tự do trước nghiên cứu trong allowlist](01-search-tu-do.md): cấu hình Google Safe Browsing, quy trình hai giai đoạn, cách chạy và các file liên quan.
2. [Phạm vi kho tri thức theo tòa soạn và bài viết](02-pham-vi-kho-tri-thuc.md): cách ly dữ liệu, tài liệu thương hiệu dùng chung và nguồn ngoài theo bài.
3. [Quản lý nguồn và xem thống kê](03-quan-ly-nguon-thong-ke.md): danh sách URL/domain, chủ đề, phiên bản nguồn, trích dẫn và cách đọc thống kê.
4. [Bổ sung nối luồng nghiên cứu](04-research-integration.md): workflow/API, hoạt động nghiên cứu và dừng/chạy tiếp. Phần sửa xác minh snapshot được giữ trong commit UC04 riêng.
5. [Fallback model khi dịch vụ AI chính lỗi](05-model-fallback.md): điền key/model, cơ chế chuyển provider, test và danh sách file thay đổi.

Mỗi tài liệu ghi thay đổi và lý do so với mốc trên. Ba task chính được chia theo thứ tự; phần nối research được bổ sung ở commit thứ tư. Các lỗi xác minh snapshot phát hiện trong quá trình kiểm tra được sửa bằng commit UC04 riêng. Các file dùng chung được chọn từng hunk; không dùng `git add .`.

**Cấu hình cần bổ sung:** thêm `GOOGLE_SAFE_BROWSING_API_KEY=<key-cua-ban>` vào `.env` của backend để đánh giá domain mới. Có thể liên hệ **elainetran-24** để được hỗ trợ cấu hình. Chỉ commit tên biến/placeholder trong `.env.example`, không commit key thật.

Các ghi chú Bé Mè trong [beme-413-local-changes.md](beme-413-local-changes.md) là ghi chú lịch sử; danh sách stage hiện tại cần đối chiếu diff thực tế, vì một số file dùng chung đã có thêm thay đổi UC-02.

## Cập nhật sau khi đồng bộ main ngày 06/12/2026

- `backend/api/visibility_jobs.py`: danh sách cấu hình đo hiển thị cả tài liệu thương hiệu dùng chung và nguồn được trích dẫn trong các bài có thể đo. Khi tạo phép đo, server vẫn lọc nguồn theo bài đã chọn, không tự dùng toàn bộ kho nguồn.
- `backend/tests/brand/test_visibility_jobs.py`: gắn nguồn mẫu với bài, tạo citation và snapshot hợp lệ; khi thay bộ nguồn, tăng phiên bản bài và đo trên revision mới. Nguồn không thuộc bài vẫn bị loại.
- `backend/tests/knowledge/test_uc2_pipeline.py`: bổ sung lại file kiểm thử offline bị thiếu để các test khác import được helper `doc` và `Judge`. File còn các test chưa đồng bộ với contract hiện tại, không coi việc khôi phục file là bộ test đã pass.
- `src/App.tsx`: sửa nút mở nguồn trong BrandWorkflow sang điều hướng trang Knowledge; xử lý lỗi kiểu dữ liệu còn lại sau khi ghép conflict với main.
- `deploy/docker/Dockerfile.frontend`: sao chép `backend/assets/contracts/` vào image vì code preview import fixture từ thư mục này khi build.
- Giữ nguyên ngân sách tìm nguồn: bước khám phá domain có trần 20 URL; bước nghiên cứu trong allowlist có trần riêng 100 URL, tối đa 10 kết quả mỗi truy vấn. Test đang kỳ vọng trần allowlist 20 cần được đồng bộ trong lần sửa test tiếp theo.

### Kết quả kiểm tra và phần còn lại

- Lượt kiểm thử tập trung có 26 test pass, gồm 23 test Visibility/phạm vi nguồn và 3 ca ngân sách URL. Sau lượt này đã trả ngân sách allowlist về 100 theo thiết kế; kết quả của 3 ca ngân sách không còn đại diện cho code hiện tại. Chưa chạy lại toàn bộ suite sau các chỉnh sửa.
- TypeScript và Vite build pass trong container frontend khi mount `backend/assets/contracts/` theo đường dẫn đã bổ sung vào Dockerfile. Chưa rebuild image frontend để kiểm tra riêng bước COPY.
- Offline eval trả exit code 1; có ca MCP `kb_search` không trả đoạn trích. Đây là eval fixture offline, không phải kết quả đo hiệu năng model AI.
- `npm run lint:ui` còn lỗi màu hex có sẵn tại `src/features/research/source-manager.css:230`. `git diff --check` không báo lỗi.
- Lượt chạy toàn bộ test trước các sửa đổi có 1.731 pass, 37 fail, 1 skip và bỏ qua 2 file do thiếu helper. Không dùng số liệu này để khẳng định trạng thái hiện tại đã sẵn sàng merge main.

## Giao diện phụ trách

Trang giới thiệu và màn hình đăng nhập. [Trang giới thiệu](../../../src/features/public/Home.tsx) · [Đăng nhập](../../../src/features/public/Login.tsx)

## Bàn giao N6.2

Phạm vi UC-02 và UC-04. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/02-knowledge-and-verification/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-02 | | | |
| UC-04 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Web Research & Snapshot** | [`backend/domains/knowledge/research.py`](../../backend/domains/knowledge/research.py), [`backend/domains/knowledge/source_repository.py`](../../backend/domains/knowledge/source_repository.py) | Cào nội dung web từ allowlist, lưu snapshot nguyên bản bất biến trong SQLite. |
| **Hybrid Search (BM25 + Vector)** | [`backend/domains/knowledge/retrieval/service.py`](../../backend/domains/knowledge/retrieval/service.py) | Lập chỉ mục kép, thuật toán Reciprocal Rank Fusion (RRF) để xếp hạng kết quả tối ưu. |
| **Fact-Checker Agent** | [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py) | Điều phối quy trình kiểm chứng sự thật cho từng bài viết. |
| **Claim Extraction** | [`backend/agent/claim_extraction.py`](../../backend/agent/claim_extraction.py) | Phân rã bài viết thành các mệnh đề nguyên tử (Atomic Claims). |
| **Evidence Policy** | [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py) | Phân loại độ tin cậy nguồn theo 3 cấp độ (Tier A/B/C) và xác minh tính hợp lệ của số liệu. |
| **Frontend Knowledge & Fact-Check** | [`src/pages/Knowledge.tsx`](../../src/pages/Knowledge.tsx), [`src/EvidenceInspector.tsx`](../../src/EvidenceInspector.tsx) | Quản lý kho nguồn và panel soi chiếu chứng cứ từng claim. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu thuật toán Reciprocal Rank Fusion (RRF):** Giải thích công thức tính điểm kết hợp giữa xếp hạng từ khóa BM25 và khoảng cách cosine của Vector search:
   $$RRF\_Score(d) = \sum_{m \in \{BM25, Vector\}} \frac{1}{k + r_m(d)}$$
2. **Hiểu chính sách đối chiếu bằng chứng (Evidence Policy):** Giải thích tại sao số liệu định lượng bắt buộc phải có ít nhất 1 nguồn Tier A hoặc 2 nguồn Tier B độc lập chứng thực.
3. **Cơ chế Snapshot bảo vệ chống Prompt Injection:** Giải thích tại sao phải lưu snapshot thô vào SQLite trước khi đưa vào Agent thay vì để Agent truy cập trực tiếp web sống.

