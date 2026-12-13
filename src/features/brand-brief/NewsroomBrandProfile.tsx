import { useId, useRef, useState } from "react";
import { Pencil } from "lucide-react";
import BrandFieldsEditor, { BrandEditForm, brandFieldsFrom, changedBrandFields, type BrandFields } from "./BrandFieldsEditor";
import PersonaRows, { usePersonaRows } from "./PersonaRows";
import { post } from "../../api";
import { Modal } from "../../components";
import type { Brand } from "../../types";
import type { BriefAnalysisResult } from "./types";
import "./newsroom-brand-profile.css";

export interface NewsroomBrand {
  brand: Brand & { website?: string }; // ui-lint-ignore: TypeScript intersection, not display text.
  brandHash: string;
}

const MIN_PERSONAS = 2;

export default function NewsroomBrandProfile({ workspace, onSaved, onBrief, onEditChange, onUpdate, onDirtyChange }: {
  workspace: NewsroomBrand;
  onSaved: (result: BriefAnalysisResult) => Promise<void>;
  onBrief: () => void;
  onEditChange?: (editing: boolean) => void;
  onUpdate: (fields: BrandFields, expectedBrandHash: string) => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const id = useId();
  const { brand } = workspace;
  const personas = usePersonaRows(brand.personas, MIN_PERSONAS);
  const { rows } = personas;
  const [draft, setDraft] = useState<{ initial: BrandFields; fields: BrandFields; hash: string }>();
  const editButton = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");

  const incomplete = rows.filter(row => !row.name.trim() || !row.need.trim()).length;
  const fields: [string, string | undefined][] = [
    ["Giới thiệu", brand.description],
    ["Khách hàng mục tiêu", brand.audience], ["Giọng thương hiệu", brand.voice],
    ["Khẩu hiệu", brand.tagline], ["Từ cấm", brand.forbidden],
  ];
  const readOnlyFields: [string, string | undefined][] = [
    ["Sản phẩm", brand.products.map(item => item.name).join(", ")], ["Website", brand.website],
  ];

  function startEdit() {
    const initial = brandFieldsFrom(brand);
    setDraft({ initial, fields: initial, hash: workspace.brandHash });
    onEditChange?.(true);
  }

  function finishEdit() {
    setDraft(undefined);
    onEditChange?.(false);
    requestAnimationFrame(() => editButton.current?.focus());
  }

  function review(event: React.FormEvent) {
    event.preventDefault();
    if (draft || busy || incomplete) return;
    setError("");
    setConfirming(true);
  }

  async function save() {
    if (busy || incomplete) return;
    setBusy(true);
    setError("");
    try {
      const result = await post<BriefAnalysisResult>("/brand-profiles/from-workspace", {
        expectedBrandHash: workspace.brandHash,
        personas: rows.map(({ name, need }) => ({ name, need })),
      });
      await onSaved(result);
      setConfirming(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Chưa lưu được hồ sơ.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="brand-profile-view" aria-label="Hồ sơ tòa soạn hiện tại">
    <div className="brand-profile-head">
      <div className="brand-profile-identity"><span>Hồ sơ thương hiệu hiện tại</span><h2>{brand.name}</h2></div>
      <div className="brand-heading-actions">
        <button ref={editButton} type="button" className="button button-secondary" disabled={busy || !!draft} onClick={startEdit}>
          <Pencil size={14} aria-hidden="true" />Chỉnh sửa
        </button>
        <button type="button" className="button button-secondary" disabled={busy || !!draft} onClick={onBrief}>Nhập brief mới</button>
      </div>
    </div>
    <div className="brand-profile-columns">
      <section aria-label="Thông tin hồ sơ">
        {draft ? <BrandEditForm dirty={Object.keys(changedBrandFields(draft.fields, draft.initial)).length > 0}
          onCancel={finishEdit} onDirtyChange={onDirtyChange} onSave={async () => {
            await onUpdate(draft.fields, draft.hash);
            finishEdit();
          }}>
          <BrandFieldsEditor values={draft.fields} onChange={fields => setDraft({ ...draft, fields })} />
        </BrandEditForm> : null}
        <dl className="brand-profile-fields">
          {(draft ? readOnlyFields : [...fields, ...readOnlyFields]).map(([label, value]) => <div key={label}>
            <dt>{label}</dt>
            <dd>{value?.trim() ? value : <span className="brand-profile-empty">Chưa có</span>}</dd>
          </div>)}
        </dl>
      </section>
      <form onSubmit={review} className="brand-profile-personas">
        <div className="brand-personas-heading"><h3>Chân dung khách hàng</h3><span>{rows.length - incomplete}/{rows.length} hoàn tất</span></div>
        <p className="brand-profile-note">Cần ít nhất {MIN_PERSONAS} chân dung. Điền tên hoặc nhãn và nhu cầu của từng người hoặc nhóm.</p>
        <PersonaRows min={MIN_PERSONAS} model={personas} disabled={busy} />
        <div className="brand-profile-actions brand-profile-submit">
          <button className="button button-primary" disabled={!!draft || busy || incomplete > 0}
            aria-describedby={incomplete ? `${id}-hint` : undefined}>Lưu và dùng hồ sơ này</button>
          {incomplete > 0 && <small id={`${id}-hint`}>
            Còn {incomplete} chân dung thiếu tên hoặc nhu cầu.
          </small>}
        </div>
      </form>
    </div>
    <Modal open={confirming} onOpenChange={open => { if (!busy) setConfirming(open); }}
      title="Lưu và dùng hồ sơ này?" description="Hồ sơ thương hiệu của tòa soạn sẽ được lưu thành phiên bản đầu tiên.">
      <p>Hồ sơ này sẽ dùng cho bài viết, câu hỏi và đo độ hiện diện. Các bài liên quan sẽ cần kiểm tra lại khi áp dụng hồ sơ.</p>
      <p>Hồ sơ gồm {rows.length} chân dung khách hàng.</p>
      {error && <p role="alert" className="error-inline">{error}</p>}
      <div className="modal-actions">
        <button type="button" className="button button-secondary" disabled={busy} onClick={() => setConfirming(false)}>Quay lại</button>
        <button type="button" className="button button-primary" disabled={busy} onClick={() => void save()}>
          {busy ? "Đang lưu…" : "Xác nhận lưu"}
        </button>
      </div>
    </Modal>
  </section>;
}
