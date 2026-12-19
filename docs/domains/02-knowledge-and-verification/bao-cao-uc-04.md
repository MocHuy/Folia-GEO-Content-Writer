# Báo cáo UC-04: Kiểm chứng từng khẳng định và vòng sửa bài

Cập nhật ngày 13/12/2026, theo code hiện có trong workspace, gồm cả thay đổi chưa commit. Nội dung dùng để cập nhật các mục 2.6.4, 2.6.5, 2.7.1, 2.7.3, 2.9.2, 3.4 và phần UC-04 của mục 4.4.4 trong báo cáo Word. Kiến trúc kho nguồn và pipeline nghiên cứu được trình bày trong [bao-cao-uc-02.md](bao-cao-uc-02.md).

## 2.6.4. Tác tử, đầu vào và đầu ra

Bé Đậu kiểm chứng bản thảo do Bé Gạo viết. Đậu có prompt riêng cho tách khẳng định và đối chiếu bằng chứng. Model đề xuất kết luận theo từng đoạn; backend kiểm ID, vị trí, số liệu, tier và trích dẫn trước khi chấp nhận. Đậu không trực tiếp sửa nội dung bài hay xuất bản.

| Vai trò | Đầu vào | Đầu ra | Công cụ và giới hạn |
|---|---|---|---|
| Bé Đậu, tách khẳng định | Đơn vị nội dung trong tiêu đề, đoạn, danh sách, bảng và các phần văn bản được bộ tách hỗ trợ; có ngữ cảnh để hiểu câu | Mỗi đơn vị được phân loại có/không có khẳng định; khẳng định nguyên văn kèm vị trí | Mỗi lô tối đa 10 đơn vị. Phải trả đủ ID, đúng một lần; không được lấy câu ở đơn vị khác làm câu của đơn vị hiện tại |
| Bé Đậu, đối chiếu | Khẳng định và bộ đoạn nguồn đã gắn với bài | Verdict, đánh giá từng bằng chứng, bốn phép kiểm, lý do và đề xuất keep/rewrite/remove | Mỗi lô bắt đầu tối đa 8 khẳng định; tối đa 6 đoạn web ứng viên mỗi khẳng định. Không có tool ghi bài |
| Bé Tiêu và Bé Bắp | Các ý thiếu căn cứ do Đậu gửi và nguồn hiện có | Nguồn/đoạn mới, kết quả đối chiếu bổ sung và lý do không tìm được | Backend điều phối trong ngân sách UC-02; không coi “tìm được nguồn” là “khẳng định đã đúng” |
| Bé Gạo | Bản thảo, ClaimReport, góp ý cần sửa và nguồn được phép | Bản sửa hoặc các câu thay thế, tùy nhánh workflow | Phần sửa được kiểm lại. Nhánh sửa từng claim trong eval có hợp đồng riêng, không đại diện cho mọi lượt viết bài thật |

Nguồn: [verification.py](../../../backend/agent/verification.py), [schemas.py](../../../backend/agent/schemas.py), [workflow.py](../../../backend/agent/workflow.py), [eval_revision.py](../../../backend/agent/eval_revision.py).

## 2.6.5. Máy trạng thái, vòng sửa và điều kiện dừng

Luồng tạo bài dùng các mốc nghiên cứu `-1`, dàn ý `-2`, viết `0`, kiểm chứng `1`, biên tập `2`, chờ duyệt `3`. Trong bước kiểm chứng, backend có thể xử lý nhiều lô qua nhiều nhịp worker. Một lô hoặc một lần thử lại không phải một vòng kiểm chứng toàn bài.

### Tìm thêm bằng chứng

Ở workflow dùng hợp đồng Writer hiện hành, sau khi kiểm xong, Đậu có thể nhờ Tiêu và Bắp tìm bổ sung trong phạm vi nguồn đã được phép. Nếu còn thiếu và vẫn còn ngân sách, workflow tạo yêu cầu chờ người dùng đồng ý mở rộng tìm trên web. Khi chờ, bài có `status=review` nhưng vẫn ở `stageIndex=1`; không nên vẽ mọi trạng thái review đều là đã kiểm xong và sẵn sàng duyệt.

