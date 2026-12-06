import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ArrowRight, CheckCircle2, FileText, Globe2, Pencil, Sparkles } from "lucide-react";
import type { BriefAnalyzer, BriefAnalysisResult } from "./types";
import { fieldLabels } from "./types";
import BrandWebsite from "./BrandWebsite";
import StructuredBriefFields, { emptyBriefFields, sampleBriefFields, serializeBriefFields } from "./StructuredBriefFields";
import type { BriefFields } from "./StructuredBriefFields";
import "./brief-analysis.css";

function sourceLink(reference: string, brandName: string | null) {
  try {
    const url = new URL(reference);
    if (url.protocol !== "https:" || url.username || url.password) return;
    const slug = url.pathname.split("/").filter(Boolean).at(-1) || "";
    const label = slug.replace(/\.html?$/i, "").replace(/[-_]+/g, " ");
    const page = label === "gioi thieu" ? "Giới thiệu" : label;
    return { href: url.href, label: [page, brandName || url.hostname].filter(Boolean).join(" · ") };
  } catch {
    return;
  }
}

const MAX_CHARS = 12_000;

const PROFILE_GROUPS = [
  { title: "Nhận diện", keys: ["name", "aliases", "tagline", "website_domains", "description"] },
  { title: "Khách hàng", keys: ["audience", "personas"] },
  { title: "Giọng văn", keys: ["voice", "forbidden", "claims"] },
  { title: "Sản phẩm và đối thủ", keys: ["products", "competitors"] },
];

/** Batch 3: 13 fields in one column left the side column mostly empty. Unknown keys go last. */
function profileGroups(keys: string[]) {
  const known = new Set(PROFILE_GROUPS.flatMap(group => group.keys));
  const groups = PROFILE_GROUPS.map(group => ({ ...group, keys: group.keys.filter(key => keys.includes(key)) }));
  const other = keys.filter(key => !known.has(key));
  return [...groups, { title: "Thông tin khác", keys: other }].filter(group => group.keys.length);
}

