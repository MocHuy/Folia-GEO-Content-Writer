// Lucian UX/UI Prompt #403 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#403
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, Check, Loader2, WifiOff } from "lucide-react";
import BrandMark, { BrandName } from "../../BrandMark";
import { ApiError, post } from "../../api";
import type { User } from "../../auth";

const USERNAME_REGEX = /^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$/;
type FieldName = "username" | "password";
type LoginError = { message: string; field?: FieldName; connection?: boolean; credentials?: boolean };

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
  const [error, setError] = useState<LoginError | null>(null);
  const [pending, setPending] = useState(false);
  const [signedIn, setSignedIn] = useState<User | null>(null);
  const [registering, setRegistering] = useState(initialRegister);
  const [showPassword, setShowPassword] = useState(false);
  const usernameInput = useRef<HTMLInputElement>(null);
  const passwordInput = useRef<HTMLInputElement>(null);
  const submitButton = useRef<HTMLButtonElement>(null);

  const trimmedUsername = username.trim();
  const isUsernameValid = USERNAME_REGEX.test(trimmedUsername);
  const isPasswordValid = password.length >= 8;
  const showUsernameHint = registering && !(error?.field === "username" && isUsernameValid);
  const isBusy = pending || !!signedIn;
  const statusText = signedIn ? "Đăng nhập thành công" : pending ? "Đang kiểm tra…" : "";
  const actionText = registering ? "Tạo tài khoản" : "Đăng nhập";

  useEffect(() => {
    if (!error) return;
    const target = error.field === "username"
      ? usernameInput.current
      : error.field === "password" ? passwordInput.current : submitButton.current;
    target?.focus({ preventScroll: true });
  }, [error]);

  useEffect(() => {
    if (!signedIn) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = window.setTimeout(() => onLogin(signedIn), reducedMotion ? 180 : 500);
    return () => window.clearTimeout(timer);
  }, [onLogin, signedIn]);

  const validateForm = (): LoginError | null => {
    if (!trimmedUsername) return { field: "username", message: "Vui lòng nhập tên tài khoản." };
    if (registering && !isUsernameValid) {
      return { field: "username", message: "Tên tài khoản cần 3–32 ký tự chữ, số, dấu chấm, gạch dưới hoặc gạch ngang." };
    }
    if (!password && !registering) return { field: "password", message: "Vui lòng nhập mật khẩu." };
    if (registering && !isPasswordValid) return { field: "password", message: "Mật khẩu cần ít nhất 8 ký tự." };
    return null;
  };

  function describeField(field: FieldName) {
    const showHint = field === "username" ? showUsernameHint : registering;
    return [showHint && `login-${field}-hint`, error?.field === field && "login-error"]
      .filter(Boolean).join(" ") || undefined;
  }

  function clearFieldError(field: FieldName) {
    if (error?.field === field || error?.credentials) setError(null);
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isBusy) return;

    const validationError = validateForm();
    setError(validationError);
    if (validationError) return;

    setPending(true);
    const credentials = { username: trimmedUsername, password };
    try {
      if (registering) await post("/auth/register", credentials);
      setSignedIn(await post<User>("/auth/login", credentials));
      setShowPassword(false);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Không đăng nhập được.";
      if (cause instanceof ApiError && cause.status === 401) {
        setError({
          field: "password",
          credentials: true,
          message: "Sai tên tài khoản hoặc mật khẩu. Hãy kiểm tra lại thông tin đăng nhập.",
        });
      } else if (cause instanceof ApiError && cause.status === 409 && registering) {
        setError({ field: "username", message });
      } else if (message.includes("Không kết nối") || message.includes("Máy chủ chưa sẵn sàng")) {
        setError({ connection: true, message: "Chưa thể kết nối với Folia. Hãy thử lại sau ít phút." });
      } else {
        setError({ message });
      }
    } finally {
      setPending(false);
    }
  };

  const baseUrl = import.meta.env.BASE_URL;

  return (
    <main className="login-page">
      <div className="login-bg-decor" aria-hidden="true">
        <img
          className="login-bg-botanical"
          src={`${baseUrl}landing-pages/folia-foreground/editorial-botanical-left.webp`}
          alt=""
          decoding="async"
        />
        <img
          className="login-bg-coffee"
          src={`${baseUrl}landing-pages/folia-foreground/coffee-cup-notebook.webp`}
          alt=""
          decoding="async"
        />
      </div>

      <div className="login-spread">
        <aside className="login-editorial" aria-label="Giới thiệu tòa soạn Folia">
          <div className="login-editorial-top">
            <span className="login-editorial-kicker">Folia · GEO Content Writer Agent</span>
            <span className="login-editorial-rule" aria-hidden="true" />
          </div>

          <figure className="login-editorial-figure">
            <img
              src={`${baseUrl}images/folia-editorial-research.webp`}
              alt="Bàn nghiên cứu và biên tập bài viết có trích dẫn của Folia"
              decoding="async"
            />
            <figcaption>Tòa soạn biên tập có căn cứ · AI hỗ trợ, con người duyệt</figcaption>
          </figure>

          <h2 className="login-editorial-headline">
            Viết có căn cứ. Để thương hiệu được tìm thấy.
          </h2>

          <ol className="login-editorial-pillars">
            <li>
              <span className="login-pillar-num">01</span>
              <div>
                <strong>Kho tri thức có trích dẫn</strong>
                <p>Mọi số liệu và khẳng định đều đối chiếu về nguồn đã lưu.</p>
              </div>
            </li>
            <li>
              <span className="login-pillar-num">02</span>
              <div>
                <strong>Kiểm chứng &amp; tối ưu GEO</strong>
                <p>Fact-checker và Editor rà soát giọng văn, cấu trúc trước khi trình duyệt.</p>
              </div>
            </li>
            <li>
              <span className="login-pillar-num">03</span>
              <div>
                <strong>Con người duyệt bản cuối</strong>
                <p>Theo dõi phiên bản và xác nhận rõ ràng trước khi xuất bản.</p>
              </div>
            </li>
          </ol>
        </aside>

        <section className="login-panel" aria-labelledby="login-title">
          <header className="login-header">
            <div className="login-wordmark"><BrandMark /><BrandName /></div>
            <button className="login-home-link" type="button" onClick={onHome} disabled={isBusy}>
              <ArrowLeft size={14} aria-hidden="true" /> Về trang giới thiệu
            </button>
          </header>
          <p className="login-kicker">{registering ? "Khởi tạo tòa soạn" : "Không gian biên tập"}</p>
          <h1 id="login-title">{actionText}</h1>
          <p className="login-subtitle">{registering ? "Tạo tài khoản để bắt đầu với tòa soạn của bạn." : "Đăng nhập để vào không gian làm việc của bạn."}</p>
          <form className="login-form" onSubmit={submit} noValidate>
            <div className="login-field-group">
              <div className="login-field" data-invalid={error?.field === "username" || undefined}>
                <input
                  id="login-username"
                  name="username"
                  ref={usernameInput}
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder=" "
                  value={username}
                  onChange={(event) => {
                    setUsername(event.target.value);
                    clearFieldError("username");
                  }}
                  aria-invalid={error?.field === "username" || undefined}
                  aria-describedby={describeField("username")}
                  required
                  autoFocus
                  disabled={isBusy}
                />
                <label htmlFor="login-username">Tài khoản</label>
              </div>
              {showUsernameHint && (
                <div id="login-username-hint" className={`login-field-hint${trimmedUsername ? isUsernameValid ? " is-valid" : " is-warn" : ""}`}>
                  {isUsernameValid && <Check size={13} aria-hidden="true" />}
                  {isUsernameValid ? "Tên tài khoản hợp lệ" : trimmedUsername
                    ? "Bắt đầu bằng chữ/số, 3–32 ký tự không dấu"
                    : "3–32 ký tự (chữ, số, dấu chấm, gạch dưới hoặc gạch ngang)"}
                </div>
              )}
            </div>

            <div className="login-field-group">
              <div className="login-field login-password-field" data-invalid={error?.field === "password" || undefined}>
                <input
                  id="login-password"
                  name="password"
                  ref={passwordInput}
                  type={showPassword ? "text" : "password"}
                  autoComplete={registering ? "new-password" : "current-password"}
                  placeholder=" "
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    clearFieldError("password");
                  }}
                  aria-invalid={error?.field === "password" || undefined}
                  aria-describedby={describeField("password")}
                  required
                  disabled={isBusy}
                />
                <label htmlFor="login-password">Mật khẩu</label>
                <button
                  type="button"
                  className="login-pw-toggle"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label="Hiện mật khẩu"
                  aria-pressed={showPassword}
                  title={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  disabled={isBusy}
                >
                  <svg viewBox="0 0 20 20" aria-hidden="true">
                    <g className="login-eye-open">
                      <path d="M2 10s3-5.2 8-5.2S18 10 18 10s-3 5.2-8 5.2S2 10 2 10z" />
                      <circle cx="10" cy="10" r="2.4" />
                    </g>
                    <path className="login-eye-closed" d="M3 10.4c2 2.4 4.4 3.4 7 3.4s5-1 7-3.4M6 13l-1 1.6M10 14v1.8M14 13l1 1.6" />
                  </svg>
                </button>
              </div>
              {registering && (
                <div id="login-password-hint" className={`login-field-hint${password ? isPasswordValid ? " is-valid" : " is-warn" : ""}`}>
                  {isPasswordValid && <Check size={13} aria-hidden="true" />}
                  {isPasswordValid ? `Đã đủ độ dài tối thiểu (${password.length} ký tự)` : password
                    ? `Cần thêm ${8 - password.length} ký tự nữa`
                    : "Tối thiểu 8 ký tự"}
                </div>
              )}
            </div>

            <div id="login-error" className={`login-error${error?.connection ? " login-error-connection" : ""}`} role="alert">
              {error?.connection && <WifiOff size={16} aria-hidden="true" />}
              {error && <span>{error.message}</span>}
            </div>
            <button
              className="login-submit"
              type="submit"
              ref={submitButton}
              data-state={signedIn ? "success" : pending ? "pending" : "ready"}
              aria-label={statusText || undefined}
              aria-busy={pending}
              disabled={isBusy}
            >
              <span>{actionText} <ArrowRight size={16} aria-hidden="true" /></span>
              <Loader2 className="login-submit-spinner" size={20} aria-hidden="true" />
              <svg className="login-submit-check" viewBox="0 0 22 22" aria-hidden="true">
                <path d="M5.5 11.5l4 4L17 7.5" />
              </svg>
            </button>
            <p className="sr-only" role="status">{statusText}</p>
          </form>
          <div className="login-switch">
            <span>{registering ? "Đã có tài khoản?" : "Chưa có tài khoản?"}</span>
            <button
              type="button"
              className="login-switch-action"
              onClick={() => {
                setRegistering(!registering);
                setError(null);
                setShowPassword(false);
              }}
              aria-label={registering ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}
              disabled={isBusy}
            >
              {registering ? "Đăng nhập" : "Đăng ký"}
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}
