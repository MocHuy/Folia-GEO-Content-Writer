# Báo cáo UC-03: Lập dàn ý và viết bài chuẩn GEO

- **Thành viên phụ trách:** Võ Thị Xuân Quỳnh (`wuindapoet`)
- **Domain:** `03-authoring-and-refresh` (`backend/domains/authoring/`, `backend/agent/writer.py`, `backend/agent/workflow.py`)
- **Đối chiếu cập nhật:** 16/12/2026

## 1. Mục tiêu và phạm vi

Từ chủ đề, tập câu hỏi mục tiêu của khách hàng (`targetPrompts`), hồ sơ thương hiệu (`BrandProfile`) và các nguồn bằng chứng đã đối chiếu từ UC-02, hệ thống thực hiện hai giai đoạn rõ ràng:

1. **Bé Mè (Lập dàn ý — `outline_article`):** Tạo `OutlinePlan` gồm tiêu đề, `meta_description`, `primary_keyword`, `secondary_keywords`, danh sách mục H2/H3, định hướng `answer_first`, định dạng trình bày (`paragraph`, `list`, `steps`, `table`) và bộ câu hỏi FAQ ánh xạ đủ 100% câu hỏi mục tiêu.
2. **Bé Gạo (Viết bản thảo — `write_article`):** Viết nội dung theo từng batch mục (thông thường 2 mục/batch để tránh cắt cụt token), gắn tham chiếu `(sourceId, chunkId)` hợp lệ cho từng khối nội dung, bảo đảm cấu trúc Answer-First và giọng văn thương hiệu.

> Lưu ý: Hoàn tất UC-03 chỉ tạo ra **bản thảo** để chuyển tiếp sang kiểm chứng (UC-04) và rà soát biên tập (UC-05). Hệ thống không tự duyệt hay tự xuất bản từ bước viết.

## 2. Luồng vận hành và cơ chế kiểm soát

1. **Khởi tạo bài viết (`ArticleComposer.tsx` → `POST /api/articles`):**
   - Kiểm tra điều kiện tối thiểu **30 câu hỏi khách hàng** trong tòa soạn trước khi tạo bài.
   - Hỗ trợ chọn chế độ nguồn: **Tìm nguồn mới trên web** hoặc **Dùng kho nguồn đã lưu** (không bắt buộc cấu hình tìm kiếm web).
   - Giới hạn nguồn trong phạm vi bài viết và tài liệu thương hiệu dùng chung; không tự kéo nguồn riêng của bài khác. Nếu cần gắn nguồn riêng, người viết lưu nháp, gắn tài liệu rồi mới chạy bài.
2. **Nạp skill và ràng buộc hợp đồng (`writer_contracts.py`):**
   - Nạp skill [`geo-outline`](../../../backend/assets/skills/geo-outline/SKILL.md) và [`brand-voice`](../../../backend/assets/skills/brand-voice/SKILL.md).
   - Xác thực chặt JSON Schema của dàn ý (`validate_outline`) và bản thảo (`validate_draft`): bắt buộc giữ nguyên `primary_keyword`, thứ tự/ID mục, ánh xạ đủ `target_prompt_ids`, không gán cặp `(sourceId, chunkId)` ngoài danh sách an toàn (đã loại chunk bị gắn cờ `suspicious`).
   - Giữ yêu cầu nguyên cụm từ khóa chính trong tiêu đề, mô tả SEO và H2 đầu; không lặp đoạn `answer_first`; kiểm soát độ dài 800–2.000 từ và tỷ lệ trùng 8-gram ≤ 5% qua bộ luật dùng chung tại [`validators.py`](../../../backend/domains/editorial/validators.py).
3. **Xử lý lỗi và lưu checkpoint (`workflow.py`):**
   - Nếu model trả JSON sai cấu trúc hoặc chạm `token_limit` ở một batch, hệ thống tự thử sửa/chạy lại đúng batch lỗi trong giới hạn lượt gọi (tối đa 3 lần thử cho outline/writer) và giữ lại phần đã viết thành công.
   - Hỗ trợ dừng giữa chừng (`stop`), viết tiếp từ checkpoint (`resumeStage`) và nhắn yêu cầu chỉnh từng phần dàn ý qua khung Trao đổi (`POST /api/articles/{id}/revise`).

