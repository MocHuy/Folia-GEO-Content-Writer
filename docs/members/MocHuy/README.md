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

## Giao diện phụ trách

Luồng mời người dùng vào cùng tòa soạn, từ gửi lời mời và chọn vai trò đến nhận thông báo và chấp nhận tham gia. [Mời thành viên](../../../src/features/newsrooms/members/NewsroomMembers.tsx) · [Thông báo lời mời](../../../src/features/newsrooms/members/InvitationNotifications.tsx)

## Bàn giao N6.4

Phạm vi UC-05 và UC-09. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/04-editorial-and-lifecycle/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-05 | Tách bộ chấm vào `backend/domains/editorial/` và lấy mã vị trí từ nhận xét khi có căn cứ rõ. Xem [báo cáo chuyển nghiệp vụ](../../domains/04-editorial-and-lifecycle/bao-cao-uc-05.md#bàn-giao). | `npm test`, `npm run build`, `npm run eval`. | |
| UC-09 | Làm backend lịch 4 tuần, lưu checkpoint mỗi bài và thêm bộ nhớ biên tập theo tòa soạn. Xem [báo cáo UC-09](../../domains/04-editorial-and-lifecycle/bao-cao-uc-09.md). | 6 ca offline, gồm khởi động lại giữa bài thứ ba. | Cần nối giao diện lịch và kiểm chứng ghi nhớ với model thật. |
| UC-09 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Editor Agent Core** | [`backend/domains/editorial/editor.py`](../../../backend/domains/editorial/editor.py) | Bé Cám chấm toàn bài theo rubric và chỉ vị trí cần sửa. |
| **Linting Validators** | [`backend/domains/editorial/validators.py`](../../../backend/domains/editorial/validators.py) | Kiểm luật bản thảo, gồm trùng lặp 8-gram, cấu trúc Answer-First và FAQ. |
| **Lifecycle & Queue State** | [`backend/agent/content.py`](../../../backend/agent/content.py), [`backend/storage/workspace.py`](../../../backend/storage/workspace.py) | Quản lý chuyển đổi trạng thái bài viết (`draft`, `writing`, `review`, `published`) và tính toán `queueTotals`. |
| **Frontend Articles & Queue** | [`src/features/articles/Articles.tsx`](../../../src/features/articles/Articles.tsx), [`src/features/dashboard/WorkspaceHome.tsx`](../../../src/features/dashboard/WorkspaceHome.tsx) | Danh sách bài viết theo hàng đợi trạng thái, bộ lọc tìm kiếm và tổng quan workspace. |
| **Editor Inspector UI** | [`src/features/articles/ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx) (Editor Tab) | Panel hiển thị chi tiết 15 tiêu chí kiểm định, thanh điểm số tổng thể và cảnh báo vi phạm. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu 15 tiêu chí kiểm định SEO/GEO:** Nắm vững từng quy tắc kiểm duyệt, đặc biệt là thuật toán đếm chuỗi trùng lặp 8-gram để phát hiện dấu hiệu đạo văn hoặc lặp từ.
2. **Hiểu vai trò của Tác tử Độc lập (Independent Critic):** Giải thích tại sao Editor không thể là một phần trong prompt của Writer Agent mà bắt buộc phải chạy riêng biệt để đảm bảo tính khách quan.
3. **Hiểu quản trị hàng đợi trạng thái (State Lifecycle):** Giải thích cách tính toán `queueTotals` và mối liên kết giữa trạng thái bài viết với Server Approval Gate.


## Tổng hợp N6.6

Đọc năm báo cáo domain sau khi ghép. Đối chiếu nơi gọi các file cũ, ghi quyết định giữ hoặc bỏ và tổng hợp kết quả kiểm thử. Xem [phân công N6](../../project/n6-ban-giao-nghiep-vu.md).

## Báo cáo

- [Khu quản trị Folia](bao-cao-khu-quan-tri.md)
- [Tổ chức thư mục evals](bao-cao-to-chuc-evals.md)
- [Luồng mời cộng tác viên tòa soạn](bao-cao-loi-moi-toa-soan.md)
