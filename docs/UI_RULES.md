# Folia: UI/UX rules

Bổ sung cho `AGENTS.md` (palette, font, layout vẫn theo file đó). Khi hai bên mâu thuẫn ở phần control và copy, file này thắng. Mọi con số dưới đây đã đo trên code thật bằng `scripts/ui-lint.mjs` (chạy `node scripts/ui-lint.mjs src`) và chụp trên app chạy với fixture.

## Hiện trạng đã đo

| Vấn đề | Hiện tại |
|---|---|
| Em dash/en dash trong chữ hiển thị | 23 chỗ, 13 file |
| `a / b` có khoảng trắng | 23 chỗ, 13 file |
| `&` trong chữ tiếng Việt | 29 chỗ (24 chỗ ở `PreviewPage`, trang chỉ chạy khi dev) |
| Rule CSS riêng cho `select` ngoài `styles-controls.css` | 30 rule, 12 file (tổng 66 rule đụng tới select) |
| Chiều cao select thực tế | 32, 36, 37, 38px; chữ 12px và 13px; nền `#fff`, `#fffdf9`, trong suốt |
| Màu hex viết thẳng ngoài `:root` | 845 chỗ, 19 file (+4 inline trong `PromptDedup.tsx`) |
| `font-size` dưới 11px | 69 chỗ |
| Khối `:root` định nghĩa lại token | 6 file (`--accent` có 2 giá trị: `#24211e` và `#a74632`, file load sau thắng) |

---

## 1. Copy và ký tự

**T1. Không em dash (—), không en dash (–)** ở bất cứ chỗ nào người dùng đọc được: JSX, string, `aria-label`, `<title>`, meta, fixture, mock, thông báo lỗi từ API, và nội dung bài do AI sinh.
Thay bằng dấu phẩy, hai chấm, dấu chấm hoặc tách câu. Khoảng số viết `3-32` hoặc `3 đến 32`.

| Hiện tại | Sửa |
|---|---|
| `Chưa rõ kết quả — cần đối soát` | `Chưa rõ kết quả, cần đối soát` |
| `` `${heading} — ${text}` `` | `` `${heading}: ${text}` `` |
| `<title>Folia — GEO Content Writer Agent</title>` | `Folia | GEO Content Writer Agent` |
| `aria-label="Folia — về trang chủ"` | `aria-label="Folia, về trang chủ"` |
| `bản cuối — trong một không gian biên tập` | `bản cuối, trong một không gian biên tập` |
| `{x ?? "—"}` (ô trống, 9 chỗ cộng `Score` trong `components.tsx`) | `{x ?? "Chưa có"}`, tốt nhất gom vào một component `Empty` |
| `1–3 chủ đề`, `3–32 ký tự` | `1-3 chủ đề`, `3-32 ký tự` |

Nội dung do AI sinh: thêm một dòng cấm em dash/en dash vào prompt của writer và editor, và cho `backend/agent/validators.py` báo lỗi khi bản thảo có hai ký tự này. Không tự động thay thế âm thầm vì có thể đổi nghĩa câu.

**T2. Dấu `/` viết liền: `a/b`, không khoảng trắng hai bên.**
Chỉ dùng khi hai vế là từ ngắn (1 đến 2 từ) hoặc là tỉ số. Vế dài thì viết lại bằng "và", "hoặc", "mỗi" hoặc dấu phẩy.

| Hiện tại | Sửa |
|---|---|
| `Việc cần làm / Kiểm chứng` | `Việc cần làm/Kiểm chứng` |
| `Nguồn / vị trí` | `Nguồn/vị trí` |
| `{count} / 12.000 ký tự` | `{count}/12.000 ký tự` |
| `{filtered.length} / {rows.length} prompt` | `{filtered.length}/{rows.length} prompt` |
| `{claimIndex + 1} / {total} khẳng định` | `{claimIndex + 1}/{total} khẳng định` |
| `Tier A: Nguồn chính thức / Có thẩm quyền` | `Tier A: nguồn chính thức, có thẩm quyền` |
| `Tập prompt / Phiên bản đã lưu` | `Tập prompt và phiên bản đã lưu` |
| `Tối đa 5 kết quả / lượt tìm` | `Tối đa 5 kết quả mỗi lượt tìm` |
| `Đóng hộp thoại trợ giúp / popup` | `Đóng hộp thoại trợ giúp` |