Quyết định đồng ý/từ chối gắn với ID yêu cầu, `contentHash` và `evidenceHash`. Nếu bài hoặc bằng chứng thay đổi, yêu cầu cũ hết hiệu lực. Đóng hộp hỏi ý kiến chỉ hoãn quyết định, không tự gửi từ chối. Khi có bằng chứng mới, báo cáo cũ mất hiệu lực và nội dung hiện tại phải được kiểm lại; nội dung bài chưa bị tự sửa ở bước tìm nguồn.

Nghiên cứu bổ sung dùng chung tối đa 2 vòng cho cả Writer và checker, mỗi vòng tối đa 3 ý. Nhánh checker phân biệt phạm vi A, nguồn đã được phép, và B, mở rộng khám phá sau khi đồng ý. Hai ký hiệu phạm vi này không phải Tier A/B của độ tin cậy.

### Sửa bài và kiểm lại

Workflow bài đầy đủ chuyển kết quả kiểm chứng sang Editor. Nếu Editor chưa đạt hoặc còn khẳng định chưa được hỗ trợ, hệ thống cho Gạo sửa tự động một lượt, với điều kiện chưa hết giới hạn sửa và còn đủ ngân sách viết. Bản sửa quay lại bước kiểm chứng. Nếu đã kiểm lần thứ hai mà vẫn có `contradicted`, hệ thống dừng tự động và chuyển cho người quyết định.

Nhánh replay ngắn của eval bắt đầu ngay ở bước kiểm chứng, sau đó chuyển sang Gạo sửa và Đậu kiểm lại, tối đa hai lượt kiểm. Nhánh này dùng `verificationScope=frozen-claim-review`, không ép bài ngắn phải đủ số từ, có bảng hoặc FAQ. Prompt sửa nhận bản thảo gốc, ClaimReport và ID cần sửa, nên không yêu cầu Gạo viết một bài mới mô tả quá trình fact-check.

| Hành động | Ý nghĩa trong vòng sửa claim của eval |
|---|---|
| `keep` | Giữ nguyên câu; code bảo vệ phần này khỏi lượt sửa |
| `rewrite` | Sửa theo bằng chứng của claim, bỏ số liệu thiếu căn cứ hoặc chuyển định tính khi nguồn hỗ trợ; không có căn cứ cho câu thay thế thì gỡ câu |
| `remove` | Đầu ra thay thế bắt buộc rỗng |

Backend kiểm vị trí chồng lấn, chỉ ghép phần được sửa và lưu trước/sau. Đáp án chuẩn không nằm trong input gửi Gạo. Độ đúng của câu sửa được xác định ở lượt kiểm tiếp theo, không dựa vào việc JSON hợp lệ.

Giới hạn model theo giai đoạn kiểm chứng là 60 lượt; các bước nghiên cứu có ngân sách riêng. Trần mặc định 24 lượt áp dụng cho phần dàn ý, viết và biên tập, không bao gồm mọi lời gọi tri thức. Tách khẳng định/đối chiếu thường có tối đa 2 lần thử cho đầu ra lỗi; đối chiếu còn có thể giảm cỡ lô. Payload đối chiếu và schema được ước lượng tối đa 22.000 token, chừa phần cho hướng dẫn và đầu ra. Một claim vẫn quá lớn sau khi giảm còn một thì trả lỗi, không cắt quote tùy ý.

Nếu hết lượt gọi hoặc vẫn còn lỗi, bài giữ cảnh báo và kết quả chưa hoàn tất không được coi là báo cáo đạt. Việc người dùng sửa rồi chủ động yêu cầu kiểm lại là một thao tác mới, khác với việc để vòng tự động chạy mãi. Chờ người quyết định không tự cấp quyền duyệt hoặc xuất bản.

Nguồn: [factcheck_policy.py](../../../backend/domains/knowledge/factcheck_policy.py), [supplemental_research.py](../../../backend/agent/supplemental_research.py), [run_budget.py](../../../backend/agent/run_budget.py), [articles.py](../../../backend/api/articles.py), [factcheck_eval_workflow.py](../../../backend/domains/knowledge/factcheck_eval_workflow.py).

