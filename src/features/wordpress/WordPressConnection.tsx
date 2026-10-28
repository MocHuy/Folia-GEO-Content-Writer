import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Link2, Loader2, Unplug } from "lucide-react";
import { api, post } from "../../api";
import { Modal } from "../../components";

interface Connection {
  configured: boolean;
  connected: boolean;
  site: { id: string; name: string; url: string } | null;
  redirectUri: string;
  error: string | null;
  sessionOnly: boolean;
}

export default function WordPressConnection() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [setupOpen, setSetupOpen] = useState(false);
  const connectButton = useRef<HTMLButtonElement>(null);
  const load = async () => {
    try {
      setConnection(await api<Connection>("/wordpress"));
      setError("");
    } catch (err) {
      setError((err as Error).message);
    }
  };
  useEffect(() => {
    void load();
  }, []);

  async function connect() {
    if (!connection?.configured) {
      setSetupOpen(true);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await post<{ authorizationUrl: string }>(
        "/wordpress/connect",
      );
      setBusy(false);
      window.location.assign(result.authorizationUrl);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true);
    setError("");
    try {
      setConnection(await post<Connection>("/wordpress/disconnect"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="brand-reference-section wordpress-connection"
      aria-label="Kết nối WordPress"
    >
      <div className="wordpress-heading">
        <Link2 size={18} aria-hidden="true" />
        <h2>WordPress</h2>
        <span
          className={
            connection?.connected
              ? "wordpress-state connected"
              : "wordpress-state"
          }
        >
          {connection
            ? connection.connected
              ? "Đã kết nối"
              : "Chưa kết nối"
            : "Đang kiểm tra…"}
        </span>
      </div>
      {connection?.site ? (
        <div className="wordpress-site">
          <strong>{connection.site.name}</strong>
          <a href={connection.site.url} target="_blank" rel="noreferrer">
            {connection.site.url} <ArrowUpRight size={13} />
          </a>
          <p>
            Kết nối được giữ trong phiên máy chủ. Khởi động lại Folio sẽ cần kết
            nối lại.
          </p>
        </div>
      ) : (
        <p>Chọn website WordPress.com của bạn để liên kết với workspace.</p>
      )}
      {(error || connection?.error) && (
        <p className="error-inline" role="alert">
          {error || connection?.error}
        </p>
      )}
      <div className="wordpress-actions">
        <button
          type="button"
          className="button button-secondary"
          ref={connectButton}
          disabled={busy || !connection}
          onClick={() => void connect()}
        >
          {busy ? <Loader2 size={15} className="spin" /> : <Link2 size={15} />}
          {connection?.connected ? "Đổi website" : "Kết nối WordPress"}
        </button>
        {connection?.connected && (
          <button
            type="button"
            className="text-link"
            disabled={busy}
            onClick={() => void disconnect()}
          >
            <Unplug size={14} /> Ngắt ở Folio
          </button>
        )}
        {!connection && error && (
          <button
            type="button"
            className="text-link"
            onClick={() => void load()}
          >
            Thử lại
          </button>
        )}
      </div>
      <small>
        Kết nối không tự gửi hay đăng bài. Chức năng xuất bản WordPress chưa
        được bật.
      </small>
      <Modal
        open={setupOpen}
        onOpenChange={setSetupOpen}
        title="Thiết lập WordPress.com"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          connectButton.current?.focus();
        }}
        description="Cấu hình ứng dụng một lần, sau đó kết nối bằng tài khoản WordPress của bạn."
      >
        <ol className="wordpress-setup">
          <li>Tạo website thử nghiệm trên WordPress.com nếu bạn chưa có.</li>
          <li>
            Đăng ký ứng dụng tại{" "}
            <a
              href="https://developer.wordpress.com/apps/"
              target="_blank"
              rel="noreferrer"
            >
              WordPress.com Apps <ArrowUpRight size={13} />
            </a>
            . Nhập Redirect URL đúng như bên dưới.
          </li>
          <li>
            Lưu Client ID và Client Secret vào file <code>.env</code> của
            backend rồi khởi động lại Folio.
          </li>
        </ol>
        <label className="wordpress-callback">
          Redirect URL
          <input
            readOnly
            value={connection?.redirectUri || ""}
            onFocus={(event) => event.currentTarget.select()}
          />
        </label>
        <pre className="wordpress-env">{`WORDPRESS_CLIENT_ID=Client ID của ứng dụng\nWORDPRESS_CLIENT_SECRET=Client Secret của ứng dụng\nWORDPRESS_REDIRECT_URI=${connection?.redirectUri || ""}`}</pre>
        <p className="wordpress-setup-note">
          Không nhập mật khẩu WordPress vào Folio. Bạn sẽ đăng nhập và cấp quyền
          trực tiếp trên WordPress.com.
        </p>
        <button
          type="button"
          className="button button-primary"
          onClick={() => {
            setSetupOpen(false);
            void load();
          }}
        >
          Đã hiểu
        </button>
      </Modal>
    </section>
  );
}