Ngoại lệ duy nhất: code, công thức trong `<code>` hoặc field `formula`, URL, đường dẫn file. Breadcrumb xem U7.

**T3. Không `&` trong chữ tiếng Việt, dùng "và". Viết hoa kiểu câu**: chỉ chữ đầu và tên riêng.
`Phím tắt & Điều hướng` → `Phím tắt và điều hướng`. `Tích hợp & Danh sách Website cho phép` → `Tích hợp và danh sách website cho phép`. `Mô hình 3 Vai trò & 8 Use Case` → `Mô hình 3 vai trò và 8 use case`.

**T4. Ba chấm dùng một ký tự `…`**, không dùng `...`. Áp dụng cho placeholder, nút đang chạy ("Đang tải…"), chuỗi cắt bớt.

**T5. Không `text-transform: uppercase` kèm `letter-spacing` cho tiếng Việt** (dấu chồng lên chữ, khó đọc). Tiêu đề cột bảng và eyebrow dùng chữ thường kiểu câu, 12px/600, màu `--muted`. Hiện có 7 chỗ.

**T6. Ngày giờ và giá trị trống**
- Ngày: `dd/MM/yyyy`, kèm `HH:mm` khi cần. Cùng năm được bỏ năm (`19/10`), nhưng không bao giờ `19-10`. Tooltip luôn có ngày đầy đủ.
- Nút lọc ngày: trống thì `Từ ngày` và `Đến ngày`; có giá trị thì `Từ 19/10/2026 10:30`. Bỏ kiểu `Từ · Chọn ngày và giờ`.
- Không dùng dấu `·` trong chữ hiển thị (xem T7).
- Giá trị trống: chữ `Chưa có` màu `--muted`.

**T7. Không dùng dấu chấm giữa `·` và gạch ngang có khoảng cách ` - ` làm dấu ngăn.** Cả hai dấu dễ bị lạm dụng, nên ưu tiên dấu hai chấm, dấu chấm, dấu chấm phẩy hoặc ngoặc đơn. Chọn dấu theo nghĩa của câu:
- Giải thích hoặc giá trị đi kèm: dấu hai chấm (`Nguồn được phép: 12 tên miền`).
- Các mục cùng cấp: dấu phẩy hoặc dấu chấm phẩy (`8 bài, bản mẫu`).
- Chú thích phụ: ngoặc đơn (`@username (Biên tập viên)`).
- Ngày giờ: cách một khoảng (`12/12/2026 14:30`).
- Mục chọn trong `select`: dấu hai chấm hoặc ngoặc đơn (`Bộ mùa hè: 12 câu`, `Bé Gạo (Biên tập viên)`). Tên chủ đề có dấu phẩy thì đặt phần phụ trong ngoặc, phần chủ đề ở cuối sau dấu hai chấm.
- Khoảng giá trị: `800 đến 2.000 từ`, không viết `800 - 2.000`.
- Một dòng tối đa hai dấu ngăn. Nhiều hơn thì tách thành hai dòng hoặc đưa phần phụ vào ngoặc đơn.
- Chuỗi do backend sinh cho giao diện (hoạt động của agent, thông báo lỗi) theo cùng quy tắc; không in `None` ra màn hình, bỏ hẳn phần trống.
- Chỗ giữ chỗ khi đang tải: `…`, không dùng `···`.
- Hộp trích dẫn, dữ liệu người dùng và chuỗi tách câu trong backend giữ nguyên ký tự gốc. `npm run lint:ui` chỉ quét `src/`.

---

## 2. Dropdown và control

