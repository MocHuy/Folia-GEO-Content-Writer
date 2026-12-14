# Cập nhật UC2, khám phá nguồn và quản lý nguồn

Cập nhật ngày 04/12/2026, múi giờ Asia/Saigon. Branch đang làm việc: `uc2-uc4-update`. Tài liệu mô tả code đang có trong workspace và các file cần đưa vào commit. Mã nguồn tiếp tục nằm ở thư mục triển khai; các đường dẫn dưới đây là danh mục thay đổi, không phải bản sao mã nguồn.

## 1. Hành vi đã triển khai

### Khám phá và xét duyệt nguồn

Source Discovery tìm kiếm tự do để lưu ứng viên và phát hiện tên miền. Một URL được tìm thấy chưa tự động được phép dùng cho Research Agent. Luồng đánh giá thu thập bằng chứng an toàn, robots.txt, điều khoản sử dụng, tổ chức, loại nguồn, chủ đề và tier đề xuất; người có quyền xét duyệt mới quyết định cho phép hoặc chặn.

Google Safe Browsing có kết quả kiểm tra riêng. Trường `security.suspicious` vẫn phục vụ phát hiện nội dung đáng ngờ/prompt injection. Thiếu khóa hoặc lỗi dịch vụ Safe Browsing được ghi là kiểm tra chưa hoàn tất. Điều khoản sử dụng cần bằng chứng và trích nguyên văn để người duyệt xác nhận. Kết quả tìm tự do được lưu để xem lại và tải/gắn vào bài sau khi tên miền được duyệt.

Tên miền đã có quyết định giữ quyết định cuối cùng khi một lần đánh giá lại thất bại. Lần thất bại được lưu riêng để đối chiếu; nó không tự ghi đè quyết định đã duyệt.

### UC2 và tri thức của bài

UC2 nhận topic và target prompts, tạo nhiều truy vấn, tìm và fetch trong allowlist hiệu lực của tòa soạn. Nguồn được gắn theo bài qua membership; snapshot đang chọn được giữ ổn định. Nội dung mới tạo candidate, người dùng chọn “Dùng phiên bản mới” trước khi đổi nguồn cho nghiên cứu tiếp theo. Bằng chứng của citation đã dùng vẫn tra được phiên bản cũ.

Usage gắn với bài, snapshot, vị trí citation và thời điểm sử dụng. Thống kê mặc định phản ánh citation nội bộ trong phiên bản bài hiện tại; chế độ lịch sử đọc usage đã lưu. Mỗi domain/URL được đếm theo số bài khác nhau. Chủ đề bài có nhiều nhãn, do người dùng chọn hoặc LLM đề xuất rồi lưu, độc lập với chủ đề nguồn.

Lưu trữ ẩn tên miền khỏi danh sách hoạt động và ngừng sử dụng cho nghiên cứu mới, giữ lịch sử và bằng chứng. Khôi phục đưa tên miền về trạng thái bị chặn để xét duyệt lại. Thao tác ảnh hưởng nguồn có kiểm quyền, phạm vi tòa soạn và token chống ghi đè.

### Giao diện

- Sidebar đổi “Kho nguồn” thành “Quản lý nguồn” và đánh dấu đúng mục đang mở.
- Trang riêng có tab danh sách, thống kê và tài liệu dùng chung, mở trực tiếp.
- Bảng gọn, phân trang 20 dòng, tìm kiếm và một menu “Sắp xếp và lọc”.
- Chi tiết, thêm nguồn và khám phá nguồn dùng panel trong trang; thông tin dài được thu gọn theo mục.
- CSS giữ palette Folia; ưu tiên font Inter có sẵn và fallback sans-serif. Import trực tiếp `@fontsource-variable/inter` đã bỏ để môi trường thiếu package không làm Vite dừng. Dependency vẫn còn trong manifest và lockfile; hiện không có font Inter đóng gói được import vào bundle.

## 2. Danh mục file quản lý nguồn và tích hợp

