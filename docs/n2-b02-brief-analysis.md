# B02 — Phân tích brief và xử lý thông tin thiếu

## Trạng thái bàn giao

Có service hai bước, validator nguồn, component mẫu, CLI opt-in và kiểm thử offline. **Chưa có lần chạy toàn luồng model thật đạt trên brief mẫu đã thử. Không đánh dấu B02/UC-01 hoàn thành.** Chưa nối HTTP API, lưu SQLite hoặc ghép màn hình chính N1.

## Luồng hiện hành

Entry point: `backend.brief_analysis.analyze_brief_two_step(brief, client, max_repairs=...)`.

1. Kiểm brief Unicode, không trắng, tối đa 12.000 code point; giữ nguyên nguồn và offset. Cách ly chỉ dẫn nghi vấn bằng heuristic có giới hạn.
2. Routing chọn `field/state/segment_id` từ các dòng nguồn do Python đánh ID. Validation ở đây kiểm cấu trúc, ID, trùng và mâu thuẫn trạng thái; **không chứng nhận đúng ý nghĩa**.
3. Extraction nhận assignments và nguồn đã chọn. Schema thu hẹp field/segment theo nhóm; mã kiểm lại tuple chính xác, từ chối record ngoài phân loại và assignment chưa được trích.
4. Python dựng attributes, provenance, confirmed_absent, missing_info và câu hỏi từ cùng records. Tìm quote nguyên văn, tính offset; nguồn thiếu/mơ hồ hoặc vùng cách ly bị từ chối. Không fuzzy matching, tự ép kiểu hoặc chọn một phía mâu thuẫn.
5. Validate BrandProfile B01 rồi trả hồ sơ ứng viên; không tự lưu. Claim luôn unverified, gợi ý tách riêng và chưa xác nhận.

`backend.brand_brief.analyze_brief` là implementation extraction một bước được entry point trên tái sử dụng. Không import công cụ probe, dữ liệu đáp án eval hoặc tự tạo client mạng.

## Schema nội bộ extraction

Cả sáu mảng bắt buộc, không có dữ kiện thì rỗng:

| Nhóm | Dữ liệu |
| --- | --- |
| scalar_records | field thuộc name/tagline/description/audience/voice; value string |
| string_list_records | field thuộc aliases/products/forbidden/website_domains/claims; value array string |
| persona_records | value object name/need |
| competitor_records | value object name/aliases |
| absent_records | field và nguồn xác nhận; không có value |
| suggestions | field/text, tách khỏi hồ sơ |

Mỗi record dữ kiện có source_id, segment_id và quote. Python cấp ID, index/path và offset. Không suy audience thành persona, sản phẩm thành description, nguồn không đề cập thành confirmed_absent. Văn bản khớp không bảo đảm gán đúng ngữ nghĩa.

## Ngân sách và client

Client được inject theo interface hiện có `client.json`. CLI dùng UPSTAGE_API_KEY, UPSTAGE_MODEL và UPSTAGE_BASE_URL từ môi trường tiến trình; không tự load .env. Không đưa key vào frontend.

Repair dùng **chung cho hai bước**, từ 0 đến 2. Tổng JSON calls tối đa = 2 + max_repairs; HTTP attempts tối đa = 3 × tổng JSON calls theo adapter hiện tại. Routing allowance 1.200 output token/call, extraction 7.000; đây là giới hạn yêu cầu, không phải usage hay dự báo tiền. Không reroute ngầm khi extraction lỗi.

Lỗi có code/path, expected_type khi có và giải thích cố định; không replay raw candidate. Lỗi còn tồn tại không trả một phần hồ sơ như kết quả thành công.

## Chạy và kiểm tra

Mặc định không gọi provider:

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.brief_trial
```

Chỉ khi đã chủ động cho phép gửi dữ liệu và chấp nhận chi phí:

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.brief_trial --enable-provider --brief-file .local/brief-b02.txt --max-repairs 0 --debug-invalid-output
```

CLI in JSON; lưu kết quả trong ignored .local/ nếu cần. Debug mặc định tắt. Khi bật, .local/brief-output-debug/ giữ candidate và metadata extraction theo run_id/attempt. Metadata giữ routing của chính lần chạy và schema đã dùng; không khẳng định phân loại đúng nghĩa. Candidate có dữ liệu nghiệp vụ: kiểm tra/che trước khi chia sẻ. Không commit debug hoặc secret.

Demo giao diện:

```powershell
npm.cmd run dev:fe
```

Mở `/brief-analysis.html`, chọn brief mẫu. **Fixture, không gọi AI**, chỉ hỗ trợ đầu vào mẫu; không thay kết quả provider bị lỗi bằng fixture. Người dùng đã thử trạng thái đầu, rỗng, nạp mẫu, mở nguồn và sửa mẫu nhận lỗi; đây là kiểm tra thủ công, không phải browser test tự động.

## Kiểm chứng và giới hạn

- Test nguồn/chuyển đổi/repair/client dùng stub hoặc MockTransport, không đọc .env/gọi provider.
- Bộ [đánh giá brief](../evals/brief-analysis/README.md) tách khỏi runtime; kiểm độ đầy đủ và rubric ngữ nghĩa riêng. Candidate rỗng có thể đúng B01 nhưng trượt độ đầy đủ.
- Chạy `npm.cmd test`, `npm.cmd run build`, `npm.cmd run eval`. Eval hiện có là fixture offline, không phải chất lượng model.
- Thử thật gần nhất vẫn thất bại: routing tự thêm các absent không được nguồn hỗ trợ; extraction sai binding/lặp. Backend từ chối; chưa có bằng chứng đủ để tuyên bố chất lượng trích xuất đạt.
- Nhận diện phủ định/absence còn bảo thủ; routing có thể sai hoặc bỏ sót. Không dùng số test xanh làm accuracy.

## Điểm tích hợp

N1 inject callback vào `src/features/brand-brief/BriefAnalysisPanel.tsx`; không gọi PUT /api/brand cũ như thể nhận BrandProfile mới. N5 chốt route/auth/error mapping, ID/version repository và transaction khi lưu; chỉ lưu sau validation/xác nhận theo quy trình nhóm. Không đổi contract B01.

Mã chính: brand_brief.py, brief_analysis.py, brief_trial.py, brand_brief_demo.py. Recorder dùng chung: provider_http_debug.py/provider_output_debug.py, lớp B02 brief_output_debug.py. Test adapter thuần tách khỏi test tích hợp workflow. Công cụ probe thử nghiệm đã đưa ra ngoài bản bàn giao; bằng chứng thực nghiệm cũ giữ riêng, không thay bằng kết quả stub.
