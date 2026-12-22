import { useEffect, useId, useState, type FormEvent } from "react";
import { api, ApiError, post } from "../../api";
import type { User } from "../../auth";
import { Modal } from "../../components";
import OtpCodeInput, { type OtpCodeStatus } from "../../components/OtpCodeInput";
import { HANDLE_RULES, validHandle } from "../public/account-handle";
import { passwordPolicyError } from "../public/PasswordSecurity";

type SettingsProps = {
  user: User;
  onClose: () => void;
  onAccountSaved: (user: User) => void;
  onPasswordSaved: () => void;
};

export default function ProfileSettings({ user, onClose, onAccountSaved, onPasswordSaved }: SettingsProps) {
  const [panel, setPanel] = useState<"profile" | "password">("profile");
  const [busy, setBusy] = useState(false);
  return <Modal open onOpenChange={open => { if (!open && !busy) onClose(); }} title="Cài đặt tài khoản"
    description="Cập nhật thông tin đăng nhập và mật khẩu.">
    <div className="profile-settings-nav" role="group" aria-label="Cài đặt tài khoản">
      <button type="button" aria-pressed={panel === "profile"} disabled={busy} onClick={() => setPanel("profile")}>Hồ sơ</button>
      <button type="button" aria-pressed={panel === "password"} disabled={busy} onClick={() => setPanel("password")}>Đổi mật khẩu</button>
    </div>
    {panel === "profile" ? <EditAccount user={user} busy={busy} setBusy={setBusy}
      onSaved={updated => { onAccountSaved(updated); onClose(); }} />
      : <ChangePassword setBusy={setBusy} onSaved={() => { onPasswordSaved(); onClose(); }} />}
  </Modal>;
}

function EditAccount({ user, onSaved, busy, setBusy }: {
  user: User; onSaved: (user: User) => void; busy: boolean; setBusy: (value: boolean) => void;
}) {
  const id = useId();
  const originalCode = user.accountCode || user.username;
  const [name, setName] = useState(user.displayName || user.username);
  const [code, setCode] = useState(originalCode);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const codeChanged = code.trim() !== originalCode;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (codeChanged && !validHandle(code.trim())) { setError(HANDLE_RULES); return; }
    setBusy(true);
    setError("");
    try {
      const updated = await api<User>("/auth/account", {
        method: "PATCH", body: JSON.stringify({ displayName: name, accountCode: code, ...(codeChanged ? { currentPassword: password } : {}) }),
      });
      onSaved(updated);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form-stack profile-settings-form" onSubmit={save}>
      <label htmlFor={`${id}-name`}>Tên hiển thị</label>
      <input id={`${id}-name`} autoComplete="name" value={name} onChange={e => setName(e.target.value)} required maxLength={80} disabled={busy} />
      <label htmlFor={`${id}-code`}>Mã tài khoản</label>
      <input id={`${id}-code`} autoComplete="username" autoCapitalize="none" spellCheck={false}
        value={code} onChange={e => setCode(e.target.value)} required minLength={1} maxLength={30}
        disabled={busy} />
      {codeChanged && <>
        <label htmlFor={`${id}-password`}>Mật khẩu hiện tại</label>
        <input id={`${id}-password`} type="password" autoComplete="current-password"
          value={password} onChange={e => setPassword(e.target.value)} required maxLength={1000} disabled={busy} />
      </>}
      {error && <p role="alert" className="error-inline">{error}</p>}
      <button className="button button-primary profile-settings-submit" disabled={busy}>{busy ? "Đang lưu…" : "Lưu thay đổi"}</button>
    </form>
  );
}

