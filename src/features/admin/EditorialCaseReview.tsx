import { ArrowLeft, ChevronLeft, ChevronRight, ScanText } from "lucide-react";
import { useEffect, useState } from "react";
import { post } from "../../api";
import { EditorialModelEvaluation } from "./EditorialModelEvaluation";
import { useAdminData } from "./useAdminData";

type Method = "rule" | "llm";
type Verdict = "pass" | "revise";

type ExpectedFinding = { ruleId: string; method: Method; location: string; reason: string };
type Finding = { ruleId: string; method: Method; location: string; message: string; suggestion: string };
type Annotation = {
  id: string;
  ruleId: string;
  method: Method;
  locations: string[];
  finding?: Finding;
  expected?: ExpectedFinding;
  passed?: { message: string };
};

type Section = {
  heading: string;
  level?: number;
  paragraphs?: string[];
  list?: string[];
  table?: string[][];
};

type CaseDetail = {
  article: {
    title: string;
    excerpt: string;
    metaDescription: string;
    keyword: string;
    content: Section[];
    targetPrompts: { id: string; text: string }[];
  };
  expectedVerdict: Verdict;
  expectedFindings: ExpectedFinding[];
  review: {
    model: string;
    source: "suite" | "single";
    finishedAt: string;
    score: number | null;
    verdict: Verdict | null;
    findings: Finding[];
    recomputedRules?: boolean;
    checks: { ruleId: string; passed: boolean; location?: string; message: string }[];
    passedRules?: { ruleId: string; locations: string[] }[];
    error: string | null;
  } | null;
  progress: { caseId?: string; completed: number; total: number } | null;
  unavailable: string | null;
  error: string | null;
};

const endpoint = "/admin/evaluations/editorial-cases";
const evaluationHash = "admin/evaluations/UC-05";
const verdictName = (verdict: Verdict) => verdict === "pass" ? "Đạt" : "Cần sửa";
const methodName = (method: Method) => method === "llm" ? "Bé Cám" : "Luật tự động";
const blockId = (location: string) => "uc05-block-" + location;

export const editorialCaseHash = (caseId: string) => evaluationHash + "/bai/" + caseId;

const ruleNames: Record<string, string> = {
  "geo-direct-answer": "Đoạn mở H2 trả lời trực tiếp",
  "geo-prompt-quality": "Trả lời đúng mục đích tìm kiếm",
  "geo-entities": "Chủ thể và thực thể rõ ràng",
  "brand-voice": "Giọng văn thương hiệu",
  "brand-claims": "Khẳng định về thương hiệu",
  "compliance-competitors": "Nhận xét về đối thủ",
  "geo-answer-first": "Độ dài đoạn mở H2",
  "geo-length": "Độ dài bài",
  "geo-faq": "Câu hỏi thường gặp",
  "geo-table": "Bảng nội dung",
  "geo-coverage": "Độ phủ câu hỏi mục tiêu",
  "geo-number-citation": "Số liệu có nguồn",
  "seo-title": "Độ dài tiêu đề",
  "seo-meta": "Độ dài mô tả tìm kiếm",
  "seo-title-keyword": "Từ khóa trong tiêu đề",
  "seo-h2-keyword": "Từ khóa trong H2 đầu",
  "seo-meta-keyword": "Từ khóa trong mô tả",
  "seo-headings": "Cấp và tên đề mục",
  "seo-title-unique": "Tiêu đề trùng",
  "seo-internal-link": "Liên kết nội bộ",
  "seo-secondary-keywords": "Từ khóa phụ",
  "brand-pronouns": "Cách xưng hô",
  "brand-forbidden": "Từ cần tránh",
  "compliance-disclosure": "Nhãn nội dung có AI hỗ trợ",
  "compliance-keyword-density": "Mật độ từ khóa",
  "compliance-citation": "Trích dẫn hợp lệ",
  "compliance-similarity": "Nội dung trùng lặp",
  "compliance-instructions": "Chỉ dẫn ẩn trong bài",
};

function locationName(location: string, content: Section[]) {
  if (location === "title") return "Tiêu đề bài";
  if (location === "excerpt") return "Mở bài";
  if (location === "metaDescription") return "Mô tả tìm kiếm";
  if (location === "article") return "Toàn bài";
  const [, index, field, row, cell] = location.split(".");
  const section = content[Number(index)]?.heading;
  if (!section) return location;
  if (field === "heading") return "Đề mục · " + section;
  if (field === "table") return section + " · Hàng " + (Number(row) + 1) + ", cột " + (Number(cell) + 1);
  return section + (field === "list" ? " · Mục " : " · Đoạn ") + (Number(row) + 1);
}

