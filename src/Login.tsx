import { useState, type FormEvent } from "react";
import { ArrowRight, Loader2, LockKeyhole, WifiOff } from "lucide-react";
import BrandMark from "./BrandMark";
import { post } from "./api";

import type { User } from "./auth";
export type { User } from "./auth";

export default function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isConnectionError, setIsConnectionError] = useState(false);
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError("");
    setIsConnectionError(false);
    try {
      onLogin(await post<User>("/auth/login", { username, password }));
    } catch (cause) {
      const msg = cause instanceof Error ? cause.message : "Không đăng nhập được.";
      if (
        msg.includes("Không kết nối") ||
        msg.includes("Failed to fetch") ||
        msg.includes("NetworkError") ||
        msg.includes("Máy chủ chưa sẵn sàng")
      ) {
        setIsConnectionError(true);
        setError("Không thể kết nối máy chủ backend. Vui lòng kiểm tra backend FastAPI đang chạy trên cổng 3001.");
      } else if (
        msg.includes("401") ||
        msg.toLowerCase().includes("unauthorized") ||
        msg.toLowerCase().includes("mật khẩu") ||
        msg.toLowerCase().includes("tài khoản")
      ) {
        setIsConnectionError(false);
        setError("Sai tên tài khoản hoặc mật khẩu. Hãy kiểm tra lại thông tin đăng nhập.");
      } else {
        setIsConnectionError(false);
        setError(msg);
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <main className="login-page">
      <section className="login-panel" aria-labelledby="login-title">
        <div className="login-wordmark"><BrandMark /><strong>Folio</strong></div>
        <div className="login-kicker"><LockKeyhole size={15} /> Không gian biên tập</div>
        <h1 id="login-title">Đăng nhập</h1>
        <p>Đăng nhập để vào không gian làm việc của bạn.</p>
        <form onSubmit={submit}>
          <label htmlFor="login-username">Tài khoản</label>
          <input
            id="login-username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            autoFocus
            disabled={pending}
          />
          <label htmlFor="login-password">Mật khẩu</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            disabled={pending}
          />
          {error && (
            <div className={`login-error ${isConnectionError ? "login-error-connection" : ""}`} role="alert">
              {isConnectionError && <WifiOff size={15} />}
              <span>{error}</span>
            </div>
          )}
          <button className="button button-primary" type="submit" disabled={pending}>
            {pending ? (
              <>
                <Loader2 size={16} className="spin" /> Đang kiểm tra…
              </>
            ) : (
              <>
                Vào workspace <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>
        <div className="login-demo-accounts">
          <strong>Tài khoản demo cục bộ</strong>
          <p><code>writer</code> · <code>reviewer</code> · <code>admin</code></p>
          <span>Mật khẩu chung: <code>123</code></span>
        </div>
      </section>
    </main>
  );
}
