# 07. Kiểm chứng, sửa câu và quyền chủ động của người dùng

Ngày 13/12/2026. File này ghi phần kiểm tra bài và cách người dùng xử lý bài sau khi kiểm tra.

## Công việc đã chỉnh

- Thu gọn chatbox của Bé Đậu.
- Chỉnh lại UI phần kiểm tra và phần nguồn.
- Khi Đậu thấy thiếu dẫn chứng, gọi Bé Bắp kiểm tra phần nguồn đang có.
- Nếu vẫn thiếu nguồn, gọi Bé Tiêu tìm thêm.
- Hiện popup hỏi người dùng có muốn tìm thêm nguồn hay không.
- Sau hai vòng, không tự ép lưu bài, ép Bé Gạo sửa hoặc ép kiểm tra tiếp.
- Cho người dùng tự sửa bài hoặc sửa từng câu, rồi tự chọn lưu hoặc kiểm tra lại.
- Khi lưu bản sửa, kết quả kiểm tra cũ được bỏ để tránh dùng nhầm kết quả cũ.

`backend/agent/eval_revision.py` hỗ trợ nhánh sửa bài của UC4. Dataset và giao diện eval nằm trong file 08.

## Danh sách file của commit

| Trạng thái | File | Mục đích |
|---|---|---|
| Thêm | `backend/agent/eval_revision.py` | Thêm nhánh sửa bài ngắn theo ClaimReport cho frozen-claim-review. |
| Sửa | `backend/agent/evidence_assessment.py` | Bỏ tự hạ verdict chỉ từ currency fail như tiêu chí độc lập. |
| Sửa | `backend/agent/schemas.py` | Ràng buộc evidence ID và số reference trong output checker. |
| Sửa | `backend/agent/streaming_check.py` | Phát snapshot kết quả kiểm trong lúc bản thảo đang được viết. |
| Sửa | `backend/agent/supplemental_research.py` | Giới hạn vòng tìm bổ sung, phân phạm vi nguồn đã duyệt và mở rộng. |
| Sửa | `backend/agent/verification.py` | Sửa extraction, payload, chia batch, đối chiếu và lịch sử claim. |
| Sửa | `backend/agent/workflow.py` | Nối rerank, consent, dừng sau hai lượt, lưu bản sửa và điểm editor. |
| Sửa | `backend/agent/writer.py` | Giữ chỉ dẫn sửa claim và giới hạn thông tin chưa có căn cứ. |
| Sửa | `backend/api/articles.py` | Thêm preview/save câu, consent và tách lưu bài khỏi recheck. |
| Sửa | `backend/api/routers/articles.py` | Mở route thao tác preview/save câu. |
| Sửa | `backend/api/views.py` | Chỉ chiếu claim snapshot khớp bản hiện hành và cờ hết vòng kiểm. |
| Sửa | `backend/api/workspace.py` | Dispatch preview ngoài lock và các action sửa câu. |
| Sửa | `backend/security/auth.py` | Cho writer dùng claim-preview/claim-save theo quyền server. |
| Thêm | `backend/domains/authoring/claim_edit.py` | Thêm bảo vệ phiên bản, vị trí câu, preview AI và lưu thay thế. |
| Sửa | `backend/domains/editorial/approval_gate.py` | Giữ gate duyệt phù hợp kết quả kiểm chứng hiện hành. |
| Sửa | `backend/domains/editorial/verification_cache.py` | Điều chỉnh dữ liệu cache cho kết quả claim và phạm vi kiểm mới. |
| Sửa | `backend/llm/client.py` | Chặn geo_verify_claims trên provider khác Upstage, trừ fixture offline. |
| Sửa | `backend/llm/fallback.py` | Chỉ định Upstage cho checker và giới hạn retry/fallback. |
| Sửa | `backend/core/runtime.py` | Giữ verificationSnapshot giữa các sự kiện tiến trình. |
| Sửa | `src/EvidenceInspector.tsx` | Tích hợp sửa câu vào bố cục evidence mới từ main. |
| Sửa | `src/app/useWorkspace.ts` | Chặn response refresh cũ ghi đè trạng thái workspace mới hơn. |
| Sửa | `src/features/articles/ArticleActivity.tsx` | Thu gọn chat Đậu, phân vai Tiêu/Bắp và hiện tiến trình kiểm. |
| Sửa | `src/features/articles/ArticleDetail.tsx` | Popup consent, điều khiển sửa/lưu/kiểm lại và tier hiệu lực. |
| Sửa | `src/features/articles/ArticleDocument.tsx` | Hiện claim theo đoạn và vị trí đang kiểm trên bản thảo. |
| Sửa | `src/features/articles/ArticleEditor.tsx` | Lưu bản sửa theo hành động chủ động của người dùng. |
| Thêm | `src/features/articles/CheckDisclosure.tsx` | Thêm khối kiểm chứng thu gọn theo batch và claim. |
| Thêm | `src/features/articles/ClaimRepair.tsx` | Thêm UI sửa thủ công, preview AI, hủy và lưu câu. |
| Sửa | `src/features/articles/PassageComment.tsx` | Điều chỉnh góp ý để sửa/lưu mà không ép kiểm lại. |
| Sửa | `src/features/articles/evidence.css` | Định kiểu inspector, thao tác sửa và trạng thái claim. |
| Sửa | `backend/tests/knowledge/test_factcheck_m2.py` | Đồng bộ lời nhắc extraction ô bảng, giữ ràng buộc kiểm theo đúng ô. |
| Sửa | `backend/tests/agent/test_n4_writer.py` | Chỉ đổi kỳ vọng sau sửa bài sang review và vô hiệu kiểm chứng cũ. |
| Sửa | `backend/tests/agent/test_supplemental_research.py` | Kiểm verdict, dừng sau hai lượt, consent và tier khi recheck UC4. |
| Thêm | `docs/members/elaine-tran-24/07-uc4-claim-review-and-user-control.md` | Ghi công việc, file thêm/sửa/xóa, mục đích và phạm vi của chính commit này. |

File xóa: không có.
