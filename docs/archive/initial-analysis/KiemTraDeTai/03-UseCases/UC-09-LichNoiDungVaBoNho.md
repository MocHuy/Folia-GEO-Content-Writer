# UC-09 - Lịch nội dung nhiều bài với bộ nhớ thương hiệu dài hạn

Ngày đối chiếu: 27/10/2026. Nguồn: [PDF đề tài, trang 15-16](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng chính: **K4 - Memory, state, context; K5 - Workflow, human-in-the-loop**. PDF là bản nháp v1 và ưu tiên rubric v3 khi khác nhau. Báo cáo không suy điểm UC.

## 1. Yêu cầu của đề

Đầu vào là tập prompt của UC-01. Agent lập **lịch 4 tuần, ít nhất 8 bài**, rồi chạy pipeline cho từng bài:

1. Gom prompt thành cụm chủ đề; mỗi bài một từ khóa chính; lên kế hoạch internal link giữa bài.
2. Lưu task state của cả lịch và từng bài (`todo/researching/drafting/review/approved/failed`), checkpoint sau mỗi bước và progress log. LangGraph/SQLite là ví dụ lựa chọn triển khai.
3. Khi ngữ cảnh vượt ngưỡng nhóm đặt (ví dụ 60% context window), thực hiện context compaction.
4. Ghi phản hồi/quyết định biên tập vào memory thương hiệu dài hạn và nạp ở các phiên sau.

Đề không đặt tên schema đầu ra riêng. Các hiện vật cần có là lịch nhiều bài, checkpoint, log tiến độ, bản compaction đủ mục và memory có quản lý vòng đời. **Chỉ dùng SQLite chưa tự chứng minh có checkpointer đáp ứng UC này.**

## 2. Repo hiện có gì liên quan

| Thành phần | Bằng chứng | Còn thiếu so với UC-09 |
| --- | --- | --- |
| Lưu bài và trạng thái qua khởi động lại | [Store](../../../backend/storage/workspace.py) hiện là **SQLite**, tạo bảng articles/sources/workspace_meta/users/sessions và đọc lại state khi mở. [runtime.py](../../../backend/core/runtime.py) lưu sau tick. | Chưa có đối tượng lịch 4 tuần/8 bài, checkpoint cấp lịch hay ID/record của lời gọi đang chạy để chống replay khi crash giữa network call và commit. |
| Worker xử lý nhiều bài | [runtime.py](../../../backend/core/runtime.py) duyệt các bài active; [articles.py](../../../backend/api/articles.py) giới hạn 5 bài active cùng lúc. | Đây là danh sách tác vụ độc lập; không phải kế hoạch 8 bài theo lịch, dependency hoặc bộ điều phối lịch. |
| State và trace mỗi bài | Bài lưu `stageIndex`, progress, trace; [events.py](../../../backend/agent/events.py) ghi sự kiện. | Chưa có crash/resume chứng minh ở bài thứ 3/8, không trùng bài/lượt gọi. `/run` gọi `start` để bắt đầu lại, không phải resume checkpoint cũ. |
| Brand được lưu | Workspace lưu brand; `start` trong [demo.py](../../../backend/core/fixtures.py) sao chép `brandSnapshot`; workflow nạp [brand-voice](../../../backend/assets/skills/brand-voice/SKILL.md). | Đây là cấu hình hiện tại và snapshot bài, chưa phải memory phản hồi biên tập nhiều phiên có item ID/nguồn/thời hạn lưu. |

Không thấy lịch nội dung, thuật toán gom prompt, validator cannibalization/internal link, context compaction, memory CRUD hoặc kiểm tuân thủ phản hồi từ phiên trước trong runtime. [test_auth_storage.py](../../../backend/tests/security/test_auth_storage.py) kiểm SQLite import/persistence và session qua restart; không phải phép thử checkpoint pipeline nhiều bài.

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu gốc | Trạng thái | Bằng chứng và phần còn thiếu |
| --- | --- | --- | --- |
| 1 | Tắt chương trình khi đang viết bài 3/8; mở lại tiếp tục checkpoint cuối, không trùng bài/mất trạng thái bài xong. | **Một phần** | SQLite lưu state và worker tiếp tục xét bài active. Chưa có lịch 8 bài, kiểm thử crash ở bài thứ 3, checkpoint call/result hoặc bằng chứng không tạo lại bài/lượt gọi đã hoàn tất. |
| 2 | Không trùng từ khóa chính; mỗi bài ≥2 internal link tới bài khác trong lịch. | **Chưa có** | API nhận keyword từng bài nhưng không kiểm uniqueness toàn lịch; schema nội dung và writer không có validator hai liên kết nội bộ/bài. |
| 3 | Compaction đủ 5 mục: mục tiêu, ràng buộc, bước xong, trạng thái hiện tại, rủi ro và bước tiếp; có hàm kiểm đủ. | **Chưa có** | Chưa có ngưỡng context, compaction summary hoặc validator 5 mục. |
| 4 | Phản hồi memory phiên 1 được tuân thủ phiên 2 không cần nhắc lại; 0 vi phạm trên bài phiên 2. | **Chưa có** | Brand config được lưu nhưng chưa có memory phản hồi theo phiên hay phép đo tuân thủ. Không được dùng sự tồn tại của SQLite/brand kit để xác nhận tiêu chí này. |
| 5 | Xem/sửa/xóa từng memory item; item xóa hết tác dụng; quy định không lưu dữ liệu cá nhân và thời gian lưu giữ. | **Chưa có** | Chưa có model/API/UI quản lý memory item, retention policy hoặc test item đã xóa không còn trong context. |

**Kết quả:** 0/5 tiêu chí có đủ bằng chứng đáp ứng trọn; 1 tiêu chí có nền tảng một phần, 4 tiêu chí chưa có.

## 4. Eval case tối thiểu trong đề

| Case | Bằng chứng hiện tại | Cần chứng minh |
| --- | --- | --- |
| Lịch chạy một lèo | Chưa có lịch 8 bài. | Hoàn tất kế hoạch và giữ state/log từng bài. |
| Ngắt giữa chừng rồi resume | Có test persistence SQLite, chưa có crash pipeline lịch. | Bài 3/8 tiếp tục đúng checkpoint, không lặp bài/lượt gọi đã xong. |
| Ngắt hai lần liên tiếp | Chưa có. | Hai lần restart giữ được invariant và tiến độ. |
| Phiên dài buộc compaction | Chưa có. | Chạm ngưỡng thực tế, tạo summary và validator 5 mục pass. |
| Phiên mới dùng lại memory | Chưa có. | Phản hồi phiên trước có tác động quan sát được ở phiên sau mà không nhập lại. |
| Xóa memory rồi chạy lại | Chưa có. | Item xóa không được đưa vào context và không còn tác dụng. |

[evals/gold.json](../../../evals/gold.json) hiện không có bộ case lịch/memory; [eval.py](../../../backend/tools/evaluations/offline.py) đo fixture retrieval/guard, không đo UC-09. Kết quả baseline offline chung xem [mục lục mục 3](../03-DanhSachUseCase.md); không gọi provider để chấm UC này.

## 5. U1/U2/U3 và phần cần làm

- **U1:** chưa có lịch 4 tuần/8 bài, gom cụm, internal link hoặc memory nhiều phiên.
- **U2:** SQLite, state và log đã là nền tảng; cần checkpoint cấp lịch/bài, cơ chế idempotent, compaction và memory quản lý được.
- **U3:** chưa có sáu kịch bản nghiệm thu và trace crash/resume/memory qua phiên.

Ưu tiên: mô hình lịch và ID bài ổn định; checkpoint cùng kết quả từng bước và phép thử crash; validator keyword/internal links; compaction có contract và ngưỡng; memory item có CRUD/retention; bộ 6 eval case. Tránh chỉ thêm bảng SQLite rồi gọi đó là hoàn thành K4/K5.
