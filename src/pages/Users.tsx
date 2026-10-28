import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api";
import { roleLabels, type User } from "../auth";
import { PageHeading } from "../components";

export default function Users({ username }: { username: string }) {
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    api<User[]>("/admin/users")
      .then((value) => { if (active) { setUsers(value); setError(""); } })
      .catch((cause: Error) => { if (active) setError(cause.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);
  return <>
    <PageHeading title="Người dùng" />
    <section className="article-library account-library" aria-label="Tài khoản trong workspace">
      <div className="list-toolbar account-toolbar">
        <strong>{loading ? "Đang tải tài khoản…" : `${users.length} tài khoản`}</strong>
        <button className="button button-secondary" disabled={loading} onClick={() => setReload((value) => value + 1)}>
          <RefreshCw size={15} /> Tải lại
        </button>
      </div>
      <p className="role-context">Danh sách tài khoản từ SQLite. Tạo, khóa và đổi vai trò chưa được hỗ trợ.</p>
      {error && <p role="alert" className="error-inline">{error}</p>}
      {!error && <div className="table-scroll"><table className="article-table account-table">
        <thead><tr><th>Tài khoản</th><th>Vai trò</th><th>Phiên hiện tại</th></tr></thead>
        <tbody>{users.map((user) => <tr key={user.username}>
          <td><strong>{user.username}</strong>{user.username === "user" && <small className="account-alias">Tài khoản cũ</small>}</td>
          <td>{roleLabels[user.role]}</td>
          <td>{user.username === username ? "Đang đăng nhập" : "—"}</td>
        </tr>)}</tbody>
      </table></div>}
    </section>
  </>;
}