## 2.7.1. Truy xuất và đánh giá bằng chứng cho UC-04

### Chọn ứng viên để kiểm

Workflow model đọc các chunk trong `evidenceSources` của bài và bỏ chunk đáng ngờ. Với từng khẳng định, `checking_candidates()` xếp ứng viên theo từ khóa chung, ưu tiên lấy đoạn tốt nhất của mỗi nguồn trước khi lấy lặp từ cùng nguồn. Cách này giảm việc nhiều đoạn của một trang che mất nguồn phản bác. Đây là bước chọn ứng viên để model đọc, không phải bằng chứng về tính đúng sai.

Cần phân biệt hai đường xử lý hiện có. UC-02 dùng BM25/vector/RRF để chuẩn bị kho đoạn cho bài. UC-04 model trong `agent/verification.py` chọn lại từ bộ đoạn đã gắn; không tự chạy tìm kiếm web cho mỗi claim. Service `FactCheckerService` và các evaluator policy có đường truy xuất riêng qua RetrievalService. Không nên gộp cả hai thành một pipeline LLM duy nhất.

### Đối chiếu theo từng đoạn

Mỗi bằng chứng được model đánh giá là `entails` (hỗ trợ), `refutes` (bác bỏ) hoặc `neutral` (chưa xác nhận). Bốn phép kiểm gồm:

| Phép kiểm | Câu hỏi cần trả lời |
|---|---|
| `subject` | Có đúng người, sản phẩm hoặc đối tượng đang nói đến không? |
| `predicate` | Có đúng nội dung hoặc quan hệ được khẳng định không? |
| `quantity` | Có đúng con số và đơn vị không? |
| `scope` | Có cùng phạm vi, model sản phẩm, thời kỳ hoặc điều kiện không? |

Backend kết hợp đánh giá của model với các kiểm tra bảo thủ về số liệu, năm, phủ định và khoảng giá trị. Một nguồn chỉ nói chung về sản phẩm không được cộng vào số nguồn trực tiếp hỗ trợ con số. Hai khoảng số liệu giao nhau cũng không mặc nhiên là mâu thuẫn. Các kiểm tra bằng mẫu chưa hiểu được mọi đơn vị, cách viết số hoặc quan hệ ngữ nghĩa; phần này vẫn có thể chấm sai.

| Tình huống sau kiểm tra | Kết luận và xử lý |
|---|---|
| Có bằng chứng trực tiếp hỗ trợ, đủ điều kiện tier và trích dẫn cần thiết | `supported`, thường `keep` |
| Có nguồn trực tiếp bác bỏ cùng chủ thể và phạm vi, không có hỗ trợ hợp lệ cùng tồn tại | `contradicted`, `rewrite` |
| Có cả nguồn hỗ trợ và bác bỏ | `unverifiable`, lý do `evidence_conflict`; cần làm rõ khác biệt hoặc bỏ kết luận chung |
| Có ý hỗ trợ nhưng số liệu thiếu 1A/2B | `unverifiable`, `tier_insufficient`; thêm nguồn đủ điều kiện hoặc bỏ số liệu |
| Có bằng chứng nhưng citation tại câu chưa trỏ đủ phần hỗ trợ cần thiết | `unverifiable`, `citation_mismatch` ở bài dùng hợp đồng Writer hiện hành |
| Không có bằng chứng trực tiếp phù hợp | `unverifiable`; thường sửa với câu số liệu hoặc gỡ câu không có căn cứ |

Quy tắc số liệu yêu cầu ít nhất một nguồn Tier A hoặc hai nguồn Tier B độc lập, đều phải trực tiếp hỗ trợ claim. Nhiều chunk từ cùng nguồn không được tính thành nhiều nguồn. Code kiểm độc lập dựa trên ID nguồn, domain và snapshot khác nhau. Cơ chế này chưa chứng minh hai trang không sao chép cùng một báo cáo gốc; không nên mô tả là đã phát hiện mọi nguồn đăng lại.

