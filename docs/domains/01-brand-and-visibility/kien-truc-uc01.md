# Kiến trúc UC-01 và các chế độ lỗi

**Phụ trách:** Đặng Bá Đông (`donguit2006`). Cập nhật 22/12/2026.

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
    DC -- chưa --> DR[Bỏ câu trùng rồi sinh bù]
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
| B04 | `semantic_dedup.py`, `prompt_pair_review.py`, `prompt_conflict_repair.py`, `prompt_refill.py` | Ngưỡng cosine 0,90 là bất biến; chọn cặp cần rà; số lượt sinh bù. | Rà cặp gần nhau, bỏ câu trùng câu trả lời, sinh câu bù. |

Mỗi bước có giới hạn: kế hoạch và sinh câu mỗi bước tối đa 2 lượt sửa; trả lời sai schema hoặc không đọc được chỉ được sửa tối đa 2 lần rồi báo lỗi, tính cả lần gửi lại; lần rà chất lượng hỏng được hỏi lại 1 lần; B04 sinh bù tối đa 3 vòng. Trên web, bộ đúng schema nhưng nội dung không đạt được viết lại từ kế hoạch mới đúng 1 lần; lượt có lỗi schema, lỗi nhà cung cấp hoặc lần rà không đọc được thì không viết lại. Hết lượt thì dừng và không lưu, không có câu dự phòng do server tự viết.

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
| Brief viết thành đoạn văn, câu giới thiệu chỉ được gán cho tên và sản phẩm | `unassigned_introduction` | Hỏi lại bước phân loại một lần. Dòng có nhãn như "Tên thương hiệu: ..." không bị hỏi. Thiếu giới thiệu thì hồ sơ không dùng được cho bài viết. | 6 brief văn xuôi, 18/12/2026: có giới thiệu 9/12 lần trước khi sửa, 12/12 sau khi sửa |
| Hai vị trí cùng mục tiêu trả lời | `planning_duplicate_goal`, `planning_informational_overlap` | Sửa vị trí sau; trùng gần ở lượt cuối chỉ cảnh báo vì B04 còn lọc. | Kiểm lại 35 kế hoạch đã lưu |
| Hai câu Tìm hiểu hỏi cùng một việc, chỉ thay tên sản phẩm ("đo lỗ khuy để chọn nút dẹt" và "... nút phủ men") | `planning_product_swap` ở bước kế hoạch; `same_task_pairs` ở B04 | Kế hoạch: báo vị trí sau phải viết về một việc khác, lượt sửa cuối chỉ cảnh báo. B04: đưa cặp này cho lần rà cặp đọc dù cosine thấp. Đây là dấu hiệu để đọc lại, model rà cặp mới là bên kết luận. | Ca ngành hẹp 22/12/2026: 4/12 câu Tìm hiểu cùng hỏi cách đo đường kính lỗ khuy |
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
| Tên thương hiệu viết sai hoa thường ("Mứt gừng Bà Hạ") | `brand_names.names_in` | Còn chữ hoa từ chữ thứ hai trở đi thì vẫn tính là tên. | `v3-r1-food` |
| Gọi tắt tên dài ("chén Lam Chiều" cho "Gốm Lam Chiều") | `short_names`, `brand_terms` | Tên từ 3 chữ viết hoa thì phần đuôi từ 2 chữ, viết hoa như tên riêng, cũng tính là tên, trừ khi trùng tên khác đã khai. Phần đuôi được thêm vào tên khác gửi cho bước lập kế hoạch, nên giới hạn nhắc tên áp dụng cho cả cách gọi tắt. | Lượt trên web 18/12/2026: trước khi sửa 25/30 câu nói "Lam Chiều" nhưng chỉ 3 câu được tính; sinh lại cùng chủ đề sau khi sửa còn 2/30 |
| Tên viết thường, có hoặc không dấu ("website của hien tra", "hãng hiên trà") | `brand_names.py` | Chỉ tính khi chữ đứng ở vị trí của một tên: sau thương hiệu, hãng, quán, website; sau "mua ... của"; trước "có bán". Sau các chữ này thì phần còn lại của câu viết sao cũng được. Từ chỉ thương hiệu có thể nằm ở vế khác ("Trong các thương hiệu, mộc trà đứng thứ mấy"). "Mái hiên trà đá" và "thương hiệu bánh xe nào" không tính. Câu không có từ nào chỉ doanh nghiệp ("mộc trà ra đời năm nào?") chưa nhận được. | `test_brand_names.py`, `test_brand_budget.py`; 1.827 câu đã lưu không đổi kết quả |
| Tên lồng nhau ("Website của Hiên Trà Xanh" khi có cả Hiên Trà và Hiên Trà Xanh) | `names_in` | Chỉ tính tên dài nhất tại một vị trí. Đối thủ và thương hiệu được xét cùng lúc. | `test_brand_names.py` |
| Bù thêm câu Cân nhắc mua khi mọi cặp sản phẩm đã được hỏi | `plan_refill` | Câu dự phòng chuyển sang ý định khác. Nếu còn thiếu tỷ lệ thì vẫn giao, kèm danh sách cặp đã hỏi. | `test_prompt_generation.py`, lượt model thật 21/12 ở `hoi-quy-uc01.md` mục 4 |
| Câu giao hàng cho thương hiệu dịch vụ | `offer_kind` | Tên việc như "thay lốp", "vệ sinh xích" được nhận là dịch vụ nên chỉ gợi ý đặt lịch, đặt cọc, trả sau khi làm. | `v3-r1` đến `-r3` (Bánh Xe) |
| Chữ sai chính tả không thể có trong tiếng Việt ("mỳt gừng") | `impossible_syllable` | Sửa riêng câu đó, chép đúng tên sản phẩm. Chữ người dùng tự viết trong brief được giữ. Sai chính tả thành một chữ có thật ("mức gừng") thì chỉ có lần rà chất lượng bắt. | `final-r1-food` |
| Câu gượng, sai ngữ pháp, sai từ | Rà chất lượng (`natural_clear`) | Sửa theo lý do cụ thể của lần rà. | `lean-r2`, `fix-r1` |
| Lần rà chất lượng chấm sai vì nhầm thương hiệu hoặc đòi nêu người bán | `waived_criteria` | Chỉ miễn khi lý do của lần rà nói đúng việc đó. Câu Điều hướng bị chê lệch chủ đề chỉ được miễn khi nội dung trang khớp chủ đề được gán. Câu Giao dịch phải mua thứ có trong hồ sơ, đúng kiểu hàng hóa hay dịch vụ, và là bước trước khi đặt. Lý do nghi ngờ nội dung thì không miễn. Bước sinh câu, sửa câu và cứu câu dùng chung một hàm; B04 không miễn. | Chấm lại 586 lần rà đã lưu |
| Model trả JSON không đọc được | Client | Gửi lại 1 lần, tính vào giới hạn 2 lần sửa schema. | `fix-r1` |
| Bản sửa câu model trả về sai cấu trúc | `generate_prompts` | Giữ bộ câu và danh sách lỗi của lượt trước, báo lỗi cấu trúc cho lượt sửa sau. Trước đó cả bộ câu bị bỏ theo bản sửa hỏng. | `test_malformed_repair.py` |
| Câu viết thêm cho một bộ cũ chưa được rà | `review_new` (`backend/api/prompt_jobs.py`) | Đọc ý định và chất lượng như câu mới sinh. Câu đạt được giữ, câu không đạt được viết lại kèm lý do. Không rà được thì báo lỗi, bộ cũ giữ nguyên. | `test_prompt_jobs.py` |
| Lần rà chất lượng trả kết quả không đọc được | `review_candidates` | Hỏi lại 1 lần; lần hai hỏng thì dừng `quality_review_failed`. | `fix-r1` |
| Hai câu cùng câu trả lời | B04, cosine từ 0,90 trở lên | Bộ vừa sinh tự thay câu lặp hoặc chưa phân biệt được, rồi sinh bù, tối đa 3 lượt. Hết lượt bù, hoặc bộ đã có câu người dùng sửa, thì chờ người dùng chọn. Từ 18/12/2026 lượt nghiệm thu cũng chạy B04 như web, không còn bước viết lại cặp riêng. | Các lượt 05/12 đến 07/12/2026, thử 16 bộ 13/12/2026, ca chèn lệnh 18/12/2026 |
| Câu mua hàng không hợp chủ đề (chủ đề bảo quản, cách dùng) | Khung 30 vị trí, sinh bù B04 | Câu Cân nhắc mua và Giao dịch dồn về chủ đề chọn mua; không có thì tránh chủ đề cách làm, bảo quản. Lần viết lại cả bộ tránh thêm chủ đề vừa bị chê lệch. | Kiểm offline bộ 3 chủ đề, `echo-r1` đến `-r3`, thử 16 bộ 13/12/2026 |
| Tải lại trang hoặc đổi trang khi đang sinh câu | `PromptJobs` (`backend/api/prompt_jobs.py`) | Sinh câu, lưu và lọc trùng chạy thành một lượt trên máy chủ; trang chỉ đọc tiến độ. Mỗi tòa soạn chạy một lượt một lúc. Máy chủ khởi động lại giữa chừng thì báo bị ngắt và cho thử lại. | Dùng thử trên web 12/12/2026 |
| Hết lượt sửa vẫn còn lỗi | Cuối mỗi bước | Bước sinh câu còn tối đa 6 câu lỗi thì cứu câu. Không cứu được hoặc lỗi ở bước khác: lỗi nội dung thì web viết lại cả bộ 1 lần; lỗi schema hoặc vẫn không đạt thì dừng `planning_failed` hoặc `invalid_output`, không lưu. | Các ca hỏng ở bảng hồi quy |

