import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { ApiError, post } from "../../api";
import { roleLabels, type User } from "../../auth";
import { passwordPolicyError } from "./PasswordSecurity";
import { useAvailability } from "./useAvailability";
import { HANDLE_RULES } from "./account-handle";
import OtpCodeInput, { type OtpCodeStatus } from "../../components/OtpCodeInput";

function suggestHandle(name: string) {
  return name.normalize("NFD").replace(/[đĐ]/g, letter => letter === "đ" ? "d" : "D")
    .replace(/[^a-zA-Z0-9]/g, "").slice(0, 30);
}

type Invitation = { email: string; username: string; newsroomName: string; role: "writer" | "reviewer" | "editor_in_chief" };

export default function RegistrationForm({ invitation, onLogin, onSwitch }: {
  invitation?: string;
  onLogin: (user: User) => void;
  onSwitch: (email: string) => void;
}) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [customHandle, setCustomHandle] = useState<string>();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);
  const [handleTouched, setHandleTouched] = useState(false);
  const [emailTouched, setEmailTouched] = useState(false);
  const [visible, setVisible] = useState(false);
  const [code, setCode] = useState("");
  const [otpStatus, setOtpStatus] = useState<OtpCodeStatus>("idle");
  const [otpErrorSeq, setOtpErrorSeq] = useState(0);
  const [sent, setSent] = useState(false);
  const [sentTo, setSentTo] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [room, setRoom] = useState<Invitation>();
  const handle = customHandle ?? suggestHandle(name);
  const handleCheck = useAvailability("username", handle);
  const emailCheck = useAvailability("email", email.trim());
  const passwordError = passwordPolicyError(password);
  const mismatch = !!confirm && confirm !== password;
  const ready = emailCheck.status === "free" && handleCheck.status === "free" && !!name.trim()
    && !passwordError && confirm === password && (!invitation || !!room);

  useEffect(() => {
    if (!invitation) return;
    let active = true;
    post<Invitation>("/auth/invitation", { token: invitation }).then(result => {
      if (!active) return;
      setEmail(result.email);
      setCustomHandle(result.username || undefined);
      setRoom(result);
    }).catch(cause => { if (active) setError(cause.message); });
    return () => { active = false; };
  }, [invitation]);

  useEffect(() => {
    if (!remaining) return;
    const timer = window.setTimeout(() => setRemaining(remaining - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [remaining]);

  async function sendCode() {
    if (busy || remaining || !ready) return;
    setBusy(true);
    setError("");
    try {
      await post("/auth/otp", { email });
      setSentTo(email);
      setCode("");
      setOtpStatus("idle");
      setSent(true);
      setRemaining(60);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!sent && sentTo === email && ready) { setSent(true); return; }
    if (!sent) return sendCode();
    if (!ready || busy || code.length !== 6) return;
    setBusy(true);
    setOtpStatus("busy");
    setError("");
    try {
      await post("/auth/register", { email, username: handle, displayName: name.trim(), password, otp: code, invitation });
      const loggedInUser = await post<User>("/auth/login", { username: email, password });
      setOtpStatus("success");
      const holdMs = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? 250 : 950;
      await new Promise((resolve) => window.setTimeout(resolve, holdMs));
      onLogin(loggedInUser);
      setPassword(""); setConfirm("");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        setSent(false);
        setOtpStatus("idle");
      } else {
        setOtpStatus("error");
        setOtpErrorSeq((seq) => seq + 1);
      }
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <p className="login-kicker">{room ? "Lời mời cộng tác" : "Tham gia Folia"}</p>
    <h1 id="login-title">{sent ? "Xác thực email" : "Tạo tài khoản"}</h1>
    {room && <p className="registration-invite">Bạn được mời vào <strong>{room.newsroomName}</strong> với vai trò {roleLabels[room.role]}. Mã lời mời đã được điền từ liên kết.</p>}
    <form className="login-form" onSubmit={submit}>
      {!sent ? <>
        <div>
          <div className="login-field">
            <input id="register-email" type="email" autoComplete="email" placeholder=" " required maxLength={254}
              value={email} readOnly={!!invitation} disabled={busy} onBlur={() => setEmailTouched(true)}
              aria-invalid={emailTouched && ['invalid', 'taken'].includes(emailCheck.status) || undefined}
              aria-describedby={emailTouched && !['', 'free', 'checking'].includes(emailCheck.status) ? 'register-email-warning' : undefined}
              onChange={e => { setEmail(e.target.value); setError(""); setRemaining(0); setSentTo(""); }} />
            <label htmlFor="register-email">Email cá nhân</label>
          </div>
          <Availability check={emailCheck} label="Email" touched={emailTouched} id="register-email-warning" />
        </div>
        <div>
          <div className="registration-pair">
            <div className="login-field">
              <input id="register-name" autoComplete="name" maxLength={80} placeholder=" " value={name}
                required disabled={busy} onChange={e => setName(e.target.value)} />
              <label htmlFor="register-name">Tên hiển thị</label>
            </div>
            <div className="login-field registration-handle">
              <input id="login-username" autoComplete="username" maxLength={100} value={handle} placeholder=" "
                autoCapitalize="none" spellCheck={false} onBlur={() => setHandleTouched(true)}
                aria-invalid={handleTouched && ['invalid', 'taken'].includes(handleCheck.status) || undefined}
                aria-describedby={handleTouched && !['', 'free', 'checking'].includes(handleCheck.status) ? 'register-handle-warning' : undefined}
                required disabled={busy} onChange={e => { setCustomHandle(e.target.value.replace(/^@/, "")); setError(""); }} />
              <label htmlFor="login-username">Tên tài khoản</label>
              <span aria-hidden="true">@</span>
            </div>
          </div>
          <Availability check={handleCheck} label="Tên tài khoản" touched={handleTouched} id="register-handle-warning" />
        </div>
        <div>
          <div className="login-field login-password-field" data-invalid={touched && !!passwordError || undefined}>
            <input id="login-password" type={visible ? "text" : "password"} autoComplete="new-password"
              placeholder=" " required minLength={8} maxLength={1000} value={password}
              aria-describedby="register-password-hint" aria-invalid={touched && !!passwordError || undefined}
              disabled={busy} onBlur={() => setTouched(true)} onChange={e => { setPassword(e.target.value); setError(""); }} />
            <label htmlFor="login-password">Mật khẩu</label>
            <button className="login-pw-toggle" type="button" onClick={() => setVisible(!visible)}
              disabled={busy} aria-pressed={visible} aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>{visible ? <EyeOff /> : <Eye />}</button>
          </div>
          <small id="register-password-hint" className="login-field-hint">Tối thiểu 8 ký tự, có ít nhất 1 chữ in hoa và 1 ký tự đặc biệt như @, ! hoặc $. Khoảng trắng không tính là ký tự đặc biệt.</small>
          {touched && passwordError && <p className="login-field-hint is-warn" role="status">{passwordError}</p>}
        </div>
        <div>
          <div className="login-field login-password-field" data-invalid={mismatch || undefined}>
            <input id="register-confirm" type={visible ? "text" : "password"} autoComplete="new-password"
              placeholder=" " required maxLength={1000} value={confirm} disabled={busy}
              aria-invalid={mismatch || undefined} aria-describedby={mismatch ? "register-confirm-error" : undefined}
              onChange={e => { setConfirm(e.target.value); setError(""); }} />
            <label htmlFor="register-confirm">Nhập lại mật khẩu</label>
          </div>
          {mismatch && <p id="register-confirm-error" className="login-field-hint is-warn" role="status">Mật khẩu không khớp.</p>}
        </div>
      </> : <>
        <p className="login-subtitle">Nhập 6 số đã gửi đến <strong>{email}</strong>. Mã có hiệu lực trong 10 phút.</p>
        <OtpCodeInput
          id="register-code"
          label="Mã OTP"
          value={code}
          disabled={busy}
          autoFocus
          required
          status={otpStatus}
          errorSeq={otpErrorSeq}
          errorAnnouncement={error || "Mã OTP chưa đúng"}
          successAnnouncement="Đã xác thực email"
          onChange={(next) => {
            setCode(next);
            if (next) {
              setError("");
              setOtpStatus("idle");
            }
          }}
        />
        <div className="registration-links">
          <button className="login-switch-action" type="button" disabled={busy} onClick={() => { setSent(false); setError(""); setOtpStatus("idle"); }}>Sửa thông tin</button>
          <button className="login-switch-action" type="button" disabled={busy || !!remaining} onClick={sendCode}>
            {remaining ? `Gửi lại sau ${remaining}s` : "Gửi lại mã"}
          </button>
        </div>
      </>}
      {error && <div className="login-error" role="alert">{error}</div>}
      <button className="login-submit" data-state="ready" type="submit" disabled={busy || !ready || (sent && code.length !== 6)}>
        <span>{busy ? "Đang xử lý…" : sent ? "Tạo tài khoản" : sentTo && sentTo === email ? "Nhập mã đã nhận" : "Gửi mã OTP"} <ArrowRight size={16} /></span>
      </button>

    </form>
    <div className="login-switch">Đã có tài khoản?
      <button className="login-switch-action" type="button" disabled={busy} onClick={() => onSwitch(email)}>Đăng nhập</button>
    </div>
  </>;
}

function Availability({ check, label, touched, id }: { check: ReturnType<typeof useAvailability>; label: string; touched: boolean; id: string }) {
  const { status, message, retry } = check;
  if (!touched || !status || status === "free" || status === "checking") return null;
  const hint = label === "Tên tài khoản" && ['invalid', 'taken'].includes(status)
    ? (status === "taken" ? 'Tên tài khoản đã được sử dụng. ' : '') + HANDLE_RULES
    : status === "taken" ? label + " đã được sử dụng" : message || "Nhập địa chỉ email hợp lệ, ví dụ ban@example.com.";
  return <div id={id} role="status" className="login-field-hint registration-availability is-warn">
    <span>{hint}</span>
    {status === "error" && <button type="button" className="login-switch-action" onClick={retry}
      aria-label={`Kiểm tra lại ${label.toLowerCase()}`}>Thử lại</button>}
  </div>;
}
