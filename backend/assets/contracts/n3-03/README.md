# Hợp Đồng Dữ Liệu N3.3 — ClaimReport & Fact-checking Interface

Tài liệu đặc tả hợp đồng dữ liệu **N3.3** thuộc cấu phần Nghiên cứu & Kiểm chứng (Research & Verification).

---

## 1. Mục Đích & Phạm Vi Bàn Giao

Hợp đồng `ClaimReport.schema.json` quy định định dạng đầu ra của **Fact-checker Agent (N3.3)** sau khi kiểm chứng bài viết độc lập từ Writer (N4) trên kho tri thức đã thu thập (N3.1 & N3.2).

### Các bên tiêu thụ hợp đồng:
- **N1 (Frontend)**: Hiển thị bảng Claim, Drawer bằng chứng (`EvidenceInspector`), huy hiệu Trust Tier A/B/C, nhãn hành động `keep` / `rewrite` / `remove` và kết nối điều hướng `onLocateClaim`.
- **N4 (Writer & Outline)**: Đọc đối tượng `feedback` từ ClaimReport để thực hiện viết lại bài viết có định hướng ở Round 2 (bỏ số liệu không nguồn, sửa sai lệch năm/đơn vị, chuyển nhận định định tính).
- **N5 (Editor & Publication Gate)**: Kiểm tra điều kiện tiên quyết `summary.passGate == true` và không còn bất kỳ claim số liệu nào mang trạng thái `unverifiable` hoặc `contradicted` trước khi cho phép xuất bản.

---

## 2. Các Trường Cốt Lõi Của ClaimReport

| Trường | Kiểu | Mô tả |
| :--- | :--- | :--- |
| `id` | `UUID` | Khóa chính của báo cáo kiểm chứng. |
| `articleId` | `string` | ID bài viết được kiểm chứng. |
| `contentVersion` | `integer` | Phiên bản nội dung bài viết tại thời điểm kiểm. |
| `contentHash` | `string` | Mã băm nội dung SHA-256 bảo đảm ràng buộc phiên bản (content-bound). |
| `evidenceHash` | `string` | Mã băm trạng thái kho bằng chứng (evidence-bound). |
| `round` | `1 \| 2` | Vòng kiểm chứng (tối đa 2 vòng). |
| `summary` | `object` | Thống kê số lượng theo từng verdict, `passGate` (boolean). |
| `claims` | `array` | Danh sách chi tiết các khẳng định nguyên tử đã kiểm chứng. |

### Cấu trúc một ClaimItem:
- `id`: Định danh duy nhất `claim:<digest(unitId+text)>[:24]`.
- `unitId`: Khóa ngoại trỏ về `ContentUnit.id` đã sinh ra claim.
- `claimType`: `"numerical"` | `"quantitative"` | `"comparative"` | `"qualitative"`.
- `text`: Mệnh đề nguyên tử cần kiểm chứng.
- `location`: Vị trí cấu trúc `{heading, paragraphIndex, sentenceIndex, path, charOffset}`.
- `verdict`: `"supported"` | `"contradicted"` | `"unverifiable"`.
- `abstainReason`: Lý do từ chối phán quyết khi unverifiable (`"no_relevant_sources"`, `"low_retrieval_confidence"`, `"insufficient_evidence_density"`, `"tier_insufficient"`, `"untrusted_evidence"`).
- `action`: Hành động khuyến nghị: `"keep"` | `"rewrite"` | `"remove"`.
- `suggestedCorrection`: Câu sửa gợi ý cụ thể khi cần `rewrite`.
- `checks`: Kết quả kiểm tra 4 khía cạnh `{subject, predicate, quantity, scope}` (boolean).
- `evidence`: Danh sách các bằng chứng độc lập trích từ snapshot (`EvidenceItem[]`).
- `explanation`: Lập luận chi tiết của Fact-checker.

---

## 3. Quy Tắc Bằng Chứng & Trust Tier (Policy v2)

1. **Khẳng định số liệu (Numerical Claims)**:
   - Chỉ đạt `verdict = "supported"` khi có **ít nhất 1 nguồn Tier A** HOẶC **ít nhất 2 nguồn Tier B độc lập** (khác domain và khác contentHash).
   - Nếu chỉ có nguồn Tier C $\rightarrow$ Trả về `verdict = "unverifiable"`, `abstainReason = "tier_insufficient"`, `action = "rewrite"`.
2. **Sai lệch mốc năm hoặc đơn vị**:
   - Nếu bằng chứng khác mốc năm (e.g. 2021 vs 2024) hoặc khác đơn vị đo $\rightarrow$ Trả về `checks.scope = false` hoặc `checks.quantity = false`, `verdict = "contradicted"`.
3. **Tính toàn vẹn của trích dẫn (Strict Snapshot Grounding)**:
   - Mọi `quote` trong `evidence` phải là chuỗi con chính xác tại `[startOffset:endOffset]` của `SourceSnapshot.content`.

