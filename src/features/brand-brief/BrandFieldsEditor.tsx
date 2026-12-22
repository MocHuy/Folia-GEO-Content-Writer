import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Modal } from "../../components";

const fields = [
  { key: "name", label: "Tên thương hiệu", min: 2, max: 80, rows: 0 },
  { key: "tagline", label: "Khẩu hiệu", min: 0, max: 160, rows: 0 },
  { key: "description", label: "Giới thiệu", min: 10, max: 2000, rows: 3 },
  { key: "audience", label: "Khách hàng mục tiêu", min: 5, max: 1000, rows: 2 },
  { key: "voice", label: "Giọng thương hiệu", min: 5, max: 1000, rows: 2 },
  { key: "forbidden", label: "Từ cấm", min: 0, max: 500, rows: 2 },
] as const;

export type BrandFields = Record<typeof fields[number]["key"], string>;

export function brandFieldsFrom(source: Record<keyof BrandFields, string | string[] | null>): BrandFields {
  return Object.fromEntries(fields.map(({ key }) => {
    const value = source[key];
    return [key, Array.isArray(value) ? value.join("\n") : value ?? ""];
  })) as BrandFields;
}

export function changedBrandFields(values: BrandFields, initial: BrandFields) {
  return Object.fromEntries(fields.flatMap(({ key }) =>
    values[key].trim() === initial[key].trim() ? [] : [[key, values[key].trim()]],
  )) as Partial<BrandFields>;
}

export default function BrandFieldsEditor({ values, onChange, versioned = false }: {
  values: BrandFields;
  onChange: (fields: BrandFields) => void;
  versioned?: boolean;
}) {
  const firstField = useRef<HTMLInputElement>(null);
  useEffect(() => { firstField.current?.focus(); }, []);
  return <div className="brand-fields-editor">
    {fields.map(({ key, label, min, max, rows }) => {
      const props = {
        required: min > 0 && (!versioned || key === "name"),
        minLength: min || undefined,
        maxLength: max,
        value: values[key],
        onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
          onChange({ ...values, [key]: event.target.value }),
      };
      return <label key={key}>{label}
        {rows ? <textarea rows={rows} {...props} /> : <input ref={key === "name" ? firstField : undefined} {...props} />}
        {key === "forbidden" && <small>{versioned ? "Mỗi mục trên một dòng." : "Phân tách bằng dấu phẩy."}</small>}
      </label>;
    })}
  </div>;
}

export function BrandEditForm({ children, dirty, invalid, onCancel, onSave, onDirtyChange, version }: {
  children: ReactNode;
  dirty: boolean;
  invalid?: boolean;
  onCancel: () => void;
  onSave: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
  version?: number;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    onDirtyChange(dirty || busy);
    return () => onDirtyChange(false);
  }, [dirty, busy, onDirtyChange]);

  function review(event: FormEvent) {
    event.preventDefault();
    if (!dirty || invalid || busy) return;
    setError("");
    setConfirming(true);
  }

  async function save() {
    if (busy || invalid || !dirty) return;
    setBusy(true);
    try {
      await onSave();
      setConfirming(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Chưa lưu được hồ sơ.");
    } finally {
      setBusy(false);
    }
  }

  return <form className="brand-edit-form" onSubmit={review}>
    <fieldset className="brand-edit-fields" disabled={busy}>
      <legend className="sr-only">Chỉnh sửa hồ sơ thương hiệu</legend>
      {children}
      <div className="brand-edit-actions">
        <p role="status">{dirty ? "Có thay đổi chưa lưu." : "Chưa có thay đổi."}</p>
        <button type="button" className="button button-secondary" onClick={onCancel}>Hủy</button>
        <button className="button button-primary" disabled={!dirty || invalid}>
          {version !== undefined ? "Lưu bản mới" : "Lưu thay đổi"}
        </button>
      </div>
    </fieldset>
    <Modal open={confirming} onOpenChange={open => { if (!busy) setConfirming(open); }}
      title={version !== undefined ? "Lưu bản hồ sơ mới?" : "Lưu thay đổi hồ sơ?"}
      description={version !== undefined
        ? "Thay đổi sẽ được lưu vào hồ sơ này. Bài viết vẫn dùng bản cũ cho tới khi bạn bấm Dùng hồ sơ này."
        : "Các bài liên quan sẽ cần kiểm tra lại. Bài đã duyệt sẽ quay về chờ duyệt trong Folia."}>
      {error && <p role="alert" className="error-inline">{error}</p>}
      <div className="modal-actions">
        <button type="button" className="button button-secondary" disabled={busy} onClick={() => setConfirming(false)}>Quay lại</button>
        <button type="button" className="button button-primary" disabled={busy} onClick={() => void save()}>
          {busy ? "Đang lưu…" : "Xác nhận lưu"}
        </button>
      </div>
    </Modal>
  </form>;
}
