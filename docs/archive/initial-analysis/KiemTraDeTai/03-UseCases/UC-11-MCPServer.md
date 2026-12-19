# UC-11 - Đóng gói công cụ nội dung thành MCP server

Ngày đối chiếu: 27/10/2026. Nguồn: [PDF đề tài, trang 17-18](../../../doc/2026-10-06_de_tai_04_geo_content_writer_agent.md.pdf). Mảng chính: **K6 - Multi-agent/MCP; K8 - Security, observability**. PDF ghi bản nháp v1; ưu tiên rubric v3 khi khác nhau. Không quy đổi nhận định này thành điểm UC.

> Mục 2 đến 5 ghi hiện trạng tại ngày đối chiếu, không phải kết quả demo hiện tại. Xem [Đợt E: kịch bản và bảng bằng chứng UC-11](../../../members/huunghiac/E-mcp.md) để biết phần đã kiểm qua MCP và giới hạn còn lại.

## 1. Yêu cầu của đề

Nhóm đóng gói hệ thống thành MCP server tên ví dụ `geo-tools`:

| Loại | Giao diện đề yêu cầu |
| --- | --- |
| Tools | `kb_search`, `fetch_url`, `check_similarity`, `validate_schema`, `wp_create_draft`. |
| Resources | Brand profile, style guide/brand voice, allowlist. |
| Scope `read` | Tra cứu. |
| Scope `research` | Thêm quyền `fetch_url`. |
| Scope `cms_draft` | Thêm quyền `wp_create_draft`. |

Agent của nhóm phải dùng công cụ qua **MCP client**, thay cho gọi hàm trực tiếp. Fact-checker/Editor chỉ được cấp `read`/`research`. Phải demo một **MCP client bên ngoài** kết nối được. Schema interface của từng tool/resource và kiểm quyền ở phía server là phần bắt buộc; HTTP API thông thường không tự trở thành MCP server.

## 2. Repo hiện có gì liên quan

| Cấu phần có thể tái sử dụng | Bằng chứng | Giới hạn |
| --- | --- | --- |
| Tra cứu và tải nguồn | [retrieval.py](../../../backend/agent/retrieval.py), [research.py](../../../backend/domains/knowledge/research.py), [research_fetch.py](../../../backend/domains/knowledge/research_fetch.py). | Là hàm Python và HTTP routes, chưa đăng ký MCP tool hoặc được gọi qua MCP client. |
| Allowlist/timeout/robots | `PageFetcher` kiểm URL phía server, gồm redirect và IP công khai. | Có bảo vệ công cụ nguồn, nhưng chưa chứng minh boundary tương ứng qua MCP protocol/client. |
| Dữ liệu làm resource | [profile.json](../../../data/brand/profile.json), [brand-voice](../../../backend/assets/skills/brand-voice/SKILL.md), `DEFAULT_DOMAINS` trong `research_fetch.py`. | Chưa có resource URI/schema/handler của MCP. |
| Quyền đọc giới hạn | `assert_read_tool` trong `retrieval.py` chỉ chấp nhận `kb_search/evidence_lookup`; provider từ chối `tool_calls` trong [provider.py](../../../backend/llm/provider.py). | Chưa có authenticated MCP scope `read/research/cms_draft`. Workflow hiện tự gọi retrieval/provider bằng hàm trực tiếp. |
| Trace và tránh lộ secret | [events.py](../../../backend/agent/events.py); [wordpress.py](../../../backend/integrations/wordpress/connection.py) giữ token phía server; [test_wordpress.py](../../../backend/tests/integrations/test_wordpress.py) kiểm response/workspace không chứa token. | Chưa có trace/audit từng MCP request/resource response hoặc test secret qua MCP. |

Không thấy MCP server entry point, transport/handshake, tool/resource registration, scope middleware hoặc MCP client trong runtime. [requirements.txt](../../../requirements.txt) và [package.json](../../../package.json) cũng chưa khai báo dependency MCP. Việc thiếu dependency không đủ để kết luận một mình (có thể tự cài protocol), nhưng kết hợp việc không có server/client/interface trong code cho thấy UC chưa được triển khai. `check_similarity`, validator **JSON-LD**, `wp_create_draft` cũng chưa có chức năng hoàn chỉnh để bọc thành tool; JSON Schema output model không phải validator schema markup của UC-06.

