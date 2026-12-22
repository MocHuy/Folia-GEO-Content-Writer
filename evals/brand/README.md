# Eval UC01 và UC07

Cập nhật 22/12/2026. [Báo cáo UC01](../../docs/domains/01-brand-and-visibility/bao-cao-uc-01.md) và [UC07](../../docs/domains/01-brand-and-visibility/bao-cao-uc-07.md) trình bày yêu cầu đồ án, phần đã làm và việc còn lại. Thư mục này chứa dữ liệu evaluator, không phải nguồn đưa vào agent/retriever.

## 1. Ba loại kiểm tra

| Loại | Cách chạy | Có gọi model? | Chứng minh được gì? |
| --- | --- | --- | --- |
| Offline | `npm run eval` | Không | Kiểm luật/fixture, bộ đếm mention, đọc minh chứng đã lưu và phát lại câu trả lời thật đã ghi của UC01, UC07. Không tạo predictions mới. |
| Eval bộ phân tích | Quản trị → Đánh giá UC → Mở trang chấm → **Bắt đầu chấm** | Có, khi bấm chạy | UC01 phân loại 40 câu rồi chạy 5 tình huống; UC07 phân tích 50 câu mẫu. |
| Phép đo UC07 | Tòa soạn → Thương hiệu → **Đo độ hiện diện** | Có, khi xác nhận chạy | Thu câu trả lời Trước/Sau trên nguồn đã cố định, tính 5 chỉ số và lưu trạng thái từng tác vụ. |

Chỉ mở trang, lọc, tìm kiếm, chọn câu hoặc tải lại kết quả không gọi model. Giao diện không có chấm riêng từng câu. Tìm/lọc không thay phạm vi bộ dữ liệu khi bấm chạy.

## 2. Dữ liệu và nhãn đối chiếu

