# Quy tắc Phối hợp Nhóm & Quản trị Hợp đồng Kỹ thuật

Tài liệu này xác định các nguyên tắc làm việc chung của 5 thành viên trong dự án Folio GEO Content Studio để bảo đảm tính toàn vẹn hệ thống và giảm thiểu tối đa xung đột mã nguồn.

---

## 1. Ranh giới Trách nhiệm & Quyền hạn theo Domain

Mỗi thành viên làm chủ một **Domain nghiệp vụ** cụ thể:
1. **Lai Mộc Huy (`MocHuy`):** Publishing & Governance (UC-06, UC-10, UC-11) kiêm Technical Lead & Frontend Integration.
2. **Nguyễn Hữu Nghĩa (`huunghiac`):** Brand & Visibility (UC-01, UC-07) kiêm LLM Gateway Owner.
3. **Trần Ánh Dương (`elaine-tran-24`):** Knowledge & Verification (UC-02, UC-04) kiêm Hybrid Retrieval Owner.
4. **Võ Thị Xuân Quỳnh (`wuindapoet`):** Authoring & Refresh (UC-03, UC-08) kiêm Workflow Orchestrator Owner.
5. **Đặng Bá Đông (`donguit2006`):** Editorial & Lifecycle (UC-05, UC-09) kiêm UI Layout & Style Coordinator.

---

## 2. Quy tắc Quản trị Module Dùng chung (Shared Modules)

Mỗi module dùng chung đều có **một Owner kỹ thuật duy nhất**. Khi một thành viên khác muốn sửa đổi:
- **Cấm sửa trực tiếp:** Không được tự ý thay đổi chữ ký hàm (function signature) hoặc kiểu dữ liệu trả về của module dùng chung.
- **Tạo Issue / Thảo luận:** Mở trao đổi với Owner của module đó.
- **Hợp đồng là bất biến:**
  - File hợp đồng Frontend - Backend: `contracts/domain.ts` và `contracts/wordpress.ts`.
  - File hợp đồng Backend Agent: `backend/contracts/` và `backend/agent/writer_contracts.py`.
  - Mọi thay đổi về Contract bắt buộc phải cập nhật đồng bộ ở cả hai phía (TypeScript và Python) và có commit riêng biệt.

---

## 3. Quy trình Git & Kiểm thử Bắt buộc Trước khi Commit/PR

Để bảo đảm repository luôn ở trạng thái "Deployable" và bảo vệ được 896 tests đang pass:
1. **Không commit trực tiếp vào branch chính (`main`):** Mỗi công việc tạo nhánh riêng theo format:
   - `feat/<domain-name>-<task-desc>` (ví dụ: `feat/brand-40-eval-prompts`)
   - `fix/<domain-name>-<bug-desc>`
2. **Kiểm tra tự động trước khi tạo PR:**
   - Chạy toàn bộ backend test:
     ```bash
     PYTHONPATH=. .venv/bin/pytest backend/tests/ -q
     ```
     *(Bắt buộc phải pass 100%, không chấp nhận lỗi gãy test).*
   - Kiểm tra kiểu dữ liệu và build frontend:
     ```bash
     npm run build
     ```
3. **Review chéo:** PR phải có ít nhất 1 thành viên liên quan (người sử dụng output của module) review và chấp thuận trước khi merge.