## 3. Bản đồ mã nguồn chính

| Thành phần | Vị trí file | Vai trò |
| --- | --- | --- |
| Form tạo bài & giao diện chi tiết | [`src/features/articles/ArticleComposer.tsx`](../../../src/features/articles/ArticleComposer.tsx), [`ArticleDetail.tsx`](../../../src/features/articles/ArticleDetail.tsx), [`ArticleEditor.tsx`](../../../src/features/articles/ArticleEditor.tsx) | Tạo bài, chọn nguồn, theo dõi tiến trình lập dàn ý/viết và chỉnh sửa trực tiếp |
| API bài viết | [`backend/api/articles.py`](../../../backend/api/articles.py) | Tiếp nhận tạo bài, chạy workflow, dừng/tiếp tục và yêu cầu chỉnh bài |
| Điều phối workflow | [`backend/agent/workflow.py`](../../../backend/agent/workflow.py) | Quản lý trạng thái, giới hạn lượt gọi và vòng lặp sửa lỗi đầu ra model |
| Writer & hợp đồng JSON | [`backend/agent/writer.py`](../../../backend/agent/writer.py), [`backend/agent/writer_contracts.py`](../../../backend/agent/writer_contracts.py) | Lập dàn ý, viết theo batch, ghép bản thảo và kiểm tra schema/citation |
| Skills & bộ luật bản thảo | [`backend/assets/skills/geo-outline/SKILL.md`](../../../backend/assets/skills/geo-outline/SKILL.md), [`brand-voice/SKILL.md`](../../../backend/assets/skills/brand-voice/SKILL.md), [`backend/domains/editorial/validators.py`](../../../backend/domains/editorial/validators.py) | Định hướng cấu trúc GEO, giọng thương hiệu và luật kiểm định bản thảo |
| Runner chạy thử tích hợp | [`backend/tools/trials/n4_live.py`](../../../backend/tools/trials/n4_live.py) | Chạy thử Writer với model và lưu bản thảo/trace để kiểm tra |

## 4. Kiểm thử và giới hạn ghi nhận

- **Kiểm thử backend (offline, dùng stub, không gọi provider thật):**
  - `python -m pytest backend/tests/agent/test_n4_writer.py backend/tests/agent/test_writer_contract.py -q` — đợt đối chiếu 11/12/2026 đạt **77 test writer**, gồm luồng nguồn đã gắn đến dàn ý không cần web search, retry batch bị cắt và dừng khi chạm giới hạn.
- **Kiểm thử giao diện (E2E offline với API giả lập):**
  - `tests/e2e/article-composer.spec.ts` — **6 ca giao diện composer đạt** (chế độ kho nguồn, chặn nguồn không hợp lệ, lưu nháp, điều kiện tối thiểu 30 câu hỏi).
- **Eval luật bản thảo offline (`npm run eval`):** nhóm `writer` kiểm tra **10/10 ca** quy tắc cấu trúc/GEO/thương hiệu (dữ liệu mẫu offline, không phải điểm đo chất lượng LLM thật).
- **Giới hạn & ghi chú bảo vệ:**
  - Tham chiếu citation hợp lệ về mặt cấu trúc chưa tự chứng minh khẳng định đúng sự thật — bước xác minh thuộc UC-04.
  - Phần lõi Writer hiện vẫn nằm tại `backend/agent/writer.py` để dùng chung trong workflow thay vì di chuyển toàn bộ sang `backend/domains/authoring/`.
  - Cần phân biệt rõ kiểm thử offline bằng stub với đánh giá chất lượng nội dung trên model thật theo 5 kịch bản đầy đủ của đề tài.

---

Xem thêm: [Báo cáo UC-08](bao-cao-uc-08.md) · [Tổng quan Domain 3](README.md) · [Hồ sơ cá nhân `wuindapoet`](../../members/wuindapoet/README.md)
