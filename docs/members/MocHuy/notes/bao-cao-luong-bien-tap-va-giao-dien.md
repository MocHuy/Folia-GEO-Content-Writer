# Báo cáo hoàn thiện luồng biên tập đầu cuối và giao diện Folia (`MocHuy`)

Tổng hợp phần việc hoàn thiện trải nghiệm người dùng, luồng vận hành toàn trình và tích hợp hệ thống do Lai Mộc Huy (`MocHuy`) triển khai bên cạnh UC-05 và UC-09.

## 1. Luồng khởi tạo tòa soạn và điều hướng không gian làm việc

- **Khởi tạo tòa soạn 5 bước và sinh bộ câu hỏi nền:** Tách bước nhập website/hồ sơ thương hiệu, chân dung độc giả, chủ đề và đưa bước sinh ≥ 30 câu hỏi mục tiêu chạy nền kèm thanh tiến độ trực tiếp trên sidebar (`src/features/dashboard/WorkspaceSidebar.tsx`, `src/features/prompt-generation/backgroundPromptJob.ts`).
- **Cổng 30 câu hỏi & theo dõi Khởi đầu 4/4:** Bổ sung hook [`useNewsroomSetup.ts`](../../../../src/features/dashboard/useNewsroomSetup.ts) theo dõi tiến độ thiết lập tòa soạn thực tế, tự ẩn khi hoàn tất 4/4; yêu cầu đủ 30 câu hỏi khách hàng trước khi tạo bài viết mới.
- **Trang chủ biên tập & Kho tri thức tinh gọn:** Thiết kế trang chủ tập trung vào khung soạn bài nhanh kèm hồ sơ tòa soạn trượt (`WorkspaceHome.tsx`), tối ưu giao diện quản lý câu hỏi và đồng bộ thuật ngữ **Kho tri thức** (`Nguồn tin cậy` / `Nguồn không uy tín`).

## 2. Trải nghiệm bàn biên tập bài viết và bộ 6 tác tử trực quan

- **Bộ mascot 2.5D cho 6 tác tử:** Cắt tách nền, chuẩn hóa hai bộ ảnh (bản màu gốc tại `public/agents/original/` và bản điều màu hài hòa với nền giấy ấm Folia tại `public/agents/*.webp`) và tích hợp vào Tiến độ tạo bài, khung Trao đổi, con trỏ đang viết, nhận xét biên tập và trang Quản trị Agent (`articleAgents.ts`, `AgentMascot.tsx`, `mascotMotion.ts`).
- **Thanh thao tác góc trên phải & kiểm soát luồng chạy:** Chuyển nhóm thao tác bài viết ra khỏi sidebar lên góc phải bảng điều khiển; bổ sung nút **Dừng** (hoạt động ở mọi giai đoạn `researching`/`writing`/`checking`), **Viết tiếp** từ checkpoint, **Viết lại** (mở bảng chọn mục dàn ý + ghi chú rồi tự điền vào khung Trao đổi) và **đồng hồ theo dõi thời gian xử lý** (tạm dừng/cộng dồn chính xác qua sự kiện `resume`).
- **Sửa lỗi vận hành & nhật ký hoạt động:** Tối ưu tìm nguồn bổ sung, tăng tốc pipeline (xem [pipeline-performance.md](../../../architecture/pipeline-performance.md) và [supplemental-research.md](../../../architecture/supplemental-research.md)), bổ sung Nhật ký vận hành (`backend/core/operations.py`, `src/features/operations/OperationLog.tsx`) và chuẩn hóa quy tắc UI tại [`docs/UI_RULES.md`](../../../UI_RULES.md).

## 3. Tích hợp hệ thống và bàn giao N6.6

- Điều phối hợp nhất 5 domain vào `src/App.tsx`, `backend/app.py`, `backend/storage/workspace.py`, bảo đảm các quy tắc an toàn máy chủ (`Server Approval Gate`), cô lập dữ liệu theo tòa soạn, vượt qua kiểm tra `npm run lint:ui`, `npm run build`, bộ test backend/E2E và chuẩn hóa toàn bộ cây tài liệu `docs/`.
