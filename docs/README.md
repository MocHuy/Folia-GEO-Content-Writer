# Tài liệu Dự án Folio GEO Content Studio (SE373)

Chào mừng bạn đến với kho tài liệu chính quy của dự án **Folio GEO Content Writer Agent** — Đề tài 04 môn **Kỹ nghệ Tác tử (SE373)**.

Hệ thống tài liệu được thiết kế lại toàn diện theo **5 Domain nghiệp vụ**, phân công trách nhiệm rõ ràng cho **5 thành viên**, bảo đảm tính truy vết 1-1 với mã nguồn thực tế và chuẩn bị đầy đủ cho buổi nghiệm thu, bảo vệ trước hội đồng giảng viên.

---

## 1. Bản đồ Điều hướng Tài liệu Nhanh

```text
docs/
├── project/                      # Tổng quan đề tài SE373, mục tiêu, ma trận 11 UC, phủ K1-K8
│   ├── overview.md               # Giới thiệu đề tài, bối cảnh GEO và mục tiêu
│   ├── use-case-matrix.md        # Ma trận 11 Use Case -> Mã nguồn -> Test suite
│   ├── knowledge-coverage-k1-k8.md # Minh chứng phủ trọn vẹn 8 mảng kiến thức K1-K8
│   └── team-coordination-rules.md # Quy tắc phân quyền, quy chuẩn Git và hợp đồng
│
├── platform/                     # Hạ tầng Kỹ thuật Dùng chung (Platform Foundation)
│   ├── llm-gateway.md            # Thiết kế Gateway, UIT Provider (Gemma/Qwen), Token budget
│   ├── storage-engine.md         # Quản lý giao dịch SQLite, khóa đa luồng và snapshot
│   ├── server-approval-gate.md   # Thiết kế chốt chặn an toàn `can_approve()` và binding băm
│   └── contract-specifications.md# Quy chuẩn hợp đồng TypeScript và Pydantic schemas
│
├── domains/                      # 5 Phân hệ Nghiệp vụ Chuyên biệt (Domain-Driven)
│   ├── 01-brand-and-visibility/  # [Nghĩa] UC-01 (Brand & Prompts) và UC-07 (AI Visibility)
│   ├── 02-knowledge-and-verification/ # [Dương] UC-02 (RAG Nguồn) và UC-04 (Fact-Checker)
│   ├── 03-authoring-and-refresh/ # [Quỳnh] UC-03 (Dàn ý & Viết bài) và UC-08 (Làm mới bài)
│   ├── 04-editorial-and-lifecycle/ # [Đông] UC-05 (Editor 15 tiêu chí) và UC-09 (Hàng đợi bài)
│   └── 05-publishing-and-governance/ # [Huy] UC-06 (JSON-LD), UC-10 (WordPress) và UC-11 (MCP)
│
├── phases/                       # Quản lý Tiến độ 3 Giai đoạn Nghiệm thu
│   ├── phase-1-foundation.md     # Nghiệm thu Phase 1: Nền tảng hạ tầng kỹ thuật (Đạt 100%)
│   ├── phase-2-core-capabilities.md # Nghiệm thu Phase 2: Năng lực lõi Agent (Đã có code & test)
│   └── phase-3-defense-ready.md  # Kế hoạch Phase 3: Hoàn thiện dữ liệu đánh giá & Bảo vệ
│
├── members/                      # Không gian Làm việc & Chuẩn bị Bảo vệ Cá nhân (5 Thành viên)
│   ├── MocHuy/                   # Lai Mộc Huy (Domain 5, Platform Gate/Storage, Frontend Lead)
│   ├── huunghiac/                # Nguyễn Hữu Nghĩa (Domain 1, Platform LLM Gateway)
│   ├── elaine-tran-24/           # Trần Ánh Dương (Domain 2, Platform Hybrid Retrieval)
│   ├── wuindapoet/               # Võ Thị Xuân Quỳnh (Domain 3, Platform Agent Workflow)
│   └── donguit2006/              # Đặng Bá Đông (Domain 4, Frontend UI Layout & Styling)
│
├── templates/                    # Biểu mẫu Chuẩn hóa Dùng chung cho Thành viên
│   ├── member-readme-template.md
│   ├── member-progress-template.md
│   ├── member-technical-notes-template.md
│   └── member-demo-script-template.md
│
├── architecture/                 # Tài liệu Phân tích Kỹ thuật & Báo cáo Kiến trúc
└── TongQuanDoAn/                 # Hồ sơ gốc của môn học (Đề bài PDF, Rubric chấm điểm)
```

---

## 2. Bảng Phân công & Sở hữu Nghiệp vụ Chính thức

| Thành viên | GitHub | Domain Chịu trách nhiệm | Use Cases Chính | Hạ tầng Chung Quản lý |
|---|---|---|---|---|
| **Lai Mộc Huy** | `MocHuy` | **5. Publishing & Governance** | **UC-06, UC-10, UC-11** | Storage Engine, Server Approval Gate, Frontend Integration Lead |
| **Nguyễn Hữu Nghĩa** | `huunghiac` | **1. Brand & Visibility** | **UC-01, UC-07** | LLM Gateway & Provider Client |
| **Trần Ánh Dương** | `elaine-tran-24` | **2. Knowledge & Verification** | **UC-02, UC-04** | Hybrid Retrieval Engine (BM25 + Vector + RRF) |
| **Võ Thị Xuân Quỳnh** | `wuindapoet` | **3. Authoring & Refresh** | **UC-03, UC-08** | Agent Workflow Orchestrator Pipeline |
| **Đặng Bá Đông** | `donguit2006` | **4. Editorial & Lifecycle** | **UC-05, UC-09** | Frontend Common UI Layout & Styling System |