Phát hiện quan trọng: **chỉ thêm CSS chuẩn là không đủ.** Mình thử chèn CSS chuẩn vào app đang chạy, vẫn còn select cao 38px, chữ 12px, nền trắng vì các selector cụ thể hơn (`.form-stack select`, `.list-advanced-filters select`, `.modal-content select`…) thắng `body select`. Sau khi xóa các rule đè đó thì toàn bộ select về đúng một spec.

**S1. Một nguồn duy nhất cho select: `styles-controls.css`.**
Xóa mọi rule định kiểu cho `select` ở file khác (danh sách do `ui-lint` in ra, rule loại S1). Với rule chia sẻ dạng `.form-stack input, .form-stack select`, chỉ bỏ `select` khỏi danh sách selector, giữ nguyên input. Biến thể kích thước dùng class modifier (`.select-sm`), không dùng selector theo vị trí.

**S2. Spec chung cho select, input, nút ngang hàng.**

| Thuộc tính | Giá trị |
|---|---|
| Chiều cao | 36px (`--control-h`); 30px (`--control-h-sm`) chỉ trong popover và hàng bảng; 44px chỉ mobile |
| Chữ | Be Vietnam Pro 13px/400, màu `--ink` |
| Viền | 1px `--control-line` |
| Bo góc | 6px |
| Nền | `--surface` (`#fffdf9`) |
| Disabled | `opacity: .5`, không đổi nền |

**S3. Menu mở ra.** Bo 8px, padding 4px, viền 1px `--line`, một bóng duy nhất `--shadow-pop`, rộng tối thiểu bằng nút (`anchor-size(width)`), cao tối đa `min(320px, 55dvh)`. Mỗi option cao tối thiểu 34px. Hover và đang chọn dùng `--accent-pale`, dấu check và chữ đang chọn dùng `--accent-ink`. Menu không được che nhãn hay hint của chính field đang mở.

**S4. Mũi tên là icon SVG chevron-down 14px** (cùng họ Lucide với phần còn lại của app), màu `--muted`, xoay 180° khi mở. Bỏ ký tự `▾` và `▲` hiện tại.

**S5. Trình duyệt chưa hỗ trợ.** `appearance: base-select` chạy trên Chromium từ 135, Safari từ 27, Firefox chưa bật mặc định. Ở đó select về popup của hệ điều hành, không theme được phần danh sách. Fallback trong CSS: `appearance: none`, chevron nền SVG, `color-scheme: light`. Nếu Firefox quan trọng với buổi demo, chuyển sang component `<Select>` dùng `@radix-ui/react-select` (dự án đã có `@radix-ui/react-dialog`); không cần làm ngay.

**S6. Giờ/phút trong popover lịch** dùng `--control-h-sm`, hai ô rộng bằng nhau.

**S7. Không `<input type="date|time">` native.** Chỉ còn `ContentCalendar.tsx:174`. Dùng lại popover lịch của `DateTimeFilter` để cùng một kiểu.

**S8. `<details>/<summary>`: bỏ tam giác native**, thay bằng chevron-right 14px xoay 90° khi mở. Áp dụng cho 53 thẻ `<summary>` (`Hồ sơ dùng cho bài`, `Thông tin bài viết`, FAQ trang chủ…). Kiểm lại từng `summary` đã có thiết kế riêng (ví dụ `admin-editorial-case`); cái nào không hợp thì thêm `data-plain` để giữ nguyên.

**S9. Một focus ring duy nhất.** `:focus-visible` vẽ `outline: 2px solid var(--accent)`, `outline-offset: 2px`. Input khi focus chỉ đổi `border-color` sang `--accent`, không vẽ thêm vòng thứ hai (hiện input chủ đề có vòng đôi hồng). Tuyệt đối không dùng `--green` cho focus (`AGENTS.md` dành xanh cho trạng thái; `styles.css:74` và `styles-responsive.css:39` đang vi phạm). Xóa các khai báo `:focus` trùng ở `styles.css`, `styles-shell.css`, `styles-product.css`, `styles-responsive.css`, `styles-editorial.css`.

