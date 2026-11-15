# Project Overview — Folio GEO Content Studio (SE373)

Dự án: **Folio GEO Content Writer Agent**  
Môn học: **SE373 - Kỹ nghệ Tác tử (Agentic Engineering)**  
Giảng viên hướng dẫn: Đại học Công nghệ Thông tin (UIT) - ĐHQG-HCM

---

## 1. Mục tiêu và Bối cảnh Đề tài

### Bối cảnh: Kỷ nguyên Tìm kiếm Tổng hợp (Generative Engine Optimization - GEO)
Trong bối cảnh các công cụ tìm kiếm và trợ lý AI thế hệ mới (Google Gemini Overviews, Perplexity AI, OpenAI Search) thay thế dần danh sách link truyền thống bằng các câu trả lời trực tiếp có tổng hợp trích dẫn (Direct Synthesized Answers), tối ưu hóa SEO truyền thống không còn đủ. Dự án **Folio** phát triển một hệ thống Multi-Agent biên tập nội dung định hướng **GEO (Generative Engine Optimization)** giúp:
- Tối ưu hóa cấu trúc nội dung để mô hình ngôn ngữ lớn (LLM) dễ dàng trích xuất và trích dẫn thông tin (Answer-First Pattern, FAQ, How-To Schema).
- Bảo đảm tính xác thực của thông tin thông qua cơ chế kiểm chứng sự thật độc lập (Fact-Checking với bằng chứng có phân hạng nguồn tin cậy Tier A/B/C).
- Quản trị an toàn luồng xuất bản (Publishing Governance) với chốt chặn Server Approval Gate tuyệt đối, không cho phép nội dung sai lệch hoặc giả mạo được tự động công khai.

---

## 2. Danh sách 11 Use Case Chính thức của Đề tài

Toàn bộ 11 Use Case dưới đây được ánh xạ chuẩn từ hồ sơ môn học ([`docs/TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf`](../TongQuanDoAn/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf)):

| Mã UC | Tên Use Case | Phân hệ Nghiệp vụ (Domain) | Thành viên Phụ trách Chính | Mảng K Phủ |
|---|---|---|---|---|
| **UC-01** | Phân tích thương hiệu và sinh tập prompt | Brand & Visibility | Đặng Bá Đông (`donguit2006`) | K1 (Model & Agent Loop) |
| **UC-02** | Nghiên cứu nguồn và kho tri thức | Knowledge & Verification | Trần Ánh Dương (`elaine-tran-24`) | K2 (Tool use), K3 (RAG), K8 (Security) |
| **UC-03** | Dàn ý và viết bài GEO | Authoring & Refresh | Võ Thị Xuân Quỳnh (`wuindapoet`) | K1 (Model & Output), K2 (Skills) |
| **UC-04** | Fact-checker (Kiểm chứng sự thật) | Knowledge & Verification | Trần Ánh Dương (`elaine-tran-24`) | K3 (RAG), K6 (Multi-agent), K7 (Verification) |
| **UC-05** | Editor SEO-GEO độc lập | Editorial & Lifecycle | Lai Mộc Huy (`MocHuy`) | K6 (Multi-agent), K7 (Evaluation) |
| **UC-06** | Schema markup JSON-LD | Publishing & Governance | Nguyễn Hữu Nghĩa (`huunghiac`) | K1 (Structured output), K7 (Verification) |
| **UC-07** | Đo AI Visibility | Brand & Visibility | Đặng Bá Đông (`donguit2006`) | K2 (Tool use), K4 (Memory), K7 (Verification) |
| **UC-08** | Làm mới bài cũ (Refresh) | Authoring & Refresh | Võ Thị Xuân Quỳnh (`wuindapoet`) | K3 (RAG), K5 (Human-in-the-loop) |
| **UC-09** | Lịch nội dung và bộ nhớ dài hạn | Editorial & Lifecycle | Lai Mộc Huy (`MocHuy`) | K4 (State & Memory), K5 (Workflow) |
| **UC-10** | Duyệt và xuất bản WordPress | Publishing & Governance | Nguyễn Hữu Nghĩa (`huunghiac`) | K5 (Human-in-the-loop), K8 (Security) |
| **UC-11** | Model Context Protocol (MCP) | Publishing & Governance | Nguyễn Hữu Nghĩa (`huunghiac`) | K6 (Interoperability), K8 (Observability) |

---

## 3. Kiến trúc Hệ thống Tổng quan

Hệ thống được thiết kế theo 5 Domain nghiệp vụ và 1 Platform Foundation:
1. **Brand & Visibility:** Nghiên cứu đối tượng, lập chiến lược nội dung và đo lường sự hiện diện thương hiệu.
2. **Knowledge & Verification:** Thu thập, lưu trữ snapshot nguồn bất biến, lập chỉ mục Hybrid RAG và kiểm chứng sự thật từng claim.
3. **Authoring & Refresh:** Tác tử lập dàn ý và viết bài văn phong tự nhiên, có cấu trúc trích dẫn và khả năng tái sinh theo phản hồi.
4. **Editorial & Lifecycle:** Kiểm định độc lập 15 tiêu chuẩn chất lượng SEO/GEO và quản trị vòng đời bài viết.
5. **Publishing & Governance:** Đóng gói siêu dữ liệu JSON-LD Schema.org, quản trị chốt chặn duyệt bài (Server Gate) và kết nối an toàn với WordPress.
- **Platform Foundation:** Cung cấp kết nối LLM (UIT Provider & Fallbacks), quản lý cơ sở dữ liệu SQLite thread-safe và định nghĩa Contract giao tiếp.

---

## 4. Bảng Phân công Nhân sự

| Thành viên | GitHub Username | Domain Phụ trách Chính | Use Cases Chính |
|---|---|---|---|
| **Lai Mộc Huy** | `MocHuy` | Editorial & Lifecycle, điều phối kỹ thuật | UC-05, UC-09 |
| **Nguyễn Hữu Nghĩa** | `huunghiac` | Publishing & Governance | UC-06, UC-10, UC-11 |
| **Trần Ánh Dương** | `elaine-tran-24` | Knowledge & Verification | UC-02, UC-04 |
| **Võ Thị Xuân Quỳnh** | `wuindapoet` | Authoring & Refresh | UC-03, UC-08 |
| **Đặng Bá Đông** | `donguit2006` | Brand & Visibility | UC-01, UC-07 |

