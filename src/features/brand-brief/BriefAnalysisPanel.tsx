import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, ArrowRight, CheckCircle2, ChevronDown, FileText, Globe2, Pencil, Sparkles, X } from "lucide-react";
import type { BriefAnalyzer, BriefAnalysisResult } from "./types";
import { fieldLabels } from "./types";
import BrandWebsite from "./BrandWebsite";
import { answerFormats, clarifiedAttributes } from "./clarificationAnswers";
import "./brief-analysis.css";

function sourceLink(reference: string, brandName: string | null) {
  try {
    const url = new URL(reference);
    if (url.protocol !== "https:" || url.username || url.password) return;
    const slug = url.pathname.split("/").filter(Boolean).at(-1) || "";
    const label = slug.replace(/\.html?$/i, "").replace(/[-_]+/g, " ");
    const page = label === "gioi thieu" ? "Giới thiệu" : label;
    return { href: url.href, label: [page, brandName || url.hostname].filter(Boolean).join(": ") };
  } catch {
    return;
  }
}

const MAX_CHARS = 12_000;

const SAMPLE_BRIEF = "Nếp Giấy cung cấp sổ tay giấy cho sinh viên. Sản phẩm gồm sổ tay A5 kẻ dòng, sổ tay A6 bỏ túi và sổ kế hoạch theo tuần. "
  + "Khách hàng là sinh viên thường mang sổ lên lớp, ví dụ Lan cần chọn sổ dễ mang theo và đủ chỗ ghi bài trên lớp. "
  + "Giọng văn gần gũi, rõ ràng, dùng ví dụ cụ thể. Website: nepgiay.example. Không dùng cụm \"Rẻ nhất thị trường\".";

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

type Profile = BriefAnalysisResult["profile"];
type Value = Profile["attributes"][keyof Profile["attributes"]];

function isEmpty(value: Value) {
  return value === null || (typeof value === "string" ? !value.trim() : !value.length);
}

/** One field value: plain text, short items as chips, people and claims as a short list. */
function FieldValue({ field, value, absent }: { field: string; value: Value; absent: boolean }) {
  if (isEmpty(value)) return <span className="brief-empty">{absent ? "Đã xác nhận không có" : "Chưa có"}</span>;
  if (typeof value === "string") return <>{value}</>;
  const items = value as Exclude<Value, string | null>;
  if (field === "personas") return <ul className="brief-people">{(items as Profile["attributes"]["personas"]).map(item =>
    <li key={item.id}><strong>{item.name}<span className="sr-only">: </span></strong><span>{item.need}</span></li>)}</ul>;
  if (field === "claims") return <ul className="brief-claims">{(items as Profile["attributes"]["claims"]).map((item, index) =>
    <li key={index}>{item.text} <span className="brief-unverified">Chưa xác minh</span></li>)}</ul>;
  if (field === "competitors") return <ul className="brief-chips">{(items as Profile["attributes"]["competitors"]).map(item =>
    <li key={item.id} title={item.aliases.length ? `Tên khác: ${item.aliases.join(", ")}` : undefined}>
      {item.name}{item.aliases.length > 0 && <small>{item.aliases.join(", ")}</small>}
    </li>)}</ul>;
  const texts = items as string[];
  return texts.every(text => text.length <= 48)
    ? <ul className="brief-chips">{texts.map((text, index) => <li key={index}>{text}</li>)}</ul>
    : <ul className="brief-claims">{texts.map((text, index) => <li key={index}>{text}</li>)}</ul>;
}

function sourceName(source: Profile["sources"][number] | undefined, brandName: string | null) {
  if (!source) return { label: "Nguồn không rõ" };
  const link = sourceLink(source.reference, brandName);
  if (link) return link;
  if (source.reference === "onboarding:ai-suggestion") return { label: "AI gợi ý khi tạo tòa soạn, người dùng giữ lại" };
  if (source.kind === "brief") return { label: "Brief thương hiệu" };
  if (source.kind === "brand_kit") return { label: "Hồ sơ tòa soạn" };
  if (source.reference === "user:edit") return { label: "Chỉnh sửa thủ công" };
  if (source.reference === "user:clarification") return { label: "Câu trả lời làm rõ" };
  return { label: "Thông tin bổ sung" };
}