function annotations(detail: CaseDetail): Annotation[] {
  const { expectedFindings, review } = detail;
  const actual = review?.findings ?? [];
  const sameRule = (finding: Finding, expected: ExpectedFinding) =>
    finding.ruleId === expected.ruleId && finding.method === expected.method;
  return [
    ...actual.map((finding, index) => ({
      ...finding, id: "found-" + index, finding, locations: [finding.location],
      expected: expectedFindings.find((expected) => sameRule(finding, expected) && finding.location === expected.location)
        ?? expectedFindings.find((expected) => sameRule(finding, expected)),
    })),
    ...expectedFindings.flatMap((expected, index) =>
      actual.some((finding) => sameRule(finding, expected) && finding.location === expected.location) ? [] :
        [{ ...expected, id: "expected-" + index, expected, locations: [expected.location] }]),
    ...(review?.checks ?? []).filter((check) => check.passed).map((check): Annotation => ({
      id: "passed-model-" + check.ruleId, ruleId: check.ruleId, method: "llm",
      locations: [check.location || "article"], passed: { message: check.message },
    })),
    ...(review?.passedRules ?? []).map((check): Annotation => ({
      id: "passed-rule-" + check.ruleId, ruleId: check.ruleId, method: "rule",
      locations: check.locations, passed: { message: "Đạt quy tắc." },
    })),
  ];
}

function annotationKind(note: Annotation) {
  return note.finding ? "found" : note.passed ? "passed" : "expected";
}

function annotationStatus(note: Annotation, reviewReady: boolean, notes: Annotation[]) {
  if (note.passed) return "Đạt";
  if (note.finding) {
    if (!note.expected) return "Phát hiện ngoài nhãn mẫu";
    return note.finding.location === note.expected.location ? "Đúng vị trí" : "Lệch vị trí";
  }
  if (!reviewReady) return "Nhãn mẫu";
  return notes.some((item) => item.finding && item.ruleId === note.ruleId && item.method === note.method)
    ? "Vị trí kỳ vọng"
    : "Bỏ sót";
}

function markedText(text: string, note: Annotation) {
  const message = note.finding?.message ?? note.passed?.message ?? "";
  const excerpts = [...message.matchAll(/“([^”]+)”|"([^"]+)"|'([^']+)'/g)].map((match) =>
    match[1] ?? match[2] ?? match[3]);
  const excerpt = excerpts.find((value) => value.trim().split(/\s+/).length >= 3 &&
    text.includes(value) && text.indexOf(value) === text.lastIndexOf(value));
  if (!excerpt) return <mark>{text}</mark>;
  const start = text.indexOf(excerpt);
  return <>{text.slice(0, start)}<mark>{excerpt}</mark>{text.slice(start + excerpt.length)}</>;
}

