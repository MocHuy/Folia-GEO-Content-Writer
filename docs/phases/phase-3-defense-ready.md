# Kế hoạch Phase 3: Hoàn thiện Dữ liệu, Đo lường & Sẵn sàng Bảo vệ (Defense-Ready)

Trạng thái: **ĐANG TRIỂN KHAI**  
Mục tiêu cuối cùng: **Bảo vệ Đồ án SE373 Thành công Trước Hội đồng Giảng viên**

---

## 1. Mục tiêu và Tiêu chuẩn Đầu ra của Phase 3

Phase 3 là giai đoạn quyết định điểm số của đồ án. Hệ thống không chỉ cần chạy được trong phòng thí nghiệm mà phải:
1. **Hoàn thiện các Use Case mở rộng:**
   - Triển khai thực nghiệm đo lường AI Visibility (UC-07).
   - Bổ sung giao diện so sánh trực quan bài cũ/mới (UC-08).
   - Bổ sung giao diện lịch xuất bản 4 tuần (UC-09).
   - Soạn thảo tài liệu đặc tả kiến trúc MCP Server (UC-11).
2. **Thu thập Bằng chứng Đo lường Thực nghiệm:**
   - Chạy toàn bộ các bộ đánh giá (Evals) trên các dataset chuẩn đã chuẩn bị ở Phase 2.
   - Ghi lại các chỉ số thống kê khách quan: Accuracy, Recall, Latency, Token consumption.
3. **Diễn tập Kịch bản Demo 5 Vai trò Độc lập:**
   - Mỗi thành viên chuẩn bị kịch bản demo riêng trong `docs/members/<username>/demo-script.md`.
   - Thành thạo giải thích luồng xử lý từ Frontend $\rightarrow$ Backend $\rightarrow$ Database của Use Case mình phụ trách.
   - Trả lời trôi chảy các câu hỏi phản biện của giảng viên.

---

## 2. Kế hoạch Phân bổ Công việc Chuẩn bị Bảo vệ

| Thành viên | Nhiệm vụ Trọng tâm Chuẩn bị Bảo vệ | Sản phẩm Đầu ra Bắt buộc |
|---|---|---|
| **Lai Mộc Huy** (`MocHuy`) | - Hoàn thiện Frontend integration cho 8 UC cốt lõi.<br>- Diễn tập kịch bản demo vai trò Admin/Gatekeeper & Xuất bản WordPress.<br>- Soạn tài liệu kiến trúc MCP Server (UC-11). | - Hệ thống Web UI chạy mượt mà không lỗi console.<br>- Log kiểm toán minh chứng Idempotency xuất bản WordPress.<br>- Video/ảnh chụp demo Server Approval Gate. |
| **Nguyễn Hữu Nghĩa** (`huunghiac`) | - Chạy đánh giá tập 40 prompt gán nhãn.<br>- Thực nghiệm đo lường hiển thị thương hiệu (UC-07).<br>- Diễn tập kịch bản demo Brand Strategist. | - Bảng phân loại 4 intent và biểu đồ lọc trùng Cosine Similarity.<br>- Báo cáo kết quả đo lường AI Visibility. |
| **Trần Ánh Dương** (`elaine-tran-24`) | - Chạy đánh giá 20 câu hỏi nghiên cứu trên kho snapshot.<br>- Chạy đánh giá 40 claims mẫu trên Fact-Checker.<br>- Diễn tập kịch bản demo Fact-Checking & RAG. | - Bảng tính Precision/Recall của Fact-Checker.<br>- Bằng chứng phân hạng nguồn tin cậy Tier A/B/C. |
| **Võ Thị Xuân Quỳnh** (`wuindapoet`) | - Chạy đánh giá 5 kịch bản sinh bài GEO hoàn chỉnh.<br>- Đo lường tỷ lệ trùng lặp 8-gram và prompt coverage.<br>- Diễn tập kịch bản demo Content Writer. | - Bản thảo bài viết mẫu chuẩn Answer-First.<br>- Minh chứng batching không vượt token limit. |
| **Đặng Bá Đông** (`donguit2006`) | - Hoàn thiện bảng chấm điểm tay 10 bài viết mẫu.<br>- Tinh chỉnh giao diện responsive và chuẩn design utility.<br>- Diễn tập kịch bản demo Senior Editor. | - Bảng đối chiếu điểm số Editor Agent vs Con người.<br>- Giao diện danh sách bài viết sạch đẹp, đồng bộ visual utility. |

