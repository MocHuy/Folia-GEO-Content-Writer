# UC-06 - Sinh và kiểm tra schema markup JSON-LD

> **Cập nhật 05/11/2026:** backend N5 đã có generator/validator JSON-LD, vòng sửa có giới hạn, mode AI có test stub và bộ case offline riêng. Xem [bàn giao N5](../../N5/README.md), [contract](../../N5/contracts.md), [bằng chứng](../../N5/validation.md). **Phần bên dưới giữ nguyên bản đối chiếu baseline 27/10**, không phải hiện trạng mới. Chưa nghiệm thu model/CMS thật; không lấy test fixture làm số đo chất lượng agent.

Ngày đối chiếu: **27/10/2026**. Nguồn: [PDF đề tài, trang 13](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng K chính: **K1 (model/structured output/agent loop), K7 (verification/evaluation)**. Đây là đối chiếu repo, chưa phải điểm UC; PDF là bản nháp v1 và ưu tiên rubric v3 nếu khác nhau.

## 1. Nội dung UC trong đề

Đầu vào là bài **đã duyệt nội dung** và brand kit. Agent sinh JSON-LD:

- `Article` bắt buộc.
- `FAQPage` khi bài có FAQ.
- `HowTo` khi bài có các bước.
- `Organization` từ brand kit.

Validator nhóm tự viết cần kiểm JSON đúng cú pháp; đúng kiểu/thuộc tính bắt buộc của tập con schema.org do nhóm chọn và mô tả bằng JSON Schema; FAQ hỏi/đáp xuất hiện nguyên văn trong bài; ngày ISO 8601; `author/publisher` từ brand kit. `aggregateRating` và `review` chỉ được sinh khi có dữ liệu thật. Google Rich Results Test là **bằng chứng phụ tùy chọn**, không thay validator của nhóm.

## 2. Hiện trạng repo

**Chưa thấy bước sinh hoặc validator schema markup JSON-LD.** [web.py](../../../backend/api/web.py) render HTML preview và xuất Markdown, chưa nhúng `application/ld+json`. [workflow.py](../../../backend/agent/workflow.py) hiện đi qua research → outline → writer → verification → review, chưa có stage JSON-LD.

[provider.validate](../../../backend/llm/provider.py), [schemas.py](../../../backend/agent/schemas.py) và [output-schemas.json](../../../data/runtime/output-schemas.json) kiểm **JSON trả về từ LLM** cho outline/draft/claim-check. Chúng chưa định nghĩa `Article`, `FAQPage`, `HowTo` hay tập con schema.org. Vì vậy việc provider dùng `response_format=json_schema` chưa đáp ứng UC-06.

Brand kit [profile.json](../../../data/brand/profile.json) có tên/mô tả/sản phẩm nhưng chưa có contract author/publisher dùng cho JSON-LD. `updatedAt` của bài là thời điểm runtime, chưa phải logic `dateModified` trên markup.

## 3. Đối chiếu từng tiêu chí chấp nhận

| # | Yêu cầu của đề | Trạng thái | Bằng chứng hiện có và phần thiếu |
| --- | --- | --- | --- |
| 1 | 100% JSON-LD qua validator; sai tự sửa theo lỗi, tối đa 2 lần. | **Chưa có** | Có tiện ích `jsonschema` dùng cho output model khác, chưa có JSON-LD schema/generator/validator hoặc vòng sửa riêng. |
| 2 | 100% cặp FAQPage hỏi-đáp khớp nguyên văn bài. | **Chưa có** | Bài có paragraphs/heading; chưa có mô hình FAQ hỏi-đáp gắn vị trí và phép đối chiếu với markup. |
| 3 | 0 trường bịa trên toàn eval. | **Chưa có** | Chưa có whitelist trường/dữ liệu brand cho markup, kiểm cấm rating/review không nguồn và tập eval. |
| 4 | Không FAQ thì không FAQPage; không steps thì không HowTo. | **Chưa có** | Outline có format và FAQ, nhưng chưa có điều kiện sinh các loại JSON-LD từ nội dung thật. |
| 5 | UC-08 cập nhật bài thì dateModified cập nhật đúng. | **Chưa có** | Runtime có `updatedAt`, nhưng chưa có JSON-LD `dateModified` hoặc tích hợp với luồng làm mới bài đã đăng. |

## 4. Năm eval case tối thiểu

| Case theo đề | Bằng chứng hiện có | Cần bổ sung |
| --- | --- | --- |
| Bài có FAQ | Chưa có test JSON-LD. | Sinh FAQPage, so từng câu hỏi/đáp nguyên văn, kiểm Article/Organization. |
| Hướng dẫn nhiều bước | Chưa có test JSON-LD. | HowTo chỉ dùng các bước có thật trong bài; validator kiểm cấu trúc. |
| Bài không FAQ | Chưa có test omission. | Chứng minh output không sinh FAQPage. |
| FAQ có dấu ngoặc kép/ký tự đặc biệt | HTML preview có escape trong [test_backend.py](../../../backend/tests/core/test_backend.py), nhưng chưa phải escape JSON-LD. | Serialize/parse JSON đúng và FAQ giữ nguyên nội dung. |
| Yêu cầu thêm đánh giá 5 sao khi thiếu dữ liệu | Chưa có gate JSON-LD cho rating/review. | Từ chối trường không có dữ liệu thật và ghi lý do; không tự tạo đánh giá. |

Không chạy Rich Results Test hay gọi provider trong lượt này; không có số đo 100%/0 lỗi JSON-LD mới để công bố. Kết quả test/eval offline chung ở [tổng quan mục 3](../03-DanhSachUseCase.md) không thay thế năm case JSON-LD.

## 5. Kết luận U1/U2/U3 và backlog

| Mặt đánh giá | Hiện trạng |
| --- | --- |
| **U1 - Chức năng** | Chưa có generator/đầu ra JSON-LD theo UC-06. |
| **U2 - Harness K1/K7** | Có thư viện structured output dùng lại được; chưa có JSON Schema cho schema.org subset, content validator và vòng sửa markup. |
| **U3 - Kiểm chứng** | Chưa có 5 case riêng, kiểm FAQ nguyên văn, trường bịa hoặc dateModified. |

Nên xác định tập con schema.org và nguồn author/publisher từ brand kit trước; chuẩn hóa FAQ/steps đã hiển thị; sinh Article/Organization và các loại có điều kiện; validator kiểm cú pháp/schema/nội dung/ngày/trường cấm; giới hạn hai lần sửa; rồi tích hợp dateModified với UC-08 và chạy đủ 5 case. Bài đã qua duyệt nội dung vẫn cần kiểm markup trước khi xem UC này hoàn tất.
