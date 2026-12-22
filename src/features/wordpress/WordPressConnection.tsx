import { useEffect, useId, useState, type FormEvent } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Link2,
  Loader2,
  Unlink,
} from "lucide-react";
import { api, post } from "../../api";
import { useSlidingIndicator } from "../../components/useSlidingIndicator";
import "./wordpress-connection.css";

interface Connection {
  configured: boolean;
  connected: boolean;
  mode?: "wpcom" | "self_hosted" | null;
  site: { id?: string; name: string; url: string; mode?: "wpcom" | "self_hosted"; username?: string } | null;
  publishSiteUrl?: string;
  publishSiteId?: string;
  allowAnySite?: boolean;
  supportsSelfHosted?: boolean;
  error: string | null;
  sessionOnly: boolean;
}

type ConnectMode = "wpcom" | "self_hosted";

function currentReturnHash() {
  const raw = window.location.hash.replace(/^#\/?/, "").trim();
  return /^[a-zA-Z0-9/_-]{1,200}$/.test(raw) ? raw : "";
}

function broadcastWordPressChanged() {
  window.dispatchEvent(new Event("folio:wordpress-updated"));
}

export default function WordPressConnection({
  readOnly = false,
  notify,
  onConnected,
}: {
  readOnly?: boolean;
  notify?: (message: string) => void;
  onConnected?: () => void;
}) {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [mode, setMode] = useState<ConnectMode>("wpcom");
  const [siteUrl, setSiteUrl] = useState("");
  const [wpUsername, setWpUsername] = useState("");
  const [appPassword, setAppPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tabId = useId();

  const canSelfHosted = connection?.supportsSelfHosted ?? false;
  const activeMode: ConnectMode = !canSelfHosted
    ? "wpcom"
    : !connection?.configured
      ? "self_hosted"
      : mode;

  const indicator = useSlidingIndicator<HTMLDivElement>(
    ".wp-mode-tab.is-active",
    [activeMode, canSelfHosted, connection?.configured, connection?.connected],
  );

  async function load() {
    setError("");
    try {
      const state = await api<Connection>("/wordpress");
      setConnection(state);
      if (!state.configured && state.supportsSelfHosted) {
        setMode("self_hosted");
      }
    } catch (err) {
      setError((err as Error).message || "Chưa tải được trạng thái kết nối WordPress.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function connectWpCom() {
    if (busy || readOnly || !connection || !connection.configured) return;
    setBusy(true);
    setError("");
    try {
      const { authorizationUrl } = await post<{ authorizationUrl: string }>(
        "/wordpress/connect",
        { returnHash: currentReturnHash() },
      );
      window.location.assign(authorizationUrl);
    } catch (err) {
      setError(
        (err as Error).message ||
          "Chưa mở được trang đăng nhập WordPress.com. Hãy thử lại.",
      );
      setBusy(false);
    }
  }

  async function authorizeSiteDirectly(event: FormEvent) {
    event.preventDefault();
    if (busy || readOnly || !siteUrl.trim()) return;
    setBusy(true);
    setError("");
    try {
      const { authorizationUrl } = await post<{ authorizationUrl: string; mode: string }>(
        "/wordpress/connect-site-authorize",
        {
          siteUrl: siteUrl.trim(),
          returnHash: currentReturnHash(),
        },
      );
      window.location.assign(authorizationUrl);
    } catch (err) {
      setError(
        (err as Error).message ||
          "Chưa mở được trang xác nhận liên kết của website WordPress này.",
      );
      setBusy(false);
    }
  }

  async function connectSelfHostedManual(event: FormEvent) {
    event.preventDefault();
    if (busy || readOnly) return;
    setBusy(true);
    setError("");
    try {
      const next = await post<Connection>("/wordpress/connect-site", {
        siteUrl: siteUrl.trim(),
        username: wpUsername.trim(),
        appPassword: appPassword.trim(),
      });
      setConnection(next);
      setAppPassword("");
      setShowPassword(false);
      broadcastWordPressChanged();
      notify?.(`Đã kết nối website ${next.site?.name || next.site?.url || "WordPress"}.`);
      onConnected?.();
    } catch (err) {
      setError(
        (err as Error).message ||
          "Chưa kết nối được website WordPress. Kiểm tra lại địa chỉ và Mật khẩu ứng dụng.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    if (busy || readOnly || !connection?.connected) return;
    setBusy(true);
    setError("");
    try {
      const next = await post<Connection>("/wordpress/disconnect");
      setConnection(next);
      broadcastWordPressChanged();
      notify?.("Đã ngắt kết nối WordPress khỏi tòa soạn.");
      onConnected?.();
    } catch (err) {
      setError((err as Error).message || "Chưa ngắt được kết nối. Hãy thử lại.");
    } finally {
      setBusy(false);
    }
  }

  const statusLabel = !connection
    ? error
      ? "Chưa rõ"
      : "Đang kiểm tra…"
    : connection.connected
      ? "Đã kết nối"
      : "Chưa kết nối";

  const connectedModeLabel =
    connection?.site?.mode === "self_hosted" || connection?.mode === "self_hosted"
      ? "Website WordPress riêng"
      : "WordPress.com";

  return (
    <section
      className="brand-reference-section wordpress-connection wp-card"
      aria-label="Kết nối WordPress"
    >
      <div className="wp-header">
        <div className="wp-title-group">
          <span className="wp-title-icon" aria-hidden="true">
            <Globe size={17} />
          </span>
          <div>
            <h2>Kết nối WordPress</h2>
            <p className="wp-subtitle">
              Liên kết blog để gửi bản nháp hoặc đăng bài trực tiếp từ Folia.
            </p>
          </div>
        </div>
        <span
          className={`wp-pill${connection?.connected ? " is-connected" : ""}`}
          role="status"
        >
          <span className="wp-pill-dot" aria-hidden="true" />
          {statusLabel}
        </span>
      </div>

      {connection?.connected && connection.site && (
        <div className="wp-connected-box">
          <div className="wp-connected-top">
            <div className="wp-connected-info">
              <span className="wp-mode-badge">{connectedModeLabel}</span>
              <strong>{connection.site.name}</strong>
              <a
                className="wp-connected-link"
                href={connection.site.url}
                target="_blank"
                rel="noreferrer"
              >
                <span>{connection.site.url}</span>
                <ArrowUpRight size={13} aria-hidden="true" />
              </a>
            </div>
            {!readOnly && (
              <button
                type="button"
                className="button button-secondary"
                disabled={busy}
                onClick={() => void disconnect()}
              >
                {busy ? (
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                ) : (
                  <Unlink size={15} aria-hidden="true" />
                )}
                Ngắt kết nối
              </button>
            )}
          </div>
          {connection.site.username && (
            <p className="wp-connected-meta">
              Tài khoản liên kết: <strong>{connection.site.username}</strong>
            </p>
          )}
          <p className="wp-connected-meta">
            {connection.sessionOnly
              ? "Kết nối hiện lưu theo phiên máy chủ; khi máy chủ khởi động lại, chủ tòa soạn cần kết nối lại."
              : "Kết nối được lưu mã hóa riêng cho tòa soạn này."}
          </p>
        </div>
      )}

      {connection && !connection.connected && readOnly && (
        <div className="wp-panel">
          <p className="wp-panel-copy">
            Tòa soạn này chưa liên kết website WordPress. Hãy liên hệ chủ tòa soạn để thiết lập kết nối.
          </p>
        </div>
      )}

      {connection && !connection.connected && !readOnly && (
        <>
          {canSelfHosted && connection.configured && (
            <div
              ref={indicator.containerRef}
              className="wp-mode-tabs"
              role="tablist"
              aria-label="Chọn loại website WordPress"
            >
              {indicator.visible && (
                <span
                  aria-hidden="true"
                  className={`wp-mode-indicator${indicator.animated ? " is-animated" : ""}`}
                  style={indicator.style}
                />
              )}
              <button
                id={`${tabId}-wpcom`}
                type="button"
                role="tab"
                aria-selected={activeMode === "wpcom"}
                className={`wp-mode-tab${activeMode === "wpcom" ? " is-active" : ""}`}
                onClick={() => {
                  setError("");
                  setMode("wpcom");
                }}
              >
                <Globe size={14} aria-hidden="true" />
                WordPress.com (Miễn phí)
              </button>
              <button
                id={`${tabId}-self`}
                type="button"
                role="tab"
                aria-selected={activeMode === "self_hosted"}
                className={`wp-mode-tab${activeMode === "self_hosted" ? " is-active" : ""}`}
                onClick={() => {
                  setError("");
                  setMode("self_hosted");
                }}
              >
                <KeyRound size={14} aria-hidden="true" />
                WordPress tên miền riêng
              </button>
            </div>
          )}

          {activeMode === "wpcom" && (
            <div
              className="wp-panel"
              role="tabpanel"
              aria-labelledby={canSelfHosted && connection.configured ? `${tabId}-wpcom` : undefined}
            >
              {connection.configured ? (
                <>
                  <p className="wp-panel-copy">
                    {connection.allowAnySite ? (
                      <>
                        Dành cho mọi blog <strong>WordPress.com</strong> (kể cả gói miễn phí, không cần tạo mật khẩu ứng dụng). Bấm nút bên dưới để mở thẳng trang WordPress.com, chọn blog và bấm <strong>Chấp thuận</strong>.
                      </>
                    ) : (
                      <>
                        Bấm nút bên dưới để mở trang WordPress.com và bấm chấp thuận liên kết cho{" "}
                        <strong>{connection.publishSiteUrl || "website đích"}</strong>.
                      </>
                    )}
                  </p>
                  <div className="wp-actions-row">
                    <button
                      type="button"
                      className="button button-primary"
                      disabled={busy}
                      onClick={() => void connectWpCom()}
                    >
                      {busy ? (
                        <Loader2 size={15} className="spin" aria-hidden="true" />
                      ) : (
                        <Link2 size={15} aria-hidden="true" />
                      )}
                      Liên kết WordPress.com
                    </button>
                  </div>
                </>
              ) : (
                <p className="wp-panel-copy">
                  Liên kết nhanh qua WordPress.com chưa được bật trên máy chủ này.
                  {canSelfHosted
                    ? " Bạn có thể dùng mục WordPress tên miền riêng."
                    : " Quản trị viên cần thiết lập ứng dụng WordPress.com cho Folia."}
                </p>
              )}
            </div>
          )}

          {activeMode === "self_hosted" && canSelfHosted && (
            <div
              className="wp-panel"
              role="tabpanel"
              aria-labelledby={connection.configured ? `${tabId}-self` : undefined}
            >
              <p className="wp-panel-copy">
                Nhập địa chỉ website WordPress tự cài đặt của bạn. Folia sẽ mở thẳng trang xác nhận trên WordPress để bạn bấm <strong>Chấp thuận</strong> (nếu nhập blog <strong>.wordpress.com</strong>, hệ thống tự chuyển sang liên kết miễn phí của WordPress.com).
              </p>
              <form className="wp-form" onSubmit={(e) => void authorizeSiteDirectly(e)}>
                <label className="wp-field">
                  <span>Địa chỉ website</span>
                  <input
                    type="text"
                    inputMode="url"
                    autoComplete="url"
                    placeholder="https://blogcuaban.com"
                    value={siteUrl}
                    onChange={(e) => setSiteUrl(e.target.value)}
                    disabled={busy}
                    required
                  />
                  <span className="wp-field-hint">
                    Chỉ nhập tên miền trang chủ có HTTPS, không kèm /wp-admin.
                  </span>
                </label>

                <div className="wp-actions-row">
                  <button
                    type="submit"
                    className="button button-primary"
                    disabled={busy || !siteUrl.trim()}
                  >
                    {busy ? (
                      <Loader2 size={15} className="spin" aria-hidden="true" />
                    ) : (
                      <ExternalLink size={15} aria-hidden="true" />
                    )}
                    {busy ? "Đang mở trang xác nhận…" : "Mở WordPress để xác nhận liên kết"}
                  </button>
                </div>
              </form>

              <details className="wp-guide">
                <summary>
                  <ChevronRight size={14} aria-hidden="true" />
                  Hoặc nhập Mật khẩu ứng dụng thủ công (dự phòng cho WordPress tự cài)
                </summary>
                <form className="wp-form wp-manual-form" onSubmit={(e) => void connectSelfHostedManual(e)}>
                  <label className="wp-field">
                    <span>Tên đăng nhập WordPress</span>
                    <input
                      type="text"
                      autoComplete="username"
                      placeholder="Ví dụ: admin hoặc banbientap"
                      value={wpUsername}
                      onChange={(e) => setWpUsername(e.target.value)}
                      disabled={busy}
                      required
                    />
                  </label>

                  <label className="wp-field">
                    <span>Mật khẩu ứng dụng (Application Password)</span>
                    <div className="wp-password-wrap">
                      <input
                        type={showPassword ? "text" : "password"}
                        autoComplete="off"
                        placeholder="xxxx xxxx xxxx xxxx xxxx xxxx"
                        value={appPassword}
                        onChange={(e) => setAppPassword(e.target.value)}
                        disabled={busy}
                        required
                      />
                      <button
                        type="button"
                        className="wp-password-toggle"
                        aria-label={showPassword ? "Ẩn mật khẩu ứng dụng" : "Hiện mật khẩu ứng dụng"}
                        onClick={() => setShowPassword((prev) => !prev)}
                      >
                        {showPassword ? <EyeOff size={15} aria-hidden="true" /> : <Eye size={15} aria-hidden="true" />}
                      </button>
                    </div>
                  </label>

                  <div className="wp-actions-row">
                    <button
                      type="submit"
                      className="button button-secondary"
                      disabled={busy || !siteUrl.trim() || !wpUsername.trim() || !appPassword.trim()}
                    >
                      {busy ? (
                        <Loader2 size={15} className="spin" aria-hidden="true" />
                      ) : (
                        <Link2 size={15} aria-hidden="true" />
                      )}
                      Kiểm tra và kết nối thủ công
                    </button>
                  </div>
                </form>
              </details>
            </div>
          )}
        </>
      )}

      {(error || connection?.error) && (
        <p className="error-inline" role="alert">
          {error || connection?.error || "WordPress chưa cấp quyền. Hãy thử kết nối lại."}
        </p>
      )}

      {!connection && error && (
        <button type="button" className="text-link" onClick={() => void load()}>
          Thử lại
        </button>
      )}

      <p className="wp-footnote">
        Mỗi tòa soạn kết nối riêng một website WordPress. Folia không bao giờ tự động đăng bài nếu chưa có xác nhận của bạn.
      </p>
    </section>
  );
}
