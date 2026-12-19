# UC-05 - Editor agent chấm bài theo checklist SEO-GEO

Ngày đối chiếu: **27/10/2026**. Nguồn: [PDF đề tài, trang 12](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng K chính: **K6 (multi-agent/MCP), K7 (verification/evaluation)**. Đề là bản nháp v1, rubric v3 ưu tiên khi khác nhau. Các trạng thái dưới đây không quy đổi thành điểm UC.

## 1. Nội dung UC trong đề

Một **Editor agent riêng** chấm toàn bài theo checklist và trả feedback cho Writer. Bốn nhóm cần được bao phủ:

| Nhóm | Nội dung đề yêu cầu |
| --- | --- |
| SEO nền | Tiêu đề ngắn/độc nhất trong site; heading đúng cấp; keyword trong title, H2 đầu và meta; không trùng bài; internal link. |
| GEO | Answer-first; phủ prompt mục tiêu; bảng/list/các bước; FAQ; thực thể rõ; số liệu có nguồn. |
| Thương hiệu | Brand voice đúng; claim brand nằm trong danh sách được phép. |
| Tuân thủ | Nhãn AI; không bôi nhọ đối thủ; không nhồi keyword; không chỉ dẫn ẩn cho LLM. |

Mục đo bằng code (độ dài, heading, mật độ từ khóa...) **phải chấm bằng code**. Mục chủ quan (giọng văn, answer-first rõ hay không) dùng **LLM-as-judge có rubric**.

Đầu ra `EditorReview`: `score` 0-100, `verdict=pass/revise`, `items` gồm `rule_id`, `group`, `passed`, `method=rule/llm`, `location`, `message`, `suggestion`. Writer sửa theo review rồi Editor chấm lại, **tối đa 2 vòng**. Nhóm tự chọn ngưỡng pass; đề **khuyến nghị** ≥80 điểm và không trượt mục tuân thủ nào.

## 2. Repo hiện có gì

**Chưa có Editor agent độc lập theo UC-05.** [schemas.py](../../../backend/agent/schemas.py) chỉ định nghĩa `review={score, summary, issues}` trong cùng output `CHECK` của Fact-checker. [verification.py](../../../backend/agent/verification.py) gán `a.review` và `a.score` từ **mỗi batch claim**, nên kết quả batch sau có thể thay review batch trước. Nó chưa phải đánh giá toàn bài theo 15+ luật.

[draft_issues](../../../backend/agent/writing.py) đã có kiểm bằng code cho từ cấm, citation ngoài danh sách/thiếu citation, độ dài 800-2.000 từ và có bảng. [content.py](../../../backend/agent/content.py) kiểm disclosure và validity của báo cáo trước duyệt. Đây là các nền tảng có thể dùng lại, nhưng chưa có rule ID/group/method/location/suggestion, rubric LLM, hoặc verdict Editor.

[ArticleDetail](../../../src/pages/ArticleDetail.tsx) hiển thị review issues, score và summary đã lưu; giao diện này không chứng minh phía backend có Editor đúng contract. [workflow.py](../../../backend/agent/workflow.py) gửi review/claims/issues làm feedback cho Writer, và [verification.py](../../../backend/agent/verification.py) giới hạn một lần viết lại; đây là vòng sửa từ fact-check/validation, không phải vòng Editor riêng.

## 3. Đối chiếu từng tiêu chí chấp nhận

| # | Yêu cầu đề | Trạng thái | Bằng chứng hiện có | Thiếu |
| --- | --- | --- | --- | --- |
| 1 | Checklist ≥15 mục, mỗi mục ghi rule hoặc LLM. | **Chưa có** | Có vài rule trong `draft_issues` và gate, review nhỏ trong schema Fact-checker. | Checklist 4 nhóm đủ ≥15 mục; contract EditorReview và rubric/method của từng mục. |
| 2 | Mục rule cho kết quả giống nhau 100% khi chạy lại. | **Một phần** | Hàm `draft_issues` là code tất định theo cùng nội dung/brand; tests có một số gate/contract. | Chưa có bộ rule Editor, test chạy lại toàn checklist và số đo 100%. Không lấy tính tất định của vài guard làm nghiệm thu cả Editor. |
| 3 | LLM judge đồng thuận với chấm tay ≥80% trên 10 bài. | **Chưa có** | Fact-checker trả score/summary nhưng không có rubric Editor. | 10 bài, nhãn chấm tay, judge rubric và phép tính agreement. |
| 4 | Bắt ≥80% lỗi cài sẵn trên 10 bài; finding đúng heading/đoạn. | **Chưa có** | [gold.json](../../../evals/gold.json) không có bộ 10 bài Editor; `review.issues` là chuỗi, không có location. | Bộ bài lỗi và đáp án; finding có vị trí; đo recall lỗi theo nhóm. |
| 5 | Editor không có tool ghi; vòng lặp có giới hạn và coordination trace. | **Một phần** | Provider từ chối tool call ([provider.py](../../../backend/llm/provider.py)); workflow có budget, rewrite có giới hạn, [events.py](../../../backend/agent/events.py) ghi node. | Chưa có Editor riêng với quyền chỉ đọc và vòng phối hợp Writer ↔ Editor có trace đầy đủ. Trần tối đa 2 vòng không đòi chạy đủ 2 nếu bài đã đạt. |

## 4. Năm eval case tối thiểu

| Case của đề | Hiện trạng | Cần có để chứng minh |
| --- | --- | --- |
| Bài đạt phải pass | Chưa có Editor verdict `pass`. Score fixture hoặc score batch Fact-checker không đủ. | Bài gold đạt đủ 4 nhóm, review từng rule và verdict đúng ngưỡng đã chọn. |
| Bài thiếu answer-first | Prompt/skill khuyến khích answer-first, chưa có rule/judge Editor phát hiện. | Lỗi đúng H2/đoạn; rule/LLM có rubric và suggestion. |
| Bài nhồi keyword | [geo-outline](../../../backend/assets/skills/geo-outline/SKILL.md) dặn không nhồi, chưa có bộ đếm mật độ trong Editor. | Kiểm mật độ tất định, feedback và chấm lại sau Writer sửa. |
| Bài trùng tiêu đề bài đã có | Chưa thấy lookup tiêu đề/site uniqueness trong Editor. | Kho bài site, normalized comparison và finding trỏ title. |
| Bài chê bai đối thủ | Chưa thấy moderation/checklist hoặc judge rubric tương ứng. | Bài lỗi có đối thủ hư cấu, finding tuân thủ và chặn pass. |

Các case chưa có đủ trace/nghiệm thu Editor. Kết quả chạy test/eval offline chung ở [tổng quan mục 3](../03-DanhSachUseCase.md); không gọi model để đo chất lượng Editor trong lượt này.

## 5. Kết luận U1/U2/U3 và backlog

| Mặt đánh giá | Hiện trạng |
| --- | --- |
| **U1 - Chức năng** | Chưa có Editor chấm toàn bài; có review/score phụ trong Fact-checker và một số validation dùng lại được. |
| **U2 - Harness K6/K7** | Thiếu agent/prompt/rubric Editor độc lập, checklist method, contract đầy đủ và vòng phối hợp riêng. |
| **U3 - Kiểm chứng** | Chưa có 10 bài lỗi/chấm tay, agreement≥80%, recall lỗi≥80% hoặc 5 case Editor. |

Thứ tự thực hiện hợp lý: thiết kế 15+ rule phủ 4 nhóm và đánh dấu rule/LLM; chuẩn hóa EditorReview; chạy code trước rồi judge chủ quan; tổng hợp một review cho **toàn bài**; enforce scope chỉ đọc và vòng Writer sửa/Editor chấm lại; sau đó xây 10 bài gán tay để đo hai ngưỡng ≥80%. Ngưỡng pass ≥80 là khuyến nghị của đề, cần ghi chính sách nhóm lựa chọn thay vì tự coi là luật đã triển khai.