function ChangePassword({ setBusy, onSaved }: { setBusy: (value: boolean) => void; onSaved: () => void }) {
  const id = useId();
  const [email, setEmail] = useState<string | null>();
  const [oldPassword, setOldPassword] = useState("");
  const [proof, setProof] = useState("");
  const [otp, setOtp] = useState("");
  const [otpStatus, setOtpStatus] = useState<OtpCodeStatus>("idle");
  const [otpErrorSeq, setOtpErrorSeq] = useState(0);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [sent, setSent] = useState(false);
  const [pending, setPending] = useState<"verify" | "send" | "save" | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void api<{ verifiedEmail: string | null }>("/auth/account", { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setEmail(result.verifiedEmail); })
      .catch(cause => { if (!controller.signal.aborted) setError((cause as Error).message); });
    return () => controller.abort();
  }, []);

  function clearVerification() {
    setProof("");
    setSent(false);
    setOtp("");
    setOtpStatus("idle");
  }

  async function verifyCurrentPassword() {
    if (!email || pending || !oldPassword) return;
    setPending("verify");
    setBusy(true);
    setError("");
    try {
      const result = await post<{ proof: string }>("/auth/account/password/verify", { currentPassword: oldPassword });
      setOldPassword("");
      setProof(result.proof);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setPending(null);
      setBusy(false);
    }
  }

  async function sendCode() {
    if (!proof || pending) return;
    setError("");
    setPending("send");
    setBusy(true);
    try {
      await post("/auth/account/password/otp", { proof });
      setOtp("");
      setOtpStatus("idle");
      setSent(true);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 403) clearVerification();
      setError((cause as Error).message);
    } finally {
      setPending(null);
      setBusy(false);
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!proof) { void verifyCurrentPassword(); return; }
    if (!sent || pending || otp.length !== 6) return;
    if (password !== confirm) {
      setError("Hai mật khẩu mới chưa khớp.");
      return;
    }
    const policyError = passwordPolicyError(password);
    if (policyError) { setError(policyError); return; }
    setPending("save");
    setBusy(true);
    setOtpStatus("busy");
    setError("");
    try {
      await post("/auth/account/password", { otp, password, proof });
      setOtpStatus("success");
      const holdMs = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? 250 : 950;
      await new Promise((resolve) => window.setTimeout(resolve, holdMs));
      onSaved();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 403) clearVerification();
      else {
        setOtpStatus("error");
        setOtpErrorSeq((seq) => seq + 1);
      }
      setError((cause as Error).message);
    } finally {
      setPending(null);
      setBusy(false);
    }
  }

  return (
    <form className="form-stack profile-settings-form" onSubmit={save}>
      {email === undefined && !error && <p role="status">Đang kiểm tra email…</p>}
      {email === null && <p>Tài khoản chưa có email đã xác minh để nhận OTP.</p>}
      {email && <>
        {!proof ? <>
          <label htmlFor={`${id}-old`}>Mật khẩu hiện tại</label>
          <input id={`${id}-old`} type="password" autoComplete="current-password" value={oldPassword}
            onChange={e => { setOldPassword(e.target.value); setError(""); }} maxLength={1000} disabled={!!pending} />
          <button type="button" className="button button-secondary profile-settings-submit"
            disabled={!oldPassword || !!pending} onClick={() => void verifyCurrentPassword()}>
            {pending === "verify" ? "Đang kiểm tra…" : "Xác nhận mật khẩu"}
          </button>
        </> : <div className="profile-password-verified">
          <span role="status">Đã xác nhận mật khẩu hiện tại.</span>
          <button type="button" className="text-link" disabled={!!pending} onClick={() => { clearVerification(); setError(""); }}>Nhập lại</button>
        </div>}
        <div className="profile-otp-actions">
          <span><small>Email nhận mã</small><strong>{email}</strong></span>
          <button type="button" className="button button-primary" disabled={!proof || !!pending} onClick={() => void sendCode()}>
            {pending === "send" ? "Đang gửi…" : sent ? "Gửi lại mã" : "Gửi mã OTP"}
          </button>
        </div>
        {sent && <>
          <p role="status">Đã gửi mã 6 số. Kiểm tra hộp thư.</p>
          <OtpCodeInput
            id={`${id}-otp`}
            label="Mã OTP"
            value={otp}
            disabled={!!pending}
            autoFocus
            required
            status={otpStatus}
            errorSeq={otpErrorSeq}
            errorAnnouncement={error || "Mã OTP chưa đúng"}
            successAnnouncement="Đã xác thực mã OTP"
            onChange={(next) => {
              setOtp(next);
              if (next) {
                setError("");
                setOtpStatus("idle");
              }
            }}
          />
          <label htmlFor={`${id}-new`}>Mật khẩu mới</label>
          <input id={`${id}-new`} type="password" autoComplete="new-password" minLength={8} maxLength={1000}
            value={password} onChange={e => setPassword(e.target.value)} required disabled={!!pending} />
          <p className="muted">Tối thiểu 8 ký tự, có chữ in hoa và ký tự đặc biệt.</p>
          <label htmlFor={`${id}-confirm`}>Nhập lại mật khẩu mới</label>
          <input id={`${id}-confirm`} type="password" autoComplete="new-password" minLength={8} maxLength={1000}
            value={confirm} onChange={e => setConfirm(e.target.value)} required disabled={!!pending} />
        </>}
      </>}
      {error && <p role="alert" className="error-inline">{error}</p>}
      {sent && <button className="button button-primary profile-settings-submit" disabled={otp.length !== 6 || !!pending}>
        {pending === "save" ? "Đang đổi…" : "Lưu mật khẩu mới"}
      </button>}
    </form>
  );
}
