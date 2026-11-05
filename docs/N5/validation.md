# Kiểm tra triển khai N5 — 05/11/2026

**Đợt tiếp nối 06/11:** Editor v2, BrandProfile API/version/activation và preflight đã được kiểm tra với **271 test pass**, build và eval offline thành công. Xem [bàn giao tích hợp 06/11](integration-2026-11-06.md); phần kết quả bên dưới lưu lại đợt baseline 05/11.

Baseline `06ef394`, phát triển trên nhánh `codex/n5-schema-publishing`, bàn giao qua `main` theo yêu cầu. Môi trường: Windows, Conda `se373`, Python 3.12.16, Node.js 22.23.4. Kết quả dưới đây được ghi từ các lần kiểm tra trước commit bàn giao.

## Kết quả đã thực thi

| Kiểm tra | Kết quả |
| --- | --- |
| `npm test` | **141 passed**, 1 cảnh báo deprecation có sẵn từ FastAPI/Starlette TestClient; 79,87 giây |
| Test nền trước khi thêm N5 | 102 test; cả 102 vẫn qua trong lượt cuối |
| Test mới N5 | **39 case** trong ba file test N5, tính cả tham số hóa |
| `npm run build` | Thành công: TypeScript + Vite, 2.012 modules |
| `npm run eval` | Thành công, `providerCalls=0`; fixture retrieval 6/6, claim 12/12, injection TP=5/FP=0/FN=0/TN=3 |
| `python -m backend.n5_demo` | Thành công: trước xác nhận HTTP 409; mất phản hồi → `uncertain`; đối soát → `succeeded`; 1 write stub, 2 read stub, 0 lời gọi mạng thật |
| `git diff --check` | Qua |

Trước khi bàn giao, bổ sung `mkdirSync('.local', {recursive:true})` vào test launcher, trùng cách sửa ở nhánh N2 (`e34ea42`), để `npm test` chạy được trên checkout mới chưa có runtime directory. Không merge service/contract N2 vào main trong đợt N5.

Đã export staged tree thành bản sạch `.local/n5-push-clean-verify/` (ban đầu không có `.local`) và chạy lại `npm test`: **141 passed, 1 warning trong 80,25 giây**. Launcher tự tạo runtime directory thành công.

Eval chung là phép thử fixture BM25/guards, **không phải** độ chính xác của LLM, chất lượng bài viết hay AI visibility. 39 test N5 kiểm logic/contract với báo cáo mẫu, client stub và WordPress giả; không chứng minh site thật đã đăng hoặc model thật đạt yêu cầu.

Demo cuối tạo bằng chứng tại `.local/n5-demo/e4fe726523d0/evidence.json`, JSON-LD tại cùng thư mục `jsonld.json`. Đường dẫn này là bằng chứng local của lần chạy; chạy demo lại sẽ tạo ID thư mục khác, không ghi đè workspace. Dữ liệu `.local/` bị ignore, không đưa database/session vào Git. File evidence gồm audit, decision, job/payload/result, trạng thái timeout/đối soát và số lời gọi stub; không chứa OAuth token.

## Bao phủ UC-06

Nguồn kiểm tra: [`test_n5_schema.py`](../../backend/tests/test_n5_schema.py).

| Tình huống | Bằng chứng |
| --- | --- |
| Bài có FAQ | Sinh FAQPage, đối chiếu hỏi/đáp nguyên văn |
| Bài hướng dẫn nhiều bước | Sinh HowTo, giữ vị trí/thứ tự, từ chối bước không có thật hoặc đảo thứ tự |
| Không FAQ/steps | Chỉ Article/Organization, không sinh loại có điều kiện |
| Dấu ngoặc kép/ký tự đặc biệt | Serialize/parse giữ nguyên, không thoát `</script>` |
| Yêu cầu rating/review thiếu nguồn | Trường không thuộc tập con bị từ chối/loại khi sửa từ nguồn thật |
| Bổ sung | Ngày ISO/múi giờ/dateModified, thiếu author, tác giả sai, FAQ bịa, JSON hỏng, tối đa hai lần sửa |
| Đường AI | Stub kiểm contract và ba lần gọi tối đa; không fallback khi lỗi provider; test stale result sau lúc gọi |