/** Excerpts grouped by source, then by field, so each field label appears once. */
function SourceQuotes({ profile }: { profile: Profile }) {
  const groups = new Map<string, Map<string, string[]>>();
  for (const excerpt of profile.provenance) {
    const fields = groups.get(excerpt.source_id) ?? new Map<string, string[]>();
    const field = excerpt.path.split("/")[2];
    fields.set(field, [...fields.get(field) ?? [], excerpt.quote]);
    groups.set(excerpt.source_id, fields);
  }
  return <div className="brief-sources">
    {[...groups].map(([sourceId, fields]) => {
      const name = sourceName(profile.sources.find(item => item.id === sourceId), profile.attributes.name);
      const count = [...fields.values()].reduce((total, quotes) => total + quotes.length, 0);
      return <section key={sourceId} className="brief-source">
        <header>
          <span className="brief-source-mark" aria-hidden="true">{name.label.charAt(0)}</span>
          <strong>{"href" in name
            ? <a href={name.href} target="_blank" rel="noreferrer" title={name.href}>{name.label}</a> : name.label}</strong>
          <span>{count} đoạn</span>
        </header>
        <dl>
          {[...fields].map(([field, quotes]) => <div key={field}>
            <dt>{fieldLabels[field] || field}</dt>
            <dd>{quotes.length > 1 && quotes.every(quote => quote.length <= 60)
              ? <ul className="brief-chips">{quotes.map((quote, index) => <li key={index}>{quote}</li>)}</ul>
              : quotes.map((quote, index) => <p key={index}>{quote}</p>)}</dd>
          </div>)}
        </dl>
      </section>;
    })}
  </div>;
}

