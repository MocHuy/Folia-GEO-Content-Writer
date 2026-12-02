import { useId, useState } from "react";
import { post } from "../../api";
import type { Brand } from "../../types";
import type { BriefAnalysisResult } from "./types";

export interface NewsroomBrand {
  brand: Brand & { website?: string }; // ui-lint-ignore: TypeScript intersection, not display text.
  brandHash: string;
}

export default function NewsroomBrandProfile({ workspace, onSaved, onBrief }: {
  workspace: NewsroomBrand;
  onSaved: (result: BriefAnalysisResult) => Promise<void>;
  onBrief: () => void;
}) {
  const id = useId();
  const { brand } = workspace;
  const [personas, setPersonas] = useState(() => brand.personas?.length
    ? brand.personas.map(({ name, need }) => ({ name, need })) : [{ name: "", need: "" }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await post<BriefAnalysisResult>("/brand-profiles/from-workspace", {
        expectedBrandHash: workspace.brandHash, personas,
      });
      await onSaved(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Chưa lưu được hồ sơ.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="brief-analysis" aria-label="Hồ sơ tòa soạn hiện tại">
    <div className="brief-result-heading">
      <div><h2>Hồ sơ thương hiệu hiện tại</h2><p>Thông tin đã lưu khi tạo và viết bài trong tòa soạn.</p></div>
      <button type="button" className="button button-secondary" disabled={busy} onClick={onBrief}>Nhập brief mới</button>
    </div>
    <div className="brief-columns">
      <section className="brief-profile-card" aria-label="Thông tin hồ sơ">
        <dl className="brief-fields">
          {([["Tên thương hiệu", brand.name], ["Giới thiệu", brand.description],
            ["Khách hàng mục tiêu", brand.audience], ["Giọng thương hiệu", brand.voice],
            ["Khẩu hiệu", brand.tagline], ["Sản phẩm", brand.products.map(item => item.name).join(", ")],
            ["Website", brand.website], ["Từ cấm", brand.forbidden]] as const).map(([label, value]) =>
            value ? <div key={label}><dt>{label}</dt><dd>{value}</dd></div> : null)}
        </dl>
      </section>
      <form onSubmit={save} className="brief-clarification-card">
        <h2>Chân dung khách hàng</h2>
        {!brand.personas?.length && <p>Bổ sung tên hoặc nhãn chân dung và nhu cầu để sinh câu hỏi.</p>}
        <fieldset className="brief-persona" disabled={busy}>
          {personas.map((persona, index) => <div className="brief-persona-fields" key={index}>
            <div className="brief-structured-field">
              <label htmlFor={id + "-name-" + index}>Tên hoặc nhãn chân dung</label>
              <input id={id + "-name-" + index} required maxLength={200} value={persona.name}
                placeholder="Ví dụ Lan hoặc sinh viên năm nhất"
                onChange={event => setPersonas(rows => rows.map((row, i) => i === index ? { ...row, name: event.target.value } : row))} />
            </div>
            <div className="brief-structured-field">
              <label htmlFor={id + "-need-" + index}>Nhu cầu</label>
              <textarea id={id + "-need-" + index} required maxLength={2000} rows={3} value={persona.need}
                placeholder="Ví dụ Chọn sổ nhẹ, đủ chỗ ghi bài trong một buổi học."
                onChange={event => setPersonas(rows => rows.map((row, i) => i === index ? { ...row, need: event.target.value } : row))} />
            </div>
          </div>)}
        </fieldset>
        <p>Hồ sơ này sẽ dùng cho bài viết, câu hỏi và đo độ hiện diện. Các bài liên quan sẽ cần kiểm tra lại khi áp dụng hồ sơ.</p>
        <button className="button button-primary" disabled={busy || personas.some(row => !row.name.trim() || !row.need.trim())}>
          {busy ? "Đang lưu…" : "Lưu và dùng hồ sơ này"}
        </button>
        {error && <p role="alert" className="error-inline">{error}</p>}
      </form>
    </div>
  </section>;
}