## 3. Từng tiêu chí chấp nhận

| # | Yêu cầu gốc | Trạng thái | Bằng chứng và phần thiếu |
| --- | --- | --- | --- |
| 1 | Có mô tả interface, schema từng tool/resource. | **Chưa có cho MCP** | Có model output schemas và Python function interfaces; chưa có danh mục MCP tools/resources và schema protocol tương ứng. |
| 2 | Client `read` gọi `wp_create_draft` bị từ chối. | **Chưa có** | Chưa có scope MCP hoặc tool tạo draft WordPress; `assert_read_tool` không phải test MCP client bị chặn. |
| 3 | `fetch_url` domain ngoài allowlist bị chặn phía server kể cả client đã kiểm. | **Chưa có trong MCP** | PageFetcher đã kiểm URL trên server và có unit tests; cần expose qua MCP rồi test một client gửi trực tiếp URL cấm, kể cả redirect. |
| 4 | Mọi MCP call có trace và audit log. | **Chưa có** | Trace hiện là sự kiện workflow bài; chưa có request ID/client/tool/scope/result cho MCP calls. |
| 5 | Không resource/tool trả secret. | **Chưa có để nghiệm thu MCP** | Một số API đã được kiểm tránh lộ token, nhưng chưa có MCP surface và test tất cả tool/resource response để xác nhận yêu cầu. |

**Kết quả:** 0/5 tiêu chí UC-11 có đủ hiện vật MCP; các bảo vệ/hàm nội bộ là nền tảng tái sử dụng, chưa được tính thành một MCP implementation.

## 4. Eval case tối thiểu

| Case theo đề | Hiện trạng | Cần có |
| --- | --- | --- |
| Gọi hợp lệ từng tool | Có một số test hàm/API nguồn. | MCP client gọi cả 5 tool, xác nhận schema và kết quả. |
| Gọi vượt quyền | Có guard read-tool nội bộ. | Client scope `read` gọi `wp_create_draft` và bị server từ chối trước side effect. |
| `fetch_url` ngoài allowlist | [test_research.py](../../../backend/tests/knowledge/test_research.py) kiểm PageFetcher/redirect. | Lặp case qua MCP boundary, không dựa vào client tự chặn. |
| Tham số sai schema | Có test output JSON Schema LLM. | MCP tool input sai schema bị từ chối có lỗi đúng contract và không side effect. |
| Client bên ngoài kết nối | Chưa có. | Kết nối từ một MCP client ngoài code nhóm, liệt kê resources/tools và thực hiện lời gọi hợp lệ. |

Không có bộ eval MCP trong [evals](../../../evals/). Kết quả fixture retrieval/injection của [eval.py](../../../backend/tools/evaluations/offline.py) không đo protocol, phân quyền hay interoperability của MCP. Kết quả baseline offline chung xem [mục lục mục 3](../03-DanhSachUseCase.md); không gọi provider để chấm UC này.

## 5. U1/U2/U3 và phần cần làm

- **U1:** chưa có MCP server/client hoặc đủ 5 tools; resources hiện chỉ là file/config.
- **U2:** có allowlist và secret boundaries nội bộ; thiếu scope enforcement trên server, tool/resource contract và observability của MCP.
- **U3:** chưa có năm case bắt buộc, trace MCP hoặc demo client bên ngoài.

Ưu tiên: hoàn thiện các tool nghiệp vụ còn thiếu; chọn transport và tạo MCP entry point; công bố schemas/resources; kiểm quyền từng scope trước thực thi; chuyển agent nội bộ sang MCP client; log/audit có request ID và lọc secret; kiểm đủ năm case cùng client ngoài. Có thể giữ service hàm Python làm lớp nghiệp vụ, nhưng agent phải sử dụng giao diện MCP để đáp ứng cách tích hợp đề yêu cầu.