CSS tham chiếu đã thử chạy trên app: `controls.proposal.css` (kèm theo).

---

## 3. Token và theme

**C1. Một file token duy nhất: `src/tokens.css`, import đầu tiên.**
Lấy giá trị đang thắng thực tế (khối `:root` của `styles-editorial.css`: `--accent #a74632`, `--accent-pale #f5e3d9`, `--accent-ink #7c3324`, `--surface #fffdf9`, `--paper #faf7f1`, `--line #e3d9cd`, `--control-line #cbbeb2`, `--ink #2e2623`, `--muted #685e57`). Gộp cả biến phi màu (`--sidebar-width`, `font-size`, `line-height`) từ 5 khối `:root` còn lại rồi xóa chúng. Xóa alias `--cobalt` và `--cobalt-dark` (26 chỗ dùng, tên "cobalt" là xanh dương, sai theme).

**C2. Không hex viết thẳng ngoài `tokens.css`.** Mapping cho các màu lệch palette đã tìm thấy:

| Màu hiện tại | Dùng token |
|---|---|
| Xám xanh `#eef0f3`, `#f0f2f5`, `#eff1f4`, `#eaecef`… (khoảng 60 chỗ, kể cả badge "Dữ liệu mẫu", class `.engine-label`) | `--surface-cool` (`#f0ebe4`) |
| `#5a5c5f` (tiêu đề modal, `styles.css:524`, `:2641`, `styles-responsive.css:1481`) | `--ink` |
| Tím còn sót: `#e7e4eb`, `#eeecf1` (`brief-analysis.css`), `#ded9e5`, `#756c7b`, `#68527e` (`PromptDedup.tsx`) | `--line`, `--muted`, `--accent` |
| Nhiều biến thể xanh lá `#22734c`, `#1b6d41`, `#206342`, `#276947`, `#2d825b`, `#1a5737` | `--green`, và thêm token `--green-pale` (hiện chưa có; nền `#e6f4ec` đang được viết thẳng) |

Không dùng fallback trong `var(--muted, #756c7b)`: bỏ phần fallback.

**C3. Không gradient.** Hai chỗ: header sticky (`styles-shell.css:670`, đang pha tím nhạt `rgba(245,242,251,…)`) → nền `--paper` đặc + `backdrop-filter`; `.profile-avatar` (`profile.css:35`) → `--accent-pale`.

**C4. Các thang giá trị cố định.**

| Thang | Giá trị cho phép | Hiện tại |
|---|---|---|
| Cỡ chữ | 11, 12, 13, 14, 16, 20, 28 đến 40 (serif, chỉ tiêu đề bài) | hơn 20 giá trị lẻ (9, 10, 11.5, 12.5, 15, 17, 21 đến 29…) |
| Chữ nhỏ nhất | 11px (tiếng Việt có dấu, dưới 11px khó đọc) | 69 khai báo dưới 11px |
| Bo góc | 4 (badge, chip), 6 (control, nút), 8 (card, popover, modal), 999 (pill) | 15 giá trị (2, 3, 5, 7, 9, 10, 12, 14…) |
| Chiều cao control | 30, 36, 44 | 30, 32, 34, 36, 38, 40, 42, 44 |
| Khoảng cách | 4, 8, 12, 16, 24, 32 | |
| Bóng | không bóng cho card và nút (dùng viền 1px); một `--shadow-pop` cho popover, modal | |

Con số trên chọn theo giá trị đang chiếm đa số trong code (12px dùng 429 lần, 13px 168 lần, bo 4/6/8). Đổi nếu bạn muốn khác, miễn là chốt một thang.

**C5. Màu ngữ nghĩa chỉ dùng cho trạng thái** (xanh = đạt, hổ phách = cần chú ý, đỏ = lỗi). Không dùng làm màu trang trí hay focus. Đổi tên `--orange` thành `--amber` (hiện giá trị là hổ phách nhưng một số file cũ gán nó là terracotta).