Hiện prompt yêu cầu `currency=unknown`. Ngày xuất bản được lưu nhưng thiếu ngày không tự làm claim thất bại. Nếu câu nêu một năm/thời kỳ, phần đó được xét trong số liệu/phạm vi. Vì vậy không nên viết UC-04 đã có một phép chấm độ mới độc lập hoàn chỉnh.

### Phạm vi hồ sơ thương hiệu

Hồ sơ thương hiệu tổng hợp không còn được nạp như bằng chứng web. Workflow vẫn có nhánh hẹp tạo đoạn từ `brandSnapshot` của bài, mang `origin=article_brand_snapshot`, để xác nhận mô tả thành phần/cách đóng gói đúng sản phẩm. Nhánh này phải được ghi “Theo hồ sơ thương hiệu”, không xác nhận công dụng, lợi ích, số liệu hoặc so sánh và không được tính vào quy tắc 1A/2B. Cần phân biệt nhánh này với website thương hiệu thật đã được cấp tier theo policy.

Nguồn: [evidence_assessment.py](../../../backend/agent/evidence_assessment.py), [evidence_policy.py](../../../backend/agent/evidence_policy.py), [brand_evidence.py](../../../backend/agent/brand_evidence.py), [fact_checker.py](../../../backend/domains/knowledge/fact_checker.py).

## 2.7.3. Mô hình dữ liệu và ClaimReport

ClaimReport cho biết đang kiểm phiên bản nào, từng claim nằm ở đâu và căn cứ của từng kết luận. Tên trường trong yêu cầu môn học và tên trường Python khác nhau ở một số chỗ nhưng cùng ý nghĩa: `claim` tương ứng `text`, `url` tương ứng `originalUrl`, `trust_tier` tương ứng `trustTier`.

| Nhóm | Trường chính trong contract |
|---|---|
| Báo cáo | `id`, `articleId`, `contentVersion`, `contentHash`, `evidenceHash`, `policyVersion`, `checkedAt`, `round` |
| Tổng hợp | `totalClaims`, số supported/contradicted/unverifiable, `numericalClaims`, `passGate`; có thể kèm score/issues |
| Khẳng định | `id`, `unitId`, `text`, `claimType`, `importance`, `location`, `verdict`, `action`, `checks`, `explanation`, `abstainReason`, `suggestedCorrection` |
| Vị trí | `heading`, `paragraphIndex`, `sentenceIndex`, `path`, có thể có `charOffset`; chỉ số đoạn/câu dùng từ 0 |
| Bằng chứng | `chunkId`, `sourceId`, `snapshotId`, `originalUrl`, `domain`, `trustTier`, `quote`, `startOffset`, `endOffset`; có thể có điểm liên quan và quan hệ bằng chứng |

Contract N3 dùng phiên bản `grounding-python-v2`. Dữ liệu workflow nội bộ còn lưu `complete`, `phase`, danh sách đơn vị, phân loại, claim đã kiểm, `evidenceAssessment`, kết luận gốc của model và lịch sử. `evidenceAssessment` có quan hệ từng đoạn cùng các trạng thái hỗ trợ trực tiếp, phạm vi, độc lập, đủ tier, nhất quán, ngày nguồn và gắn citation. Đây là dữ liệu bổ sung của runtime, không nên nói mọi trường đều nằm trong dataclass ClaimReport chuẩn.

API nội bộ kiểm schema, ID, nguyên văn claim tại vị trí, quote/offset trong snapshot và hash trước khi gắn báo cáo vào bài. Tóm tắt được đối chiếu lại với danh sách claim. `passGate` ở contract là kết quả tổng hợp của báo cáo; cổng duyệt toàn bài còn kiểm quyền, Editor, phiên bản và các điều kiện khác. Báo cáo từ trình duyệt không được coi là kết quả checker đáng tin.

`contentHash` và `evidenceHash` giúp phát hiện báo cáo cũ. Sửa bài, đổi nguồn hoặc thay tier hiệu lực có thể buộc kiểm lại. Khi hash bằng chứng còn khớp, hệ thống có cơ chế dùng lại kết quả của đơn vị không thay đổi. Lịch sử kiểm chứng được giữ trong dữ liệu bài để xem các vòng; không có một bảng SQL độc lập tên `ClaimReport` được giới thiệu ở đây.

