import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "../../api";
import "./delete-newsroom.css";

type DeletionPreview = {
  name: string;
  articles: number;
  sources: number;
  calendars: number;
  measurements: number;
  members: number;
  invitations: number;
  blockers: string[];
};

export default function DeleteNewsroom({ newsroomId, onDeleted }: {
  newsroomId: string;
  onDeleted: (storagePending: boolean) => void;
}) {
  const endpoint = `/newsrooms/${newsroomId}`;
  const [step, setStep] = useState(0);
  const [preview, setPreview] = useState<DeletionPreview>();
  const [understood, setUnderstood] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const passwordField = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (step) heading.current?.focus();
  }, [step]);

  async function loadPreview() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      setPreview(await api<DeletionPreview>(`${endpoint}/deletion`));
      setStep(1);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function moveTo(next: number) {
    setStep(next);
    setError("");
    setName("");
    setPassword("");
    if (next <= 1) setUnderstood(false);
  }

  const ready = !!preview && name === preview.name && password.length > 0;
  async function remove(event: FormEvent) {
    event.preventDefault();
    if (busy || !ready || step !== 3) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<{ storagePending: boolean }>(endpoint, {
        method: "DELETE", body: JSON.stringify({ confirmName: name, password }),
      });
      onDeleted(result.storagePending);
    } catch (cause) {
      setError((cause as Error).message);
      if (cause instanceof ApiError && cause.status === 403) {
        setPassword("");
        requestAnimationFrame(() => passwordField.current?.focus());
      }
    } finally {
      setBusy(false);
    }
  }

  const counts = preview && [
    ["Bài viết", preview.articles], ["Nguồn tài liệu", preview.sources],
    ["Lịch nội dung", preview.calendars], ["Lần đo độ hiện diện", preview.measurements],
    ["Thành viên khác", preview.members], ["Lời mời đang chờ", preview.invitations],
  ] as const;

  return (
    <div className="newsroom-deletion">
      {step > 0 && <p className="newsroom-deletion-step">Bước {step}/3</p>}
      <h2 tabIndex={-1} ref={heading}>{[
        "Xóa tòa soạn", "Dữ liệu sẽ bị xóa", "Xác nhận hậu quả", "Xác thực để xóa tòa soạn",
      ][step]}</h2>
      {step === 0 && <p>Xóa vĩnh viễn tòa soạn và dữ liệu của tòa soạn trong Folia. Không thể khôi phục.</p>}
      {step === 1 && preview && <>
        <p>Tòa soạn <strong>{preview.name}</strong> sẽ bị xóa khỏi Folia.</p>
        <dl className="newsroom-deletion-counts">
          {counts?.map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}
        </dl>
        <p>Hồ sơ thương hiệu, bộ câu hỏi, lịch sử duyệt và dữ liệu kết nối WordPress trong Folia cũng sẽ bị xóa.</p>
        {!!preview.blockers.length && <div className="error-inline" role="alert">
          <strong>Chưa thể xóa tòa soạn.</strong>
          <ul>{preview.blockers.map(blocker => <li key={blocker}>{blocker}</li>)}</ul>
        </div>}
      </>}
      {step === 2 && <>
        <p>Thao tác này không thể hoàn tác. Thành viên sẽ mất quyền truy cập. Bài đã đăng trên WordPress sẽ không bị xóa.</p>
        <label className="newsroom-deletion-check">
          <input type="checkbox" checked={understood} onChange={event => setUnderstood(event.target.checked)} />
          Tôi hiểu rằng dữ liệu trong Folia không thể khôi phục.
        </label>
      </>}
      {error && <p role="alert" className="error-inline">{error}</p>}
      {step === 3 ? <form className="form-stack" onSubmit={remove}>
        <p>Nhập đúng tên <strong>{preview?.name}</strong> và mật khẩu tài khoản Folia.</p>
        <label>Tên tòa soạn
          <input value={name} onChange={event => setName(event.target.value)} autoComplete="off" spellCheck={false} readOnly={busy} required />
        </label>
        <label>Mật khẩu
          <input type="password" ref={passwordField} value={password} onChange={event => setPassword(event.target.value)} autoComplete="current-password" readOnly={busy} required />
        </label>
        <div className="newsroom-deletion-actions">
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => moveTo(2)}>Quay lại</button>
          <button type="submit" className="button newsroom-delete-button" disabled={busy || !ready}>
            {busy ? "Đang xóa…" : "Xóa vĩnh viễn tòa soạn"}
          </button>
        </div>
      </form> : <div className="newsroom-deletion-actions">
        {step > 0 && <button type="button" className="button button-secondary" disabled={busy} onClick={() => moveTo(step - 1)}>
          {step === 1 ? "Hủy" : "Quay lại"}
        </button>}
        {step === 0 || (step === 1 && !!preview?.blockers.length)
          ? <button type="button" className="button newsroom-delete-button" disabled={busy} onClick={() => void loadPreview()}>
              {busy ? "Đang kiểm tra…" : step === 0 ? "Xóa tòa soạn" : "Kiểm tra lại"}
            </button>
          : <button type="button" className="button button-primary" disabled={step === 2 && !understood} onClick={() => moveTo(step + 1)}>Tiếp tục</button>}
      </div>}
    </div>
  );
}
