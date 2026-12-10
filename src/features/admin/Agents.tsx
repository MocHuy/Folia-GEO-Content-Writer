import { ChevronRight, RefreshCw } from "lucide-react";
import { PageHeading } from "../../components";
import { agentByNode, articleAgents, type ArticleAgent } from "../articles/articleAgents";
import { useAdminData } from "./useAdminData";
import { AgentMascot } from "../articles/AgentMascot";

type AgentStatus = {
  defaultModel: string | null;
  models: string[];
  provider: string | null;
  webSearchConfigured: boolean;
  runningByNode: Record<string, number>;
  failuresByNode: Record<string, number>;
};

const agentRows = [
  ["research", "UC-02"],
  ["curator", "UC-02"],
  ["outline", "UC-03"],
  ["writer", "UC-03"],
  ["check", "UC-04"],
  ["editor", "UC-05"],
] as const;

function countForAgent(counts: Record<string, number>, agent: ArticleAgent) {
  return Object.entries(counts).reduce((total, [node, count]) => total + (agentByNode[node] === agent ? count : 0), 0);
}

export function Agents() {
  const { data, error, loading, refresh } = useAdminData<AgentStatus>("/admin/agents");

  return <section className="article-library account-library" aria-label="Quản lý agent">
    <PageHeading title="Quản lý agent" />
    <div className="list-toolbar account-toolbar">
      <span className="admin-count" role="status">{loading ? "Đang tải…" : data && !error && (
        data.defaultModel ? `Model mặc định · ${data.defaultModel}${data.provider ? ` · ${data.provider}` : ""}` : "Chưa cấu hình model"
      )}</span>
      <button type="button" className="button button-secondary" disabled={loading} onClick={refresh}>
        <RefreshCw size={15} /> Tải lại
      </button>
    </div>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {data && !error && <>
      <p className="role-context admin-agent-config">
        <span><strong>Tìm nguồn web</strong> · {data.webSearchConfigured ? "Đã cấu hình" : "Chưa cấu hình"}</span>
        {data.models.length > 1 && <span><strong>Model có thể chọn</strong> · {data.models.join(", ")}</span>}
      </p>
      <div className="table-scroll">
        <table className="article-table account-table admin-agent-table">
          <thead><tr>
            <th scope="col">Agent</th><th scope="col">Nhiệm vụ</th><th scope="col">Bài đang xử lý</th>
            <th scope="col">Lỗi gần đây</th><th scope="col">Đánh giá</th>
          </tr></thead>
          <tbody>{agentRows.map(([id, uc]) => {
            const { name, role } = articleAgents[id];
            const running = countForAgent(data.runningByNode, id);
            const failures = countForAgent(data.failuresByNode, id);
            return <tr key={id}>
              <th scope="row">
                <span className="admin-agent-name">
                  <AgentMascot agent={id} size={32} className="admin-agent-avatar" working={running > 0} />
                  {name}
                </span>
              </th>
              <td>{role}</td>
              <td className={running ? "admin-pass" : undefined}>{running}</td>
              <td className={failures ? "admin-fail" : undefined}>{failures}</td>
              <td><a className="admin-agent-evaluation" href={`#admin/evaluations/${uc}`} aria-label={`Xem đánh giá ${uc} của ${name}`}>
                {uc}<ChevronRight size={15} aria-hidden="true" />
              </a></td>
            </tr>;
          })}</tbody>
        </table>
      </div>
      <p className="role-context">Số bài đang xử lý tính tại thời điểm tải. Số lỗi lấy từ nhật ký gần đây.</p>
    </>}
  </section>;
}