| Nhóm | File | Vai trò |
| --- | --- | --- |
| Backend nguồn | `backend/domains/knowledge/discovery.py` | Search tự do, Safe Browsing, đánh giá và quyết định domain, ứng viên và lịch sử đánh giá. |
| Backend nguồn | `backend/domains/knowledge/article_sources.py` | Gắn nguồn vào bài, snapshot đang chọn, candidate và usage. |
| Backend nguồn | `backend/domains/knowledge/source_management.py` | List/detail/stats/impact, sửa metadata, archive, membership và nhiều nhãn bài. |
| Chính sách và retrieval | `backend/domains/knowledge/domain_policy.py`, `research.py`, `research_fetch.py`, `source_repository.py`, `source_retrieval.py` | Áp dụng policy, fetch và snapshot, kiểm nguồn được chọn trong UC2. |
| Nối workflow/API | `backend/agent/workflow.py`, `backend/api/articles.py`, `backend/api/workspace.py`, `backend/api/routers/sources.py` | Nối nghiên cứu, nguồn theo bài, discovery và API quản lý. |
| Phạm vi và lưu trữ | `backend/security/auth.py`, `backend/domains/newsroom/service.py`, `backend/storage/workspace.py` | Quyền, trạng thái tòa soạn và dữ liệu nguồn. |
| Runtime | `backend/__main__.py`, `backend/llm/client.py` | Cấu hình runtime/provider dùng trong bản tích hợp. |
| Contract | `backend/assets/contracts/n3-01/SourceRecord.schema.json`, `.env.example` | Metadata nguồn và placeholder cấu hình, gồm Safe Browsing. |
| Điều hướng | `src/App.tsx`, `src/types.ts`, `src/features/dashboard/WorkspaceSidebar.tsx` | Route trang nguồn, kiểu dữ liệu và sidebar. |
| Trang nguồn | `src/pages/Knowledge.tsx` | Nối quản lý nguồn và tài liệu dùng chung. |
| Component nguồn | `src/features/research/SourceManager.tsx`, `SourcePanel.tsx`, `SourceViewMenu.tsx` | Bảng, thống kê, panel và menu hiển thị. |
| Thêm và xét duyệt | `src/features/research/AttachSource.tsx`, `SourceDiscovery.tsx` | Gắn nguồn và khám phá/xét duyệt. |
| Nhãn bài | `src/features/research/ArticleCategories.tsx` | Chọn nhiều nhãn, nhận đề xuất LLM và lưu. |
| Tích hợp bài | `src/features/articles/ArticleComposer.tsx`, `ArticleDetail.tsx` | Chọn nguồn đã lưu và tri thức theo bài. |
| Kiểu giao diện | `src/features/research/source-manager.css`, `src/styles-controls.css` | Table, tabs, panel, typography và select. |
| Dependency | `package.json`, `package-lock.json` | Manifest và lockfile frontend. |
| Backend tests | `backend/tests/knowledge/test_source_discovery.py`, `test_source_management.py`, `test_expanded_source_policy.py`, `test_source_snapshots.py`, `test_research.py`, `test_crawl_pipeline.py` | Policy, discovery, membership, usage và hồi quy nghiên cứu. |
| E2E | `tests/e2e/source-management.spec.ts`, `source-management.config.ts` | Kiểm tra trực tiếp bản build với backend offline và fixture. |

Các tên file rút gọn trong cùng một ô dùng chung thư mục của đường dẫn đầu tiên.

## 3. Những file UC2 đã tích hợp trước đợt giao diện

Các nhóm sau đang có thay đổi so với HEAD, bao gồm phần đã stage trước đó. Xem báo cáo hiện trạng ở [README.md](README.md) để phân biệt kết quả tích hợp UC2 và phần UC4 chưa nghiệm thu.

