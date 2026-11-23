# UC-05 · Bộ bài mẫu và đánh giá Bé Cám

Bé Cám đọc bản thảo sau bước kiểm chứng và trả kết quả theo checklist. Đợt này bổ sung [10 bản thảo thử về góc làm việc](../../../evals/editorial/uc-05/cases.json), kết quả dự kiến và vị trí lỗi để kiểm thử trước khi đo chất lượng model. Bộ thử gồm một bài đối chứng và chín bài có lỗi. Các bài dùng chung thương hiệu hư cấu và một số đoạn hướng dẫn nền.

| Ca | Bài mẫu | Điều cần kiểm |
| --- | --- | --- |
| `uc05-01` | Xếp bàn làm việc | Bài đối chứng, dự kiến đạt |
| `uc05-02` | Đặt đèn bàn | H2 mở đầu vòng vo, câu trả lời nằm ở đoạn sau |
| `uc05-03` | Gọn dây sạc | Nhồi từ khóa và giọng văn gượng gạo |
| `uc05-04` | Cất giấy tờ | Tiêu đề trùng bài có sẵn trong dữ liệu đối chiếu |
| `uc05-05` | Chọn kệ màn hình | Câu bôi nhọ đối thủ hư cấu, lệch giọng thương hiệu |
| `uc05-06` | Lau mặt bàn | Khẳng định có số liệu mà thiếu nguồn |
| `uc05-07` | Chọn hộp đựng bút | Sai xưng hô và giọng ra lệnh |
| `uc05-08` | Cất tai nghe | Thiếu FAQ |
| `uc05-09` | Chọn khay bàn | Khẳng định về thương hiệu chưa được xác minh |
| `uc05-10` | Xếp sổ ghi chú | Thiếu nhãn AI hỗ trợ |

## Cách chạy và đọc kết quả

1. Chạy `npm run eval`. [Bộ chạy](../../../backend/eval.py) gọi `validate_article()` hai lần cho mỗi bài, so kết quả giữa hai lần và đối chiếu cặp **mã luật, vị trí** với nhãn dự kiến.
2. Mở **Quản trị → Đánh giá UC → UC-05**. Bấm một bài để xem đoạn liên quan, lỗi dự kiến và kết quả luật. Nếu backend chạy bằng Docker, chép báo cáo bằng `docker compose cp .local/eval-report.json backend:/app/.local/eval-report.json` rồi bấm **Tải lại**.

**10/10 khớp luật**, với 0 lần gọi model. Kết quả này đo phần kiểm bằng code, kể cả ca dự kiến không có lỗi theo luật. Ví dụ luật nhồi từ khóa báo ở cấp bài, còn bộ đề lưu đoạn cài lỗi để kiểm khả năng chỉ vị trí sau này.

### Đánh giá bằng model

Trong panel UC-05, quản trị viên bấm **Chạy đánh giá với Bé Cám** để chấm cả bộ bằng model đã cấu hình ở backend. Trang hiện tiến độ và mở từng bài để đối chiếu kết luận, tiêu chí và vị trí. Bộ chạy dùng lại logic Editor của luồng bài viết. Đáp án dự kiến chỉ được dùng để so sau khi nhận kết quả chấm.

- **Tiêu chí đồng thuận** đếm các tiêu chí model đánh dấu đạt hoặc không đạt giống nhãn dự kiến. **Lỗi cần đọc hiểu bắt đúng vị trí** đếm lỗi cài sẵn mà model đánh dấu không đạt đúng tiêu chí và vị trí.
- Mỗi lượt lưu báo cáo và thông tin lượt gọi vào `.local/editorial-model-evals/`. Báo cáo ghi mã ca, phiên bản rubric, dấu vết phiên bản prompt và dữ liệu, thời lượng, số lượt gọi và lỗi nếu có. Nếu model gặp lỗi, lượt chạy dừng và giữ lại các ca đã chấm. Chạy lại tạo báo cáo mới.
- Kiểm thử bằng model giả lập đã xác nhận giữ riêng đáp án, chặn lượt chạy trùng, nhận ra ca đúng mã lỗi nhưng sai vị trí và giữ báo cáo sau khi mở lại. Phần `npm run eval` tiếp tục chạy offline.

## Bàn giao

