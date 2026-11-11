# B03 — Sinh và kiểm tra tập prompt

## Trạng thái bàn giao

Có service, validator quy tắc, component/demo và CLI opt-in. **Chưa có lần chạy provider thật tạo PromptSet đạt được xác nhận.** Chưa đạt toàn bộ UC-01; chưa có semantic dedup B04, API hoặc lưu repository.

## Service và đầu vào

`backend.prompt_generation.generate_prompts(brand, topics, client, max_repairs=2)` nhận BrandProfile B01 hợp lệ và 1–3 chủ đề riêng biệt. Name/personas phải đủ theo readiness hiện tại; thiếu trả câu hỏi làm rõ, không tự tạo persona. Snapshot brand và topics được sao chép trước khi xử lý.

Client inject dùng `client.json`. Model chỉ sinh candidate; Python cấp PromptSet ID/version và kiểm metadata, schema, reference và quy tắc. Không persistence, tool executor hoặc fallback fixture.

## Các quy tắc xác định bằng mã

- N ít nhất 30; tối đa 120 là giới hạn vận hành cục bộ, không phải giới hạn trên của đề tài.
- Đủ informational/navigational/commercial/transactional; mỗi intent có `100 × count >= 15 × N`.
- Số prompt nhắc brand có `100 × mentions <= 10 × N`; chỉ navigational được nhắc brand.
- Tự nhận diện name/alias trong text bằng NFKC/casefold/khoảng trắng và biên từ; không tin cờ mentions_brand của model.
- ID không trùng, topic/persona thuộc đầu vào và reference đúng ID/version.
- Phát hiện text trùng sau chuẩn hóa; **không phải loại trùng ngữ nghĩa**.

N=30 cần ít nhất 5 câu mỗi intent, tối đa 3 câu nhắc brand. Tỷ lệ dùng tổng thực tế, không làm tròn trước quyết định.

Report `passed` chỉ xác nhận luật bằng mã. Luôn tách `semantic_quality=not_evaluated`, `semantic_dedup=not_run`. Nhãn intent do model khai có thể sai; cần đánh giá độc lập tính tự nhiên, hữu ích, persona/topic và độ bao phủ.

## Repair và dữ liệu không tin cậy

Một lượt đầu + tối đa hai lượt sửa = tối đa ba `client.json` calls. Retry transport riêng không phải vòng sửa ngữ nghĩa. Các lỗi không sửa được trong budget trả report, không trả tập sai như hợp lệ. Repair nhận code/path an toàn, không raw output. Input và output có kiểm chỉ dẫn nghi vấn bằng heuristic; không bảo đảm phát hiện mọi injection.

## Provider và tương thích schema

Adapter dùng bản sao schema cho request. `uniqueItems` bị Upstage từ chối trong lần thử thật; riêng `pattern=\S` liên quan đến output một ký tự trong đối chứng A/B/C/D đã quan sát. Hai ràng buộc này được bỏ khỏi bản sao gửi đi, **giữ nguyên kiểm tra bằng schema gốc phía backend**. Không kết luận mọi regex/provider/model đều lỗi.

CLI đọc UPSTAGE_API_KEY, UPSTAGE_MODEL và UPSTAGE_BASE_URL từ môi trường tiến trình, không tự load .env. Read timeout mặc định 120 giây, có thể chọn riêng cho trial; không tự tăng toàn ứng dụng. Output allowance mỗi JSON call 12.000 token, không phải usage thực tế.

## Cách chạy

Mặc định không gọi mạng:

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.prompt_trial
```

Chỉ khi đã cho phép gọi dịch vụ và chấp nhận chi phí:

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.prompt_trial --enable-provider --brand-file .local/my-brand.json --topic "Bảo quản trà tại nhà" --max-repairs 0 --read-timeout 300
```

Đây là chạy mới, không tiếp tục kết quả cũ. Dùng `--help` để xem cờ debug HTTP/output. Debug mặc định tắt, lưu riêng trong ignored .local/, không API/UI. File có thể còn dữ liệu nghiệp vụ; che trước chia sẻ. Không commit key hoặc output riêng tư.

## Component và demo

`src/features/prompt-generation/PromptGenerationPanel.tsx` nhận brand, callback generate và mode fixture/provider; không fetch hoặc lưu trực tiếp. Có form chủ đề, pending/error, bảng/filter intent/topic và report vi phạm. N1/N5 cần chốt API/auth/error mapping trước tích hợp; không đưa key vào browser.

```powershell
npm.cmd run dev:fe
```

Mở `/prompt-generation.html`. Fixture offline có 30 câu: 12 informational, 6 navigational, 6 commercial, 6 transactional; 3 câu nhắc brand. Không phải model output hoặc gold labels độc lập. Input khác mẫu báo chưa nối API. Tài liệu `data/runtime/prompt-navigation-demo.md` là đích điều hướng hư cấu cho mẫu, không phải nguồn web, evidence hay kết quả retrieval.

## Kiểm chứng và giới hạn

Tests dùng stub/MockTransport kiểm biên tỷ lệ N=30/31/40, mention/alias, references, duplicate, repair và lỗi provider. Regression output hỏng giữ để không biến dữ liệu sai thành kết quả đạt. Tests không đọc .env/gọi mạng.

Chạy `npm.cmd test`, `npm.cmd run build`, `npm.cmd run eval`; eval repo là fixture offline. Các lần thử provider đã gặp output ký tự, keywords trùng/JSON hỏng; chưa xác nhận tập provider đạt sau toàn bộ bản sửa. Không báo accuracy hoặc hoàn thành UC-01 từ test pass.

N2/B04 còn embedding dedup và kiểm lại coverage sau lọc. Cần bộ intent gán nhãn độc lập theo yêu cầu môn; không dùng nhãn fixture làm bằng chứng accuracy. N5 quản lý immutable references/version khi lưu. B03 chưa cấp quyền đo chính thức hoặc publish.

Mã chính: prompt_generation.py, prompt_generation_demo.py, prompt_trial.py; helper dùng chung trial_support.py, provider_http_debug.py, provider_output_debug.py. Schema B01, API/auth/Store và app navigation không được thay trong phạm vi này.