| Phạm vi | File/thư mục chính |
| --- | --- |
| Nghiên cứu và trả lời | `backend/domains/knowledge/research_answers.py`, `search_context.py`, `relevance.py`, `brand_knowledge.py`, `website_collection.py`, `hybrid.py`, `retrieval_service.py`, `run_uc2.py` |
| Hybrid retrieval | `backend/domains/knowledge/retrieval/`: BM25, tokenizer, vector store, pgvector store, RRF fusion, provider, schemas, service và download model F2LLM. |
| Snapshot/audit/eval | `backend/domains/knowledge/source_audit.py`, `audit_sources.py`, `evaluation.py`, `eval_metrics.py`, `snapshot_eval_dataset.py`, `snapshot_evaluation.py` |
| Tích hợp dùng chung | `backend/agent/context_manager.py`, `backend/agent/retrieval.py`, `backend/agent/evidence_policy.py`, `backend/app.py`, `backend/api/routers/admin.py`, `backend/api/brand_profiles.py`, `backend/domains/knowledge/claim_report_boundary.py`, `backend/core/workflow_failures.py`, `backend/paths.py` |
| Phạm vi tòa soạn | `backend/domains/newsroom/scope.py`, `backend/domains/knowledge/newsroom_corpus.py`, `backend/domains/knowledge/newsroom_retrieval.py`, `backend/storage/postgres_schema.py` |
| Compatibility | `backend/domains/knowledge/research.py`, `backend/domains/knowledge/source_audit.py`, `backend/domains/knowledge/source_repository.py`, `backend/domains/knowledge/retrieval/schemas.py`, `backend/domains/knowledge/retrieval/service.py` |
| UI UC2 | `src/SourceDetails.tsx`, `src/api.ts`, `src/features/research/DomainPolicy.tsx`, `ResearchPanel.tsx`, `WebsiteCollection.tsx`, `src/features/admin/KnowledgeModelEvaluation.tsx`, `AdminWorkspace.tsx` |
| Policy/corpus | `config/allowlist.json`, `data/knowledge/mini-web/`, các corpus và dataset UC2 đã stage trong `data/` và `evals/` |
| Script kiểm tra | `scripts/audit_research_snapshots.py`, `crawl_live_smoke.py`, `crawl_pgvector_live.py`, `kb_storage_dry_run.py`, `live_uc2_web_smoke.py`, `source_library_live_smoke.py`, `uc02_acceptance.py`, `uc2_ranking_ablation.py` |
| Test UC2 | `backend/tests/knowledge/test_uc2_pipeline.py`, `test_research_query_generation.py`, `test_research_discovery_repairs.py`, `test_knowledge_deletion.py`, `test_brand_knowledge.py`, `test_website_collection.py`, `test_search_brand_context.py`, `test_newsroom_scope.py`, `test_pgvector_store.py`, `test_retrieval_provider.py`, `test_uc02_eval_acceptance.py`, `backend/tests/fixtures/crawl/`, `tests/e2e/research-brand.spec.ts`, `website-collection.spec.ts` |

Workspace còn chứa các file UC4/provider đang phát triển và một số file UC4 đã stage. Không suy ra chúng đã nghiệm thu chỉ từ trạng thái Git. Khi commit, đọc `git diff --cached --name-status` để biết chính xác nội dung commit hiện tại.

## 4. Docker và Torch

`deploy/docker/Dockerfile.backend` dùng Python 3.11 và thêm:

```dockerfile
ARG TORCH_VERSION=2.6.0
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cu126
RUN pip install --no-cache-dir torch==${TORCH_VERSION} --index-url ${TORCH_INDEX_URL}
RUN pip install --no-cache-dir -r requirements.txt
RUN python -c "import torch, transformers; assert torch.version.cuda, 'CUDA-enabled PyTorch required'"
```

Torch được tải riêng từ index CUDA trước khi cài requirements. Kiểm tra lúc build xác nhận wheel có hỗ trợ CUDA; nó chưa xác nhận GPU thực tế khả dụng. deploy/docker/Dockerfile.backend cũng copy `config/` để runtime đọc allowlist. `requirements.txt` có `transformers` và `sentence-transformers` phục vụ embedding/retrieval.

`docker-compose.yml` đặt `EMBEDDING_DEVICE=cuda`, cache Hugging Face tại `/app/.local/huggingface`, yêu cầu một GPU NVIDIA và giữ runtime trong volume. Máy chạy cần hỗ trợ GPU NVIDIA cho container. Chưa có kết quả build/chạy Docker GPU mới trong đợt tài liệu này.

Sau khi cập nhật dependency frontend, môi trường Docker có volume `/app/node_modules` cần đồng bộ dependency, ví dụ:

```powershell
docker compose exec frontend npm ci
docker compose restart frontend
```

## 5. Bằng chứng kiểm tra và giới hạn