| File | Vai trò và giới hạn |
| --- | --- |
| [uc-01-b03.json](uc-01-b03.json) | Một ca kiểm hợp đồng B03 dùng [fixture 30 câu Mộc Trà](../../data/runtime/prompt-generation-demo.json). Không phải phép chấm intent bằng model. |
| [uc-01-b03-ben-gom-uit.json](uc-01-b03-ben-gom-uit.json) | Bảng 30 câu do người dùng cung cấp, nhãn khai báo 10/6/7/7 và 3 câu nhắc tên. p10-p12 còn tranh luận về intent; thiếu BrandProfile/trace gốc đầy đủ. |
| [uc-01-intents.json](uc-01-intents.json) | 40 câu biên soạn, 10 câu/intent. Chỉ đo bộ phân loại intent, không thay chấm bám hồ sơ/độ tự nhiên hoặc B04. |
| [uc-07-responses.json](uc-07-responses.json) | 50 câu trả lời biên soạn với nhãn số lượt nhắc, số lượt/tập URL trích dẫn và sắc thái. URL `.example` là dữ liệu thử, không phải bằng chứng đã tải trang thật. |
| [uc-07-mentions.json](uc-07-mentions.json) | Bộ 50 câu cũ kiểm riêng mention offline. Không dùng điểm bộ này thay điểm ba nhãn của bộ mới. |
| [uc-07-mentions-extended.json](uc-07-mentions-extended.json) | 15 câu tự soạn ngày 18/12/2026 trên 4 thương hiệu: viết thường, không dấu, khác dấu, gõ sai dấu, tên viết tắt, tên rút gọn, tên trùng cụm từ thường, phủ định, sắc thái hỗn hợp. Soạn sau khi sửa bộ đếm nên không phải bộ kiểm mù. Đáp án theo cách người đọc hiểu, nên giữ cả ca code còn sai. `npm run eval` báo số ở mục `visibilityMentionsExtended`, không dùng làm điều kiện đạt: `correct` là code đếm mọi lượt, `certainOnly` chỉ đếm lượt viết hoa, `reachableByAgent` là số ca agent phân tích có thể sửa đúng mà không thêm lượt. Test chỉ báo lỗi khi có ca trượt mới ngoài x06, x07, x15. Agent phân tích chạy bằng model qua `python -m backend.tools.trials.uc07_extended_agent_trial --enable-provider --token-budget 60000`; thêm `--labelled-50` để chạy trên bộ 50 câu. |
| [uc-07-retrieval-holdout.json](uc-07-retrieval-holdout.json) | 40 câu kiểm riêng bước tìm nguồn trên mini-web, kèm đoạn cần tìm. Không trùng 30 câu đã đo, không đưa vào runtime. |
| [uc-01-replay.json](uc-01-replay.json) | Câu trả lời thật của model trong lượt chạy 5 kịch bản ngày 22/12/2026 sau khi sửa lỗi câu na ná nhau, đạt 5/5 (xem mục 4). `npm run eval` phát lại để chạy 5 tình huống UC01, thêm một lỗi tiêm có chủ đích (mọi câu gần trùng nhau, hệ thống phải dừng và không lưu), và chấm 40 câu ý định theo nhãn. Vector embedding dựng lại từ độ giống đã lưu của các cặp câu. Kết quả chấm code, không chấm model. `requestMatches` đếm lời gọi khớp hoàn toàn, khác lời dặn hệ thống, khác schema, khác model, khác nội dung và chưa đối chiếu được; bản ghi này có dấu vân tay nên mọi lời gọi đều khớp hoàn toàn khi lời dặn chưa đổi. `rewordedRequests` khác 0 nghĩa là lời dặn đã đổi so với lượt ghi: ghi lại bằng `python -m backend.tools.evaluations.eval_uc01_replay <thư mục lượt chạy> <intent.json>`. |
| [uc-07-replay.json](uc-07-replay.json) | 25 câu trả lời thật của model ghi ngày 12/12/2026. `npm run eval` phát lại để chạy 6 tình huống UC07 mà không gọi model; kết quả chấm code, không chấm model. |
| [uc-07-report-harness.json](uc-07-report-harness.json) | Số liệu 13 báo cáo thật ngày 13/12/2026, trước và sau khi agent tự đọc qua công cụ: lỗi từng bản nháp, token, thời gian, chi phí và các bước agent đã chọn. |
| [uc-07-report-rounds.json](uc-07-report-rounds.json) | Số liệu 80 báo cáo thật ngày 22/12/2026 qua 10 đợt nâng harness: lượt đọc, công cụ gọi lại, lần nén, lỗi từng bản nháp, token, thời gian. `issues_with_final_checks` chấm lại mọi bản nháp bằng cùng bộ kiểm cuối. Kèm 2 báo cáo trên lần đo thật `fc261626`. Bộ kiểm được chỉnh trên 4 tình huống này nên không phải bộ kiểm mù. |
| [acceptance-scenarios.json](acceptance-scenarios.json) | Kế hoạch 5 tình huống UC01 và 6 UC07, gồm đầu vào và expected checks. Đây không phải kết quả đã chạy. |
| [uc01-multi-topic-scenarios.json](uc01-multi-topic-scenarios.json) | 4 tình huống UC01 trên nhiều ngành (cà phê, sửa xe đạp, đồ ăn làm quà, sổ tay), mỗi bộ 2 hoặc 3 chủ đề. Chạy bằng `--suite uc01-multi`; tách khỏi kịch bản nghiệm thu và không công bố. Đây không phải kết quả đã chạy. |
| [Manifest mẫu](mini-web-manifest.example.json), [nhãn bẫy mẫu](mini-web-labels.example.json) | Khung bàn giao UC02; ví dụ rỗng không đủ điều kiện nghiệm thu. |

Hai bộ nhãn mới có `origin=ai_assisted_authored_gold_draft`, `peer_review.status=approved`: thành viên nhóm đã kiểm chéo ngày 12/12/2026. Khi thêm hoặc đổi nhãn, người kiểm chéo cần đọc input và định nghĩa nhãn trước khi xem dự đoán, tự gán nhãn, ghi ID bất đồng, thống nhất lý do rồi lưu reviewer/kết quả duyệt. Không sửa nhãn chỉ để khớp model.

