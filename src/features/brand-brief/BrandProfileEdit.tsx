import { useState } from "react";
import { post } from "../../api";
import BrandFieldsEditor, { BrandEditForm, brandFieldsFrom, changedBrandFields } from "./BrandFieldsEditor";
import PersonaRows, { usePersonaRows } from "./PersonaRows";
import type { BrandProfile, BriefAnalysisResult } from "./types";

type Competitor = BrandProfile["attributes"]["competitors"][number];

function competitorText(rows: Omit<Competitor, "id">[]) {
  return rows.map(row => row.aliases.length ? `${row.name}: ${row.aliases.join(", ")}` : row.name).join("\n");
}

// One competitor per line, aliases after a colon. Known names keep their ID and citation.
function parseCompetitors(text: string, previous: Competitor[]) {
  return text.split("\n").map(line => line.trim()).filter(Boolean).map(line => {
    const [name, ...rest] = line.split(":");
    const aliases = [...new Set(rest.join(":").split(",").map(alias => alias.trim()).filter(Boolean))];
    const known = previous.find(row => row.name.toLocaleLowerCase("vi") === name.trim().toLocaleLowerCase("vi"));
    return { ...(known ? { id: known.id } : {}), name: name.trim(), aliases };
  });
}

export default function BrandProfileEdit({ profile, onCancel, onSaved, onDirtyChange }: {
  profile: BrandProfile;
  onCancel: () => void;
  onSaved: (result: BriefAnalysisResult) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const initial = brandFieldsFrom(profile.attributes);
  const [fields, setFields] = useState(() => initial);
  const personas = usePersonaRows(profile.attributes.personas);
  const savedCompetitors = profile.attributes.competitors ?? [];
  const [competitors, setCompetitors] = useState(() => competitorText(savedCompetitors));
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
  const competitorRows = parseCompetitors(competitors, savedCompetitors);
  if (competitorText(competitorRows) !== competitorText(savedCompetitors)) attributes.competitors = competitorRows;

  return <section className="brand-profile-view brand-version-editor" aria-label="Hồ sơ thương hiệu hiện tại">
    <div className="brand-profile-head">
      <h2>Hồ sơ thương hiệu hiện tại</h2>
      <span className="brand-profile-note">Đang sửa · Hồ sơ v{profile.version}</span>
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
          <div className="brand-profile-competitors">
            <h3 id="brand-competitors-title">Đối thủ</h3>
            <p className="brand-profile-note" id="brand-competitors-note">Câu hỏi điều hướng không nhắc thương hiệu chỉ tìm trang của đối thủ ở đây. Cần ít nhất một đối thủ có thật để tạo câu hỏi. Mỗi dòng một đối thủ, bí danh đặt sau dấu hai chấm.</p>
            <textarea rows={3} maxLength={2000} value={competitors} placeholder="Ví dụ: Lá Xanh: LX"
              aria-labelledby="brand-competitors-title" aria-describedby="brand-competitors-note"
              onChange={event => setCompetitors(event.target.value)} />
          </div>
        </section>
      </div>
    </BrandEditForm>
  </section>;
}