| Kiểm tra | Kết quả đã ghi nhận |
| --- | --- |
| Backend quản lý nguồn và nghiên cứu tập trung | 74 test đạt trong lượt triển khai trước, chạy offline. |
| UC2 tập trung trước đó | 149 test đạt theo báo cáo hiện trạng, không chạy lại trong lượt viết tài liệu. |
| E2E giao diện | 3 test Edge đạt: sort/phân trang/desktop/mobile, snapshot/archive/citation drilldown và nhiều nhãn bài. Nguồn dùng fixture. |
| Build và TypeScript | Đạt sau khi bỏ import font gây lỗi. |
| UI lint | 0 lỗi trong lượt chỉnh giao diện. |
| Toàn bộ `npm test` | Dừng ở 4 lỗi import: `_KEY_COOLDOWNS`, `UC04_EVAL_CASES`, `compact_request_schema`. |
| `npm run eval` | Lỗi timestamp kết thúc `Z` trong `brand_memory.py` trên Python 3.10. |
| Provider thật, PostgreSQL và Docker GPU | Chưa xác nhận lại trong đợt quản lý nguồn/giao diện. |

Không dùng kết quả fixture để khẳng định chất lượng model hoặc mức hoàn thiện toàn dự án.

## 6. Chuẩn bị commit và push

Các lệnh dưới chỉ chọn các đường dẫn được liệt kê của đợt quản lý nguồn, giao diện và Docker. Trước tiên bỏ stage hiện tại bằng `git restore --staged :/`; lệnh này giữ nguyên nội dung file trên ổ đĩa, kể cả file mới, và chỉ xóa lựa chọn staged cũ. Sau đó add từng file cụ thể. Không dùng `git add .` hoặc `git add -A`.

File đã có thay đổi từ trước và được chọn bên dưới sẽ được commit toàn bộ phiên bản hiện tại, gồm cả phần UC2 nền trong cùng file. Các file UC2 khác đã stage trước đó không nằm trong danh sách sẽ không vào commit mới; vì vậy đây không phải gói tích hợp UC2 đầy đủ có thể chạy độc lập trên HEAD. Nếu cần đưa toàn bộ nền UC2 lên, phải review và commit riêng danh mục ở mục 3 trước.

```powershell
Set-Location C:\Users\anhdu\senhom19\nhom-19
git restore --staged :/
git add -- .gitignore
git add -- deploy/docker/Dockerfile.backend docker-compose.yml requirements.txt .env.example package.json package-lock.json backend/assets/contracts/n3-01/SourceRecord.schema.json
git add -- backend/__main__.py backend/agent/workflow.py backend/api/articles.py backend/api/routers/sources.py backend/api/workspace.py backend/security/auth.py backend/llm/client.py backend/domains/newsroom/service.py backend/storage/workspace.py
git add -- backend/domains/knowledge/discovery.py backend/domains/knowledge/article_sources.py backend/domains/knowledge/source_management.py backend/domains/knowledge/domain_policy.py backend/domains/knowledge/research.py backend/domains/knowledge/research_fetch.py backend/domains/knowledge/source_repository.py backend/domains/knowledge/source_retrieval.py
git add -- src/App.tsx src/types.ts src/pages/Knowledge.tsx src/features/dashboard/WorkspaceSidebar.tsx src/features/articles/ArticleComposer.tsx src/features/articles/ArticleDetail.tsx src/styles-controls.css
git add -- src/features/research/ArticleCategories.tsx src/features/research/AttachSource.tsx src/features/research/SourceDiscovery.tsx src/features/research/SourceManager.tsx src/features/research/SourcePanel.tsx src/features/research/SourceViewMenu.tsx src/features/research/source-manager.css
git add -- backend/tests/knowledge/test_source_discovery.py backend/tests/knowledge/test_source_management.py backend/tests/knowledge/test_research.py backend/tests/knowledge/test_crawl_pipeline.py tests/e2e/source-management.spec.ts tests/e2e/source-management.config.ts
git add -- docs/domains/02-knowledge-and-verification/README.md docs/domains/02-knowledge-and-verification/source-management-update-2026-12-04.md
git diff --cached --check
git diff --cached --stat
git diff --cached --name-status
git commit -m "fix(uc2): repair source workflow and add free search tool"
git push -u origin uc2-uc4-update
```

Chỉ chạy commit sau khi danh sách staged đúng phạm vi muốn đưa lên. `venv/` và `.venv/` không nằm trong danh sách add; cả hai được bỏ qua trong `.gitignore`. File untracked chỉ vào commit nếu được add đích danh, ví dụ các component nguồn mới và hai file test E2E bên trên. Push gửi các commit trên branch, không gửi trực tiếp toàn bộ thư mục làm việc. Lượt viết tài liệu này chưa stage, commit hoặc push thay người dùng.
