import { useState } from "react";
import { post } from "../../api";
import BrandFieldsEditor, { BrandEditForm, brandFieldsFrom, changedBrandFields } from "./BrandFieldsEditor";
import PersonaRows, { usePersonaRows } from "./PersonaRows";
import type { BrandProfile, BriefAnalysisResult } from "./types";

export default function BrandProfileEdit({ profile, onCancel, onSaved, onDirtyChange }: {
  profile: BrandProfile;
  onCancel: () => void;
  onSaved: (result: BriefAnalysisResult) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const initial = brandFieldsFrom(profile.attributes);
  const [fields, setFields] = useState(() => initial);
  const personas = usePersonaRows(profile.attributes.personas);
  const attributes: Record<string, unknown> = changedBrandFields(fields, initial);
  if (typeof attributes.forbidden === "string") {
    const terms = attributes.forbidden.split("\n").map(term => term.trim()).filter(Boolean);
    const unique = [...new Set(terms)];
    if (JSON.stringify(unique) === JSON.stringify(profile.attributes.forbidden)) delete attributes.forbidden;
    else attributes.forbidden = unique;
  }
  const rows = personas.rows.map(({ id, name, need }) => ({ id, name: name.trim(), need: need.trim() }));
  if (JSON.stringify(rows) !== JSON.stringify(profile.attributes.personas.map(({ id, name, need }) => ({ id, name, need })))) {
    attributes.personas = rows;
  }

  return <section className="brand-profile-view brand-version-editor" aria-label="Hồ sơ thương hiệu hiện tại">
    <div className="brand-profile-head">
      <h2>Hồ sơ thương hiệu hiện tại</h2>
      <span className="brand-profile-note">Đang sửa · v{profile.version}</span>
    </div>
    <BrandEditForm version={profile.version} dirty={Object.keys(attributes).length > 0}
      invalid={rows.some(row => !row.name || !row.need)} onCancel={onCancel} onDirtyChange={onDirtyChange}
      onSave={async () => {
        const path = `/brand-profiles/${encodeURIComponent(profile.id)}/versions/${profile.version}/edit`;
        onSaved(await post<BriefAnalysisResult>(path, { attributes }));
      }}>
      <div className="brand-profile-columns">
        <section aria-label="Thông tin hồ sơ">
          <BrandFieldsEditor versioned values={fields} onChange={setFields} />
        </section>
        <section className="brand-profile-personas" aria-label="Chân dung khách hàng">
          <h3>Chân dung khách hàng</h3>
          <p className="brand-profile-note">Cần ít nhất một chân dung để tạo câu hỏi.</p>
          <PersonaRows min={0} model={personas} disabled={false} />
        </section>
      </div>
    </BrandEditForm>
  </section>;
}
