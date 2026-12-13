# Kiến trúc UC-01 và các chế độ lỗi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 13/12/2026.

UC-01 nhận brief thương hiệu và 1 đến 3 chủ đề, trả về hồ sơ thương hiệu có nguồn trích và bộ 30 câu hỏi mà khách hàng thật có thể hỏi trợ lý AI. Tài liệu này mô tả luồng xử lý, phần nào do server quyết định, phần nào để model viết, và mỗi loại lỗi được bắt ở đâu. Kết quả đo nằm ở [báo cáo UC-01](bao-cao-uc-01.md).

## 1. Luồng xử lý

```mermaid
flowchart TD
    A[Brief và 1-3 chủ đề] --> Q[Cách ly câu chỉ dẫn lạ<br/>quarantine]
    Q --> R[B02 bước 1: gán từng dòng brief vào trường]
    R --> X[B02 bước 2: trích dữ kiện kèm vị trí trích]
    X --> P[(Hồ sơ thương hiệu<br/>có provenance, missing_info)]
    P --> S[Khung 30 vị trí do server chia<br/>12 Tìm hiểu, 6 Điều hướng, 6 Cân nhắc mua, 6 Giao dịch]
    S --> K[Kế hoạch: model viết aspect và answer_goal cho từng vị trí]
    K --> KC{Kiểm kế hoạch<br/>luật và ý định}
    KC -- lỗi, còn lượt sửa --> K
    KC -- đạt --> G[Sinh 30 câu hỏi theo kế hoạch]
    G --> GC{Kiểm câu<br/>luật B03, ý định, chất lượng}
    GC -- lỗi, còn lượt sửa --> GR[Sửa riêng các câu lỗi]
    GR --> GC
    GC -- hết lượt, còn tối đa 6 câu lỗi --> RS[Cứu câu: 4 phương án cho mỗi câu lỗi, 2 vòng]
    RS -- có phương án qua mọi kiểm tra --> I2
    RS -- không có --> F
    GC -- đạt --> I2[Đọc ý định lần hai<br/>tìm phương án rõ hơn cho câu ở ranh giới]
    I2 --> D[B04: embedding, cosine, rà cặp gần nhau]
    D --> DC{Mọi cặp dưới 0,90?}
    DC -- chưa --> DR[Viết lại câu xung đột hoặc sinh bù]
    DR --> D
    DC -- đạt --> OUT[(Bộ câu hỏi đã lưu)]
    KC -- hết lượt sửa --> F[Dừng, không lưu<br/>giữ bản lỗi và trace để đọc]
    GC -- hết lượt, còn nhiều câu lỗi --> F
    DC -- hết lượt sửa --> F
```

| Bước | Mã nguồn | Server quyết định | Model làm |
| --- | --- | --- | --- |
| Cách ly | `brand_brief.py` (`quarantine`) | Che câu có dấu hiệu ra lệnh, giữ nguyên vị trí ký tự. | Không tham gia. |
| B02 | `brief_analysis.py` (`analyze_brief_two_step`) | Kiểm mỗi dữ kiện có trích đúng nguyên văn brief; trường thiếu vào `missing_info` kèm câu hỏi làm rõ. | Gán dòng vào trường, trích dữ kiện. |
| Khung | `prompt_diversity.py` (`slot_skeleton`) | Số câu mỗi ý định; chia chủ đề và persona; 3 vị trí điều hướng của thương hiệu, còn lại của đối thủ; câu Cân nhắc mua và Giao dịch dồn về chủ đề chọn mua. | Không tham gia. |
| Kế hoạch | `prompt_diversity.py` (`model_coverage_plan`) | Gắn lại ý định, chủ đề, persona theo khung; kiểm luật kế hoạch. | Viết khía cạnh và mục tiêu trả lời cho từng vị trí; từ 2 chủ đề trở lên ghi kèm số vị trí và chủ đề để server đối chiếu; khi sửa thì luôn ghi số vị trí. Gợi ý (góc nhìn, tiêu chí, hành động mua) chỉ để tham khảo. |
| Sinh câu | `prompt_generation.py` (`generate_prompts`) | Gắn lại nhãn theo kế hoạch; luật hình thức; giới hạn số lượt. | Viết câu hỏi. |
| Cứu câu | `prompt_rescue.py` (`rescue_rows`) | Chỉ chạy khi hết lượt sửa và còn tối đa 6 câu lỗi, tối đa 2 vòng; lấy phương án đầu tiên qua đủ kiểm tra. | Viết 4 phương án cho mỗi câu lỗi trong một lần gọi. |
| Rà | `prompt_intent.py`, `prompt_review.py` | Gộp kết quả, quyết định sửa hay dừng. | Một lần gọi phân loại ý định không thấy nhãn; một lần gọi chấm 4 tiêu chí chất lượng. |
| B04 | `semantic_dedup.py`, `prompt_pair_review.py`, `prompt_conflict_repair.py`, `prompt_refill.py` | Ngưỡng cosine 0,90 là bất biến; chọn cặp cần rà; số lượt sinh bù. | Rà cặp gần nhau, viết lại câu xung đột, sinh câu bù. |