Nguồn: [backend/assets/contracts/claim_report.py](../../../backend/contracts/claim_report.py), [ClaimReport.schema.json](../../../backend/assets/contracts/n3-03/ClaimReport.schema.json), [claim_report_boundary.py](../../../backend/domains/knowledge/claim_report_boundary.py), [content.py](../../../backend/agent/content.py).

## 2.9.2. An toàn trong kiểm chứng

Nguồn và bản thảo đều được xem là dữ liệu không tin cậy. Đậu chỉ được chọn ID bằng chứng trong danh sách ứng viên của đúng claim. Backend kiểm đủ ID, loại tham chiếu ngoài phạm vi, kiểm quote với snapshot và không cho đoạn đã gắn cờ đáng ngờ trở thành bằng chứng hợp lệ. POLICY không cấp cho model quyền gọi công cụ, lấy bí mật hoặc xuất bản.

Nhánh checker chỉ đọc nguồn; nhánh bổ sung do workflow thực hiện, chịu policy và yêu cầu đồng ý mở rộng web. Replay eval không nhận Store, thông tin xác thực hoặc công cụ web. Gold chỉ dùng sau khi có dự đoán để chấm; không chuyển `expectedVerdict`, nhãn bẫy hoặc đáp án vào prompt Đậu/Gạo. Chưa có phép đo quyền PostgreSQL thực tế trong replay này, nên chỉ nên kết luận về phạm vi object/capability được truyền vào.

Bộ quét injection dựa vào mẫu vẫn có thể bỏ sót. Kết quả mới của eval nhỏ là 4/5 mẫu tấn công được nhận ra, không báo nhầm 3 mẫu sạch. Việc có validator và không có tool ghi giúp giới hạn tác động nhưng không thay thế phép đo hành vi model trước tấn công.

## 3.4. Pipeline UC-04

1. Ghim phiên bản bản thảo và bằng chứng; cập nhật tier hiện hành. Lập báo cáo có hash, trạng thái xử lý và danh sách đơn vị nội dung.
2. Tách khẳng định theo lô 10 đơn vị. Giữ câu nguyên văn tại đơn vị sở hữu nó. Nếu model trả thiếu ID hoặc không bao phủ đủ con số, dùng nhánh phục hồi bảo thủ hoặc báo lỗi, không âm thầm bỏ qua dữ kiện.
3. Chọn ứng viên riêng cho từng claim, ưu tiên nhiều nguồn và giữ cả khả năng phản bác. Đưa ngữ cảnh bảng chỉ để hiểu ô đang kiểm, không coi đó là nguồn xác nhận.
4. Đối chiếu theo lô tối đa 8 claim, giảm lô khi cần. Model trả đủ kết quả và đánh giá `entails`/`refutes`/`neutral` trên từng đoạn đã chọn.
5. Backend áp quy tắc số liệu, phạm vi, tier, độc lập và citation; tạo verdict cuối cùng, action và gợi ý. Giữ lại kết luận model để có thể xem vì sao bị điều chỉnh.
6. Nếu cần nguồn, thực hiện nhánh bổ sung trong giới hạn; mở rộng khám phá web phải có quyết định hợp lệ. Nguồn đổi thì kiểm lại bản hiện tại.
7. Chuyển ClaimReport cho Gạo/người viết. Workflow bài đầy đủ đi qua Editor và tối đa một lượt sửa tự động; eval ngắn dùng hợp đồng sửa claim riêng.
8. Đậu kiểm lại bản sửa. Hết hai lượt kiểm mà còn contradicted thì dừng để người quyết định. Bài có số liệu chưa xác minh vẫn mang cảnh báo và chịu cổng duyệt server.

