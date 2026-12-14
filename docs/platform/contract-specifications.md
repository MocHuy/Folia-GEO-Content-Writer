# Platform Foundation: Quy chuẩn Hợp đồng Giao tiếp (Contract Specifications)

**Owner Kỹ thuật Chính:** Lai Mộc Huy (`MocHuy`)  
**Người Phối hợp:** Nguyễn Hữu Nghĩa (`huunghiac`), Trần Ánh Dương (`elaine-tran-24`)  
**Mã nguồn Triển khai:** [`backend/assets/contracts/domain.ts`](../../backend/assets/contracts/domain.ts), [`backend/assets/contracts/wordpress.ts`](../../backend/assets/contracts/wordpress.ts), [`backend/contracts/`](../../backend/contracts/)

---

## 1. Trách nhiệm và Phạm vi Kỹ thuật

Tầng Contract đóng vai trò là "luật giao tiếp" bất biến giữa Frontend (TypeScript) và Backend (Python):
1. **Frontend Typing:** Toàn bộ dữ liệu hiển thị trên giao diện người dùng được type chặt chẽ qua file `backend/assets/contracts/domain.ts`. Cấm sử dụng kiểu `any` tùy tiện cho các thực thể cốt lõi (`Article`, `BrandProfile`, `VerificationReport`, `EditorReview`, `SchemaResult`).
2. **Backend Validation:** Backend sử dụng Pydantic models và JSON Schema chuẩn để xác thực các request payload gửi lên từ client và các phản hồi trả về từ mô hình ngôn ngữ lớn (LLM).
3. **Cơ chế Kiểm soát Phiên bản Lạc quan (Optimistic Versioning Contract):**
   - Mọi thao tác cập nhật bài viết đều bắt buộc gửi kèm trường `revisionId`.
   - Nếu `revisionId` từ client không khớp với phiên bản mới nhất đang lưu trong cơ sở dữ liệu, server trả về `409 Conflict`, ngăn chặn triệt để hiện tượng ghi đè dữ liệu của nhau khi nhiều người cùng mở một bài viết.

---

## 2. Quy trình Cập nhật Contract

1. Không chỉnh sửa file `backend/assets/contracts/domain.ts` độc lập mà không đồng bộ schema tương ứng trong `backend/agent/schemas.py` hoặc `backend/domains/publishing/contracts.py`.
2. Chạy lệnh kiểm tra tính toàn vẹn:
   ```bash
   npm run build
   PYTHONPATH=. .venv/bin/pytest backend/tests/agent/test_writer_contract.py backend/tests/agent/test_verification_contract.py
   ```