/** Stateless integration boundary: no fetch, storage, or automatic profile save. */
export default function BriefAnalysisPanel({ analyze, mode, sampleBrief, initialResult, onUseProfile, onReadyProfileChange,
  onEdit, editButtonRef, usingProfile = false }: {
  analyze: BriefAnalyzer;
  mode: "fixture" | "provider";
  sampleBrief?: string;
  initialResult?: BriefAnalysisResult;
  onUseProfile?: (profile: NonNullable<BriefAnalysisResult["profile"]>) => void;
  onReadyProfileChange?: (profile: BriefAnalysisResult["profile"] | null | undefined) => void;
  onEdit?: (result: BriefAnalysisResult) => void;
  editButtonRef?: React.Ref<HTMLButtonElement>;
  usingProfile?: boolean;
}) {
  const id = useId();
  const [brief, setBrief] = useState(() => initialResult?.profile.sources.find(source => source.kind === "brief" || source.kind === "brand_kit")?.text ?? "");
  const [pastedBrief, setPastedBrief] = useState<string | undefined>(() => initialResult ? brief : undefined);
  const [entryMode, setEntryMode] = useState<"fields" | "paste">(mode === "fixture" || initialResult ? "paste" : "fields");
  const [briefFields, setBriefFields] = useState(emptyBriefFields);
  const structuredBrief = serializeBriefFields(briefFields);
  const draft = entryMode === "fields" ? structuredBrief : (pastedBrief ?? structuredBrief);
  const [autoWebsite, setAutoWebsite] = useState("");
  const [websiteBusy, setWebsiteBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BriefAnalysisResult | null>(initialResult ?? null);
  const savedVersion = useRef(initialResult?.saved);
  const [error, setError] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [clarificationError, setClarificationError] = useState("");
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);
  const count = Array.from(draft).length; // Unicode code points, matching Python.

  function resetAnalysis() {
    request.current += 1;
    setAnswers({});
    setClarificationError("");
    setResult(current => current?.saved ? current : null);
    setError("");
    setBusy(false);
  }

  function editPaste(value: string) {
    setPastedBrief(value);
    resetAnalysis();
  }

  function editFields(value: BriefFields) {
    setBriefFields(value);
    resetAnalysis();
  }

  function changeEntryMode(value: "fields" | "paste") {
    if (value === entryMode) return;
    setEntryMode(value);
    setError("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || websiteBusy) return;
    setResult(current => current?.saved ? current : null);
    setAnswers({});
    setClarificationError("");
    await analyzeInput(draft, savedVersion.current);
  }

  async function analyzeInput(input: string, previous?: BriefAnalysisResult["saved"], clarification = false) {
    const showError = clarification ? setClarificationError : setError;
    showError("");
    if (!input.trim() || Array.from(input).length > MAX_CHARS) {
      showError(!input.trim() ? "Vui lòng nhập nội dung brief." : "Brief tối đa 12.000 ký tự Unicode.");
      return;
    }
    const ticket = ++request.current;
    setBusy(true);
    try {
      const value = await analyze(input, previous);
      if (ticket !== request.current) return;
      if (value.origin !== mode) throw new Error("Nguồn kết quả không khớp chế độ phân tích.");
      if (previous && (!value.saved || value.saved.id !== previous.id || value.saved.version !== previous.version + 1)) {
        throw new Error("Chưa xác nhận được phiên bản hồ sơ mới.");
      }
      setBrief(input);
      if (entryMode === "paste" || previous) setPastedBrief(input);
      if (previous) setEntryMode("paste");
      const domain = value.profile.attributes.website_domains.find(host => !/\.(?:example|test|invalid|localhost)$/i.test(host));
      setAutoWebsite(!previous && mode === "provider" && value.saved && domain ? `https://${domain}/` : "");
      setResult(value);
      setError("");
      setClarificationError("");
      savedVersion.current = value.saved;
      setAnswers({});
    } catch (cause) {
      if (ticket === request.current) {
        showError(cause instanceof Error ? cause.message : "Chưa phân tích được brief. Vui lòng thử lại.");
      }
    } finally {
      if (ticket === request.current) setBusy(false);
    }
  }

  const profile = result?.profile;
  const required = profile ? (["name", "personas"] as const).filter(field => {
    const value = profile.attributes[field];
    return !value || value.length === 0 || profile.missing_info.includes(field);
  }) : [];
  const fields = profile ? [...new Set([...required, ...profile.missing_info])].filter(field =>
    Object.hasOwn(fieldLabels, field)) : [];
  const canClarify = mode === "provider" && !!onUseProfile && !!result?.saved;
  const additions = fields.flatMap(field => {
    const answer = answers[field]?.trim();
    return answer ? [`${fieldLabels[field]}: ${answer}`] : [];
  });

  const dirty = !!result?.saved && draft !== brief;
  const readyProfile = canClarify && profile && !dirty && !busy && !websiteBusy && !required.length && !profile.errors.length && !additions.length
    ? profile : null;
  const nextProfile = busy || result ? readyProfile : undefined;
  useEffect(() => { onReadyProfileChange?.(nextProfile); }, [onReadyProfileChange, nextProfile]);

  async function submitClarifications(event: FormEvent) {
    event.preventDefault();
    if (busy || websiteBusy || !result?.saved || !additions.length) return;
    if (dirty) return;
    await analyzeInput(`${brief}\n${additions.join("\n")}`, result.saved, true);
  }
  return (
    <section className="brief-analysis" aria-label="Phân tích brief thương hiệu" aria-busy={busy}>
      <details className="brief-editor" open={!profile}>
        <summary><FileText size={18} aria-hidden="true" />{profile ? "Xem hoặc sửa brief" : "Nhập brief để tạo hồ sơ"}</summary>
        {mode === "fixture" && <div className="brief-toolbar">
          <span className="brief-mode">Mẫu offline · Không gọi AI</span>
          {sampleBrief && <button type="button" className="button" disabled={busy}
            onClick={() => editPaste(sampleBrief)}>Điền brief mẫu</button>}
        </div>}
        {mode === "provider" && <div className="brief-entry-toolbar">
          <div className="brief-entry-modes" role="group" aria-label="Cách nhập brief">
            <button type="button" aria-pressed={entryMode === "fields"} disabled={busy || websiteBusy}
              onClick={() => changeEntryMode("fields")}>Điền theo mẫu</button>
            <button type="button" aria-pressed={entryMode === "paste"} disabled={busy || websiteBusy}
              onClick={() => changeEntryMode("paste")}>Dán brief có sẵn</button>
          </div>
          {entryMode === "fields" && <button type="button" className="button button-secondary"
            disabled={busy || websiteBusy} onClick={() => editFields(sampleBriefFields)}>Điền brief mẫu</button>}
        </div>}
        <form onSubmit={submit} noValidate>
          {entryMode === "fields" ? <StructuredBriefFields fields={briefFields} disabled={busy || websiteBusy}
            onChange={editFields} /> : <>
            <label htmlFor={id + "-brief"}>Brief thương hiệu</label>
            <textarea id={id + "-brief"} rows={8} value={draft} disabled={busy || websiteBusy}
              aria-describedby={id + "-hint"} aria-invalid={!!error}
              onChange={(event) => editPaste(event.target.value)}
              placeholder="Tên thương hiệu, sản phẩm, khách hàng mục tiêu và nhu cầu của họ…" />
          </>}
          {mode === "provider" && onUseProfile && <p className="brief-form-note">
            <Globe2 size={15} aria-hidden="true" /> Có tên miền công khai thì Folia sẽ tự đọc tối đa 5 trang và gửi đoạn văn bản tới AI để đề xuất thông tin.
          </p>}
          <div className="brief-actions">
            <small id={`${id}-hint`}>{count.toLocaleString("vi-VN")}/12.000 ký tự</small>
            <button className="button button-primary" disabled={busy || websiteBusy || !draft.trim() || count > MAX_CHARS}>
              <Sparkles size={16} aria-hidden="true" />
              {busy ? "Đang xử lý…" : mode === "fixture" ? "Xem kết quả mẫu" : "Phân tích brief"}
            </button>
          </div>
        </form>
      </details>
      <div className="brief-live-status" role="status" aria-live="polite">
        {busy && <p>Đang phân tích brief…</p>}
        {!busy && websiteBusy && <p>Đang xử lý thông tin từ website…</p>}
      </div>
      {error && <p className="error-inline" role="alert">{error}</p>}
      {dirty && <p className="brief-notice" role="status">Brief đang có thay đổi chưa được lưu. Hồ sơ bên dưới là phiên bản đã lưu trước đó.</p>}
      {profile && <>
        <div className="brief-result-heading">
          <div>
            <h2>Hồ sơ thương hiệu hiện tại</h2>
            <div className="brief-result-state">
              {result.saved && <CheckCircle2 size={15} aria-hidden="true" />}
              {result.saved ? `Đã lưu · Hồ sơ v${profile.version}` : result.origin === "fixture" ? "Kết quả mẫu" : "Chưa lưu hồ sơ"}
            </div>
          </div>
          <div className="brand-heading-actions">
            {mode === "provider" && result.origin !== "fixture" && result.saved && onEdit && <button ref={editButtonRef} type="button"
              className="button button-secondary" disabled={dirty || busy || websiteBusy || usingProfile || !!additions.length}
              onClick={() => onEdit(result)}><Pencil size={14} aria-hidden="true" />Chỉnh sửa</button>}
            {result.saved && onUseProfile && <button type="button" className="button button-primary"
              disabled={!readyProfile || usingProfile}
              onClick={() => onUseProfile(profile)}>Dùng hồ sơ này <ArrowRight size={16} aria-hidden="true" /></button>}
          </div>
        </div>
        {onUseProfile && <p className="brief-notice">Dùng hồ sơ này để áp dụng cho bài viết, câu hỏi và đo độ hiện diện. Các bài liên quan sẽ cần kiểm tra lại khi hồ sơ thay đổi.</p>}
        {required.length > 0 && <p className="brief-notice">Bổ sung {required.map(field => fieldLabels[field]).join(", ").toLocaleLowerCase("vi")} trước khi sinh câu hỏi.</p>}
        {!required.length && profile.errors.length > 0 && <p className="brief-notice">Hồ sơ còn lỗi. Hãy kiểm tra brief trước khi tiếp tục.</p>}
        <p className="brief-notice">{result.manualEdit
          ? "Phiên bản này có thông tin chỉnh sửa thủ công. Nội dung chưa được kiểm chứng độc lập."
          : "Thông tin trong hồ sơ được trích từ các nguồn bên dưới và chưa được kiểm chứng độc lập."}</p>
        <div className="brief-columns">
          <section className="brief-profile-card" aria-label="Thông tin hồ sơ">
            <div className="brief-field-groups">
              {profileGroups(Object.keys(profile.attributes)).map(group => <div key={group.title} className="brief-field-group">
                <h3>{group.title}</h3>
                <dl className="brief-fields">
                  {group.keys.map(key => {
                    const value = profile.attributes[key as keyof typeof profile.attributes];
                    return <div key={key}>
                      <dt>{fieldLabels[key] || key}</dt>
                      <dd>{value === null || (typeof value === "string" ? !value.trim() : !value.length)
                        ? <span className="brief-empty">{profile.confirmed_absent.includes(key) ? "Đã xác nhận không có" : "Chưa có"}</span>
                        : typeof value === "string" ? value
                        : <ul>{value.map((item, index) => <li key={index}>
                          {typeof item === "string" ? item
                            : "text" in item ? <>{item.text} <span className="brief-unverified">Chưa xác minh</span></>
                            : "need" in item ? <><strong>{item.name}</strong>: {item.need}</>
                            : `${item.name}${item.aliases.length ? ` (${item.aliases.join(", ")})` : ""}`}
                        </li>)}</ul>}
                      </dd>
                    </div>;
                  })}
                </dl>
              </div>)}
            </div>
          </section>
          <div className="brief-side">
            {canClarify && profile.attributes.website_domains.some(domain => !domain.endsWith(".example")) &&
              <BrandWebsite key={`${profile.id}/${profile.version}`} result={result} autoUrl={autoWebsite} disabled={dirty || busy || !!additions.length}
                onBusy={setWebsiteBusy} onSaved={value => {
                  setAutoWebsite("");
                  setResult({ ...result, ...value });
                }} />}
            <section className="brief-clarification-card" aria-label="Thông tin thiếu và câu hỏi làm rõ">
              <h2>Cần làm rõ <span className="count">{canClarify ? fields.length : profile.missing_info.length}</span></h2>
              {canClarify ? (fields.length ? <form onSubmit={submitClarifications} className="brief-clarifications">
                {([true, false] as const).map(mandatory => {
                  const group = fields.filter(field => required.some(key => key === field) === mandatory);
                  if (!group.length) return null;
                  const items = <ul className="brief-questions">{group.map(field =>
                    <li key={field}>
                      <label htmlFor={`${id}-clarify-${field}`}>{fieldLabels[field]}</label>
                      <textarea id={`${id}-clarify-${field}`} rows={2} disabled={dirty || busy || websiteBusy} value={answers[field] ?? ""}
                        placeholder={field === "personas" ? "Ví dụ: An làm việc tại nhà và cần giữ dây sạc gọn trên bàn nhỏ." : undefined}
                        onChange={event => {
                          const value = event.target.value;
                          setAnswers(previous => ({ ...previous, [field]: value }));
                          setClarificationError("");
                        }} />
                    </li>)}</ul>;
                  return mandatory
                    ? <div key="required"><p>Cần bổ sung để tạo câu hỏi.</p>{items}</div>
                    : <details key="optional" className="brief-optional">
                      <summary>Thông tin có thể bổ sung sau ({group.length})</summary>{items}
                    </details>;
                })}
                <div className="brief-clarification-actions">
                  <button className="button button-secondary" disabled={dirty || busy || websiteBusy || !additions.length}>
                    {busy ? "Đang xử lý…" : "Phân tích và lưu bản mới"}
                  </button>
                  {additions.length > 0 && <button type="button" className="button button-secondary" disabled={busy || websiteBusy}
                    onClick={() => { setAnswers({}); setClarificationError(""); }}>Bỏ phần vừa nhập</button>}
                </div>
                {clarificationError && <p className="error-inline" role="alert">{clarificationError}</p>}
              </form> : <p>Không còn mục cần làm rõ.</p>) : profile.clarification_questions.length === 0 ? <p>Không có trường thiếu được ghi nhận.</p>
                : <ul className="brief-questions">{profile.clarification_questions.map((q, index) => <li key={`${q.field}-${index}`}>
                  <strong>{fieldLabels[q.field] || q.field}</strong><p>{q.question}</p>
                </li>)}</ul>}
              {result.suggestions.length > 0 && <aside className="brief-suggestions">
                <h3>Gợi ý hệ thống · Chưa xác nhận</h3>
                <p>Gợi ý chưa được đưa vào hồ sơ.</p>
                <ul>{result.suggestions.map((s, i) => <li key={i}>{s.text}</li>)}</ul>
              </aside>}
            </section>
          </div>
        </div>
        <details className="brief-evidence">
          <summary>Nguồn và đoạn trích ({profile.provenance.length})</summary>
          <ul className="brief-source-quotes">
            {profile.provenance.map((excerpt, index) => {
              const source = profile.sources.find(item => item.id === excerpt.source_id);
              const field = excerpt.path.split("/")[2];
              const link = source && sourceLink(source.reference, profile.attributes.name);
              return <li key={index}>
                <strong>{fieldLabels[field] || field}</strong>
                <blockquote>{excerpt.quote}</blockquote>
                <small>Nguồn · {link
                  ? <a href={link.href} target="_blank" rel="noreferrer">{link.label}<span>{link.href}</span></a>
                  : source?.kind === "brief" ? "Brief thương hiệu" : "Thông tin bổ sung"}</small>
              </li>;
            })}
          </ul>
          <details>
            <summary>Chi tiết kỹ thuật</summary>
            <p>{result.attempts} lượt phân tích · {result.repairs} lượt sửa.</p>
            {profile.sources.map((source) => <div key={source.id}>
              <h3>{source.id} · {source.kind}</h3><pre>{source.text}</pre>
            </div>)}
            <div className="brief-table-scroll"><table>
              <caption>Offset theo Unicode code point, dạng [start, end)</caption>
              <thead><tr><th>Thuộc tính</th><th>Đoạn trích</th><th>Nguồn/vị trí</th></tr></thead>
              <tbody>{profile.provenance.map((p, index) => <tr key={index}>
                <td><code>{p.path}</code></td><td>{p.quote}</td>
                <td>{p.source_id} [{p.start}, {p.end})</td>
              </tr>)}</tbody>
            </table></div>
          </details>
        </details>
      </>}
    </section>
  );
}