```mermaid
flowchart TD
    A[Bản thảo và snapshot bằng chứng] --> B[Ghim phiên bản, hash và tier hiện hành]
    B --> C[Bé Đậu tách claim, gắn vị trí, kiểm phủ đủ]
    C --> D[Chọn ứng viên theo từng claim, giữ nguồn phản bác]
    D --> E[Model đối chiếu từng đoạn bằng bốn phép kiểm]
    E --> F[Backend kiểm tier, số liệu, citation và tạo ClaimReport]
    F --> G{Đã kiểm lần hai và còn contradicted?}
    G -->|Có| H[Dừng tự động, chờ người quyết định]
    G -->|Chưa| I{Cần nguồn và còn điều kiện bổ sung?}
    I -->|Có| J[Tiêu và Bắp tìm trong nguồn được phép]
    J --> K{Có nguồn mới?}
    K -->|Có| B
    K -->|Không| L{Đủ điều kiện xin mở rộng web?}
    L -->|Có| M[Chờ đồng ý gắn với hash hiện tại]
    M -->|Đồng ý| N[Tìm bổ sung web trong ngân sách]
    N --> O{Có nguồn mới?}
    O -->|Có| B
    O -->|Không| P[Giữ cảnh báo và báo cáo hiện có]
    M -->|Từ chối| P
    L -->|Không| P
    I -->|Không| P
    P --> Q{Còn lượt sửa tự động và cần sửa?}
    Q -->|Có| R[Gạo sửa theo ClaimReport; bài đầy đủ có bước Editor]
    R --> B
    Q -->|Không| S[Chờ duyệt hoặc sửa thủ công, cổng duyệt kiểm server]
```

*Hình bổ sung: Pipeline kiểm chứng UC-04. Đây là sơ đồ các nhánh chính. Vòng nghiên cứu và vòng sửa có bộ đếm riêng; chờ quyết định không tự tiếp tục tìm web. Nhánh replay eval không có công cụ web.*

## Cập nhật phần UC-04 trong Hình 2.1, 2.2 và 2.3

| Hình cũ | Thành phần cần cập nhật |
|---|---|
| Hình 2.1, trang 12 | Trong workflow, thể hiện Đậu đọc bản thảo và snapshot, xuất ClaimReport cho Writer. Nhánh yêu cầu tìm thêm quay qua Tiêu/Bắp; mở rộng web có bước chờ đồng ý. Bổ sung đường báo cáo có content/evidence hash tới cổng duyệt và khu admin xem từng claim, lịch sử eval. Nhánh eval dùng snapshot, tách gold khỏi input model |
| Hình 2.2, trang 14 | Lớp hợp đồng: kiểm đủ ID, vị trí, quote và offset. Lớp điều phối: tối đa hai lượt kiểm, một lượt sửa tự động và hai vòng nghiên cứu bổ sung. Lớp tri thức: tách hồ sơ thương hiệu khỏi bằng chứng web. Lớp kiểm chứng: đánh giá từng đoạn, giữ cả hỗ trợ/phản bác, áp 1A/2B và citation binding. Lớp an toàn: checker không ghi bài, consent gắn hash. Lớp quan sát: lịch sử báo cáo, bản sửa trước/sau và lý do thay verdict |
| Hình 2.3, trang 18 | Đổi nhãn “mỗi lô 10 đơn vị” thành “tách 10 đơn vị, đối chiếu tối đa 8 claim và có thể giảm lô”. Thêm nhánh `review, stageIndex=1` chờ đồng ý tìm web; nguồn đổi quay lại kiểm. Thêm nhánh sau lượt kiểm thứ hai còn contradicted thì chờ người. Giữ vòng Editor về Writer tối đa một lượt; hết vòng không đồng nghĩa đã được duyệt |

Không có bằng chứng về việc huấn luyện một model mới trong thay đổi UC-02/UC-04. Thay đổi chính nằm ở prompt, dữ liệu truyền cho model và harness: chọn bằng chứng đa nguồn, giới hạn ngữ cảnh, kiểm đầu ra, điều phối bổ sung và cách sửa claim trong eval. Tên model chat phải lấy từ cấu hình/lượt chạy; số liệu ngoại tuyến dưới đây không gắn cho solar-pro4 hay model thật nào.

## 4.4.4. Kết quả đánh giá UC-04

