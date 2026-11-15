# Không gian Làm việc: Lai Mộc Huy

- **GitHub Username:** `MocHuy`
- **Domain Nghiệp vụ Chính:** **4. Editorial & Lifecycle**
- **Use Cases Phụ trách Chính:**
  - **UC-05:** Editor SEO-GEO độc lập (Editorial Critic Agent)
  - **UC-09:** Lịch nội dung và bộ nhớ dài hạn (Content Lifecycle & Queue)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Storage Engine:** [`backend/storage/workspace.py`](../../../backend/storage/workspace.py)
  - **Server Approval Gate:** [`backend/agent/content.py`](../../../backend/agent/content.py)
  - **Contract Specifications:** [`backend/n5_contracts.py`](../../../backend/n5_contracts.py)
  - **Frontend Integration Lead:** Điều phối toàn bộ luồng kết nối giữa giao diện React và Backend API.

---

## Bàn giao N6.4

Phạm vi UC-05 và UC-09. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/04-editorial-and-lifecycle/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-05 | | | |
| UC-09 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Editor Agent Core** | [`backend/agent/editor.py`](../../../backend/agent/editor.py) | Tác tử biên tập độc lập thực thi chấm điểm bản thảo theo checklist 15 tiêu chuẩn. |
| **Linting Validators** | [`backend/agent/validators.py`](../../../backend/agent/validators.py) | Thuật toán kiểm tra trùng lặp cụm 8 từ liên tiếp (8-gram), cấu trúc Answer-First, FAQ, How-To. |
| **Lifecycle & Queue State** | [`backend/agent/content.py`](../../../backend/agent/content.py), [`backend/storage/workspace.py`](../../../backend/storage/workspace.py) | Quản lý chuyển đổi trạng thái bài viết (`draft`, `writing`, `review`, `published`) và tính toán `queueTotals`. |
| **Frontend Articles & Queue** | [`src/pages/Articles.tsx`](../../../src/pages/Articles.tsx), [`src/pages/Home.tsx`](../../../src/pages/Home.tsx) | Danh sách bài viết theo hàng đợi trạng thái, bộ lọc tìm kiếm và tổng quan workspace. |
| **Editor Inspector UI** | [`src/pages/ArticleDetail.tsx`](../../../src/pages/ArticleDetail.tsx) (Editor Tab) | Panel hiển thị chi tiết 15 tiêu chí kiểm định, thanh điểm số tổng thể và cảnh báo vi phạm. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu 15 tiêu chí kiểm định SEO/GEO:** Nắm vững từng quy tắc kiểm duyệt, đặc biệt là thuật toán đếm chuỗi trùng lặp 8-gram để phát hiện dấu hiệu đạo văn hoặc lặp từ.
2. **Hiểu vai trò của Tác tử Độc lập (Independent Critic):** Giải thích tại sao Editor không thể là một phần trong prompt của Writer Agent mà bắt buộc phải chạy riêng biệt để đảm bảo tính khách quan.
3. **Hiểu quản trị hàng đợi trạng thái (State Lifecycle):** Giải thích cách tính toán `queueTotals` và mối liên kết giữa trạng thái bài viết với Server Approval Gate.


## Tổng hợp N6.6

Đọc năm báo cáo domain sau khi ghép. Đối chiếu nơi gọi các file cũ, ghi quyết định giữ hoặc bỏ và tổng hợp kết quả kiểm thử. Xem [phân công N6](../../project/n6-ban-giao-nghiep-vu.md).