export function EditorialCaseReview({ caseId, onSelect }: { caseId: string; onSelect: (id: string) => void }) {
  const path = endpoint + "/" + caseId;
  const { data: cases, error: caseListError } = useAdminData<{ id: string; title: string }[]>(endpoint);
  const { data, loading, error, refresh } = useAdminData<CaseDetail>(path);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const [showSuite, setShowSuite] = useState(false);
  const [selection, setSelection] = useState<{ id: string; location: string }>();
  const running = !!data?.progress;
  const review = data?.review;
  const ready = review?.score != null;
  const notes = data ? annotations(data) : [];
  const findings = notes.filter((note) => !note.passed);
  const selected = notes.find((note) => note.id === selection?.id) ?? findings[0];
  const selectedLocation = selection?.id === selected?.id ? selection?.location : selected?.locations[0];
  const related = selectedLocation && selectedLocation !== "article"
    ? notes.filter((note) => note.id !== selected?.id && note.locations.includes(selectedLocation))
    : [];
  const caseIndex = cases?.findIndex((item) => item.id === caseId) ?? -1;
  const prev = caseIndex > 0 ? cases?.[caseIndex - 1] : undefined;
  const next = caseIndex >= 0 ? cases?.[caseIndex + 1] : undefined;

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post(path);
      setSelection(undefined);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa chấm được bài mẫu.");
    } finally {
      refresh();
      setStarting(false);
    }
  }

  function selectCase(id: string) {
    if (id === caseId) return;
    onSelect(id);
    window.scrollTo(0, 0);
  }

  function openNote(note: Annotation, location: string) {
    setSelection({ id: note.id, location });
    requestAnimationFrame(() => document.getElementById("uc05-annotation-detail")?.scrollIntoView({ block: "nearest" }));
  }

  function block(location: string, text: string) {
    const marked = notes.filter((note) => note.locations.includes(location));
    if (!marked.length || !text.trim()) return <span id={blockId(location)}>{text}</span>;
    const current = marked.find((note) => note.id === selected?.id) ?? marked[0];
    const kind = annotationKind(marked[0]);
    return <button type="button" id={blockId(location)} className="editorial-mark"
      data-source={kind} aria-pressed={selectedLocation === location}
      aria-controls="uc05-annotation-detail" onClick={() => openNote(current, location)}>
      {markedText(text, annotationKind(current) === kind ? current : marked[0])}
    </button>;
  }

  function noteList(items: Annotation[]) {
    return <ul className="editorial-note-list">
      {items.map((note) => <li key={note.id} data-source={annotationKind(note)}>
        <button type="button" className="editorial-note-toggle" aria-pressed={selected?.id === note.id}
          onClick={() => openNote(note, note.locations[0])}>
          <span>
            <strong>{ruleNames[note.ruleId] ?? note.ruleId}</strong>
            <small>{methodName(note.method)} · {annotationStatus(note, ready, notes)}
              {note.locations[0] === "article" && " · Toàn bài"}</small>
          </span>
        </button>
      </li>)}
    </ul>;
  }

  return <section className="editorial-reader" aria-label="Đọc kết quả chấm bài UC-05">
    <a className="text-link editorial-reader-back" href={"#" + evaluationHash}><ArrowLeft size={16} /> Kết quả UC-05</a>
    <div className="editorial-reader-layout">
      {data ? <article className="editorial-manuscript" id={blockId("article")}>
        <h1>{block("title", data.article.title)}</h1>
        <p className="editorial-lead">{block("excerpt", data.article.excerpt)}</p>
        <dl className="editorial-metadata">
          <div><dt>Mô tả tìm kiếm</dt><dd>{block("metaDescription", data.article.metaDescription)}</dd></div>
          <div><dt>Từ khóa chính</dt><dd>{data.article.keyword}</dd></div>
        </dl>
        {data.article.targetPrompts.length > 0 && <details className="editorial-reader-prompts">
          <summary>Câu hỏi mục tiêu</summary>
          <ul>{data.article.targetPrompts.map((prompt) => <li key={prompt.id}>{prompt.text}</li>)}</ul>
        </details>}
        {data.article.content.map((section, index) => {
          const base = "content." + index;
          const heading = block(base + ".heading", section.heading);
          return <section key={base}>
            {section.level === 3 ? <h3>{heading}</h3> : <h2>{heading}</h2>}
            {section.paragraphs?.map((text, i) => <p key={i}>{block(base + ".paragraphs." + i, text)}</p>)}
            {!!section.list?.length && <ul>{section.list.map((text, i) => <li key={i}>{block(base + ".list." + i, text)}</li>)}</ul>}
            {!!section.table?.length && <div className="table-scroll"><table className="editorial-draft-table"><tbody>
              {section.table.map((row, i) => <tr key={i}>{row.map((text, j) => {
                const cell = block(base + ".table." + i + "." + j, text);
                return i === 0 ? <th scope="col" key={j}>{cell}</th> : <td key={j}>{cell}</td>;
              })}</tr>)}
            </tbody></table></div>}
          </section>;
        })}
      </article> : <div className="editorial-reader-placeholder" />}
      <aside className="editorial-review-notes" aria-label="Nhận xét theo vị trí">
        <header className="editorial-review-controls">
          <div className="editorial-reader-stepper">
            <label className="editorial-reader-choice">Bài mẫu
              {caseIndex >= 0 && <span aria-hidden="true"> · {caseIndex + 1}/{cases?.length}</span>}
              <select value={caseId} onChange={(event) => selectCase(event.target.value)} disabled={!cases?.length}>
                {!cases?.some((item) => item.id === caseId) && <option value={caseId}>{caseId}</option>}
                {cases?.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
              </select>
            </label>
            <button type="button" className="icon-button" aria-label="Bài mẫu trước" disabled={!prev}
              onClick={() => prev && selectCase(prev.id)}><ChevronLeft size={17} /></button>
            <button type="button" className="icon-button" aria-label="Bài mẫu tiếp theo" disabled={!next}
              onClick={() => next && selectCase(next.id)}><ChevronRight size={17} /></button>
          </div>
          <button type="button" className="button button-primary" onClick={() => void start()}
            disabled={!data || loading || starting || running || !!error || !!data.unavailable}>
            <ScanText size={16} /> Chấm bài này với Bé Cám
          </button>
          <div role="status" className="editorial-reader-status">
            {running ? <p>{!data?.progress?.caseId || data.progress.caseId === caseId
              ? "Bé Cám đang chấm. Kết quả sẽ hiện khi xử lý xong." : "Bé Cám đang chấm một bài mẫu khác."}</p>
              : data?.unavailable ? <p>{data.unavailable}</p>
                : loading && !data ? <p>Đang mở bài mẫu…</p> : null}
          </div>
        </header>
        <div className="editorial-review-results">
          {(error || caseListError || startError || data?.error || review?.error) &&
            <p role="alert" className="error-inline">{error || caseListError || startError || data?.error || review?.error}</p>}
          <h2>Tiêu chí đánh giá</h2>
          {ready && review?.verdict && <p className="editorial-reader-score"><strong>{review.score}/100</strong> · {verdictName(review.verdict)}</p>}
          {review && <p className="editorial-reader-meta">{review.model} · {review.source === "single" ? "Chấm riêng bài" : "Chấm cả bộ"}
            {" · "}<time dateTime={review.finishedAt}>{new Date(review.finishedAt).toLocaleString("vi-VN")}</time></p>}
          {ready && data && <p className="editorial-reader-meta">Kết luận mẫu · {verdictName(data.expectedVerdict)}
            {review?.recomputedRules && " · Luật tính lại từ bài mẫu"}</p>}
          {!ready && !running && data && <p>Chấm bài để xem tiêu chí và nhận xét của Bé Cám.</p>}
          {notes.some((note) => note.locations.some((location) => location !== "article")) && <p className="editorial-reader-legend">
            {notes.some((note) => note.passed && note.locations.some((location) => location !== "article")) && <span><i data-source="passed" /> Đạt</span>}
            {notes.some((note) => note.finding && note.locations[0] !== "article") && <span><i data-source="found" /> Phát hiện</span>}
            {notes.some((note) => annotationKind(note) === "expected" && note.locations[0] !== "article") &&
              <span><i data-source="expected" /> Nhãn mẫu</span>}
          </p>}
          {data && selected && selectedLocation && <section id="uc05-annotation-detail" className="editorial-note-detail" aria-live="polite">
            <div className="editorial-note-tag">{methodName(selected.method)} · {annotationStatus(selected, ready, notes)}</div>
            <h3>{ruleNames[selected.ruleId] ?? selected.ruleId}</h3>
            <p className="editorial-note-location">{locationName(selectedLocation, data.article.content)}</p>
            {(selected.finding || selected.passed) && <p>{selected.finding?.message ?? selected.passed?.message}</p>}
            {selected.finding?.suggestion && <p><strong>Gợi ý sửa</strong> · {selected.finding.suggestion}</p>}
            {selected.expected && <p><strong>Nhãn mẫu</strong> · {locationName(selected.expected.location, data.article.content)}.
              {" "}{selected.expected.reason}</p>}
            {selectedLocation !== "article" && <button type="button" className="text-link"
              onClick={() => document.getElementById(blockId(selectedLocation))?.scrollIntoView({ block: "center" })}>Xem trong bài</button>}
            {!!related.length &&
              <div className="editorial-related-checks">
                <strong>Cùng vị trí</strong>
                {related.map((note) =>
                  <button type="button" key={note.id} className="text-link"
                    onClick={() => openNote(note, selectedLocation)}>{ruleNames[note.ruleId] ?? note.ruleId}</button>)}
              </div>}
          </section>}
          {ready && !findings.length && !selected && <p>Không phát hiện vấn đề trong bài mẫu này.</p>}
          {!!findings.length && noteList(findings)}
          {notes.some((note) => note.method === "llm" && note.passed) && <details className="editorial-reader-checks">
            <summary>Tiêu chí Bé Cám chấm đạt</summary>
            {noteList(notes.filter((note) => note.method === "llm" && note.passed))}
          </details>}
          {notes.some((note) => note.method === "rule" && note.passed) && <details className="editorial-reader-checks">
            <summary>Luật tự động đạt</summary>
            {noteList(notes.filter((note) => note.method === "rule" && note.passed))}
          </details>}
          <details className="editorial-suite-summary" onToggle={(event) => setShowSuite(event.currentTarget.open)}>
            <summary>Chấm cả bộ bài mẫu</summary>
            {showSuite && <EditorialModelEvaluation onRunChange={refresh} />}
          </details>
        </div>
      </aside>
    </div>
  </section>;
}
