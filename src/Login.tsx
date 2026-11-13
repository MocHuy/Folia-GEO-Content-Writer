import { useState, type FormEvent } from "react";
import { ArrowRight, Check, Eye, EyeOff, Loader2, LockKeyhole, WifiOff } from "lucide-react";
import BrandMark, { BrandName } from "./BrandMark";
import { post } from "./api";

import type { User } from "./auth";
export type { User } from "./auth";

const USERNAME_REGEX = /^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$/;

export default function Login({
  onLogin,
  onHome,
  initialRegister = false,
}: {
  onLogin: (user: User) => void;
  onHome: () => void;
  initialRegister?: boolean;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isConnectionError, setIsConnectionError] = useState(false);
  const [pending, setPending] = useState(false);
  const [registering, setRegistering] = useState(initialRegister);
  const [showPassword, setShowPassword] = useState(false);

  const trimmedUsername = username.trim();
  const isUsernameValid = USERNAME_REGEX.test(trimmedUsername);
  const isPasswordValid = password.length >= 8;

  const validateForm = (): string | null => {
    if (!trimmedUsername) {
      return "Vui lòng nhập tên tài khoản.";
    }
    if (registering) {
      if (!isUsernameValid) {
        return "Tên tài khoản cần 3–32 ký tự chữ, số, dấu chấm, gạch dưới hoặc gạch ngang.";
      }
      if (!isPasswordValid) {
        return "Mật khẩu cần ít nhất 8 ký tự.";
      }
    } else {
      if (!password) {
        return "Vui lòng nhập mật khẩu.";
      }
    }
    return null;
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;

    const validationMsg = validateForm();
    if (validationMsg) {
      setError(validationMsg);
      setIsConnectionError(false);
      return;
    }

    setPending(true);
    setError("");
    setIsConnectionError(false);
    try {
      if (registering) await post("/auth/register", { username: trimmedUsername, password });
      onLogin(await post<User>("/auth/login", { username: trimmedUsername, password }));
    } catch (cause) {
      const msg = cause instanceof Error ? cause.message : "Không đăng nhập được.";
      if (
        msg.includes("Không kết nối") ||
        msg.includes("Failed to fetch") ||
        msg.includes("NetworkError") ||
        msg.includes("Máy chủ chưa sẵn sàng")
      ) {
        setIsConnectionError(true);
        setError("Chưa thể kết nối với Folia. Hãy thử lại sau ít phút.");
      } else if (!registering && (
        msg.includes("401") ||
        msg.toLowerCase().includes("unauthorized") ||
        msg.toLowerCase().includes("mật khẩu") ||
        msg.toLowerCase().includes("tài khoản")
      )) {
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
        <button className="text-link" onClick={onHome}>Về trang giới thiệu</button>
        <div className="login-wordmark"><BrandMark /><BrandName /></div>
        <div className="login-kicker"><LockKeyhole size={15} /> Không gian biên tập</div>
        <h1 id="login-title">{registering ? "Tạo tài khoản" : "Đăng nhập"}</h1>
        <p>{registering ? "Tạo tài khoản để bắt đầu với tòa soạn của bạn." : "Đăng nhập để vào không gian làm việc của bạn."}</p>
        <form onSubmit={submit}>
          <label htmlFor="login-username">Tài khoản</label>
          <div className={`login-field-wrap ${registering ? "has-hint" : ""}`}>
            <input
              id="login-username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              autoFocus
              disabled={pending}
            />
          </div>
          {registering && (
            trimmedUsername.length === 0 ? (
              <div className="login-field-hint">3–32 ký tự (chữ, số, dấu chấm, gạch dưới hoặc gạch ngang)</div>
            ) : isUsernameValid ? (
              <div className="login-field-hint is-valid"><Check size={13} /> Tên tài khoản hợp lệ</div>
            ) : (
              <div className="login-field-hint is-warn">Bắt đầu bằng chữ/số, 3–32 ký tự không dấu</div>
            )
          )}

          <label htmlFor="login-password">Mật khẩu</label>
          <div className={`login-input-wrap ${registering ? "has-hint" : ""}`}>
            <input
              id="login-password"
              type={showPassword ? "text" : "password"}
              autoComplete={registering ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              disabled={pending}
            />
            <button
              type="button"
              className="login-pw-toggle"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              title={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              tabIndex={-1}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {registering && (
            password.length === 0 ? (
              <div className="login-field-hint">Tối thiểu 8 ký tự</div>
            ) : isPasswordValid ? (
              <div className="login-field-hint is-valid"><Check size={13} /> Đã đủ độ dài tối thiểu ({password.length} ký tự)</div>
            ) : (
              <div className="login-field-hint is-warn">Cần thêm {8 - password.length} ký tự nữa</div>
            )
          )}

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
                {registering ? "Tạo tài khoản" : "Đăng nhập"} <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>
        <div className="login-switch">
          <span>{registering ? "Đã có tài khoản?" : "Chưa có tài khoản?"}</span>
          <button
            type="button"
            className="login-switch-action"
            onClick={() => {
              setRegistering(!registering);
              setError("");
              setShowPassword(false);
            }}
            aria-label={registering ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}
          >
            {registering ? "Đăng nhập" : "Đăng ký"}
          </button>
        </div>
      </section>
    </main>
  );
}