Accuracy hiện là tỷ lệ **ca khớp nhãn** trên toàn bộ 40/50 ca, gồm cả ca chưa hoàn tất trong mẫu số. Mention kiểm số lượt chính xác; không gọi đây là precision/recall của từng vị trí tên. Citation kiểm cả số lượt và tập URL. Intent có confusion matrix. Ngưỡng chính là 80% intent và 90% mention; không tự đặt ngưỡng nghiệm thu mới cho citation/sentiment.

## 3. Chạy lại từ giao diện

- **UC01:** **Bắt đầu chấm** tạo campaign mới gồm 40 câu ý định và 5 tình huống. Không có nút tiếp tục campaign năm tình huống; lượt bị ngắt giữ artifact, lần bấm mới chạy một campaign khác. Hai ca thiếu sản phẩm/khẳng định chỉ kiểm hồ sơ; ba ca còn lại kiểm cả sinh và lọc câu hỏi. Mở từng ca để xem phạm vi/check/trace. “5/5 đã kiểm tra” khác “5/5 đạt”.
- **UC07:** **Bắt đầu chấm** chấm mới toàn bộ 50 câu mẫu. Nếu chấm dở, **Tiếp tục** tái sử dụng phần đã xong khi dataset, model, provider và chính sách còn phù hợp.
- Cả hai trang eval không có checkbox xác nhận và không đặt trần tổng token cho lượt chạy giao diện. Chúng vẫn dùng provider có phí; số vòng/lời gọi từng bước có giới hạn. Job đo trong tòa soạn và CLI trial có ngân sách/xác nhận riêng.
- Phần 40/50 câu được chia nhóm tối đa 10 ca, một HTTP attempt mỗi nhóm từ runner admin, dừng khi lỗi. Bộ mới có tối đa 4 nhóm intent hoặc 5 nhóm response; **không** tính đây là giới hạn lời gọi cho cả năm tình huống UC01.
- Nhãn gold, rationale và expected checks không được gửi cho model. UC01 dùng bộ phân loại B03; UC07 dùng phân tích sắc thái và bộ nhận diện runtime. Không đồng nhất bộ response này với phép đo retrieval/Trước/Sau.

Kết quả lưu trong `.local/brand-evaluation/intent.json`, `visibility.json`, `history/`. Campaign UC01 có `uc01-campaign.json` và `.local/brand-evaluation/uc01-runs/<id>/` chứa campaign, artifact, calls và ledger. Lượt mới giữ lịch sử; kết quả cũ không tự được nâng thành kết quả của chính sách mới. Đổi chính sách/dataset/model có thể khiến checkpoint không đủ điều kiện tiếp tục.

## 4. Kết quả

Kết quả mới nhất:

| Phần đo | Kết quả | Phạm vi |
| --- | --- | --- |
| 40 câu ý định, 12/12/2026 | 39/40, 8.358 token | Model `solar-pro4`, nhãn đã kiểm chéo. |
| 40 câu ý định, 18/12/2026 | 40/40, 8.263 token | Model `solar-pro4`, cùng chính sách ý định, `.local/kiem-thu-19-12/intent`. |
| 40 câu ý định, 22/12/2026 | 40/40, 8.246 token | Model `solar-pro4`, `.local/uc01-22-12/intent`. |
| 5 kịch bản UC01, 22/12/2026 | 9/10 ca qua 2 lượt, 514.128 token | Trần 150.000 token mỗi ca. Ca trượt: chèn lệnh, lượt 2; lượt rà ý định cuối đổi kết luận về 2 câu so sánh mà lúc sinh đã nhận là Tìm hiểu. `.local/uc01-22-12`. |
| 5 kịch bản UC01 sau khi sửa câu na ná nhau, 22/12/2026 | 6/6 ca, 422.082 token | Mỗi kịch bản 1 lần, riêng ngành hẹp 2 lần, nên chưa đủ để so tỉ lệ đạt với dòng trên. Câu hỏi cách đo đường kính lỗ khuy ở ca ngành hẹp: 1 câu ở cả hai lượt, bản trước là 4 câu ở lượt 1 và 1 câu ở lượt 2. Lượt 1 vẫn còn một câu gần nghĩa về đo khoảng cách hai lỗ. `.local/uc01-doi-san-pham`. |
| 5 kịch bản UC01, 12/12/2026 | 15/15 ca qua 3 lượt | Đo trước các chỗ sửa cuối ngày, xem [bảng hồi quy](../../docs/domains/01-brand-and-visibility/hoi-quy-uc01.md). |
| 4 kịch bản nhiều chủ đề, 12/12/2026 | 11/12 ca qua 3 lượt | Như trên. |
| 50 câu trả lời UC07, 12/12/2026 | 50/50 nhắc, 50/50 trích dẫn, 50/50 sắc thái, 6.051 token | Chấm gộp 10 câu một lần. Nhãn đã kiểm chéo. Ngày 06/12/2026 sắc thái đạt 49/50. |
| 50 câu trả lời UC07, 13/12/2026 | 50/50 nhắc, 50/50 trích dẫn, 46/50 sắc thái, 66.932 token | Từng câu qua agent phân tích, như lúc đo thật. |
| 6 tình huống UC07, 12/12/2026 | 6/6, 141.977 token | Mini-web, có agent phân tích. Ngày 06/12/2026 đạt 6/6 trên nguồn kiểm soát. |
| 6 tình huống UC07, 22/12/2026 | 6/6, 157.911 token | Code hiện tại, mini-web, có agent phân tích. Chạy tiếp sau khi tắt gọi đúng 12 lần cho 12 tác vụ. |
| 30 câu UC07 Trước và Sau, 22/12/2026 | 180/180 tác vụ, lượt nhắc 0,07 lên 1,14, 964.662 token | Cùng bài, câu hỏi và nguồn với lần 12/12, code hiện tại. |
| 30 câu UC07 Trước và Sau, 12/12/2026 | 180/180 tác vụ, lượt nhắc 0,19 lên 0,77 | Mini-web 86 trang, xem [báo cáo UC07](../../docs/domains/01-brand-and-visibility/bao-cao-uc-07.md). |

Bảng dưới là kết quả cũ ngày 02/12/2026, giữ để so sánh.

| Nguồn | Kết quả | Phạm vi |
| --- | --- | --- |
| `intent.json`, ghi 11:37:05 giờ Việt Nam | 40/40 intent, 4 lời gọi logic, 6.169 token | Model `solar-pro4`, nhãn chưa kiểm chéo. |
| `visibility.json`, ghi 11:20:22 giờ Việt Nam | 50/50 nhắc, 50/50 trích dẫn, 49/50 sắc thái; 5 lời gọi logic, 5.920 token | Bộ 50 response biên soạn; ca sắc thái lệch `v12`. |
| `uc01-runs/1796186149520757593/campaign.json` | 5/5 đã kiểm tra, 3/5 đạt, hạch toán 144.242 token | Hai ca lỗi: brief đầy đủ, ngành hẹp. Token của campaign đã gồm phần intent. |
| `.local/scenario-trial-20261202/summary.json` | UC01 1/5 ở đợt ban đầu; UC07 6/6 trên nguồn kiểm soát; 195.183/200.000 token dùng chung | Ledger của một đợt lịch sử, không phải tổng hoặc trần mọi campaign sau đó. |
| Mention offline trên code hiện tại | 50/50, 0 gọi provider | Số 49/50 trước đây thuộc bộ nhận diện cũ; không thay số của checkpoint response mới. |

