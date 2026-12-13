import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { ApiError, post } from "../../api";
import { roleLabels, type User } from "../../auth";
import { useAvailability } from "./useAvailability";

function suggestHandle(name: string) {
  return name.normalize("NFD").replace(/[đĐ]/g, letter => letter === "đ" ? "d" : "D")
    .replace(/[^a-zA-Z0-9]/g, "").slice(0, 32);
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
  const [visible, setVisible] = useState(false);
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [sentTo, setSentTo] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [room, setRoom] = useState<Invitation>();
  const handle = customHandle ?? suggestHandle(name);
  const handleCheck = useAvailability("username", handle);
  const emailCheck = useAvailability("email", email.trim());
  const ready = emailCheck.status === "free" && handleCheck.status === "free" && !!name.trim()
    && password.length >= 8 && (!invitation || !!room);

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
    setError("");
    try {
      await post("/auth/register", { email, username: handle, displayName: name.trim(), password, otp: code, invitation });
      onLogin(await post<User>("/auth/login", { username: email, password }));
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) setSent(false);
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
              value={email} readOnly={!!invitation} disabled={busy}
              onChange={e => { setEmail(e.target.value); setError(""); setRemaining(0); setSentTo(""); }} />
            <label htmlFor="register-email">Email cá nhân</label>
          </div>
          <Availability check={emailCheck} label="Email" />
        </div>
        <div>
          <div className="registration-pair">
            <div className="login-field">
              <input id="register-name" autoComplete="name" maxLength={80} placeholder=" " value={name}
                required disabled={busy} onChange={e => setName(e.target.value)} />
              <label htmlFor="register-name">Tên hiển thị</label>
            </div>
            <div className="login-field registration-handle">
              <input id="login-username" autoComplete="username" maxLength={32} value={handle} placeholder=" "
                required disabled={busy} onChange={e => { setCustomHandle(e.target.value.replace(/^@/, "")); setError(""); }} />
              <label htmlFor="login-username">Mã tài khoản</label>
              <span aria-hidden="true">@</span>
            </div>
          </div>
          <small className="login-field-hint">Dùng tên cá nhân hoặc doanh nghiệp. Bạn có thể sửa mã @.</small>
          <Availability check={handleCheck} label="Mã tài khoản" />
        </div>
        <div>
          <div className="login-field login-password-field">
            <input id="login-password" type={visible ? "text" : "password"} autoComplete="new-password"
              placeholder=" " required minLength={8} maxLength={1000} value={password}
              disabled={busy} onChange={e => setPassword(e.target.value)} />
            <label htmlFor="login-password">Mật khẩu</label>
            <button className="login-pw-toggle" type="button" onClick={() => setVisible(!visible)}
              aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>{visible ? <EyeOff /> : <Eye />}</button>
          </div>
          <small className="login-field-hint">Tối thiểu 8 ký tự</small>
        </div>
      </> : <>
        <p className="login-subtitle">Nhập 6 số đã gửi đến <strong>{email}</strong>. Mã có hiệu lực trong 10 phút.</p>
        <div className="login-field">
          <input id="register-code" autoComplete="one-time-code" inputMode="numeric" value={code}
            disabled={busy} autoFocus required placeholder=" " onChange={e => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} />
          <label htmlFor="register-code">Mã OTP</label>
        </div>
        <div className="registration-links">
          <button className="login-switch-action" type="button" disabled={busy} onClick={() => { setSent(false); setError(""); }}>Sửa thông tin</button>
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

function Availability({ check, label }: { check: ReturnType<typeof useAvailability>; label: string }) {
  const { status, message, retry } = check;
  if (!status) return null;
  const hint = status === "checking" ? "Đang kiểm tra…" : status === "free" ? label + " có thể sử dụng"
    : status === "taken" ? label + " đã được sử dụng" : message || (label === "Email"
      ? "Nhập địa chỉ email hợp lệ." : "Mã cần 3-32 ký tự không dấu, bắt đầu bằng chữ hoặc số.");
  return <div role="status" className={`login-field-hint registration-availability ${status === "free" ? "is-valid" : status === "checking" ? "" : "is-warn"}`}>
    <span>{hint}</span>
    {status === "error" && <button type="button" className="login-switch-action" onClick={retry}
      aria-label={`Kiểm tra lại ${label.toLowerCase()}`}>Thử lại</button>}
  </div>;
}