**C6. `!important` chỉ cho utility** (hiện 16 chỗ). Sau khi dọn S1 và C1 phần lớn không còn lý do tồn tại.

---

## 4. Bố cục sạch

**U1. Mỗi vùng chỉ một hành động chính** (nút terracotta). Còn lại là nút viền hoặc ghost. Thanh công cụ có tối đa 1 primary và 2 secondary; thêm nữa thì gom vào menu "Thêm".

**U2. Header modal không có khối nền riêng.** Hiện header là khối beige thụt vào bên trong dialog trắng (thẻ trong thẻ). Sửa: header sát mép dialog, không nền, tiêu đề 18 đến 20px/600 màu `--ink`, mô tả 13px `--muted`, nút đóng 32px, ngăn với nội dung bằng viền 1px `--line`.

**U3. Dòng metadata tối đa 3 mục, không lặp.** Trang bài viết đang ghi "Bản 3" ngay trên "Bản thảo, phiên bản 3". Giữ một.

**U4. Bảng.** Tiêu đề cột theo T5; hàng cao 48 đến 56px; số căn phải, `font-variant-numeric: tabular-nums`; ô trống theo T6.

**U5. Badge trạng thái = chấm hoặc icon + chữ**, không chỉ dựa vào màu. Màu: ngữ nghĩa (C5) hoặc trung tính ấm (`--surface-cool` + `--ink`), bo 4px.

**U6. Nút bị khóa trông như bị khóa**: `opacity: .5`, không bóng, không đổi hue (hiện "Áp dụng", "Gửi lời mời", "Tạo bản thảo" khi bị khóa vẫn có bóng và nền be như nút bấm được). Nút chính bị khóa phải có một dòng hint nói thiếu gì.

**U7. Breadcrumb dùng chevron-right 12px** (`aria-hidden`), khoảng cách 6px hai bên, thay cho chữ `/` đang cách rất xa. Đây là chỗ mình tự quyết; nếu bạn muốn giữ `/` thì để `margin: 0 4px` và theo T2.

**U8. Khoảng cách dọc.** Dùng 4px giữa các dòng metadata, 8px giữa tiêu đề và đoạn hoặc hai đoạn, 12 đến 16px trước hành động hay nhóm nội dung mới. Đặt `gap` trên nhóm hoặc `margin-block-start` trên phần tử kề sau, không đặt margin chung cho mọi `p`. Tiêu đề nhiều dòng dùng `line-height` từ 1.2; giữ chiều cao control và mật độ bảng. Lint tĩnh cảnh báo các cụm chữ JSX chưa thấy khoảng cách trong CSS; kiểm tra thêm trên trình duyệt với nội dung động, ở cả màn hình hẹp và desktop.

---

## 5. Thứ tự làm và kiểm tra

1. **Token và select** (C1, S1 đến S9). Thắng lớn nhất về mặt thấy được. Xong thì chụp lại trang bài viết, tạo bài, modal thành viên để so.
2. **Quét copy** (T1 đến T6). Cơ học, `ui-lint` về 0 ở các loại T.
3. **Dọn màu** (C2, C3). 845 chỗ, làm theo file, bắt đầu từ `styles.css` (khoảng 380 chỗ).
4. **Chỉnh bố cục** (U1 đến U7).

Thêm vào `package.json`: `"lint:ui": "node scripts/ui-lint.mjs src"`. Dòng nào cố ý giữ thì thêm comment `ui-lint-ignore` cuối dòng. Script là kiểm tra heuristic: có thể bỏ sót chuỗi JSX nhiều dòng; nội dung động (từ API, từ AI) phải kiểm bằng Playwright trên DOM, không bắt được bằng lint tĩnh.

Thêm vào `AGENTS.md` một đoạn:
> UI: theo `docs/UI_RULES.md`. Không em/en dash, không `a / b` (viết `a/b`), không `&` trong chữ tiếng Việt, không hex ngoài `tokens.css`, mọi `select` định kiểu ở `styles-controls.css`. Chạy `npm run lint:ui` trước khi xong.