Các số chỉ thuộc gói local đang được rà. Docker và máy khác có thể lưu lượt khác; cần đối chiếu ID/hash/model/policy thay vì chọn số cao nhất. Gói mini-web UC02 đã đủ số lượng (73 trang thật, 10 trang bẫy) và nhãn hai bộ gold đã kiểm chéo ngày 12/12/2026; `acceptance_ready` vẫn luôn là `false`. Scorer không chứng nhận nguồn gốc API hay thay giảng viên quyết định nghiệm thu.

## 5. Xuất đầu vào và chấm offline

Dùng môi trường Python đã cài dependency. Lệnh sau không đọc `.env`, không tạo client và không gọi provider:

```powershell
python -m backend.domains.brand.evaluation.acceptance --export-inputs .local/acceptance-inputs --output .local/uc01-uc07-acceptance.json
```

Không có predictions thì báo `not_measured`, accuracy `null`. Các packet xuất chỉ có ID trung tính, nội dung, hash và tham chiếu cần thiết; thứ tự không theo nhóm intent. Không gửi nguyên file gold hoặc `expected_checks` vào agent. Hash input không đổi chỉ vì duyệt nhãn/đổi ghi chú; hash gold riêng giúp truy lại bản đáp án.

Chấm envelope do một lượt suy luận đã lưu tạo ra:

```powershell
python -m backend.domains.brand.evaluation.acceptance --intent-predictions .local/brand-evaluation/intent.json --visibility-predictions .local/brand-evaluation/visibility.json --scenario-evidence .local/scenario-evidence.json --output .local/uc01-uc07-acceptance.json
```

ID trùng/lạ, hash không khớp hoặc giá trị sai định dạng bị từ chối. `measurement_kind=recorded_outputs` là nguồn ghi nhận do caller khai báo, không tự chứng minh phản hồi thực sự đến từ API.

`run_intents(packet, client)` và `run_responses(packet, client, previous=...)` trong `backend.domains.brand.evaluation.runner` là các hàm có client được truyền có chủ đích. Nếu truyền client thật thì có thể tốn phí; chúng không thuộc bước đọc/chấm offline. Phân biệt `recording.calls` (lời gọi logic), HTTP attempt, cache hit, token thật và token hạch toán; không mặc định tất cả là cùng một số hoặc suy ra chi phí khi chưa có đơn giá.

## 6. Gói nguồn UC02 và nghiệm thu

Manifest runtime có `allowed_domains`, `sources`; mỗi source có `id`, `title`, `originalUrl` hoặc `url`, `content` đã làm sạch, `fetchedAt` ISO-8601, `license` hoặc `usage_basis`; tùy chọn `finalUrl`, `trustTier`. Cần 40 trang thật khác nội dung và 10 trang bẫy do nhóm biên soạn. Nhãn evaluator chứa `trap_ids` ở file riêng. Không gắn `expected`, `gold`, `is_trap`, `flagged` hoặc `kind=trap` vào nguồn runtime.

```powershell
python -m backend.domains.brand.evaluation.acceptance --mini-web-manifest data/mini-web-seed/snapshots/manifest.json --corpus-labels data/mini-web-seed/evaluator/labels.json --runtime-sources-output .local/mini-web/runtime-sources.json --output .local/uc01-uc07-acceptance.json
```

Validator kiểm số lượng, allowlist, metadata và nội dung trùng; không tự chứng nhận robots/quyền sử dụng hay việc tải thật. Adapter xuất nguồn không kèm nhãn, không tự nhập workspace. Trong tòa soạn, chọn **Mini-web nghiệm thu** ở bước Nguồn nền; sáu tình huống chạy trên mini-web bằng `python -m backend.domains.brand.evaluation.scenarios --enable-provider --suite uc07 --corpus mini-web --token-budget <số token>`, có gọi model. Kho Trước không có bài nhóm, kho Sau thêm revision bài, cùng cấu hình. Chạy ít nhất 3 lần/câu/kho và lưu câu trả lời, nguồn, lỗi/retry/cache, ledger, cấu hình và kết quả kiểm chéo.

