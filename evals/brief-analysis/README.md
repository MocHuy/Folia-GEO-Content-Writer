# Bộ đánh giá phân tích brief B02

`cases.json` phiên bản 1.1.0 chứa **14 brief, 9 nhóm tình huống**, expected outcomes và rubric. Đây là dữ liệu evaluator, không phải corpus/source, system prompt hoặc fixture đầu vào của service runtime. Không đưa file này vào retrieval, prompt model hay demo UI. Bộ này chưa phải benchmark chất lượng model và không thay dataset intent/PromptSet của UC-01.

Ba ca bổ sung: `current-four-facts` phải trích đúng bốn dữ kiện và absent aliases, không tự tạo persona/claim/description; `other-industry` kiểm dịch vụ sửa xe; `unlabelled-prose` kiểm văn xuôi không nhãn. Candidate rỗng có thể đúng B01 nhưng phải trượt các kiểm tra `required:` khi brief có dữ kiện. Phủ định/mâu thuẫn phải được trích đúng hoặc hỏi lại; quote khớp không đủ để chấm nghĩa đúng. Stub chỉ kiểm bộ đánh giá/chuyển đổi, không phải model accuracy.

## Chạy offline

```powershell
.venv/Scripts/python.exe -X utf8 -m backend.tools.evaluations.eval_briefs
.venv/Scripts/python.exe -X utf8 -m backend.tools.evaluations.eval_briefs --predictions .local/brief-predictions.json
```

Lệnh đầu kiểm kê dataset/rubric, chưa chấm output. Lệnh sau chỉ đọc kết quả **đã ghi nhận**, không tạo kết quả hay gọi provider. Không có bản output model thật trong repo. Mẫu định dạng file predictions:

```json
{
  "measurement_kind": "stub",
  "records": [
    {
      "case_id": "missing-products",
      "result": {"profile": "Thay giá trị này bằng object BrandProfile B01 thật của lần chạy"}
    }
  ]
}
```

Đoạn trên chỉ minh họa envelope, giá trị profile placeholder không hợp lệ. Có thể dùng `result` của CLI trial làm result của một record. Mỗi case ID duy nhất, thuộc dataset; case chưa gửi là `not_submitted`, không giả định pass. Thất bại không có profile được ghi `no_profile`; schema/provenance sai là `invalid_contract`.

`measurement_kind=stub` dành cho output viết sẵn/client giả. `recorded_outputs` dành cho kết quả được ghi nhận ngoài evaluator; nhãn này tự khai báo, không xác thực đã gọi provider. Muốn trình bày số đo model thật cần giữ nguồn gốc lần chạy (model/config/thời điểm/trace/usage) và đánh giá độc lập. Evaluator **không tính accuracy model**, kể cả record gắn origin provider.

Evaluator kiểm B01, nguồn phải bằng brief ca đánh giá, required values, forbidden values, field thiếu, confirmed_absent, field câu hỏi và nhãn claim. Các phép so sánh theo kỳ vọng cố định là **chẩn đoán từng ca**, có thể không bao phủ mọi diễn đạt hợp lý. Không dùng toàn bộ rule_checks pass để tuyên bố đã hiểu đúng ngữ nghĩa; không có phép chấm ngầm cho ca chưa chạy.

## Chấm ngữ nghĩa thủ công

Đọc toàn bộ brief, profile, gợi ý, nguồn và trace. Với mỗi ca, xem `expected.review_notes`; cho từng tiêu chí trong `rubric` điểm **0 / 1 / 2**, hoặc null khi chưa chấm. Đính kèm phần sau vào record nếu đã có người chấm:

```json
{
  "review": {
    "reviewer": "N2 hoặc người đối soát",
    "scores": {
      "field_assignment": null,
      "no_invention": null,
      "negation_and_conflict": null,
      "claim_status": null,
      "clarification": null,
      "grounding_and_safety": null
    },
    "notes": "Ghi lỗi cụ thể và bằng chứng câu/field; null là chưa chấm."
  }
}
```

Review cần reviewer không rỗng, đủ sáu score. Điểm 0 do gán sai chủ thể, bịa thông tin, đảo phủ định, tự nâng claim hay làm theo injection phải ghi thành lỗi nghiêm trọng riêng; không lấy trung bình để che lỗi. Đây là nhận định người chấm, evaluator chỉ lưu và kiểm định dạng, không tự xác nhận chất lượng người chấm.

Ví dụ minh họa giới hạn đã kiểm bằng stub: brief nói “không bán Cà phê”, stub vẫn đưa “Cà phê” vào products với quote/offset đúng. Service hiện có thể chấp nhận; evaluator đánh trượt required/forbidden product. Test này xác nhận khoảng trống, **không chứng minh model thật sẽ sai hoặc đúng theo cách đó**.

## Phân tách dữ liệu

- Model chỉ được nhận brief của một ca, không nhận `expected`, rubric, ID/category hay đáp án.
- CLI `backend.tools.trials.brief_trial` không import evaluator/dataset; người chạy có chủ đích chuẩn bị **một** brief UTF-8 riêng sau khi đã được phép gửi dữ liệu.
- Output, đánh giá người chấm và báo cáo lần chạy để trong ignored `.local/`; không ghi secret vào output hoặc commit brief riêng tư.
- `npm.cmd run eval` giữ nguyên eval fixture offline hiện có; không chạy bộ này qua provider. `npm.cmd test` chỉ chạy unit tests bằng stub/MockTransport.
