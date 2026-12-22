import { useState, type FormEvent } from 'react';
import { ApiError, post } from '../../api';
import './password-security.css';

export const MIN_PASSWORD_LENGTH = 8;
export const passwordLength = (value: string) => Array.from(value).length;

export function passwordPolicyError(value: string): string {
  const length = passwordLength(value);
  if (length < MIN_PASSWORD_LENGTH || length > 1000) return 'Mật khẩu mới cần tối thiểu 8 ký tự.';
  if (!/\p{Lu}/u.test(value)) return 'Mật khẩu mới cần ít nhất 1 chữ in hoa.';
  if (!/[\p{P}\p{S}]/u.test(value)) return 'Mật khẩu mới cần ít nhất 1 ký tự đặc biệt, ví dụ @, ! hoặc $.';
  const lowered = value.toLowerCase().trim();
  if (new Set(lowered).size < 3 || /^(.{1,4})\1+$/u.test(lowered)) return 'Mật khẩu quá phổ biến hoặc lặp lại. Hãy dùng một cụm từ dài khó đoán.';
  return '';
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 429) {
    const seconds = (error.payload as { retryAfter?: number })?.retryAfter;
    return seconds ? `Đã thử quá nhiều lần. Thử lại sau khoảng ${Math.ceil(seconds / 60)} phút.` : error.message;
  }
  return error instanceof Error ? error.message : 'Chưa thực hiện được thao tác.';
}

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [notice, setNotice] = useState('');
  return <section className="password-security" aria-label="Mã khôi phục tài khoản">
    <h2>Lưu mã khôi phục</h2>
    <p>Mỗi mã chỉ dùng một lần để đặt lại mật khẩu. Bộ mã này chỉ hiển thị lúc cấp; hãy lưu ở nơi riêng tư.
      Tạo bộ mới hoặc khôi phục tài khoản sẽ vô hiệu hóa bộ cũ.</p>
    <ul className="recovery-codes">{codes.map(code => <li key={code}><code>{code}</code></li>)}</ul>
    <div className="password-actions">
      <button type="button" className="button button-secondary" onClick={async () => {
        try { await navigator.clipboard.writeText(codes.join('\n')); setNotice('Đã sao chép mã.'); }
        catch { setNotice('Hãy chọn mã và sao chép thủ công.'); }
      }}>Sao chép mã</button>
      <button type="button" className="button button-primary" onClick={onDone}>Đã lưu mã, tiếp tục</button>
    </div>
    {notice && <p role="status">{notice}</p>}
  </section>;
}

function NewPasswordFields({ value, confirm, onChange, onConfirm, disabled }: {
  value: string; confirm: string; onChange: (value: string) => void; onConfirm: (value: string) => void; disabled: boolean;
}) {
  return <>
    <label>Mật khẩu mới<input type="password" autoComplete="new-password" required minLength={MIN_PASSWORD_LENGTH} maxLength={1000}
      value={value} disabled={disabled} onChange={event => onChange(event.target.value)} /></label>
    <p className="field-hint">Tối thiểu 8 ký tự, có ít nhất 1 chữ in hoa và 1 ký tự đặc biệt như @, ! hoặc $. Khoảng trắng không tính là ký tự đặc biệt.</p>
    <label>Nhập lại mật khẩu mới<input type="password" autoComplete="new-password" required maxLength={1000}
      value={confirm} disabled={disabled} onChange={event => onConfirm(event.target.value)} /></label>
  </>;
}

export function PasswordReset({ onBack }: { onBack: () => void }) {
  const [username, setUsername] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [done, setDone] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    if (password !== confirm) { setError('Mật khẩu không khớp.'); return; }
    const policyError = passwordPolicyError(password);
    if (policyError) { setError(policyError); return; }
    setPending(true); setError('');
    try {
      await post('/auth/reset-password', {
        username: username.trim(), recoveryCode: code, newPassword: password,
      });
      setPassword(''); setConfirm(''); setCode(''); setDone(true);
    } catch (cause) { setError(errorMessage(cause)); }
    finally { setPending(false); }
  }
  if (done) return <section className="password-security" aria-label="Đã đặt lại mật khẩu">
    <h2>Đã đặt lại mật khẩu</h2>
    <p>Mật khẩu mới đã được cập nhật. Bạn có thể đăng nhập ngay bây giờ.</p>
    <div className="password-actions">
      <button type="button" className="button button-primary" onClick={onBack}>Về đăng nhập</button>
    </div>
  </section>;
  return <section className="password-security password-reset" aria-label="Khôi phục mật khẩu">
    <h2>Khôi phục mật khẩu</h2>
    <p>Nhập mã đặt lại do quản trị viên cấp để tạo mật khẩu mới.</p>
    <form className="form-stack" onSubmit={submit}>
      <label>Tài khoản cần khôi phục<input autoComplete="username" required maxLength={32} value={username}
        disabled={pending} onChange={event => setUsername(event.target.value)} /></label>
      <label>Mã đặt lại<input type="password" autoComplete="off" required maxLength={200} value={code}
        disabled={pending} onChange={event => setCode(event.target.value)} /></label>
      <NewPasswordFields value={password} confirm={confirm} onChange={setPassword} onConfirm={setConfirm} disabled={pending} />
      {error && <p role="alert" className="error-inline">{error}</p>}
      <div className="password-actions">
        <button className="button button-primary" disabled={pending}>{pending ? 'Đang khôi phục…' : 'Đặt lại mật khẩu'}</button>
        <button type="button" className="button button-secondary" disabled={pending} onClick={onBack}>Về đăng nhập</button>
      </div>
    </form>
    <p className="password-reset-note">Mã do quản trị viên cấp có hạn 15 phút. Nếu chưa có mã, hãy liên hệ quản trị viên.</p>
  </section>;
}

export function AccountSecuritySettings({ hideHeading = false }: { hideHeading?: boolean } = {}) {
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  async function change(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    if (password !== confirm) { setError('Mật khẩu không khớp.'); return; }
    const policyError = passwordPolicyError(password);
    if (policyError) { setError(policyError); return; }
    setPending(true); setError(''); setNotice('');
    try {
      await post('/auth/change-password', { currentPassword: current, newPassword: password });
      setCurrent(''); setPassword(''); setConfirm('');
      setNotice('Đã đổi mật khẩu. Các phiên đăng nhập cũ đã kết thúc; phiên hiện tại được cấp lại.');
    } catch (cause) { setError(errorMessage(cause)); }
    finally { setPending(false); }
  }
  return <section className="profile-card password-security" aria-label="Bảo mật tài khoản">
    {!hideHeading && <h2>Bảo mật tài khoản</h2>}
    <details><summary>Đổi mật khẩu</summary>
      <form className="form-stack" onSubmit={change}>
        <label>Mật khẩu hiện tại<input type="password" autoComplete="current-password" required maxLength={1000}
          disabled={pending} value={current} onChange={event => setCurrent(event.target.value)} /></label>
        <NewPasswordFields value={password} confirm={confirm} onChange={setPassword} onConfirm={setConfirm} disabled={pending} />
        <button className="button button-primary" disabled={pending}>{pending ? 'Đang xử lý…' : 'Đổi mật khẩu'}</button>
      </form>
    </details>
    {error && <p role="alert" className="error-inline">{error}</p>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}
