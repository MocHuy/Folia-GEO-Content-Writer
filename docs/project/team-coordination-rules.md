# Quy tắc Phối hợp Nhóm & Quản trị Hợp đồng Kỹ thuật

Tài liệu này xác định các nguyên tắc làm việc chung của 5 thành viên trong dự án **Folio GEO Content Studio (SE373)** để bảo đảm tính toàn vẹn hệ thống, thúc đẩy tiến độ song song và triệt tiêu tối đa xung đột mã nguồn (Git conflicts).

---

## 1. Ranh giới Trách nhiệm & Quyền hạn theo 5 Domain

Mỗi thành viên làm chủ một **Domain nghiệp vụ** cụ thể, chịu trách nhiệm từ API, logic tác tử, unit test cho tới dataset đánh giá của domain đó:

1. **Lai Mộc Huy (`MocHuy`):**
   - **Domain 04:** Editorial & Lifecycle (UC-05, UC-09).
   - **Vai trò:** Technical Lead, Backend Architect & Frontend Orchestrator.
   - **Modules làm chủ:** `backend/domains/editorial/`, `backend/storage/`, `src/App.tsx`, `src/features/newsrooms/members/`.
2. **Nguyễn Hữu Nghĩa (`huunghiac`):**
   - **Domain 05:** Publishing & Governance (UC-06, UC-10, UC-11).
   - **Vai trò:** Phụ trách LLM Gateway và Publishing.
   - **Modules làm chủ:** `backend/domains/publishing/`, `backend/llm/`, `src/features/articles/PublicationPanel.tsx`.
3. **Trần Ánh Dương (`elaine-tran-24`):**
   - **Domain 02:** Knowledge & Verification (UC-02, UC-04).
   - **Vai trò:** Hybrid Retrieval & Fact-Checker Owner.
   - **Modules làm chủ:** `backend/domains/retrieval/`, `backend/agent/fact_checker.py`, `backend/agent/claim_extraction.py`, `src/pages/Knowledge.tsx`.
4. **Võ Thị Xuân Quỳnh (`wuindapoet`):**
   - **Domain 03:** Authoring & Refresh (UC-03, UC-08).
   - **Vai trò:** Content Writer Agent Owner.
   - **Modules làm chủ:** `backend/domains/writing/`, `backend/agent/workflow.py`, `src/features/articles/`.
5. **Đặng Bá Đông (`donguit2006`):**
   - **Domain 01:** Brand & Visibility (UC-01, UC-07).
   - **Vai trò:** Phụ trách Brand & Visibility và phối hợp QA giao diện.
   - **Modules làm chủ:** `backend/domains/brand/`, `src/pages/Brand.tsx`, `src/pages/PromptDedup.tsx`, `src/features/dashboard/`.

---

## 2. Quy tắc Phối hợp Phân chia Công việc Theo 3 Tuyến (3-Track Coordination)

Để không gián đoạn tiến độ chung, các công việc được chia làm 3 tuyến độc lập:
- **Track A (Refactoring Kiến trúc):** Do Tech Lead phụ trách lập kế hoạch và triển khai từng đợt có commit riêng biệt.
- **Track B (Phát triển Use Case):** Mỗi thành viên tự do phát triển logic nghiệp vụ và test case trong thư mục domain của mình mà không chạm vào domain của thành viên khác.
- **Track C (Thực nghiệm & Evals):** Mỗi thành viên chuẩn bị bộ dataset và kịch bản demo cá nhân tương ứng với domain mình phụ trách (theo [`docs/templates/`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/docs/templates/)).

---

## 3. Quy định Đặc thù về Phát triển Giao diện (Frontend Policy)

> [!IMPORTANT]
> **Nguyên tắc Điều phối Frontend Tập trung:**
> 1. **Tech Lead làm chủ Shell & Routing**: File [`src/App.tsx`](file:///home/HuyLai/Documents/Project/HK5/nhom-19/src/App.tsx), cơ chế định tuyến hash, state quản lý bài viết và gác cổng duyệt bài do Tech Lead (`MocHuy`) trực tiếp điều phối.
> 2. **Thành viên phát triển Component độc lập**: Khi cần làm giao diện cho Use Case của mình, thành viên tạo component mẫu trong thư mục feature domain (ví dụ `src/features/brand-brief/demo.tsx`, `src/features/research/ResearchPanel.tsx`). Sau khi component hoàn thiện và đúng contract, Tech Lead sẽ ghép vào `App.tsx`.
> 3. **CSS theo màn hình**: Đặt CSS riêng trong thư mục feature và giới hạn selector theo màn hình phụ trách. Huy tích hợp các thay đổi ở `App.tsx`, thanh điều hướng và CSS dùng chung.

| Phạm vi giao diện | Phụ trách | Thư mục |
| --- | --- | --- |
| Giới thiệu, bài minh họa và đăng nhập | Dương | [public](../../src/features/public) |
| Trang chủ sau đăng nhập, hồ sơ và danh sách tòa soạn | Đông | [dashboard](../../src/features/dashboard) |
| Bên trong tòa soạn và chi tiết bài viết | Quỳnh | [articles](../../src/features/articles) |
| Người dùng, agent, nhật ký lỗi và đánh giá UC | Nghĩa | [admin](../../src/features/admin) |
| Mời và quản lý thành viên tòa soạn | Mộc Huy | [newsrooms/members](../../src/features/newsrooms/members) |

---

## 4. Quản trị Module Dùng chung & Quy tắc Two-Person Approval

Các module dùng chung bao gồm:
- **LLM Gateway:** `backend/llm/` (Nghĩa làm chủ).
- **Storage Engine:** `backend/storage/` (Huy làm chủ).
- **Hybrid Retrieval:** `backend/domains/knowledge/retrieval/` (Dương làm chủ).
- **Workflow State Machine:** `backend/agent/workflow.py` (Quỳnh làm chủ).
- **Shared Contracts:** `backend/assets/contracts/` và `backend/contracts/`.

**Quy tắc thay đổi:**
1. **Cấm sửa trực tiếp:** Không được tự ý sửa đổi hàm hoặc thay đổi kiểu dữ liệu của module dùng chung khi chưa có sự đồng ý của Owner module đó.
2. **Quy tắc Two-Person Approval cho Contracts:** Mọi sửa đổi liên quan đến JSON Schema hoặc TypeScript contract bắt buộc phải có ít nhất **2 thành viên** (trong đó có Owner bên gọi và Owner bên nhận) đồng thuận trước khi merge.

---

## 5. Quy trình Git & Kiểm thử Bắt buộc Trước khi Mở PR

Để bảo đảm 896 tests luôn xanh và nhánh chính không bao giờ bị lỗi:
1. **Không commit trực tiếp vào `main`:** Mỗi tính năng hoặc sửa lỗi phải tạo nhánh riêng:
   - `feat/<domain>-<ten-tinh-nang>` (ví dụ: `feat/brand-eval-40-prompts`)
   - `fix/<domain>-<ten-loi>`
2. **Kiểm tra tự động bắt buộc (Local Pre-commit Checklist):**
   ```bash
   # 1. Toàn bộ backend test phải pass 100%
   PYTHONPATH=. .venv/bin/pytest backend/tests/ -q

   # 2. Frontend build phải không có lỗi TypeScript
   npm run build

   # 3. Eval offline phải pass 100%
   npm run eval
   ```
3. **Review chéo:** PR phải được ít nhất 1 thành viên khác trong nhóm review và xác nhận không có conflict trước khi merge vào nhánh chung.
