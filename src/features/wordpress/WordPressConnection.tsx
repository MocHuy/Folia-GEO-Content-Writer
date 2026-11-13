import { useEffect, useState } from "react";
import { ArrowUpRight, Link2, Loader2 } from "lucide-react";
import { api, post } from "../../api";

interface Connection {
  configured: boolean;
  connected: boolean;
  site: { name: string; url: string } | null;
  publishSiteUrl?: string;
  publishSiteId?: string;
  error: string | null;
  sessionOnly: boolean;
}

export default function WordPressConnection({ readOnly = false }: { readOnly?: boolean }) {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      setConnection(await api<Connection>("/wordpress"));
    } catch {
      setError("Chưa tải được trạng thái WordPress.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function changeConnection() {
    if (busy || readOnly || !connection || (!connection.connected && !connection.configured)) return;
    setBusy(true);
    setError("");
    try {
      if (connection.connected) {
        setConnection(await post<Connection>("/wordpress/disconnect"));
      } else {
        const { authorizationUrl } = await post<{ authorizationUrl: string }>("/wordpress/connect");
        window.location.assign(authorizationUrl);
      }
    } catch {
      setError(connection.connected
        ? "Chưa ngắt được kết nối. Hãy thử lại."
        : "Chưa mở được WordPress. Hãy thử lại hoặc liên hệ quản trị viên.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="brand-reference-section wordpress-connection" aria-label="Kết nối WordPress">
      <div className="wordpress-heading">
        <h2>WordPress</h2>
        <span className={connection?.connected ? "wordpress-state connected" : "wordpress-state"} role="status">
          {connection ? (connection.connected ? "Đã kết nối" : connection.configured ? "Chưa cấp quyền" : "Chưa cấu hình") : (error ? "Chưa rõ" : "Đang kiểm tra…")}
        </span>
      </div>
      {connection?.connected && connection.site && (
        <div className="wordpress-site">
          <strong>{connection.site.name}</strong>
          <a href={connection.site.url} target="_blank" rel="noreferrer">
            {connection.site.url} <ArrowUpRight size={13} aria-hidden="true" />
          </a>
          {connection.sessionOnly && <p>Khi máy chủ khởi động lại, chủ tòa soạn cần kết nối lại.</p>}
        </div>
      )}
      {connection?.configured && !connection.connected && (
        <div className="wordpress-site">
          <p>
            OAuth đã được cấu hình trong hệ thống (.env).
            {connection.publishSiteUrl && (
              <> Website đích: <strong>{connection.publishSiteUrl}</strong>.</>
            )}
            {" "}Bấm nút bên dưới để cấp quyền kết nối WordPress.
          </p>
        </div>
      )}
      {connection && !connection.connected && !connection.configured && (
        <p>Quản trị viên cần thiết lập WordPress cho Folio.</p>
      )}
      {readOnly && connection?.configured && !connection.connected && (
        <p>Liên hệ chủ tòa soạn để kết nối WordPress.</p>
      )}
      {(error || connection?.error) && (
        <p className="error-inline" role="alert">
          {error || connection?.error || "WordPress chưa cấp quyền. Hãy thử kết nối lại."}
        </p>
      )}
      {!readOnly && connection && (connection.connected || connection.configured) && (
        <div className="wordpress-actions">
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => void changeConnection()}>
            {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Link2 size={15} aria-hidden="true" />}
            {connection.connected ? "Ngắt kết nối" : "Kết nối WordPress"}
          </button>
        </div>
      )}
      {!connection && error && (
        <button type="button" className="text-link" onClick={() => void load()}>Thử lại</button>
      )}
      <small>Mỗi tòa soạn cấp quyền riêng. Website được phép đăng do quản trị viên thiết lập chung cho Folio.</small>
    </section>
  );
}
