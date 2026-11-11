# Không gian Làm việc: Trần Ánh Dương

- **GitHub Username:** `elaine-tran-24`
- **Domain Nghiệp vụ Chính:** **2. Knowledge & Verification**
- **Use Cases Phụ trách Chính:**
  - **UC-02:** Nghiên cứu nguồn và kho tri thức (RAG)
  - **UC-04:** Fact-checker (Kiểm chứng sự thật)
- **Hạ tầng Chung Quản lý (Platform Ownership):**
  - **Hybrid Retrieval Engine:** [`backend/retrieval/`](../../backend/retrieval/)

---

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

