import { useState } from "react";
import { RefreshCw, Search } from "lucide-react";
import { post } from "../../api";
import { roleLabels, type User } from "../../auth";
import { PageHeading } from "../../components";
import { useAdminData } from "./useAdminData";

export default function Users({ username }: { username: string }) {
  const { data, error, loading, refresh } = useAdminData<User[]>("/admin/users");
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState("");
  const [recoveryUser, setRecoveryUser] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [recoveryCode, setRecoveryCode] = useState('');
  const [notice, setNotice] = useState<{ message: string; failed?: boolean }>();
  const users = (data ?? []).filter((user) => user.username.toLowerCase().includes(query.trim().toLowerCase()));

  async function revoke(target: string) {
    if (!window.confirm(`Kết thúc tất cả phiên đăng nhập của @${target}?`)) return;
    setPending(target);
    setNotice(undefined);
    try {
      const { revoked } = await post<{ revoked: number }>(`/admin/users/${encodeURIComponent(target)}/revoke-sessions`);
      setNotice({ message: revoked
        ? `Đã kết thúc ${revoked} phiên của @${target}.`
        : `@${target} không có phiên cần kết thúc.` });
    } catch (cause) {
      setNotice({ message: (cause as Error).message, failed: true });
    } finally {
      setPending("");
    }
  }

  return <>
    <PageHeading title="Người dùng" />
    <section className="article-library account-library" aria-label="Tài khoản người dùng">
      <div className="list-toolbar account-toolbar">
        <label className="list-search">
          <Search size={16} />
          <input type="search" aria-label="Tìm tài khoản" placeholder="Tìm tài khoản…" value={query}
            onChange={(event) => setQuery(event.target.value)} />
        </label>
        <span className="admin-count">{loading ? "Đang tải…" : `${users.length} tài khoản`}</span>
        <button type="button" className="button button-secondary" disabled={loading} onClick={refresh}>
          <RefreshCw size={15} /> Tải lại
        </button>
      </div>
      {error && <p role="alert" className="error-inline">{error}</p>}
      {notice && <p role={notice.failed ? "alert" : "status"} className={notice.failed ? "error-inline" : "role-context"}>{notice.message}</p>}
      {recoveryUser && <section className="password-security" aria-label="Cấp mã khôi phục người dùng">
        <h2>Khôi phục tài khoản @{recoveryUser}</h2>
        <p>Chỉ cấp sau khi đã xác minh người yêu cầu. Mã dùng một lần, hết hạn sau 15 phút và thay thế mọi mã cũ của tài khoản.</p>
        {recoveryCode ? <><code>{recoveryCode}</code>
          <p>Chuyển mã cho đúng người đã xác minh qua kênh riêng. Mã không được lưu ở trình duyệt.</p></> :
          <form className="form-stack" onSubmit={async event => {
            event.preventDefault(); if (pending) return;
            setPending(recoveryUser); setNotice(undefined);
            try {
              const result = await post<{ recoveryCode: string }>(`/admin/users/${encodeURIComponent(recoveryUser)}/recovery-code`, { password: adminPassword });
              setRecoveryCode(result.recoveryCode); setAdminPassword('');
            } catch (cause) { setNotice({ message: (cause as Error).message, failed: true }); }
            finally { setPending(''); }
          }}>
            <label>Mật khẩu quản trị viên<input type="password" autoComplete="current-password" required maxLength={1000}
              disabled={!!pending} value={adminPassword} onChange={event => setAdminPassword(event.target.value)} /></label>
            <button className="button button-primary" disabled={!!pending}>Xác minh và cấp mã</button>
          </form>}
        <button type="button" className="button button-secondary" disabled={!!pending}
          onClick={() => { setRecoveryUser(''); setRecoveryCode(''); setAdminPassword(''); }}>Đóng khôi phục</button>
      </section>}
      {!error && data && <div className="table-scroll"><table className="article-table account-table">
        <thead><tr><th scope="col">Tài khoản</th><th scope="col">Vai trò</th><th scope="col">Thao tác</th></tr></thead>
        <tbody>{users.map((user) => <tr key={user.username}>
          <td><strong>{user.username}</strong>{user.username === username && <small className="account-alias">Bạn</small>}</td>
          <td>{roleLabels[user.role]}</td>
          <td>{user.role === "admin" ? "Chưa có" : <button type="button" className="button button-secondary admin-row-action"
            disabled={!!pending} aria-label={`Kết thúc phiên của ${user.username}`}
            onClick={() => void revoke(user.username)}>
            {pending === user.username ? "Đang xử lý…" : "Kết thúc phiên"}
          </button>}{user.role !== 'admin' && <button type="button" className="button button-secondary admin-row-action"
            disabled={!!pending} onClick={() => { setRecoveryUser(user.username); setRecoveryCode(''); setAdminPassword(''); }}>
            Cấp mã khôi phục cho {user.username}
          </button>}</td>
        </tr>)}</tbody>
      </table></div>}
      {!error && data && !users.length && <p className="admin-empty">Không tìm thấy tài khoản.</p>}
    </section>
  </>;
}
