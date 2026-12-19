# Hồ sơ bàn giao: Lai Mộc Huy (`MocHuy`)

- **Phụ trách chính:** Domain 4 — Biên tập và Vòng đời bài viết (`UC-05`, `UC-09`)
- **Hạ tầng dùng chung:** Lưu trữ (`backend/storage/workspace.py`), Chốt chặn duyệt phía máy chủ (`backend/agent/content.py`), Hợp đồng dữ liệu (`backend/domains/publishing/contracts.py`)
- **Điều phối tích hợp:** Kiến trúc Frontend/Backend (`src/App.tsx`, `backend/app.py`), luồng mời thành viên tòa soạn, khu quản trị và tổng hợp N6.6

---

## 1. Báo cáo UC và kết quả kiểm thử

| Use case | Phạm vi đã triển khai | Kết quả kiểm thử (offline / model) | Báo cáo chuẩn |
| --- | --- | --- | --- |
| **UC-05** | Tách bộ chấm độc lập 15 tiêu chí SEO/GEO (`Bé Cám`) vào `backend/domains/editorial/`, kiểm 8-gram ≤ 5%, đối chiếu đúng vị trí lỗi trên giao diện | **11/11 bài** khớp luật offline (10 bài cài lỗi + 1 bài đối chứng); lượt model Pro đồng thuận **56/66** nhãn dự kiến, chỉ đúng vị trí **5/8** lỗi đọc hiểu | [Báo cáo UC-05](../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) |
| **UC-09** | Lịch nội dung 4 tuần từ bộ prompt UC-01, checkpoint từng bài, khôi phục sau tắt tiến trình và bộ nhớ thương hiệu qua nhiều phiên viết | **8/8 ca offline** (gồm ca tắt tiến trình thật giữa bài 3/8); lượt model ghi nhớ đạt **3/3 phiên** | [Báo cáo UC-09](../../domains/04-editorial-and-lifecycle/bao-cao-uc-09.md) |

## 2. Đóng góp chính theo hạng mục

| Hạng mục | Mô tả phần việc | Mã nguồn chính |
| --- | --- | --- |
| **Editor SEO-GEO (UC-05)** | Tác tử chấm độc lập Bé Cám, kiểm 15 tiêu chí, thuật toán trùng 8-gram và giao diện đối chiếu vị trí lỗi | [`backend/domains/editorial/editor.py`](../../../backend/domains/editorial/editor.py), [`validators.py`](../../../backend/domains/editorial/validators.py), [`similarity.py`](../../../backend/domains/editorial/similarity.py) |
| **Lịch nội dung & Bộ nhớ (UC-09)** | Quản lý lịch 4 tuần, hàng đợi `queueTotals`, checkpoint khôi phục và bộ nhớ quy tắc biên tập | [`backend/domains/editorial/content_calendar.py`](../../../backend/domains/editorial/content_calendar.py), [`brand_memory.py`](../../../backend/domains/editorial/brand_memory.py), [`backend/storage/workspace.py`](../../../backend/storage/workspace.py) |
| **Mời thành viên & Khu quản trị** | Luồng gửi lời mời/nhận thông báo/phân quyền tòa soạn; trang quản trị người dùng, agent, nhật ký và đánh giá UC | [`src/features/newsrooms/members/`](../../../src/features/newsrooms/members/), [`src/features/admin/`](../../../src/features/admin/), [`backend/core/operations.py`](../../../backend/core/operations.py) |
| **Trải nghiệm biên tập & Tích hợp N6.6** | Luồng khởi tạo 5 bước & sinh câu hỏi nền, cổng 30 câu hỏi, 6 mascot tác tử, nút Dừng/Viết tiếp/Viết lại theo dàn ý, đồng hồ tiến độ, tối ưu pipeline và chuẩn hóa tài liệu/evals | [`src/App.tsx`](../../../src/App.tsx), [`src/features/articles/`](../../../src/features/articles/), [`src/features/dashboard/`](../../../src/features/dashboard/), [`docs/UI_RULES.md`](../../UI_RULES.md) |

## 3. Mục lục tài liệu và ghi chú cá nhân

- **Tài liệu domain:** [Tổng quan Domain 4](../../domains/04-editorial-and-lifecycle/README.md) · [Báo cáo UC-05](../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md) · [Báo cáo UC-09](../../domains/04-editorial-and-lifecycle/bao-cao-uc-09.md)
- **Ghi chú & báo cáo chuyên đề:**
  - [Hoàn thiện luồng biên tập đầu cuối và giao diện Folia](notes/bao-cao-luong-bien-tap-va-giao-dien.md)
  - [Khu quản trị Folia](notes/bao-cao-khu-quan-tri.md)
  - [Luồng mời cộng tác viên tòa soạn](notes/bao-cao-loi-moi-toa-soan.md)
  - [Tổ chức thư mục evals](notes/bao-cao-to-chuc-evals.md)
  - [Cải thiện eval UC-05 và UC-09 (N6.4)](notes/bao-cao-cai-thien-eval-n6-4.md)

## 4. Trọng tâm trình bày bảo vệ

- Cơ chế tách **Independent Critic (Bé Cám)** khỏi Writer Agent và phép kiểm 8-gram ≤ 5% chống sao chép nguồn.
- Khả năng khôi phục checkpoint của lịch nội dung 4 tuần (UC-09) khi tắt tiến trình đột ngột và lưu bền vững bộ nhớ thương hiệu qua các phiên.
- Vai trò của **Server Approval Gate** (`backend/agent/content.py`), cô lập dữ liệu theo tòa soạn và luồng điều phối tích hợp toàn bộ 5 domain.
