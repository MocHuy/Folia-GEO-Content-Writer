# Nghiệm thu Phase 2: Năng lực Lõi của Hệ thống Tác tử (Core Capabilities)

Trạng thái: **ĐÃ CÓ CODE & TEST (Chờ hoàn thiện Eval Datasets)**  
Ngày cập nhật: **11/11/2026**

---

## 1. Mục tiêu Cốt lõi của Phase 2

Triển khai và tích hợp hoàn chỉnh các pipeline thông minh của hệ thống tác tử:
1. **Pipeline Phân tích Brand & Sinh Prompt (UC-01):** Trích xuất BrandProfile và sinh 30+ prompt, lọc trùng Cosine Similarity qua Vector Embedding.
2. **Pipeline Hybrid RAG (UC-02):** Kết hợp BM25 + Dense Vector Store + Reciprocal Rank Fusion (RRF) trên kho snapshot nguồn bất biến.
3. **Pipeline Tác tử Viết bài GEO (UC-03):** Lập dàn ý OutlinePlan và sinh bài theo từng batch có trích dẫn nguồn.
4. **Pipeline Fact-Checking (UC-04):** Phân rã claim nguyên tử và đối chiếu nguồn tin cậy theo phân hạng Trust Tier.
5. **Pipeline Editor Độc lập (UC-05):** Kiểm định 15 tiêu chuẩn chất lượng SEO/GEO và chấm điểm bài viết.
6. **Pipeline Đóng gói JSON-LD (UC-06):** Sinh Schema.org Article, FAQPage, HowTo có vòng lặp tự sửa lỗi.
7. **Server Approval Gate & Xuất bản WordPress (UC-10):** Chốt chặn duyệt bài và xuất bản CMS chống trùng lặp.

---

## 2. Tiêu chí Nghiệm thu & Bằng chứng Thực tế

| Pipeline / Chức năng | Hiện vật Mã nguồn & Bằng chứng | Kết quả Test Suite | Trạng thái Đánh giá |
|---|---|---|---|
| **Hybrid RAG & Fact-Checker** | `backend/domains/knowledge/retrieval/service.py`<br>`backend/agent/fact_checker.py` | `test_retrieval_fusion.py` (PASS)<br>`test_factcheck_m1.py` (PASS) | **Đã có code & test** |
| **Writer Agent & Section Batching** | `backend/agent/writer.py`<br>`backend/agent/workflow.py` | `test_n4_writer.py` (PASS)<br>`test_writer_contract.py` (PASS) | **Đã có code & test** |
| **Editor v2 15 Tiêu chí** | `backend/agent/editor.py`<br>`backend/agent/validators.py` | `test_editor_v2.py` (PASS)<br>`test_n4_validation.py` (PASS) | **Đã có code & test** |
| **Server Gate & WordPress** | `backend/agent/content.py`<br>`backend/integrations/wordpress/posts.py` | `test_n5_publication.py` (PASS)<br>`test_wordpress.py` (PASS) | **Đã có code & test** |

---

## 3. Khoảng trống Cần Bổ sung Trước Khi Chuyển Sang Phase 3

Mặc dù 896 tests tự động đã pass toàn bộ, để đạt chuẩn nghiệm thu tuyệt đối trước hội đồng chấm thi môn SE373, nhóm cần hoàn thiện các **Bộ dữ liệu đánh giá thực nghiệm (Evaluation Datasets)**:
- **Tập 40 prompt gán nhãn** phân loại theo 4 search intents (Domain 1).
- **Tập 20 câu hỏi nghiên cứu** đánh giá độ chính xác truy hồi RAG (Domain 2).
- **Tập 40 claims mẫu** bao gồm cả các bẫy số liệu sai để đo lường Precision/Recall của Fact-Checker (Domain 2).
- **Bảng chấm điểm tay trên 10 bài viết mẫu** để đối chiếu với điểm số của Editor Agent (Domain 4).