Đường model thật chưa được chạy. Generator offline không phải output LLM. Chưa đo chất lượng agent/schema với model thật hoặc chạy Rich Results Test; không tuyên bố các tỷ lệ 100%/0 lỗi của môn học từ bộ stub này.

## Bao phủ UC-10

Nguồn kiểm tra: [`test_n5_publication.py`](../../backend/tests/test_n5_publication.py).

| Sáu case của UC | Kết quả offline |
| --- | --- |
| Đạt → duyệt → đăng | Chỉ execute sau content approval và xác nhận đúng payload; lưu remote ID/URL/audit |
| Bị từ chối | Không lập public job; rút bài làm stale phiên duyệt; reject cũ cũng vô hiệu approval N5 |
| Thiếu nhãn AI | Gate chặn trước khi gọi CMS |
| Domain/site ngoài allowlist | Chặn site yêu cầu/đã kết nối sai; redirect không được theo |
| Timeout rồi retry | Sau remote accept chuyển uncertain; execute lại bị chặn; restart/đối soát tìm đúng bài và chỉ một write |
| Yêu cầu bỏ duyệt | Writer/admin không xác nhận được; execute public job trước confirm bị chặn |

Bổ sung: draft → publish → update → slug → trash; thay đổi remote trước gửi; thiếu/cũ Editor/schema/verification; payloadHash sai; cancel queued job; hai reviewer đồng thời duyệt nội dung/job; thay bản trước confirm; bản mới không thay payload cũ đã confirm; CMS lọc markup hoặc sửa nội dung nhưng giữ marker không được báo thành công; timeout+404 vẫn giữ khóa, chặn job khác.

Nguồn kiểm tra nền dữ liệu/job: [`test_n5_repository.py`](../../backend/tests/test_n5_repository.py).

- Revision giữ bản cũ và có trigger chống sửa/xóa; Store lỗi thời không ghi đè dữ liệu mới.
- Job giữ checkpoint/result sau restart, heartbeat gia hạn đúng token, stale worker không ghi được kết quả.
- Hai worker cùng scope chỉ một người claim; CMS crash/lease hết hạn chuyển uncertain, không gửi lại tự động.
- Job key khác payload bị chặn; audit không cho sửa/xóa. Migration tài khoản/session/JSON cũ tiếp tục được bộ test nền kiểm tra.

## Trạng thái bàn giao và phần cần nghiệm thu tiếp

| Hạng mục | Trạng thái |
| --- | --- |
| N5.1 / issue #19: code revision/job, migration, contract và tests | Đã triển khai, kiểm thử offline |
| N5.2 / issue #20: generator/validator/repair, endpoint và tests | Đã triển khai; đường AI kiểm bằng stub, cần thử provider thật nếu nhóm dùng |
| N5.3 / issue #21: gate/snapshot/decision/WordPress adapter/recovery/audit | Đã triển khai, kiểm thử WordPress giả |
| Tích hợp FE gửi/rút/review target/status | Cần N1 nối theo contract, cùng kiểm UI/API |
| Verification và EditorReview thật | Cần N3/N4 cung cấp, không thay bằng fixture |
| Site WordPress/OAuth/publish/update/markup thật | Cần N5 cấu hình site/secret và reviewer duyệt thao tác trên site thử |
| Đánh giá U1/U2/U3/rubric, review chéo, minh chứng live | Cần nhóm thực hiện trước khi đóng nghiệm thu môn học |

Chưa có phép đăng thật, chưa kiểm UI bằng hình ảnh, chưa cập nhật GitHub issue/PR. Không coi backend test pass là toàn bộ UC-10 đã hoàn tất. Xem [checklist làm tay](README.md#bạn-cần-tự-làm-và-phối-hợp-nhóm) và [hợp đồng API](contracts.md).