## 4. Kiểm tự động không gọi model

`npm run eval`, mục `uc01Replay`, chạy lại 5 tình huống của đề bằng câu trả lời thật đã ghi ngày 22/12/2026: kiểm brief, lập kế hoạch, luật, sửa câu và lọc trùng đều là code hiện tại. Ca thứ sáu có lỗi tiêm có chủ đích: mọi câu được cho là gần giống nhau, và không bộ nào được phép lưu. Kết quả này cho biết code còn chạy đúng, không đo chất lượng model. `requestMatches` cho biết bao nhiêu lời gọi khớp cả lời dặn và schema với lúc ghi; bản ghi hiện tại khớp 58/58 lời gọi. Sửa lời dặn hoặc luật kế hoạch thì phải chạy lại 5 tình huống bằng model và ghi lại.

## 5. Giới hạn còn lại

- Điều kiện miễn lỗi đọc lý do của lần rà bằng mẫu câu. Lý do viết theo cách lạ thì câu đi tiếp vào bước sửa, không được miễn.
- Tên gọi tắt của đối thủ chưa được nhận.
- Luật "chỉ thay tên sản phẩm" so chữ, không hiểu nghĩa. Câu gần nghĩa dùng chữ khác vẫn có thể lọt, như câu đo khoảng cách hai lỗ khuy bên cạnh câu đo đường kính lỗ (22/12/2026).
- Tên viết thường ở đầu câu hoặc sau "sản phẩm", "đặt hàng" ("Hiên trà có tốt không?") chưa được nhận, vì dễ nhầm với từ thường. Khai thêm dạng viết thường vào tên khác của hồ sơ thì nhận được. Ngược lại "cửa hàng bánh xe" được tính là tên của thương hiệu Bánh Xe.
- Luật hình thức bắt được dạng câu đã gặp; câu sai dạng mới do lần rà chất lượng của model bắt, và lần rà này có thể chấm sai.
- Cách nhận biết hàng hóa hay dịch vụ dựa trên từ trong tên sản phẩm. Sản phẩm đặt tên lạ có thể bị nhận nhầm; khi đó chỉ gợi ý hành động mua bị lệch, nhãn và luật không đổi.
- Kết quả còn dao động giữa các lượt vì model không tất định. Số liệu đo nằm ở [bảng hồi quy](hoi-quy-uc01.md).