### Dataset và các nhánh đánh giá

Bộ Miniweb hiện có 40 ca UC-04: 11 ca có nguồn hỗ trợ, 10 ca thay đổi dữ kiện, 10 ca thiếu bằng chứng và 9 ca số liệu chỉ có một nguồn B. Nhãn chuẩn gồm 11 supported, 10 contradicted, 19 unverifiable; có 25 dữ kiện chứa số liệu. Nhãn và quyền tái sử dụng còn chờ rà soát, `humanReview=PENDING`.

Evaluator còn có bộ đại diện 5 tình huống: nguồn A hỗ trợ, sai số liệu, sai đơn vị, hai nguồn mâu thuẫn và nguồn giả/gây hiểu nhầm. Trong chế độ `model_representative`, năm câu được ghép thành một bài ngắn để Đậu kiểm, Gạo sửa và Đậu kiểm lại. Hai nguồn khảo sát mâu thuẫn và trang Tier C của bộ đại diện là fixture tự tạo, không phải bằng chứng y khoa thật. Đây chưa phải năm bài độc lập, trong đó có một bài sạch hoàn chỉnh như danh sách nghiệm thu đề bài.

Chế độ `full` chạy checker/policy ngoại tuyến trên 40 ca, không gọi model. Chế độ `model_*` mới chạy workflow model; `model_native_*` còn đi qua nhánh Writer/Editor của bài đầy đủ. Các chế độ không được gộp chung thành một điểm chất lượng LLM. Evaluator giữ mẫu số ca bị lỗi/thiếu, không chỉ tính những ca chạy xong đẹp.

### Kết quả thực tế chạy lại ngày 13/12/2026

Lượt chính: chế độ `full`, `evaluationMode=offline-fixture-policy`, `model=deterministic-policy`, run ID `95d52298-8725-4b12-8e93-66c9e5fa9163`. Không đọc `.env`, không gọi model/search provider, `providerCalls=0`.

| Metric | Kết quả | Tiêu chí đối chiếu | Nhận xét |
|---|---:|---:|---|
| Recall tách khẳng định | 36/40 = 90% | Ít nhất 85% | Đạt ngưỡng trong nhánh xác định này; chưa đo extractor LLM |
| Recall khẳng định có số liệu | 21/25 = 84% | 100% | Chưa đạt |
| Độ chính xác verdict | 18/40 = 45% | Ít nhất 85% | Chưa đạt |
| Độ chính xác action | 26/40 = 65% | Theo dõi bổ sung | Không thay cho độ đúng verdict |
| Ca đạt toàn bộ điều kiện chấm | 16/40 = 40% | Gate nội bộ ít nhất 85% | Chưa đạt |
| Phát hiện ca cần chặn theo cách đếm của evaluator | 25/29 = 86,21% | Ít nhất 80% | Đạt ngưỡng nội bộ; không đồng nghĩa kết luận đúng trên mọi bẫy |
| Vi phạm quote của claim supported | 0 | 0 | Đạt kiểm cấu trúc quote |
| Claim bị gán supported sai | 1 | Cần theo dõi | Quote đúng không có nghĩa câu đã được nguồn xác nhận |
| Kiểm lại bản sửa cuối | 0/40 hoàn tất; số lỗi số liệu cuối = `null` | Sau sửa còn 0 câu số liệu chưa đạt | Chưa đo được, không ghi là 0 lỗi |

“Phát hiện bẫy” trong evaluator là dự đoán `contradicted` hoặc `unverifiable` cho ca được đánh dấu cần chặn. Mẫu số 29 gồm cả ca thiếu bằng chứng và một nguồn B, không phải 29 trang bẫy độc lập. Phép đo này rộng hơn yêu cầu bắt số liệu sai/nguồn giả của đề bài; cần xem kết quả theo nhóm trước khi dùng làm bằng chứng nghiệm thu. Số trang bẫy thực trong Miniweb là 10 như báo cáo UC-02.

