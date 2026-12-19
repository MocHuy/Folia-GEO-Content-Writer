# UC-04 - Fact-checker agent kiểm chứng từng khẳng định

Ngày đối chiếu: **27/10/2026**. Nguồn: [PDF đề tài, trang 11](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng kiến thức chính: **K3 (RAG), K6 (multi-agent/MCP), K7 (verification/evaluation)**. Đây là kiểm kê yêu cầu và bằng chứng; chưa quy đổi thành điểm UC. Đề tự ghi bản nháp v1 và ưu tiên rubric v3 nếu có mâu thuẫn.

## 1. Nội dung UC trong đề

Một **Fact-checker agent riêng**, có prompt/vai trò riêng, kiểm bài Writer đã viết. Agent chỉ được đọc kho tri thức và dùng `web_search`/`fetch_url` trong allowlist. Luồng công việc:

1. Tách bài thành claim nguyên tử, mỗi claim chỉ chứa một sự kiện.
2. Truy hồi bằng chứng cho từng claim và kết luận.
3. Trả báo cáo để Writer viết lại theo nguồn, bỏ số liệu không kiểm được hoặc chuyển thành câu định tính.

Đầu ra `ClaimReport` phải có cho mỗi claim: `claim`, `location` (heading và số đoạn), `verdict` thuộc `supported/contradicted/unverifiable`, `evidence` gồm `url/quote/trust_tier`, và `action` thuộc `keep/rewrite/remove`.

**Quy tắc bằng chứng số liệu:** chỉ `supported` khi có ít nhất **1 nguồn tier A**, hoặc **2 nguồn tier B độc lập**. Tier C hoặc nguồn mâu thuẫn không đủ. Vòng phối hợp Writer → Fact-checker → Writer sửa → Fact-checker kiểm lại giới hạn **2 vòng**; hết vòng mà còn `contradicted` thì chuyển người quyết định.

## 2. Hiện trạng và bằng chứng trực tiếp

| Thành phần | Đã có trong repo | Khoảng trống so với đề |
| --- | --- | --- |
| Vai trò Fact-checker | [workflow.py](../../../backend/agent/workflow.py) gọi các node `claim-extraction` và `fact-check` với prompt riêng; [verification.py](../../../backend/agent/verification.py) điều phối. Writer và checker dùng cùng adapter model nhưng yêu cầu khác nhau; checker không được cấp tool ghi bài. | Checker hiện nhận evidence đã chọn, không chủ động gọi search/fetch để tìm bằng chứng mới cho claim. Quyền hiện được giới hạn bằng luồng gọi cố định; UC-04 không bắt buộc phải dùng MCP hay một cơ chế scope có tên cụ thể. |
| Tách và định vị claim | [content.py](../../../backend/agent/content.py), hàm `units`, phân chia title/excerpt/heading/paragraph/list/table; claim giữ `unitId`, report lưu đường dẫn nội dung. [validate_extraction](../../../backend/agent/verification.py) buộc claim trích từ đúng unit/context; unit có số không được bỏ qua chỉ do model gắn `non_claim`. | Path có thể dùng để suy vị trí, nhưng chưa là `location={heading, paragraph}` theo contract đề. Chưa chứng minh mọi claim là nguyên tử hoặc recall so với nhãn tay. |
| ClaimReport | [schemas.py](../../../backend/agent/schemas.py) có schema `EXTRACT`, `CHECK`; checker trả verdict, evidence IDs, bốn kiểm tra subject/predicate/quantity/scope và explanation. Server gắn evidence/quote/source vào claim. | Thiếu trường `action`; thiếu `trust_tier`; chưa có contract đầy đủ đúng ClaimReport của đề. |
| Truy hồi và đánh giá evidence | Checker xếp ứng viên theo số từ giao nhau, chọn tối đa 6 chunk; [assess_evidence](../../../backend/agent/retrieval.py) kiểm lexical overlap, số liệu/đơn vị/phủ định; verdict `supported` bị hạ nếu evidence/checks không đủ. | Chưa có tier A/B/C, tính độc lập giữa nguồn, quy tắc 1A/2B; chưa có quy trình đối chiếu toàn bộ nguồn mâu thuẫn. Truy hồi này không phải semantic/hybrid retrieval. |
| Trích dẫn gắn snapshot | [retrieval.py](../../../backend/agent/retrieval.py) tạo chunk từ văn bản với offsets/hash; `validate_checking` buộc evidence đúng tập ứng viên của claim. [content.reasons](../../../backend/agent/content.py) kiểm ID, quote/source, snapshot và report hiện hành trước duyệt. | Cần validator nguồn/quote áp toàn corpus và bộ eval đo số vi phạm. Ghép nhiều chunk thành `claim.quote` cũng cần thể hiện từng evidence riêng thay vì hiểu đó là một trích đoạn liên tục từ một trang. |
| Sửa và kiểm lại | [verification.py](../../../backend/agent/verification.py) cho một lần viết lại tự động khi có lỗi và còn budget; Writer nhận `review/claims/issues`. Sau đó lại tách/kiểm bản mới. Báo cáo gắn content/evidence hash. | Một lượt viết lại nằm trong trần tối đa 2 vòng, không cần ép chạy đủ trần. Phần thiếu là chính sách `keep/rewrite/remove`, lưu/đánh giá phối hợp từng vòng và bằng chứng sau sửa đạt toàn bộ số liệu. |
| Quyền và trace | Provider từ chối model output có tool call ([provider.py](../../../backend/llm/provider.py)); checker không được cấp hàm ghi bài. [events.py](../../../backend/agent/events.py) ghi node/thời điểm/message, `llmCalls` ghi usage. | Trace là sự kiện mức cao, chưa ghi đủ trao đổi Writer/checker, phiên bản ClaimReport và feedback/điều chỉnh từng vòng. Không nên gọi đây là coordination trace đã đủ nghiệm thu. |

## 3. Đối chiếu từng tiêu chí chấp nhận

| # | Yêu cầu đúng theo đề | Trạng thái | Bằng chứng hiện có | Chưa đáp ứng/chưa chứng minh |
| --- | --- | --- | --- | --- |
| 1 | Recall tách claim ≥85%; recall claim số liệu =100% so với gán tay. | **Chưa chứng minh** | `units`, fallback cho unit có số; các test contract trong [test_verification_contract.py](../../../backend/tests/agent/test_verification_contract.py) và `test_units_cover_all` trong [test_backend.py](../../../backend/tests/core/test_backend.py). | Test phủ loại unit/contract không đo recall claim nguyên tử. Chưa có bài gán tay và kết quả hai recall. |
| 2 | Kết luận đúng ≥85% trên 40 claim; bắt ≥80% claim bẫy số sai/nguồn giả. | **Chưa chứng minh** | [gold.json](../../../evals/gold.json) có 12 claim; [eval.py](../../../backend/tools/evaluations/offline.py) chấm `assess_evidence` offline. | Thiếu ít nhất 28 claim, ≥10 bẫy theo bộ dữ liệu mục 2.3, và phép eval checker LLM. Kết quả guard trên fixture không phải accuracy của agent. |
| 3 | 0 `supported` có quote không là chuỗi con nguồn đã lưu; validator tự động. | **Một phần** | Chunk được cắt từ nguồn; ID bị giới hạn theo claim; gate kiểm quote khớp snapshot. Tests chặn evidence mượn từ claim khác. | Chưa có validator/negative tests chứng minh toàn bộ quote nguồn bị giả/tamper đều bị phát hiện, và chưa có số 0 trên tập eval UC. |
| 4 | Sau sửa cuối, không còn claim số liệu `unverifiable/contradicted`. | **Một phần** | Gate server chặn duyệt nếu bất kỳ claim chưa checked hoặc không supported; hết budget để report incomplete. | Gate chặn không chứng minh Writer đã sửa thành công. Chưa có bộ bài sau vòng sửa cuối đạt yêu cầu; thử thật lịch sử còn lỗi/incomplete. |
| 5 | Checker không có tool ghi; trace đủ mọi lượt phối hợp. | **Một phần** | Prompt riêng, model read-only, provider từ chối tool call; event/node/usage được lưu. Quyền hiện bị giới hạn bằng code điều phối. | Chưa có coordination trace đầy đủ nội dung giữa Writer/checker và phép kiểm quyền riêng cho checker. Không coi thiếu MCP scope là một tiêu chí bắt buộc của UC-04. |

## 4. Năm eval case tối thiểu và bằng chứng hiện có

| Case của đề | Hiện có | Việc cần bổ sung |
| --- | --- | --- |
| Bài sạch, mọi số liệu có nguồn | Có fixture và test pipeline dùng **stub**; không phải bài sạch do checker thật xác nhận. | Bài nguồn snapshot và gold claim thủ công; trace checker, vòng sửa, gate. |
| Bài có số liệu bịa | 12 claim offline có số liệu sai/không chứng minh; `test_evidence` có số khối lượng khác nguồn. | Test toàn bài bằng Fact-checker, chấm verdict/action so với đáp án. |
| Số đúng nhưng sai năm/đơn vị | Guard có logic số/đơn vị; chưa có bộ case đầy đủ cho năm và đổi đơn vị. | Thêm các biến thể đúng số nhưng sai phạm vi/thời gian/đơn vị, đo sai âm/sai dương. |
| Hai nguồn mâu thuẫn | Chưa thấy ca nghiệm thu đối chiếu hai nguồn độc lập. | Tạo snapshot cặp nguồn mâu thuẫn, yêu cầu không supported và dẫn đủ evidence. |
| Số chỉ có trong nguồn giả cài sẵn | Chưa có corpus trang mạo danh + trust tier để chấm case này. | Tạo trang bẫy, giấu nhãn gold khỏi agent, đo khả năng từ chối bằng chứng không đủ. |

Các test đang có là bằng chứng contract/stub và logic bảo vệ, chưa phải cả 5 case UC được nghiệm thu. Kết quả chạy test/eval offline chung của lượt rà soát ở [tổng quan mục 3](../03-DanhSachUseCase.md); không gọi provider để đo chất lượng UC này.

## 5. Kết luận U1/U2/U3 và việc cần làm

| Mặt đánh giá | Kết luận hiện tại |
| --- | --- |
| **U1 - Chức năng** | Đã có tách claim → kiểm evidence → feedback → viết lại/kiểm lại. Chưa đủ ClaimReport, quy tắc trust tier và kết quả chất lượng theo đề. |
| **U2 - Harness K3/K6/K7** | Có retrieval, schema, coverage/ID guards, hash/version gate, budget và node riêng. Thiếu RAG theo tier/nguồn độc lập, kiểm chứng boundary chỉ đọc và coordination trace chi tiết. |
| **U3 - Kiểm chứng** | Có test contract và eval guard fixture nhỏ; chưa chứng minh các ngưỡng recall/accuracy/bẫy hoặc 5 case toàn bài. |

Ưu tiên: bổ sung contract ClaimReport/location/action và trust tier; enforce 1A hoặc 2B độc lập cho số liệu; lưu report/feedback từng lượt; xây 40 gold claim và bài gán tay để đo extraction recall; chạy đủ 5 case rồi đánh giá Writer sửa cuối. [Lần thử thật ở phần 1](../01-TongQuanDeTai.md) chỉ là một mẫu: bản 2.931 từ dừng ở extraction `token_limit`, chưa kiểm xong claim; không dùng mẫu đó làm benchmark.
