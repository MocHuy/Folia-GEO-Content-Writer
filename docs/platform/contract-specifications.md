# Platform Foundation: Quy chuẩn Hợp đồng Giao tiếp (Contract Specifications)

- **Owner kỹ thuật chính:** Lai Mộc Huy (`MocHuy`)
- **Người phối hợp:** Nguyễn Hữu Nghĩa (`huunghiac`), Trần Ánh Dương (`elaine-tran-24`)
- **Mã nguồn triển khai:** [`src/types.ts`](../../src/types.ts), [`backend/agent/schemas.py`](../../backend/agent/schemas.py), [`backend/domains/publishing/contracts.py`](../../backend/domains/publishing/contracts.py), [`backend/assets/contracts/mcp-v1/`](../../backend/assets/contracts/mcp-v1/)

---

## 1. Trách nhiệm và phạm vi kỹ thuật

Tầng Contract đóng vai trò là hợp đồng giao tiếp chặt chẽ giữa Frontend (TypeScript), Backend (Python) và các công cụ MCP:

1. **Frontend Typing ([`src/types.ts`](../../src/types.ts)):** Toàn bộ dữ liệu cốt lõi (`Article`, `BrandProfile`, `Claim`, `EditorReview`, `RefreshProposal`, `Source`, `Workspace`) được định kiểu chặt chẽ trong TypeScript.
2. **Backend JSON Schema & Validation:** Backend dùng JSON Schema chuẩn tại [`backend/agent/schemas.py`](../../backend/agent/schemas.py), [`backend/agent/writer_contracts.py`](../../backend/agent/writer_contracts.py) và [`backend/domains/publishing/contracts.py`](../../backend/domains/publishing/contracts.py) để xác thực payload API và toàn bộ đầu ra JSON từ LLM.
3. **MCP Tool & Resource Contracts:** 5 tools và 3 resources của UC-11 được khai báo tường minh tại [`backend/assets/contracts/mcp-v1/tools.json`](../../backend/assets/contracts/mcp-v1/tools.json) và [`resources.json`](../../backend/assets/contracts/mcp-v1/resources.json).
4. **Kiểm soát phiên bản lạc quan (Optimistic Locking):** Mọi thao tác sửa, duyệt, làm mới hoặc xuất bản đều đối chiếu `contentVersion`/`contentHash`/`revisionId`; nếu lệch phiên bản mới nhất, máy chủ trả về `409 Conflict` để ngăn ghi đè dữ liệu.

## 2. Quy trình cập nhật Contract

1. Khi đổi kiểu dữ liệu trong `src/types.ts`, luôn đồng bộ schema tương ứng tại backend (`schemas.py`, `writer_contracts.py`, `contracts.py`).
2. Chạy kiểm tra tính toàn vẹn trước khi mở PR:
   ```bash
   npm run build
   .venv/bin/python -m pytest backend/tests/agent/test_writer_contract.py backend/tests/agent/test_verification_contract.py -q
   ```