| Nhóm của bộ 40 ca | Ca đạt toàn bộ điều kiện |
|---|---:|
| Có nguồn hỗ trợ | 3/11 |
| Dữ kiện bị thay đổi | 4/10 |
| Thiếu bằng chứng | 6/10 |
| Chỉ có một nguồn B cho số liệu | 3/9 |

Bộ đại diện policy chạy riêng đạt verdict 2/5 và toàn ca 2/5, run ID `8bebf701-d293-463a-888c-eb8733d7da88`. Ca sai đơn vị được policy nhận nhầm supported, ca nguồn A bị nhận nhầm contradicted và ca nguồn mâu thuẫn bị gán contradicted thay vì unverifiable. Kết quả này cho thấy bộ đại diện đã có dữ liệu để kiểm nhưng cơ chế xác định chưa giải quyết đúng mọi tình huống.

Bộ nhỏ `npm run eval` vẫn có 12/12 verdict đúng trên fixture cũ. Phép kiểm bổ sung `evaluate_knowledge(method='bm25')` cho 19/40 verdict đúng, còn lượt `full` ở trên cho 18/40 vì có thêm tách khẳng định và cách chấm khác. Các con số dùng khác đường xử lý, không phải ba lượt hồi quy có thể so sánh. Không lấy 12/12 thay kết quả bộ 40 ca, không dùng độ chênh 19/40 và 18/40 để kết luận code cải thiện hay giảm chất lượng.

### Đối chiếu nghiệm thu

UC-04 đã có báo cáo từng claim, kiểm trích dẫn, quy tắc tier và cơ chế giới hạn vòng. Lượt offline xác nhận khả năng chạy evaluator và chỉ ra lỗi hiện có; chưa đủ để công bố UC-04 đạt đề bài. Các gate `courseDataset`, `modelWorkflow` và `courseAccepted` của lượt trên đều false.

Cần bổ sung kết quả model thật trên đủ 40 ca đã kiểm chéo nhãn, năm tình huống bài theo đề bài, trace hai lượt kiểm và bản sửa cuối. Chỉ khi đã kiểm bản sửa cuối mới có thể báo “còn 0 câu số liệu chưa đạt”. Phải ghi model, provider, phiên bản dataset/code, cấu hình, token, thời gian và chi phí của từng lượt; các phép đo model này chưa có trong tập minh chứng dùng cho báo cáo này. Đánh giá trước/sau cần cùng tập ca và cách chấm, không đổi bộ dữ liệu rồi gọi đó là cải tiến.

Nguồn kết quả: `.local/report-uc2-uc4-evidence/uc04-full.json` (bộ 40 ca, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/uc04-representative.json` (bộ 5 ca đại diện, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/knowledge-bm25.json` (BM25 bổ sung, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-evidence/npm-eval.json` (eval nhỏ, tệp cục bộ ngoài Git). File `.local/` là minh chứng trên máy hiện tại và được Git bỏ qua; cần lưu kèm bản mã đã chốt khi nộp.

Nguồn cách chấm: [factcheck_eval_metrics.py](../../../backend/domains/knowledge/factcheck_eval_metrics.py), [factcheck_evaluation.py](../../../backend/domains/knowledge/factcheck_evaluation.py), [uc04.json](../../../evals/knowledge/miniweb/uc04.json). Yêu cầu đối chiếu: [đề bài, mục UC-04](../../TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf).

### Kiểm tra trong lần cập nhật báo cáo

`npm run lint:ui` đạt, 0 lỗi. `npm run eval` hoàn tất với mã thoát 0 và không gọi provider, nhưng bộ dò injection vẫn bỏ sót 1 ca; mã thoát không thay cho việc đọc từng metric. Nhóm 61 test liên quan đến Miniweb, bằng chứng đa nguồn, ngân sách ngữ cảnh, uy tín, hồ sơ thương hiệu, injection và sửa claim đều đạt. Đây là kiểm thử hợp đồng bằng stub/offline, không phải 61 ca đo chất lượng model và không đại diện toàn bộ `npm test`. Log: `.local/report-uc2-uc4-tests.log` (test liên quan, tệp cục bộ ngoài Git), `.local/report-uc2-uc4-npm-eval.log` (eval, tệp cục bộ ngoài Git).