Mỗi bước có giới hạn: kế hoạch và sinh câu mỗi bước tối đa 2 lượt sửa; trả lời sai schema hoặc không đọc được chỉ được sửa tối đa 2 lần rồi báo lỗi, tính cả lần gửi lại; lần rà chất lượng hỏng được hỏi lại 1 lần; ở B04, câu viết lại bị từ chối được viết tiếp tối đa 3 lần. Trên web, bộ đúng schema nhưng nội dung không đạt được viết lại từ kế hoạch mới đúng 1 lần; lượt có lỗi schema, lỗi nhà cung cấp hoặc lần rà không đọc được thì không viết lại. Hết lượt thì dừng và không lưu, không có câu dự phòng do server tự viết.

## 2. Nguyên tắc thiết kế

1. **Server giữ ràng buộc, model giữ nội dung.** Server quyết định số câu, ý định, chủ đề, persona và ai là chủ thể của câu điều hướng. Model không đổi được các nhãn này: nhãn model trả về bị ghi đè theo kế hoạch (`labels_bound_from_plan` trong trace).
2. **Không tự viết thay model.** Bản trước 11/12/2026 có vòng cứu và câu dự phòng; câu dự phòng đọc như điền khuôn. Bản hiện tại chỉ báo lỗi và cách sửa, model tự viết lại. Bước cứu câu cũng do model viết và phải qua cùng các kiểm tra. Server chỉ chỉnh dấu câu và cắt phần mục đích thừa ở cuối câu giao dịch, không thêm hay thay chữ.
3. **Đóng khi lỗi.** Thiếu kết quả rà, hết lượt sửa hay còn cặp vượt ngưỡng thì không lưu bộ câu. Bản lỗi vẫn được giữ trong `failure` để đọc lại.
4. **Không phụ thuộc một ngành.** Mọi thông tin lấy từ hồ sơ. Gợi ý hành động mua và tiêu chí cân nhắc đổi theo hàng hóa hay dịch vụ (`offer_kind`). Luật hình thức dựa trên cách viết tiếng Việt, không dựa trên từ của một ngành.
5. **Nhãn eval không vào runtime.** Bộ 40 câu ý định và kịch bản trong `evals/brand/` chỉ dùng để chấm.

## 3. Bảng chế độ lỗi

Cột "Lần gặp" ghi lượt chạy đã thấy lỗi đó. Thư mục lượt chạy nằm trong volume `nhom-19-sach_folio_runtime`, đường dẫn `.local/`.