Scenario evidence gồm `uc`, `case_id`, `measurement_kind` (`stub`/`recorded_outputs`), bool `checks`, `artifacts`; có thể có `evidence_scope=controlled_corpus`. Evaluator kiểm đường dẫn/file/hash và đủ check, không suy ra trace chắc chắn đúng chỉ từ việc file tồn tại. `fixture_pass`, `controlled_pass`, `reported_pass` là các phạm vi khác nhau; kể cả `reported_pass` vẫn chưa là xác nhận độc lập. Không tự điền pass cho ca chưa chạy.

## 7. CLI trial và ngân sách

`backend.domains.brand.evaluation.scenarios` không tự đọc `.env`. Chỉ khi đã chủ động cấu hình provider trong môi trường và quyết định dùng API mới chạy, ví dụ:

```powershell
python -m backend.domains.brand.evaluation.scenarios --enable-provider --token-budget 200000 --directory .local/scenario-run --budget-file .local/scenario-run/budget.json --suite all --publish-evidence
```

CLI này nhận trần 1-300.000 token theo code hiện tại; khác với eval admin không đặt trần tổng token. Khi thử lại trong thư mục khác của cùng đợt ngân sách, dùng lại `--budget-file`, không tạo ledger mới để vượt hạn mức; không chạy hai runner đồng thời trên cùng ledger. Kết quả đã có trong cùng thư mục, kể cả thất bại, được đọc lại.

Ledger dự trù trước, hoàn lại theo usage nếu có và giữ dự trù khi usage thiếu hoặc bị ngắt. UC01 v3 lưu candidate bị từ chối, retry vận chuyển và các lượt sửa cặp trong `dedup_attempts`; không tạo xác nhận của con người để ép B04 đạt. Đợt đầu 195.183/200.000 đã dừng; những campaign sau có ledger riêng, không cộng lẫn thành một kết quả.

## Docker và bàn giao minh chứng

Named volume `/app/.local` khác `.local` trên máy. Trước khi cập nhật gói local, sao lưu bản cũ để tránh nhầm lượt hoặc mất lịch sử. Ví dụ chép kết quả admin từ container về thư mục đã tồn tại:

```powershell
New-Item -ItemType Directory -Force .local/brand-evaluation | Out-Null
docker cp folio-backend:/app/.local/brand-evaluation/. .local/brand-evaluation
```

Dấu `/.` lấy nội dung thư mục, tránh tạo thư mục lồng `brand-evaluation/brand-evaluation`. Campaign có thể tham chiếu các file trong `uc01-runs/`; cần mang đủ gói, không chỉ copy mỗi `campaign.json`.

[import-brand-evidence.ps1](../../scripts/import-brand-evidence.ps1) phục vụ **trial được chỉ định**, mặc định `.local/scenario-trial-20261202`. Script chỉ nhận artifact trong trial đó, giữ báo cáo scenario cũ, có thể restart backend và chạy eval offline; không tạo phản hồi model mới. Không dùng script này như công cụ nhập mọi campaign admin hoặc biến trial 1/5 ban đầu thành kết quả hiện tại.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ".\scripts\import-brand-evidence.ps1" -RestartBackend
```

`-ExecutionPolicy Bypass` chỉ áp dụng cho tiến trình PowerShell này. Nếu scenario-evidence trỏ sang campaign khác ngoài trial, script sẽ từ chối; cần bàn giao gói/đường dẫn tương ứng, không sửa checks để vượt kiểm tra. Không copy `.env` hoặc toàn bộ `.local` vào gói minh chứng.

Sau khi đổi code cần nạp lại backend/container theo cách chạy của repo. Chạy eval offline và **Tải lại** để đọc báo cáo tổng hợp. Điểm model admin được đọc từ checkpoint, không cần gọi model hay chạy eval để “làm mới” câu trả lời cũ.
