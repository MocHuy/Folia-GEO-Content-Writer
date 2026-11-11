# Hướng Dẫn & Điều Hướng N3 — Ingestion, Hybrid Retrieval & Fact-Checking

Tài liệu này đóng vai trò là chỉ mục và bản đồ điều hướng trung tâm cho toàn bộ cấu phần **N3 (Nghiên Cứu, Kho Tri Thức & Kiểm Chứng Bằng Chứng)** gồm các mốc: **N3.1**, **N3.2**, và **N3.3**.

---

## 1. Tổng Quan Cấu Phần N3

N3 chịu trách nhiệm đảm bảo toàn bộ dữ liệu tham khảo, bằng chứng và cơ sở xác thực số liệu trong Folio là trung thực, bất biến, có nguồn gốc rõ ràng (provenance) và ngăn chặn triệt để hiện tượng bịa đặt (hallucination) trước khi bài viết được chuyển sang N4 (Biên tập) và N5 (Xuất bản).

```text
[ N3.1: Ingestion & Snapshots ]
      │ (Fetch, Deduplication, Trust Tiers A/B/C, Raw HTML Sidecars)
      ▼
[ N3.2: Hybrid Retrieval Engine ]
      │ (BM25 Tokenizer Tiếng Việt + Vector Store SQLite + Reciprocal Rank Fusion)
      ▼
[ N3.3: Fact-Checker & Evidence Policy ]
      │ (100% Numerical Recall, Policy 1A / 2B, ClaimReport Schema)
      ▼
[ N1 Frontend (Drawer) / N4 Writer (Feedback loop) / N5 Gate (passGate) ]
```

---

## 2. Bản Đồ Điều Hướng Chi Tiết (N3.1, N3.2, N3.3)

| Phân hệ / Mốc | Nhiệm vụ cốt lõi | Tài liệu kỹ thuật & Hướng dẫn | Contracts & Schemas | Test & Bằng chứng |
| :--- | :--- | :--- | :--- | :--- |
| **N3.1**<br>Thu thập, Snapshot & Bằng chứng | • Fetch trang web an toàn (allowlist, SSRF, robots, timeout 15s)<br>• Snapshot bất biến (SQLite trigger cấm sửa/xóa)<br>• Phát hiện trang trùng (`duplicateOf`)<br>• Phân loại độ tin cậy nguồn (**Trust Tiers A, B, C**)<br>• Lưu trữ Raw HTML Sidecar (`.local/raw-snapshots/`) | • [Tài liệu N3.1](README.md)<br>• [Quy chuẩn Trust Tiers](trust-tiers.md) | • [README Hợp đồng N3.1](../../contracts/n3-01/README.md)<br>• [`SourceRecord`](../../contracts/n3-01/SourceRecord.schema.json)<br>• [`SourceSnapshot`](../../contracts/n3-01/SourceSnapshot.schema.json)<br>• [`EvidenceChunk`](../../contracts/n3-01/EvidenceChunk.schema.json)<br>• [`FetchAttempt`](../../contracts/n3-01/FetchAttempt.schema.json) | • `backend/tests/test_source_snapshots.py`<br>• `backend/tests/test_source_audit.py`<br>• `backend/tests/test_research.py` |
| **N3.2**<br>Truy xuất thông tin lai ghép (Hybrid Retrieval) | • BM25 tokenizer chuyên biệt tiếng Việt (bảo toàn dấu, phân tách mệnh đề clause-bounded)<br>• Vector Search đa nhà cung cấp (Upstage Solar-2, CodeFuse F2LLM, Mock tất định)<br>• SQLite BLOB Vector Store chuẩn hóa L2, cô lập `(chunk_id, model_id)`<br>• Dung hợp xếp hạng nghịch đảo (Reciprocal Rank Fusion - RRF $k=60$)<br>• Chính sách từ chối (`AbstainPolicy`) | • [Đặc tả Hybrid Retrieval](hybrid-retrieval.md)<br>• [Báo cáo bàn giao N3.2](N3.2-handover-report.md) | • Module: `backend/retrieval/`<br>• `backend/retrieval/schemas.py` (`RetrievalScope`, `RetrievalOptions`, `RetrievalResponse`) | • `backend/tests/test_retrieval_*.py` (6 files test)<br>• `evals/retrieval_20_questions.json`<br>• Benchmark: `scripts/benchmark_retrieval_comparison.py`, `scripts/benchmark_vector_store.py` |
| **N3.3**<br>Kiểm chứng & Báo cáo Fact-Check | • Tách khẳng định nguyên tử bảo đảm **100% recall số liệu**<br>• Ràng buộc độ tin cậy (Policy v2: số liệu cần **1 nguồn Tier A** hoặc **2 nguồn Tier B độc lập**)<br>• Báo cáo kiểm chứng `ClaimReport` ràng buộc phiên bản (`contentHash`, `evidenceHash`)<br>• Khuyến nghị hành động `keep` / `rewrite` / `remove` và gợi ý sửa<br>• Cổng duyệt tự động: chặn xuất bản nếu claim số liệu bị `unverifiable` hoặc `contradicted` | • Đang tổng hợp (Xem mục 3 bên dưới) | • [README Hợp đồng N3.3](../../contracts/n3-03/README.md)<br>• [`ClaimReport.schema.json`](../../contracts/n3-03/ClaimReport.schema.json)<br>• Examples: `contracts/n3-03/examples/` | • `backend/tests/test_factcheck_m1.py`<br>• `backend/tests/test_factcheck_m2.py`<br>• `evals/gold_factcheck_40.json` |

