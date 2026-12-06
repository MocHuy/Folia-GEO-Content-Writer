# Không gian Làm việc: Trần Ánh Dương

- **GitHub Username:** `elaine-tran-24`
- **Domain Nghiệp vụ Chính:** **2. Knowledge & Verification**
- **Use Cases Phụ trách Chính:**
  - **UC-02:** Nghiên cứu nguồn và kho tri thức (RAG)
  - **UC-04:** Fact-checker (Kiểm chứng sự thật)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Hybrid Retrieval Engine:** [`backend/retrieval/`](../../backend/retrieval/)

---

## Cập nhật UC-02 ngày 05/12/2026

Ba task được bàn giao theo thứ tự commit, đối chiếu với HEAD `5be876c` (`repair source workflow and add free search tool, fix uc2`):

1. [Thêm giai đoạn tìm kiếm tự do trước nghiên cứu trong allowlist](01-search-tu-do.md): cấu hình Google Safe Browsing, quy trình hai giai đoạn, cách chạy và các file liên quan.
2. [Phạm vi kho tri thức theo tòa soạn và bài viết](02-pham-vi-kho-tri-thuc.md): cách ly dữ liệu, tài liệu thương hiệu dùng chung và nguồn ngoài theo bài.
3. [Quản lý nguồn và xem thống kê](03-quan-ly-nguon-thong-ke.md): danh sách URL/domain, chủ đề, phiên bản nguồn, trích dẫn và cách đọc thống kê.
4. [Bổ sung nối luồng nghiên cứu](04-research-integration.md): workflow/API, hoạt động nghiên cứu và dừng/chạy tiếp. Phần sửa xác minh snapshot được giữ trong commit UC04 riêng.
5. [Fallback model khi dịch vụ AI chính lỗi](05-model-fallback.md): điền key/model, cơ chế chuyển provider, test và danh sách file thay đổi.

Mỗi tài liệu ghi thay đổi và lý do so với mốc trên. Ba task chính được chia theo thứ tự; phần nối research được bổ sung ở commit thứ tư. Các lỗi xác minh snapshot phát hiện trong quá trình kiểm tra được sửa bằng commit UC04 riêng. Các file dùng chung được chọn từng hunk; không dùng `git add .`.

**Cấu hình cần bổ sung:** thêm `GOOGLE_SAFE_BROWSING_API_KEY=<key-cua-ban>` vào `.env` của backend để đánh giá domain mới. Có thể liên hệ **elainetran-24** để được hỗ trợ cấu hình. Chỉ commit tên biến/placeholder trong `.env.example`, không commit key thật.

Các ghi chú Bé Mè trong [beme-413-local-changes.md](beme-413-local-changes.md) là ghi chú lịch sử; danh sách stage hiện tại cần đối chiếu diff thực tế, vì một số file dùng chung đã có thêm thay đổi UC-02.

## Giao diện phụ trách

Trang giới thiệu và màn hình đăng nhập. [Trang giới thiệu](../../../src/features/public/Home.tsx) · [Đăng nhập](../../../src/features/public/Login.tsx)

## Bàn giao N6.2

Phạm vi UC-02 và UC-04. Xem [công việc và cách kiểm thử N6](../../project/n6-ban-giao-nghiep-vu.md) và cập nhật [bản đồ mã nguồn của domain](../../domains/02-knowledge-and-verification/README.md).

Ghi một dòng cho mỗi UC khi bàn giao. Nêu bước còn thiếu đối với luồng đang làm dở.

| Use case | Luồng đã rà và phần đã sửa | Thao tác hoặc lệnh kiểm thử và kết quả | PR |
| --- | --- | --- | --- |
| UC-02 | | | |
| UC-04 | | | |

## 1. Bản đồ Mã nguồn Phụ trách

| Thành phần | Vị trí File | Trách nhiệm Nghiệp vụ |
|---|---|---|
| **Web Research & Snapshot** | [`backend/research.py`](../../backend/research.py), [`backend/source_repository.py`](../../backend/source_repository.py) | Cào nội dung web từ allowlist, lưu snapshot nguyên bản bất biến trong SQLite. |
| **Hybrid Search (BM25 + Vector)** | [`backend/retrieval/service.py`](../../backend/retrieval/service.py) | Lập chỉ mục kép, thuật toán Reciprocal Rank Fusion (RRF) để xếp hạng kết quả tối ưu. |
| **Fact-Checker Agent** | [`backend/agent/fact_checker.py`](../../backend/agent/fact_checker.py) | Điều phối quy trình kiểm chứng sự thật cho từng bài viết. |
| **Claim Extraction** | [`backend/agent/claim_extraction.py`](../../backend/agent/claim_extraction.py) | Phân rã bài viết thành các mệnh đề nguyên tử (Atomic Claims). |
| **Evidence Policy** | [`backend/agent/evidence_policy.py`](../../backend/agent/evidence_policy.py) | Phân loại độ tin cậy nguồn theo 3 cấp độ (Tier A/B/C) và xác minh tính hợp lệ của số liệu. |
| **Frontend Knowledge & Fact-Check** | [`src/pages/Knowledge.tsx`](../../src/pages/Knowledge.tsx), [`src/EvidenceInspector.tsx`](../../src/EvidenceInspector.tsx) | Quản lý kho nguồn và panel soi chiếu chứng cứ từng claim. |

---

## 2. Kế hoạch Học tập & Ôn tập Bảo vệ

1. **Hiểu sâu thuật toán Reciprocal Rank Fusion (RRF):** Giải thích công thức tính điểm kết hợp giữa xếp hạng từ khóa BM25 và khoảng cách cosine của Vector search:
   $$RRF\_Score(d) = \sum_{m \in \{BM25, Vector\}} \frac{1}{k + r_m(d)}$$
2. **Hiểu chính sách đối chiếu bằng chứng (Evidence Policy):** Giải thích tại sao số liệu định lượng bắt buộc phải có ít nhất 1 nguồn Tier A hoặc 2 nguồn Tier B độc lập chứng thực.
3. **Cơ chế Snapshot bảo vệ chống Prompt Injection:** Giải thích tại sao phải lưu snapshot thô vào SQLite trước khi đưa vào Agent thay vì để Agent truy cập trực tiếp web sống.

