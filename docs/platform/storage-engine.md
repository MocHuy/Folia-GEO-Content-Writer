# Platform Foundation: Động cơ Lưu trữ & Quản lý Trạng thái (Storage Engine)

**Owner Kỹ thuật Chính:** Lai Mộc Huy (`MocHuy`)  
**Người Phối hợp:** Đặng Bá Đông (`donguit2006`), Trần Ánh Dương (`elaine-tran-24`)  
**Mã nguồn Triển khai:** [`backend/storage/workspace.py`](../../backend/storage/workspace.py), [`backend/paths.py`](../../backend/paths.py)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

Storage Engine chịu trách nhiệm bảo đảm tính bền vững (Persistence) và nhất quán dữ liệu của toàn bộ workspace:
1. **Thread-Safe Lock & Concurrency Control:**
   - Toàn bộ thao tác đọc/ghi vào workspace state được đồng bộ thông qua `store.lock` (sử dụng `threading.RLock`), bảo đảm không có race condition giữa các tiến trình nền của Agent và các request HTTP từ người dùng.
2. **Mô hình Lưu trữ Kép (Dual Persistence Model):**
   - **In-Memory Cache & Snapshot JSON:** Giúp truy xuất nhanh trạng thái toàn hệ thống phục vụ endpoint `GET /api/workspace`.
   - **SQLite Database (`.local/workspace.db`):** Lưu trữ có cấu trúc các bảng thực thể quan trọng: `sources`, `source_snapshots`, `fts_chunks`, `vector_chunks`, `n5_records`, `n5_jobs`, `n5_audits`, `n5_revisions`.
3. **Atomic Transactions & Di chuyển Lược đồ (Schema Migration):**
   - Tự động kiểm tra và khởi tạo các bảng SQLite khi khởi động server.
   - Cơ chế ghi nguyên tử (Atomic commit) ngăn chặn việc lưu dữ liệu dang dở khi gặp lỗi hệ thống.

---

## 2. Các Module và Use Case Sử dụng

Toàn bộ 11 Use Case đều phụ thuộc vào Storage Engine:
- **UC-01, 07:** Lưu trữ hồ sơ thương hiệu và lịch sử đo lường visibility.
- **UC-02, 04:** Lưu trữ snapshot bài viết nguồn và các chunk dữ liệu trích xuất.
- **UC-03, 08:** Lưu trữ các phiên bản nháp bài viết, lịch sử sửa đổi và batching state.
- **UC-05, 09:** Lưu trữ điểm kiểm duyệt Editor và hàng đợi bài viết theo trạng thái (`draft`, `review`, `published`).
- **UC-06, 10:** Lưu trữ JSON-LD schema artifact, phiên gửi duyệt, quyết định của reviewer và nhật ký audit log.

---

## 3. Quy tắc Khi Sửa đổi hoặc Nâng cấp

- **Tuyệt đối không bypass Lock:** Mọi thao tác ghi dữ liệu bắt buộc phải nằm trong khối `with self.store.lock:`.
- **Bảo toàn dữ liệu cũ:** Bất kỳ thay đổi nào với cấu trúc bảng SQLite đều phải có cơ chế fallback hoặc script migration tự động, không để phát sinh lỗi `no such column`.
- **Kiểm thử bắt buộc:**
  ```bash
  PYTHONPATH=. .venv/bin/pytest backend/tests/test_backend.py backend/tests/test_auth_storage.py
  ```

