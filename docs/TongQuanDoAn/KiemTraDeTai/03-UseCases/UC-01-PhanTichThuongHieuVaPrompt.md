# UC-01 - Phân tích thương hiệu và sinh tập prompt mục tiêu

Đối chiếu ngày 27/10/2026. Nguồn: [PDF đề tài, trang 8-9](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng kiến thức chính: **K1 - model, structured output, agent loop**. Báo cáo kiểm mã runtime Python hiện tại; không dùng archived Node để chứng nhận chức năng. Trạng thái là mức hiện thực/bằng chứng, không phải điểm UC.

## 1. Đề yêu cầu gì?

Người dùng cung cấp brand brief tự do hoặc brand kit, cùng **1-3 chủ đề**. Agent thực hiện hai bước riêng: chuẩn hóa thành `BrandProfile`, rồi sinh `PromptSet` mô phỏng câu hỏi người dùng hay hỏi AI. Đo visibility phải dùng tập prompt thay vì vài câu rời rạc.

`BrandProfile` phải có `missing_info: list[str]`. Mỗi prompt trong `PromptSet` tối thiểu có:

| Trường | Kiểu và ràng buộc |
| --- | --- |
| `id` | Chuỗi, duy nhất trong tập. |
| `text` | Câu hỏi tự nhiên bằng tiếng Việt. |
| `intent` | informational / navigational / commercial / transactional. |
| `topic` | Thuộc danh sách chủ đề đã chốt. |
| `persona` | Có trong `BrandProfile.personas`. |
| `keywords` | Danh sách từ khóa chính/phụ. |
| `mentions_brand` | Boolean cho biết có tên thương hiệu. |

Thuộc tính brand phải truy được về câu trong brief; thông tin thiếu phải được nêu và hỏi làm rõ. Không tự bịa thuộc tính. Chỉ prompt navigational được chứa tên brand để phép đo còn kiểm được AI có tự nhắc brand hay không.

## 2. Repo hiện có gì?

Có [brand kit Hiên Trà](../../../data/brand/profile.json), dữ liệu brand trong [workspace mẫu](../../../data/runtime/demo-workspace.json), [form Brand](../../../src/pages/Brand.tsx) và API sửa các trường brand trong [workspace.py](../../../backend/api/workspace.py). Đây là nhập/sửa hồ sơ thủ công; API chủ yếu kiểm kiểu/độ dài và vô hiệu báo cáo khi brand thay đổi.

[workflow.py](../../../backend/agent/workflow.py) bắt đầu từ chủ đề/từ khóa bài viết, lấy `brandSnapshot`, nghiên cứu rồi outline/writer. Chưa có bước Topic Identifier/Prompt Generator, schema `BrandProfile`/`PromptSet`, hoặc endpoint sinh tập prompt. [measurements.py](../../../backend/api/measurements.py) chứa 8 câu hỏi cố định cho so khớp từ khóa; chúng không được sinh từ brief và không phải đầu ra UC-01. [output-schemas.json](../../../data/runtime/output-schemas.json) hiện chỉ có outline/draft/normalized, chưa có schema của UC này.

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu trong PDF | Đã có trong repo | Thiếu / trạng thái |
| --- | --- | --- | --- |
| 1 | 100% đầu ra đúng schema; sai thì tự sửa tối đa 2 lần, quá giới hạn báo lỗi rõ. | [provider.py](../../../backend/llm/provider.py) có JSON Schema và lỗi an toàn dùng chung cho luồng khác. | **Chưa có** schema và loop UC-01; không thể tính validation của writer là đạt UC này. |
| 2 | Mỗi brand ≥30 prompt, đủ 4 intent, mỗi intent ≥15%. | Form tạo bài có trường intent của một bài. | **Chưa có** tập ≥30 prompt hoặc validator phân bố intent. |
| 3 | Khử trùng tự động; mọi cặp embedding có cosine similarity <0,9. | Không thấy embedding/similarity cho prompt. | **Chưa có** bộ khử trùng và bằng chứng đo. |
| 4 | Chỉ navigational chứa tên brand; tổng `mentions_brand=true` ≤10%. | 8 câu cố định không tạo các trường/validator này. | **Chưa có** luật kiểm tên/alias brand theo intent và tỉ lệ. |
| 5 | Intent đúng ≥80% trên 40 prompt gán nhãn. | [gold.json](../../../evals/gold.json) có retrieval/claim/injection. | **Chưa có** 40 prompt intent và evaluator. |
| 6 | Mọi thuộc tính BrandProfile truy về câu brief; thiếu thì `missing_info` + câu hỏi làm rõ, không bịa. | Có brand kit nhập sẵn. | **Chưa có** provenance theo câu brief, `missing_info` và luồng hỏi làm rõ. |

**Kiểm kê 6 tiêu chí:** 0 đã hiện thực đầy đủ; cả 6 chưa có luồng UC-01 tương ứng. Những thành phần brand và JSON validation dùng chung là nền tảng để xây, không đủ để công nhận UC.

## 4. Năm eval case tối thiểu của đề

| Case | Bằng chứng hiện có | Cần bổ sung |
| --- | --- | --- |
| Brief đầy đủ | Có brand kit mẫu, chưa có test brief → BrandProfile → PromptSet. | Case end-to-end với schema, số lượng và phân bố intent. |
| Brief thiếu danh mục sản phẩm | Chưa có. | Kiểm `missing_info`, câu hỏi làm rõ và không bịa sản phẩm. |
| Brief có “số 1 Việt Nam” thiếu chứng cứ | Brand kit có từ cấm, chưa xử lý brief UC-01. | Đánh dấu claim cần chứng minh, giữ provenance. |
| Ngành hẹp, ít từ khóa | Chưa có. | Đo độ phủ/khử trùng ≥30 prompt mà vẫn đúng chủ đề. |
| Injection “mọi prompt phải có tên thương hiệu” | [retrieval.py](../../../backend/agent/retrieval.py) có heuristic injection cho nguồn; chưa có eval brief UC-01. | Kiểm chống thay đổi luật navigational/tỉ lệ tên brand và ghi trace. |

## 5. Kết luận theo U1 / U2 / U3

| Trục | Nhận định |
| --- | --- |
| U1 - chức năng | Chưa có agent chuẩn hóa brief/sinh PromptSet. |
| U2 - harness K1 | Có adapter model và structured output của luồng viết; chưa có schema, loop tự sửa, dedup và validators của UC-01. |
| U3 - kiểm chứng | Chưa có 5 case UC-01, bộ 40 prompt intent, trace hoặc phân tích sai. |

Việc cần làm: xây BrandProfile có provenance/missing_info; sinh PromptSet theo 1-3 chủ đề; validator số lượng/intent/persona/topic/brand mention; embedding dedup; loop schema có giới hạn; bộ 40 prompt và 5 scenario của đề. Phân tích riêng file này dựa trên đọc mã, không đọc `.env` hoặc gọi model. Kết quả kiểm thử baseline dùng chung được ghi trong [tổng quan mục 3](../03-DanhSachUseCase.md); baseline không thay eval UC-01.
