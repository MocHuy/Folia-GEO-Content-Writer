# Không gian Làm việc: Võ Thị Xuân Quỳnh

- **GitHub Username:** `wuindapoet`
- **Domain Nghiệp vụ Chính:** **3. Authoring & Refresh**
- **Use Cases Phụ trách Chính:**
  - **UC-03:** Dàn ý và viết bài chuẩn GEO (Outline & Writing)
  - **UC-08:** Làm mới bài viết cũ (Content Refresh & Revision)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Agent Workflow Orchestrator:** [`backend/agent/workflow.py`](../../backend/agent/workflow.py)

---

## Giao diện phụ trách

Màn hình bên trong tòa soạn và màn hình chi tiết từng bài viết. [Chi tiết tòa soạn](../../../src/features/articles/Articles.tsx) · [Chi tiết bài viết](../../../src/features/articles/ArticleDetail.tsx)

## Bàn giao N6.3

Phạm vi UC-03 và UC-08. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/03-authoring-and-refresh/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-03 | Tạo bài → workflow → outline → Writer. Giữ `n4_live.py` để chạy thử model và lưu trace. | `test_n4_writer.py` kiểm tra sinh bản thảo, retry batch bị cắt và dừng khi hết lượt. | — |
| UC-08 | Phân tích bài published → xem toàn bộ diff → duyệt đúng đề xuất → review. Có thể khôi phục revision đã chọn. | `python -m pytest backend/tests/test_authoring_refresh.py -q` kiểm tra ngưỡng 30%, tiêu đề/mở bài, duyệt, từ chối và khôi phục đúng hash. | — |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Writer Agent Core** | [`backend/agent/writer.py`](../../backend/agent/writer.py) | Điều phối sinh dàn ý (OutlinePlan) và sinh nội dung hoàn chỉnh. |
| **Section Batching Pipeline** | [writer.py](../../../backend/agent/writer.py), [n4_live.py](../../../backend/n4_live.py) | Writer chia batch. Runner gọi lại Writer để kiểm tra tích hợp và lưu kết quả. |
| **Writing Contracts** | [`backend/agent/writer_contracts.py`](../../backend/agent/writer_contracts.py) | Định nghĩa schema cho dàn ý, trích dẫn citation và section blocks. |
| **Workflow State Machine** | [`backend/agent/workflow.py`](../../backend/agent/workflow.py) | Chuyển đổi trạng thái bài viết từ bản nháp qua các bước sinh nội dung và sửa đổi. |
| **Content Refresh** | [refresh_service.py](../../../backend/domains/authoring/refresh_service.py) | Phân tích, chuẩn bị diff, áp dụng đề xuất đã duyệt và khôi phục revision. |
| **Frontend Editor & Outline** | [`src/features/articles/ArticleEditor.tsx`](../../../src/features/articles/ArticleEditor.tsx), [`src/features/articles/ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx) | Màn hình soạn thảo trực quan, hiển thị tiến trình sinh bài và cấu trúc dàn ý. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu cơ chế Batching & Streaming:** Giải thích tại sao không nên yêu cầu LLM viết một bài 2.000 từ trong một lần gọi duy nhất và cách gom cụm context để mô hình giữ được mạch văn mạch lạc giữa các phần.
2. **Hiểu cấu trúc Answer-First cho GEO:** Giải thích tại sao đoạn mở đầu của mỗi mục H2/H3 phải trả lời trực diện câu hỏi của người dùng và cách đưa định dạng danh sách/bảng biểu vào bài.
3. **Hiểu cơ chế trích dẫn tự động (Citations):** Giải thích cách Writer Agent ràng buộc nội dung viết ra với danh sách `retrievableSources` để không bịa nguồn.

## UC-08 implementation report

- Added `backend/domains/authoring/refresh_service.py` for stale claims, broken-link metadata, prompt gaps, brand-voice drift, `keep/patch/rewrite`, evidence-backed diffs, approval, rejection, and revision restore.
- Added API actions `refresh`, `refresh-approve`, `refresh-reject`, and `refresh-restore`; approval remains server-owned and applying a refresh stores the old snapshot and returns the article to `review`.
- Added the Article Detail refresh panel and a restore action in the revision history. Existing Writer/Workflow files remain the UC-03 pipeline; `backend/api/articles.py` is the adapter/dispatcher.
- UC-08 rewrite intentionally stops for human content input; it does not invent replacement facts or auto-publish.

Kiểm tra UC-08 bằng `python -m pytest backend/tests/test_authoring_refresh.py -q` trong venv (8 ca). Ca trình duyệt `tests/e2e/authoring-refresh.spec.ts` dùng hai tài khoản: writer gửi bốn thay đổi, reviewer mở thay đổi thứ tư và duyệt, sau đó test đối chiếu nội dung được lưu.
