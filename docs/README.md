# Tài liệu Dự án Folio GEO Content Studio (SE373)

Cập nhật N5: [luồng duyệt nội dung → JSON-LD → WordPress và kiểm thử trình duyệt](domains/05-publishing-and-governance/publication-v3.md).

Chào mừng bạn đến với kho tài liệu chính quy của dự án **Folio GEO Content Writer Agent** — Đề tài 04 môn **Kỹ nghệ Tác tử (SE373)**.

Hệ thống tài liệu được thiết kế lại toàn diện theo **5 Domain nghiệp vụ**, phân công trách nhiệm rõ ràng cho **5 thành viên**, phân lập **3 tuyến công việc độc lập (Tracks A, B, C)**, bảo đảm tính truy vết 1-1 với mã nguồn thực tế và chuẩn bị đầy đủ cho buổi nghiệm thu, bảo vệ trước hội đồng giảng viên.

---

## 1. Bản đồ Điều hướng Tài liệu Nhanh

```text
docs/
├── architecture/                 # Kiến trúc Kỹ thuật & Lộ trình Tái cấu trúc
│   ├── refactoring-roadmap.md    # Lộ trình tái cấu trúc 6 đợt & Chuyển đổi PostgreSQL
│   ├── overview.md               # Tổng quan kiến trúc hệ thống 4 tầng & 3 Tracks
│   ├── dependencies.md           # Mạng lưới phụ thuộc, coupling hotspots & ranh giới import
│   ├── module-responsibilities.md# Phân định trách nhiệm module, ownership 5 thành viên & debug
│   ├── use-case-map.md           # Bản đồ ánh xạ 11 Use Case -> Mã nguồn -> DB
│   └── llm-providers.md          # Hướng dẫn cấu hình Gateway UIT LLM (Gemma/Qwen) & Solar
│
├── project/                      # Tổng quan đề tài SE373, mục tiêu, ma trận 11 UC, phủ K1-K8
│   ├── overview.md               # Giới thiệu đề tài, bối cảnh GEO và mục tiêu
│   ├── use-case-matrix.md        # Ma trận 11 Use Case -> Mã nguồn -> Test suite
│   ├── knowledge-coverage-k1-k8.md # Minh chứng phủ trọn vẹn 8 mảng kiến thức K1-K8
│   └── team-coordination-rules.md # Quy tắc phân quyền 5 thành viên, Git workflow và hợp đồng
│
├── platform/                     # Hạ tầng Kỹ thuật Dùng chung (Platform Foundation)
│   ├── llm-gateway.md            # Thiết kế Gateway, UIT Provider (Gemma/Qwen), Token budget
│   ├── storage-engine.md         # Báo cáo kiểm toán SQLite (17 bảng, 12 triggers) & Kế hoạch PostgreSQL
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
├── archive/                      # Lưu trữ lịch sử (Ghi chép sprint cũ N2-N5, legacy specs)
└── TongQuanDoAn/                 # Hồ sơ gốc của môn học (Đề bài PDF, Rubric, đề cương và KiemTraDeTai)
```

---

## 2. Bảng Phân công & Sở hữu Nghiệp vụ Chính thức

| Thành viên | GitHub | Domain Chịu trách nhiệm | Use Cases Chính | Hạ tầng Chung Quản lý |
|---|---|---|---|---|
| **Lai Mộc Huy** | `MocHuy` | **5. Publishing & Governance** | **UC-06, UC-10, UC-11** | Storage Engine, Server Approval Gate, Frontend Integration Lead |
| **Nguyễn Hữu Nghĩa** | `huunghiac` | **1. Brand & Visibility** | **UC-01, UC-07** | LLM Gateway & Provider Client |
| **Trần Ánh Dương** | `elaine-tran-24` | **2. Knowledge & Verification** | **UC-02, UC-04** | Hybrid Retrieval Engine (BM25 + Dense Vector + RRF) |
| **Võ Thị Xuân Quỳnh** | `wuindapoet` | **3. Authoring & Refresh** | **UC-03, UC-08** | Agent Workflow Orchestrator Pipeline |
| **Đặng Bá Đông** | `donguit2006` | **4. Editorial & Lifecycle** | **UC-05, UC-09** | Frontend Common UI Layout & Styling System |

---

## 3. Ba Tuyến Công Việc Độc Lập (3 Independent Tracks)

1. **Track A — Repository Architecture Refactoring (6 Đợt Kỹ thuật):**
   - Đợt 1 (Đã xong): Dọn dẹp tài liệu & tập trung hồ sơ đề tài.
   - Đợt 2: Tách module nền tảng, dọn dẹp scripts thử nghiệm & cô lập contracts LLM.
   - Đợt 3: Phân chia FastAPI Domain Routers, loại bỏ catch-all monolithic dispatcher.
   - Đợt 4: Gom cụm 5 Domain packages trong `backend/domains/` với Facade Shims.
   - Đợt 5: Trừu tượng hóa DAL, xây dựng adapter PostgreSQL + Alembic + pgvector cho Production.
   - Đợt 6: Phân chia `src/features/` trên Frontend (chỉ thực hiện sau khi Track B hoàn tất luồng chính).
2. **Track B — Core Use Case Development (Nghiệp vụ Cốt lõi):**
   - Hoàn thiện và ghép nối 8 Use Case chính (01, 02, 03, 04, 05, 06, 07, 10).
   - Tech Lead trực tiếp điều phối `App.tsx`, routing và state management trên Frontend.
3. **Track C — Evaluation & Defense (Thực nghiệm & Bảo vệ):**
   - Xây dựng 4 bộ dataset đánh giá định lượng (40 Prompts, 40 Claims, 20 RAG, 10 Editor).
   - Đo lường AI Visibility, soạn kịch bản demo cho 5 thành viên và chuẩn bị slide bảo vệ.