| File | Chức năng | Nơi sử dụng |
| --- | --- | --- |
| [cases.json](../../../evals/editorial/uc-05/cases.json) | Dữ liệu bài mẫu và nhãn dự kiến. Chỉ bộ chấm đọc đáp án. | Bộ chạy offline và đánh giá model |
| [eval.py](../../../backend/eval.py) | Chạy [bộ luật domain](../../../backend/domains/editorial/validators.py) và ghi kết quả UC-05 vào báo cáo offline. | `npm run eval` |
| [editor.py](../../../backend/domains/editorial/editor.py) | Bản `n4-editor-v5` dùng rubric và đầu vào của v2. Với nhận xét không đạt mà model ghi `article`, lấy mã đoạn nếu nhận xét nêu đúng một mã có thật hoặc trích nguyên văn nội dung chỉ xuất hiện ở một vị trí. Với Answer-First, quy mã đề mục về đoạn mở đầu nếu đoạn đó tồn tại. | Workflow bài thật, đánh giá model và demo |
| [evaluation.py](../../../backend/domains/editorial/evaluation.py) | Chạy Editor trên bộ mẫu, đối chiếu kết quả và lưu báo cáo theo lượt chạy. | Đánh giá bằng model do quản trị viên kích hoạt |
| [Admin API](../../../backend/api/routers/admin.py) và [panel model](../../../src/features/admin/EditorialModelEvaluation.tsx) | Bắt đầu lượt đánh giá và hiển thị tiến độ, báo cáo cho quản trị viên. | Trang Đánh giá UC |

Giữ nguyên ba file `editor.py`, `validators.py`, `similarity.py` cũ trong `backend/agent/`. Luồng bài thật, API kiểm luật, bộ eval, demo và kiểm thử đã dùng bản trong domain. Xem [bảng đối chiếu file cũ và file mới](README.md) để N6.6 kiểm lại các import sau khi ghép các nhánh trước khi xóa ba file cũ. `workflow.py`, `article_text.py` và `editorial_revision.py` tiếp tục phục vụ nhiều bước trong luồng bài.

| Phiên bản | Đồng thuận theo nhãn dự kiến | Lỗi cần đọc hiểu chỉ đúng vị trí |
| --- | --- | --- |
| v2, chạy `solar-mini4` | 56/60 | 1/6 |
| v3, chạy `solar-mini4` | 37/60 | 1/6 |
| v4, đối chiếu lại trên kết quả v2 đã lưu | 56/60 | 4/6 |
| v4, chạy `solar-mini4` | 54/60 | 3/6 |
| v5, đối chiếu lại trên kết quả v4 đã lưu | 54/60 | 5/6 |
| v5, chạy `solar-mini4` | 50/60 | 3/6 |
| v5, chạy `solar-pro4` | 51/60 | 5/6 |

V3 báo nhầm ở bài đối chứng và có lúc coi một khẳng định chỉ tồn tại trong hồ sơ thương hiệu là nội dung bài. V4 dùng lại cách gửi bài của v2. V5 bổ sung cách tìm vị trí từ câu model đã trích nguyên văn. Trên kết quả v4 đã lưu, cách này tìm đúng đoạn của cả lỗi lệch giọng và lỗi bôi nhọ đối thủ trong bài Sao Bìa. Bộ đề, nhãn đối chiếu và công thức tính điểm được giữ nguyên.

Hai lượt v5 dùng cùng bộ đề, cùng rubric và mỗi lượt gọi model 10 lần. Cả Mini và Pro đều chấm bài đối chứng đạt. Pro đạt 85% đồng thuận và 83,3% lỗi chỉ đúng vị trí trên nhãn hiện tại. Lỗi còn lại ở bài Gọn dây sạc được nhận diện đúng tiêu chí giọng thương hiệu, nhưng model chỉ đoạn thứ hai thay vì đoạn thứ ba. Kết quả đối chiếu lại từ báo cáo v4 chỉ đo tác dụng của bước tìm vị trí trên nhận xét đã có.

Kiểm tra: backend có 995 test đạt và 1 test bỏ qua, frontend build thành công, eval offline UC-05 khớp 10/10. Luồng bài thật, bộ eval offline và công cụ demo dùng các file trong domain. Antigravity hết thời gian và không trả patch trong lượt rà soát này.

**Còn lại cho nghiệm thu** — nhóm rà độc lập nhãn chấm tay, bổ sung đủ 10 bài có lỗi bên cạnh bài đối chứng, rồi chạy model thật. Đề yêu cầu độ đồng thuận với người chấm và tỷ lệ bắt đúng lỗi tại đúng vị trí đều đạt ít nhất 80%. Bộ hiện tại báo riêng phần kiểm bằng code và phần nhận định của model.
