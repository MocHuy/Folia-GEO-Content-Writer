# Domain 2: Kho Tri thức & Kiểm chứng Sự thật (Knowledge & Verification)

**Thành viên Phụ trách Chính:** Trần Ánh Dương (`elaine-tran-24`)  
**Các Use Case Quản lý:**
- **UC-02:** Nghiên cứu nguồn và kho tri thức (RAG)
- **UC-04:** Fact-checker (Kiểm chứng sự thật)

---

**Bàn giao N6** [N6.2 · Kho tri thức và kiểm chứng](../../project/n6-ban-giao-nghiep-vu.md) · [Báo cáo cá nhân](../../members/elaine-tran-24/README.md)

Khi bàn giao UC-02 và UC-04, cập nhật bản đồ mã nguồn bên dưới và ghi từng thay đổi theo bảng đối chiếu. Ghi rõ phần còn được dùng và đề xuất giữ hoặc bỏ.

| File cũ | Hàm hoặc nghiệp vụ đã thay | File mới và chức năng | Nơi gọi hiện tại | Phần còn dùng hoặc đề xuất bỏ |
| --- | --- | --- | --- | --- |

## 1. Mục tiêu Nghiệp vụ của Domain

Domain này đóng vai trò là "bộ não tri thức" và "lá chắn sự thật" của toàn bộ hệ thống:
1. **Thu thập Nguồn & Lập chỉ mục Hybrid RAG (UC-02):**
   - Thu thập tài liệu từ các nguồn được phép (Allowlist URLs) và lưu vết bất biến dưới dạng **Snapshot nguyên bản** trong SQLite, ngăn chặn tấn công Prompt Injection từ nội dung web rác.
   - Chia đoạn thông minh (Chunking) kèm metadata chi tiết: tiêu đề, tác giả, ngày xuất bản và cấp độ tin cậy (Trust Tier).
   - Cơ chế tìm kiếm lai (Hybrid Retrieval) kết hợp:
     - **BM25 Lexical Search:** Bắt chính xác các từ khóa kỹ thuật, tên riêng, thuật ngữ chuyên ngành.
     - **Dense Vector Search:** Bắt ngữ nghĩa tương đồng theo ngữ cảnh thông qua Embedding.
     - **Reciprocal Rank Fusion (RRF):** Dung hợp điểm số từ hai phương pháp với tham số chuẩn $k=60$ để trả về top kết quả tối ưu nhất.
2. **Fact-Checking & Phân hạng Bằng chứng (UC-04):**
   - Tự động phân tách nội dung bài viết do Writer Agent sinh ra thành các **Mệnh đề nguyên tử (Atomic Claims)** độc lập.
   - Tìm kiếm bằng chứng đối chiếu từ Kho tri thức cho từng mệnh đề.
   - Áp dụng chính sách bằng chứng nghiêm ngặt (Evidence Policy):
     - **Claim Số liệu/Dữ kiện định lượng:** Bắt buộc phải có ít nhất **1 nguồn Tier A** (báo cáo khoa học, cơ quan chính phủ) hoặc **2 nguồn Tier B** độc lập (báo chí uy tín) chứng thực. Nguồn Tier C (blog, diễn đàn) không được coi là bằng chứng hợp lệ cho số liệu.
     - Phân loại trạng thái mệnh đề: `supported` (chứng thực), `refuted/contradicted` (sai lệch/mâu thuẫn), `unverifiable` (không đủ dữ liệu).
   - Xuất bản báo cáo xác thực (`ClaimReport` / `VerificationReport`) làm đầu vào bắt buộc cho Server Approval Gate.

---

## 2. Bản đồ Mã nguồn & Điểm cuối API

| Thành phần | Vị trí File | Chức năng Kỹ thuật |
|---|---|---|
| **Frontend** | `src/pages/Knowledge.tsx`<br>`src/SourceDetails.tsx`<br>`src/EvidenceInspector.tsx` | Quản lý danh mục nguồn, tra cứu snapshot, xem chi tiết từng claim và đoạn trích dẫn chứng cứ |
| **API Endpoints** | `backend/api/workspace.py`<br>`backend/api/articles.py` | `POST /api/research/search`<br>`POST /api/research/fetch`<br>`POST /api/articles/{id}/validate`<br>`GET /api/workspace` |
| **Core Logic** | `backend/research.py`<br>`backend/source_repository.py`<br>`backend/retrieval/service.py`<br>`backend/agent/fact_checker.py`<br>`backend/agent/claim_extraction.py`<br>`backend/agent/evidence_policy.py` | Crawler, snapshot store, thuật toán BM25/Vector/RRF, trích xuất claim nguyên tử, logic đánh giá trust tier |
| **Kiểm thử** | `backend/tests/test_research.py`<br>`backend/tests/test_source_snapshots.py`<br>`backend/tests/test_retrieval_fusion.py`<br>`backend/tests/test_factcheck_m1.py`<br>`backend/tests/test_factcheck_m2.py` | Kiểm thử an toàn web injection, snapshot bất biến, xếp hạng RRF, phát hiện mâu thuẫn số liệu và 40 eval claims mẫu |

---

## 3. Dữ liệu Đánh giá Cần Hoàn thiện (Evaluation Dataset)

- **20 câu hỏi nghiên cứu mẫu (Research Questions):** Dùng để đo lường độ bao phủ và chất lượng tìm kiếm của hệ thống Hybrid Retrieval.
- **40 claims mẫu (bao gồm trap cases - các bẫy số liệu sai lệch):** Dùng để tính toán độ chính xác (Precision) và độ nhạy (Recall) của Fact-Checker Agent.

