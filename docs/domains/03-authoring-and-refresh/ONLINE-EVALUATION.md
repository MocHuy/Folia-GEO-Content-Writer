# Đánh giá model UC08 bằng bộ ca cố định

## Cách dùng

Đăng nhập quản trị, mở Đánh giá UC → UC08 và bấm **Chạy đánh giá UC08**. Một lượt gồm đúng 13 ca: 9 ca logic tự động và 4 ca gọi model thật. Máy chủ chấm rubric sau khi nhận đề xuất và lưu báo cáo. Không cần nhập URL/bài hay sửa policy của tòa soạn.

Online ở đây là gọi model thật. Nguồn dùng **trích đoạn cố định từ trang WHO History**, được đối chiếu thủ công ngày 16/12/2026; không phải tải mới trang web khi chạy. Trích đoạn ngắn giữ nội dung nguồn tiếng Anh để citation có căn cứ rõ ràng. Bài cũ là dữ liệu thử do nhóm biên soạn.

## Bộ ca ban đầu

1. Sửa năm sai trong một đoạn.
2. Sửa toàn bài có hai thông tin sai.
3. Giữ nguyên đoạn đã đúng.
4. Sửa đoạn được chọn, giữ đoạn còn lại.

Bốn ca model hiển thị theo ID cũ: `uc08-stale`, `uc08-all`, `uc08-keep`, `uc08-selected`. Ca toàn bài kiểm cả năm sai và quan hệ sự kiện sai.

Chín ca logic: `uc08-link`, `uc08-writer`, `uc08-approve`, `uc08-reject`, `uc08-conflict`, `uc08-invalid`, `uc08-no-evidence`, `uc08-source-approve`, `uc08-source-reject`. Mỗi lượt chạy lại hàm kiểm nghiệp vụ bằng stub và giữ kết quả thực tế, không gán Đạt sẵn. Ca metadata link vẫn là offline, không phải kiểm URL trực tiếp.

Bộ nhỏ này chỉ xoay quanh một trích đoạn lịch sử WHO. Nhãn đang là **provisional-not-peer-reviewed**, cần nhóm kiểm chéo và bổ sung chủ đề trước khi dùng để nghiệm thu hoặc khái quát chất lượng UC08.

## Tách đầu vào và đáp án

- `data/runtime/uc08-evaluation-inputs.json`: bài cũ, phạm vi, yêu cầu và nguồn. Không có đáp án/rubric.
- `evals/authoring/uc08-expected.json`: vị trí cần sửa, mẫu nhận diện dữ kiện đúng/sai, chỉ dùng để chấm sau khi gọi model.
- `generate_refresh()` chỉ nhận bài, nguồn, phạm vi và yêu cầu. Không nhận object chứa đáp án.
- Kết quả kiểm giả lập không được tự đưa vào báo cáo model thật.

## Điểm và giới hạn

- Mỗi ca kiểm đủ vị trí cần đổi, không đổi phần đang đúng, đúng phạm vi, khớp dữ kiện theo regex rubric, citation và giữ bài khi pending.
- Ca giữ nguyên yêu cầu không có diff và quyết định `keep`.
- Báo cáo hiển thị diff và từng điều kiện đạt/chưa đạt để người xem tự đối chiếu.
- Số vị trí cần sửa được đổi chỉ đo trùng vị trí; không tự chứng minh nội dung sửa đúng. Ca chỉ đạt khi các điều kiện khác cũng đạt.
- Regex rubric có thể bỏ sót diễn đạt tương đương hoặc chưa phát hiện mọi dạng khẳng định sai. Đây là điểm khớp rubric ban đầu, chưa phải chấm đúng sai ngữ nghĩa toàn diện.
- Model lỗi/đầu ra sai được ghi thành ca không hoàn tất, không loại khỏi tổng số ca.
- Tổng 13 ca hiển thị chung nhưng báo rõ điểm logic và điểm model riêng; tổng không phải độ chính xác AI. Từ chối/duyệt, quyền và lịch sử phiên bản dùng kiểm nghiệp vụ offline tự động.

## API và lưu trữ

- `GET /api/admin/evaluations/refresh-online`: bộ ca, nguồn, tiến độ và báo cáo gần nhất.
- `POST /api/admin/evaluations/refresh-online`, body `{}`: chạy bộ cố định, trả HTTP 202 và `runId`.
- Chỉ tài khoản có quyền quản trị được chạy. Không có điều kiện theo username cá nhân.
- Báo cáo từng lượt ở `.local/refresh-online-benchmark/`, được giữ trong runtime volume khi deploy.
- Hash của cả đầu vào và rubric gắn vào báo cáo; đổi bộ ca thì giao diện nhắc cần chạy lại.
- Chặn chạy chồng trong một tiến trình. Background task chưa hỗ trợ tự tiếp tục khi server restart hoặc khóa xuyên nhiều replica.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/authoring/test_refresh_online_evaluation.py -q
$env:E2E_BROWSER_CHANNEL = 'chrome'
npx playwright test --config tests/e2e/modal-layout.config.ts --grep "UC08 online"
```

Kiểm tự động dùng model stub và không đọc `.env`. Chỉ nút chạy trên trang quản trị mới khởi động lượt model thật theo thao tác người dùng. Bộ `npm run eval` offline giữ nguyên.