---

## 3. Hướng Dẫn Tích Hợp Cho Các Nhóm (N1, N2, N4, N5)

### Cho N1 (Frontend):
- **Trang Nguồn tri thức (`Knowledge.tsx`)**: Hiển thị nhãn Trust Tier (Huy hiệu xanh lá cho Tier A, xanh dương cho Tier B, xám cho Tier C), cờ trùng lặp `duplicateOf` và cảnh báo chất lượng trích xuất.
- **Drawer Bằng chứng (`EvidenceInspector.tsx`)**: Kết nối hiển thị trích dẫn, câu trích gốc trong snapshot, đường dẫn heading (`headingPath`) và vị trí offset chính xác.
- **Báo cáo kiểm chứng bài viết (`ArticleDetail.tsx`)**: Đọc mảng `claims` từ `ClaimReport`, hiển thị trạng thái `supported` / `contradicted` / `unverifiable`, nút bấm `onLocateClaim` cuộn thẳng tới đoạn văn chứa claim, và hiển thị gợi ý sửa bài (`suggestedCorrection`).

### Cho N4 (Writer & Editor):
- **Giai đoạn Dàn ý & Viết bài (Outline & Draft)**: Sử dụng `RetrievalService.retrieve_evidence()` để lấy các chunk bằng chứng có căn cứ, không dùng nguồn ngoài danh sách kiểm duyệt.
- **Vòng sửa bài (Round 2 Loop)**: Khi `ClaimReport.summary.passGate == false`, đọc các claim có hành động `rewrite` (sửa số liệu/câu từ theo gợi ý) hoặc `remove` (loại bỏ khẳng định không thể kiểm chứng).

### Cho N5 (Gate Duyệt & Xuất Bản):
- **Điều kiện tiên quyết cổng xuất bản**: Trước khi tạo `PublishAction` gửi bài lên WordPress, cổng kiểm tra điều kiện:
  1. `claim_report.summary.passGate == true`.
  2. Không có claim nào mang loại `numerical` hoặc `quantitative` bị `unverifiable` hoặc `contradicted`.
  3. `claim_report.contentHash` và `claim_report.evidenceHash` phải khớp với snapshot bài viết và kho tri thức hiện hành.

---

## 4. Chạy Thử Nghiệm & Kiểm Thử Offline

Tất cả các thành phần N3 đều hỗ trợ kiểm thử ngoại tuyến 100% không cần API key và không gọi mạng:

```powershell
# Kích hoạt môi trường
conda activate se373

# Chạy toàn bộ test của N3
pytest backend/tests/test_source_snapshots.py backend/tests/test_source_audit.py backend/tests/test_retrieval_*.py backend/tests/test_factcheck_*.py backend/tests/test_n3_contracts.py

# Đo kiểm tra hiệu năng retrieval
python scripts/benchmark_vector_store.py
python scripts/benchmark_retrieval_comparison.py
```