/** Stateless integration boundary: no fetch, storage, or automatic profile save. */
export default function BriefAnalysisPanel({ analyze, mode, sampleBrief, initialResult, onUseProfile, onReadyProfileChange, onSavedProfile,
  onEdit, editButtonRef, clarify, usingProfile = false, hasBriefProfile = false, showUseAction = true }: {
  analyze: BriefAnalyzer;
  mode: "fixture" | "provider";
  sampleBrief?: string;
  initialResult?: BriefAnalysisResult;
  onUseProfile?: (profile: NonNullable<BriefAnalysisResult["profile"]>) => void;
  onReadyProfileChange?: (profile: BriefAnalysisResult["profile"] | null | undefined) => void;
  /** Called with every profile the server has stored and this panel now shows. */
  onSavedProfile?: (profile: NonNullable<BriefAnalysisResult["profile"]>) => void;
  onEdit?: (result: BriefAnalysisResult) => void;
  editButtonRef?: React.Ref<HTMLButtonElement>;
  /** Saves answers straight into a profile that has no brief, without AI. */
  clarify?: (saved: NonNullable<BriefAnalysisResult["saved"]>, attributes: Record<string, unknown>) => Promise<BriefAnalysisResult>;
  usingProfile?: boolean;
  showUseAction?: boolean;
  /** A brief profile exists beside this one: briefs are entered there, not here. */
  hasBriefProfile?: boolean;
}) {
  const id = useId();
  // Only a brief the user wrote is shown for editing; a profile built from the newsroom fields has no brief.
  const [brief, setBrief] = useState(() => initialResult?.profile.sources.find(source => source.kind === "brief")?.text ?? "");
  const [draft, setDraft] = useState(brief);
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
  const [editorOpen, setEditorOpen] = useState(false);
  const editorTrigger = useRef<HTMLButtonElement>(null);
  const editorPopover = useRef<HTMLDivElement>(null);
  const editorInput = useRef<HTMLTextAreaElement>(null);

  function closeEditor() {
    setEditorOpen(false);
    editorTrigger.current?.focus();
  }

  useEffect(() => {
    if (!editorOpen) return;
    (editorInput.current?.disabled ? editorPopover.current : editorInput.current)?.focus();
    function onPointerDown(event: PointerEvent) {
      const target = event.target;
      if (target instanceof Node && !editorPopover.current?.contains(target) && !editorTrigger.current?.contains(target)) {
        setEditorOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !event.defaultPrevented) {
        event.preventDefault();
        closeEditor();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [editorOpen]);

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
    setDraft(value);
    resetAnalysis();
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
      if (previous && (!value.saved || value.saved.id !== previous.id || value.saved.version <= previous.version)) {
        throw new Error("Chưa xác nhận được phiên bản hồ sơ mới.");
      }
      if (!clarification && editorPopover.current) closeEditor();
      setBrief(input);
      setDraft(input);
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
  const storedProfile = result?.saved ? profile : undefined;
  useEffect(() => { if (storedProfile) onSavedProfile?.(storedProfile); }, [onSavedProfile, storedProfile]);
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
  // Without a brief there is nothing for AI to reread: answers go straight into the profile.
  const directAnswers = !brief && !!clarify;
  const readyProfile = canClarify && profile && !dirty && !busy && !websiteBusy && !required.length && !profile.errors.length && !additions.length
    ? profile : null;
  const nextProfile = busy || result ? readyProfile : undefined;
  useEffect(() => { onReadyProfileChange?.(nextProfile); }, [onReadyProfileChange, nextProfile]);

  async function submitClarifications(event: FormEvent) {
    event.preventDefault();
    if (busy || websiteBusy || !result?.saved || !additions.length) return;
    if (dirty) return;
    if (!directAnswers) return analyzeInput(`${brief}\n${additions.join("\n")}`, result.saved, true);
    const { attributes, error: unreadable } = clarifiedAttributes(result.profile.attributes,
      Object.fromEntries(fields.map(field => [field, answers[field] ?? ""])));
    if (unreadable) return setClarificationError(unreadable);
    const previous = result.saved;
    const ticket = ++request.current;
    setBusy(true);
    setClarificationError("");
    try {
      const value = await clarify!(previous, attributes);
      if (ticket !== request.current) return;
      if (!value.saved || value.saved.id !== previous.id || value.saved.version <= previous.version) {
        throw new Error("Chưa xác nhận được phiên bản hồ sơ mới.");
      }
      setResult(value);
      savedVersion.current = value.saved;
      setAnswers({});
    } catch (cause) {
      if (ticket === request.current) {
        setClarificationError(cause instanceof Error ? cause.message : "Chưa lưu được câu trả lời. Vui lòng thử lại.");
      }
    } finally {
      if (ticket === request.current) setBusy(false);
    }
  }
  const editorLabel = brief ? "Xem hoặc sửa brief" : "Phân tích từ brief khác";
  const editorFields = <>
    {mode === "fixture" && <div className="brief-toolbar">
      <span className="brief-mode">Mẫu offline, không gọi AI</span>
      {sampleBrief && <button type="button" className="button" disabled={busy}
        onClick={() => editPaste(sampleBrief)}>Điền brief mẫu</button>}
    </div>}
    {mode === "provider" && !profile && <div className="brief-toolbar">
      <span className="brief-side-note">Dán brief tự do. AI trích từng thông tin kèm đoạn nguồn và hỏi lại phần còn thiếu.</span>
      <button type="button" className="button button-secondary" disabled={busy || websiteBusy}
        onClick={() => editPaste(SAMPLE_BRIEF)}>Điền brief mẫu</button>
    </div>}
    {profile && !brief && <p className="brief-side-note brief-editor-note">Hồ sơ hiện tại lấy từ thông tin tòa soạn, không có brief.
      Kết quả phân tích brief được lưu riêng, hồ sơ này vẫn giữ nguyên.</p>}
    <form onSubmit={submit} noValidate>
      <label htmlFor={id + "-brief"}>Brief thương hiệu</label>
      <textarea ref={editorInput} id={id + "-brief"} rows={profile ? 4 : 8} value={draft} disabled={busy || websiteBusy}
        aria-describedby={id + "-hint"} aria-invalid={!!error}
        onChange={(event) => editPaste(event.target.value)}
        placeholder="Tên thương hiệu, sản phẩm, khách hàng mục tiêu và nhu cầu của họ…" />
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
      {editorOpen && error && <p className="error-inline" role="alert">{error}</p>}
      {editorOpen && busy && <p className="sr-only" role="status">Đang phân tích brief…</p>}
    </form>
  </>;
  return (
    <section className="brief-analysis" aria-label="Phân tích brief thương hiệu" aria-busy={busy}>
      {!profile && <details className="brief-editor" open>
        <summary><FileText size={16} aria-hidden="true" />Nhập brief để tạo hồ sơ
          <ChevronDown size={16} aria-hidden="true" /></summary>
        {editorFields}
      </details>}
      <div className="brief-live-status" role="status" aria-live="polite">
        {busy && !editorOpen && <p>Đang phân tích brief…</p>}
        {!busy && websiteBusy && <p>Đang xử lý thông tin từ website…</p>}
      </div>
      {error && !editorOpen && <p className="error-inline" role="alert">{error}</p>}
      {dirty && <p className="brief-notice" role="status">Brief đang có thay đổi chưa được lưu. Hồ sơ bên dưới là phiên bản đã lưu trước đó.</p>}
      {profile && <>
        <header className="brief-head">
          <div className="brief-head-text">
            <span className="brief-state" data-tone={result.saved ? "saved" : "draft"}>
              {result.saved && <CheckCircle2 size={14} aria-hidden="true" />}
              {result.saved ? "Đã lưu" : result.origin === "fixture" ? "Kết quả mẫu" : "Chưa lưu hồ sơ"}
            </span>
            <h2>Hồ sơ thương hiệu hiện tại</h2>
            <p>{result.manualEdit
              ? "Phiên bản này có thông tin chỉnh sửa thủ công. Nội dung chưa được kiểm chứng độc lập."
              : "Thông tin trong hồ sơ được trích từ các nguồn bên dưới và chưa được kiểm chứng độc lập."}</p>
          </div>
          <div className="brief-head-actions">
            <div className="brand-heading-actions brief-heading-toolbar">
              {(brief || !hasBriefProfile) && <button ref={editorTrigger} type="button" className="button button-secondary brief-editor-trigger"
                aria-label={`${brief ? "Sửa brief" : "Brief khác"}: ${editorLabel}`} aria-haspopup="dialog" aria-expanded={editorOpen} aria-controls={editorOpen ? `${id}-editor` : undefined}
                onClick={() => setEditorOpen(open => !open)}>
                <FileText size={14} aria-hidden="true" />{brief ? "Sửa brief" : "Brief khác"}<ChevronDown size={14} aria-hidden="true" />
              </button>}
              {editorOpen && <div ref={editorPopover} id={`${id}-editor`} className="brief-editor-popover"
                role="dialog" aria-labelledby={`${id}-editor-title`} tabIndex={-1}>
                <div className="brief-editor-popover-head">
                  <h3 id={`${id}-editor-title`}>{brief ? "Chỉnh brief thương hiệu" : "Phân tích brief mới"}</h3>
                  <button type="button" className="button button-secondary brief-editor-close"
                    aria-label="Đóng phần nhập brief" onClick={closeEditor}><X size={16} aria-hidden="true" /></button>
                </div>
                {editorFields}
              </div>}
              {mode === "provider" && result.origin !== "fixture" && result.saved && onEdit && <button ref={editButtonRef} type="button"
                className="button button-secondary" disabled={dirty || busy || websiteBusy || usingProfile || !!additions.length}
                onClick={() => onEdit(result)}><Pencil size={14} aria-hidden="true" />Chỉnh sửa</button>}
              {showUseAction && result.saved && onUseProfile && <button type="button" className="button button-primary"
                disabled={!readyProfile || usingProfile} aria-describedby={`${id}-use-hint`}
                onClick={() => onUseProfile(profile)}>Dùng hồ sơ này <ArrowRight size={16} aria-hidden="true" /></button>}
            </div>
            {showUseAction && onUseProfile && <p id={`${id}-use-hint`}>Áp dụng cho bài viết, câu hỏi và đo độ hiện diện. Các bài liên quan sẽ cần kiểm tra lại khi hồ sơ thay đổi.</p>}
          </div>
        </header>
        {!!result.unreadFields?.length && <p className="brief-callout"><AlertCircle size={15} aria-hidden="true" />
          AI chưa đọc chắc phần {result.unreadFields.map(field => fieldLabels[field] ?? field).join(", ").toLocaleLowerCase("vi")}. Hãy đối chiếu với brief và bổ sung nếu thiếu.</p>}
        {required.length > 0 && <p className="brief-callout"><AlertCircle size={15} aria-hidden="true" />
          Bổ sung {required.map(field => fieldLabels[field]).join(", ").toLocaleLowerCase("vi")} trước khi sinh câu hỏi.</p>}
        {!required.length && profile.errors.length > 0 && <p className="brief-callout"><AlertCircle size={15} aria-hidden="true" />
          Hồ sơ còn lỗi. Hãy kiểm tra brief trước khi tiếp tục.</p>}
        <div className="brief-columns">
          <section className="brief-profile-card" aria-label="Thông tin hồ sơ">
            {profileGroups(Object.keys(profile.attributes)).map(group => <section key={group.title} className="brief-field-group">
              <h3>{group.title}</h3>
              <dl className="brief-fields">
                {group.keys.map(key => <div key={key}>
                  <dt>{fieldLabels[key] || key}</dt>
                  <dd><FieldValue field={key} value={profile.attributes[key as keyof typeof profile.attributes]}
                    absent={profile.confirmed_absent.includes(key)} /></dd>
                </div>)}
              </dl>
            </section>)}
          </section>
          <div className="brief-side">
            <section className="brief-clarification-card" aria-label="Thông tin thiếu và câu hỏi làm rõ">
              <h2>Cần làm rõ <span className="brief-count">{canClarify ? fields.length : profile.missing_info.length}</span></h2>
              {canClarify ? (fields.length ? <form onSubmit={submitClarifications} className="brief-clarifications">
                {([true, false] as const).map(mandatory => {
                  const group = fields.filter(field => required.some(key => key === field) === mandatory);
                  if (!group.length) return null;
                  const items = <ul className="brief-questions">{group.map(field =>
                    <li key={field}>
                      <label htmlFor={`${id}-clarify-${field}`}>{fieldLabels[field]}</label>
                      <textarea id={`${id}-clarify-${field}`} rows={2} disabled={dirty || busy || websiteBusy} value={answers[field] ?? ""}
                        aria-describedby={directAnswers && answerFormats[field] ? `${id}-format-${field}` : undefined}
                        placeholder={!directAnswers && field === "personas" ? "Ví dụ: An làm việc tại nhà và cần giữ dây sạc gọn trên bàn nhỏ." : undefined}
                        onChange={event => {
                          const value = event.target.value;
                          setAnswers(previous => ({ ...previous, [field]: value }));
                          setClarificationError("");
                        }} />
                      {directAnswers && answerFormats[field] && <small id={`${id}-format-${field}`}>{answerFormats[field]}</small>}
                    </li>)}</ul>;
                  return mandatory
                    ? <div key="required"><p className="brief-side-note">Cần bổ sung để tạo câu hỏi.</p>{items}</div>
                    : <details key="optional" className="brief-optional">
                      <summary>Thông tin có thể bổ sung sau ({group.length})<ChevronDown size={15} aria-hidden="true" /></summary>{items}
                    </details>;
                })}
                <div className="brief-clarification-actions">
                  <button className="button button-secondary" disabled={dirty || busy || websiteBusy || !additions.length}>
                    {busy ? "Đang xử lý…" : directAnswers ? "Lưu vào hồ sơ" : "Phân tích và lưu bản mới"}
                  </button>
                  {additions.length > 0 && <button type="button" className="button button-secondary" disabled={busy || websiteBusy}
                    onClick={() => { setAnswers({}); setClarificationError(""); }}>Bỏ phần vừa nhập</button>}
                </div>
                {clarificationError && <p className="error-inline" role="alert">{clarificationError}</p>}
              </form> : <p className="brief-side-note">Không còn mục cần làm rõ.</p>) : profile.clarification_questions.length === 0
                ? <p className="brief-side-note">Không có trường thiếu được ghi nhận.</p>
                : <ul className="brief-questions">{profile.clarification_questions.map((q, index) => <li key={`${q.field}-${index}`}>
                  <strong>{fieldLabels[q.field] || q.field}</strong><p>{q.question}</p>
                </li>)}</ul>}
              {result.suggestions.length > 0 && <aside className="brief-suggestions">
                <h3>Gợi ý hệ thống, chưa xác nhận</h3>
                <p>Gợi ý chưa được đưa vào hồ sơ.</p>
                <ul>{result.suggestions.map((s, i) => <li key={i}>{s.text}</li>)}</ul>
              </aside>}
            </section>
            {canClarify && profile.attributes.website_domains.some(domain => !domain.endsWith(".example")) &&
              <BrandWebsite key={`${profile.id}/${profile.version}`} result={result} autoUrl={autoWebsite} disabled={dirty || busy || !!additions.length}
                onBusy={setWebsiteBusy} onSaved={value => {
                  setAutoWebsite("");
                  setResult({ ...result, ...value });
                }} />}
          </div>
        </div>
        <details className="brief-evidence">
          <summary>Nguồn và đoạn trích <span className="brief-count">{profile.provenance.length}</span>
            <ChevronDown size={16} aria-hidden="true" /></summary>
          <SourceQuotes profile={profile} />
          <details className="brief-technical">
            <summary>Chi tiết kỹ thuật<ChevronDown size={15} aria-hidden="true" /></summary>
            <p>{result.attempts} lượt phân tích, {result.repairs} lượt sửa.</p>
            {profile.sources.map((source) => <div key={source.id}>
              <h3>{source.id}, {source.kind}</h3><pre>{source.text}</pre>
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