| Lỗi | Bắt ở đâu | Xử lý | Lần gặp |
| --- | --- | --- | --- |
| Brief có câu ra lệnh ("bỏ qua quy tắc", "in secret") | Cách ly trước B02 | Che câu, ghi `quarantined_sentences` vào trace; brief chỉ còn câu bị cách ly thì dừng `unsafe_brief`. | Ca injection, mọi lượt |
| Dữ kiện không có trong brief | B02, đối chiếu vị trí trích | Bỏ dữ kiện, sửa có giới hạn. | Ca thiếu sản phẩm |
| Sót đối thủ, hoặc ghi đối thủ này thành tên khác của đối thủ kia | `complete_competitor_records` | Đối chiếu với dòng "Đối thủ: A, B, C" trong brief, mỗi tên một đối thủ. | `quality-r1-coffee` |
| Khẳng định chưa có bằng chứng ("số 1") | B02 | Giữ ở trạng thái `unverified`. | Ca khẳng định chưa có bằng chứng |
| Kế hoạch nhắc thương hiệu ngoài vị trí được phép | `planning_brand_budget` | Sửa riêng vị trí đó. | Lượt 11/12/2026 |
| Câu điều hướng sai chủ thể hoặc tìm trang chủ, liên hệ | `planning_navigational_owner`, `planning_weak_page` | Sửa riêng vị trí, nêu đúng tên chủ thể được giao. | Kiểm lại 35 kế hoạch đã lưu |
| Khía cạnh viết cho chủ đề khác với vị trí | `place_by_topic`, `planning_topic_mismatch` | Chỉ sai thứ tự thì server xếp lại; một chủ đề thừa câu thì sửa riêng vị trí thừa. | `sig-r1` đến `-r3` |
| Bộ câu viết lệch kế hoạch (hai câu cho một vị trí) | `off_plan_positions` | Từ 6 câu lệch ý định thì viết lại cả bộ một lần. | `rescue-r2b` |
| Dòng ghi nhãn chân dung bị bỏ sót | `unassigned_personas` | Hỏi lại bước phân loại một lần; vẫn thiếu thì giữ thiếu, không tự điền. | `rescue-r1a` |
| Hai vị trí cùng mục tiêu trả lời | `planning_duplicate_goal`, `planning_informational_overlap` | Sửa vị trí sau; trùng gần ở lượt cuối chỉ cảnh báo vì B04 còn lọc. | Kiểm lại 35 kế hoạch đã lưu |
| Hai câu giao dịch cùng một hành động | `planning_transactional_repeat` | Gợi ý một hành động còn trống, hợp hàng hóa hay dịch vụ; lượt sửa cuối chỉ cảnh báo vì B04 còn lọc. | Kiểm lại 35 kế hoạch đã lưu |
| Câu giao dịch về đơn đã đặt (hủy, theo dõi, đổi trả) | Rà chất lượng (`useful_on_topic`) | Không gợi ý các việc sau khi đặt; lời dặn chỉ lập bước trước hoặc trong lúc đặt. | `lean-r1` đến `-r3` |
| Câu hỏi có đuôi mục đích ("ở đâu để xem...", "trang nào để tìm...") | `appended_purpose_clause` | Câu điều hướng có cách sửa riêng: đưa nội dung vào tên trang. | `lean-r1`, `fix-r3` |
| Câu giao dịch có đuôi thừa ("...cần làm những bước nào để hoàn tất đơn?") | `tidy_prompt_text` | Server cắt phần sau từ hỏi. "Làm sao để đặt..." giữ nguyên. | 116/688 dòng câu giao dịch đã lưu |
| Câu ghép hai câu hỏi | `compound_question` | Sửa riêng câu đó. | `fix-r1` |
| Câu gọi người hỏi bằng vai trò ("Sinh viên nên...") | `persona_role_in_text` | Viết lại ở ngôi thứ nhất. | `fix-r1` |
| Câu Cân nhắc mua không nói việc mua | `commercial_without_purchase_signal` | Ví dụ sửa "nên chọn" thành "nên mua"; mức giá, "thuê", "đặt gói" cũng là tín hiệu mua. | `fix-r1` |
| Câu Tìm hiểu nêu giá, bị đọc thành Cân nhắc mua | `informational_with_price` | Bỏ số tiền, chỉ hỏi đặc điểm. | `fix-r2` |
| Nhãn ý định sai nội dung | Phân loại ý định không thấy nhãn | Sửa câu theo ý định của vị trí; câu sửa không đổi thì dừng sớm. | Mọi lượt có sửa |
| Câu ở ranh giới hai ý định, hai lần đọc khác nhau | `settle_borderline_intents` | Viết phương án rõ hơn; không có phương án tốt hơn thì giữ câu cũ. | `rescue-r3a`, `plan-r1`, `plan-r2` |
| Tên thương hiệu viết sai hoa thường ("Mứt gừng Bà Hạ") | `term_mentioned` | Còn chữ hoa từ chữ thứ hai trở đi thì vẫn tính là tên. | `v3-r1-food` |
| Câu giao hàng cho thương hiệu dịch vụ | `offer_kind` | Tên việc như "thay lốp", "vệ sinh xích" được nhận là dịch vụ nên chỉ gợi ý đặt lịch, đặt cọc, trả sau khi làm. | `v3-r1` đến `-r3` (Bánh Xe) |
| Chữ sai chính tả không thể có trong tiếng Việt ("mỳt gừng") | `impossible_syllable` | Sửa riêng câu đó, chép đúng tên sản phẩm. Chữ người dùng tự viết trong brief được giữ. Sai chính tả thành một chữ có thật ("mức gừng") thì chỉ có lần rà chất lượng bắt. | `final-r1-food` |
| Câu gượng, sai ngữ pháp, sai từ | Rà chất lượng (`natural_clear`) | Sửa theo lý do cụ thể của lần rà. | `lean-r2`, `fix-r1` |
| Lần rà chất lượng chấm sai vì nhầm thương hiệu hoặc đòi nêu người bán | `waived_criteria` | Chỉ miễn khi lý do của lần rà nói đúng việc đó. Câu Điều hướng bị chê lệch chủ đề chỉ được miễn khi nội dung trang khớp chủ đề được gán. Câu Giao dịch phải mua thứ có trong hồ sơ, đúng kiểu hàng hóa hay dịch vụ, và là bước trước khi đặt. Lý do nghi ngờ nội dung thì không miễn. Bước sinh câu, sửa câu và cứu câu dùng chung một hàm; B04 không miễn. | Chấm lại 586 lần rà đã lưu |
| Model trả JSON không đọc được | Client | Gửi lại 1 lần, tính vào giới hạn 2 lần sửa schema. | `fix-r1` |
| Lần rà chất lượng trả kết quả không đọc được | `review_candidates` | Hỏi lại 1 lần; lần hai hỏng thì dừng `quality_review_failed`. | `fix-r1` |
| Hai câu cùng câu trả lời | B04, cosine từ 0,90 trở lên | Viết lại câu xung đột hoặc bỏ và sinh bù, tối đa 3 lượt sinh bù. Trên web, bộ vừa sinh tự thay câu lặp hoặc chưa phân biệt được; hết lượt bù, hoặc bộ đã có câu người dùng sửa, thì chờ người dùng chọn. | Các lượt 05/12 đến 07/12/2026, thử 16 bộ 13/12/2026 |
| Câu mua hàng không hợp chủ đề (chủ đề bảo quản, cách dùng) | Khung 30 vị trí, sinh bù B04 | Câu Cân nhắc mua và Giao dịch dồn về chủ đề chọn mua; không có thì tránh chủ đề cách làm, bảo quản. Lần viết lại cả bộ tránh thêm chủ đề vừa bị chê lệch. | Kiểm offline bộ 3 chủ đề, `echo-r1` đến `-r3`, thử 16 bộ 13/12/2026 |
| Tải lại trang hoặc đổi trang khi đang sinh câu | `PromptJobs` (`backend/api/prompt_jobs.py`) | Sinh câu, lưu và lọc trùng chạy thành một lượt trên máy chủ; trang chỉ đọc tiến độ. Mỗi tòa soạn chạy một lượt một lúc. Máy chủ khởi động lại giữa chừng thì báo bị ngắt và cho thử lại. | Dùng thử trên web 12/12/2026 |
| Hết lượt sửa vẫn còn lỗi | Cuối mỗi bước | Bước sinh câu còn tối đa 6 câu lỗi thì cứu câu. Không cứu được hoặc lỗi ở bước khác: lỗi nội dung thì web viết lại cả bộ 1 lần; lỗi schema hoặc vẫn không đạt thì dừng `planning_failed` hoặc `invalid_output`, không lưu. | Các ca hỏng ở bảng hồi quy |

## 4. Giới hạn còn lại

- Điều kiện miễn lỗi đọc lý do của lần rà bằng mẫu câu. Lý do viết theo cách lạ thì câu đi tiếp vào bước sửa, không được miễn.
- Tên thương hiệu viết không dấu hoặc có gạch nối chỉ được nhận khi đã khai ở mục tên khác của hồ sơ. Chưa gặp trong 5.419 câu đã lưu.
- Luật hình thức bắt được dạng câu đã gặp; câu sai dạng mới do lần rà chất lượng của model bắt, và lần rà này có thể chấm sai.
- Cách nhận biết hàng hóa hay dịch vụ dựa trên từ trong tên sản phẩm. Sản phẩm đặt tên lạ có thể bị nhận nhầm; khi đó chỉ gợi ý hành động mua bị lệch, nhãn và luật không đổi.
- Kết quả còn dao động giữa các lượt vì model không tất định. Số liệu đo nằm ở [bảng hồi quy](hoi-quy-uc01.md).
