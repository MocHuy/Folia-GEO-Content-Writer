import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowRight, Check, Download, FileText, X } from "lucide-react";
import { api, apiFile, post } from "../../api";
import { download, formatDate, labels, type Metric } from "./format";

type Issue = { code: string; message: string };
type Example = { prompt_id: string; repeat: number; comment: string };
type Output = {
  conclusion: string; scope: string; previous_run_note: string;
  metrics: { metric: Metric; before: string; after: string; delta: string; std_before: string; std_after: string }[];
  groups: { group: string; before: string; after: string }[];
  improved: Example[]; unimproved: Example[];
  previous_run: { metric: Metric; previous: string; current: string; delta: string }[];
  /** Absent in reports written before the agent gave advice. */
  suggestions?: { prompt_id: string; title: string; advice: string }[];
  limitations: string[]; next_steps: string[];
  /** One reading per signal code found; absent in reports written before signals (18/12/2026). */
  readings?: { signal: string; meaning: string; cause: string; action: string;
    evidence: { prompt_id: string; repeat: number; corpus: "before" | "after" }[] }[];
};
type Step = { turn: number; by: "agent" | "code"; label: string; detail: string; status: string; attempts: number; ms: number; summary: string; recalled?: boolean };
type Trace = {
  rounds: { issues: Issue[] }[]; calls: { status: string }[];
  /** Absent in reports written before the agent read through tools. */
  agent?: { steps: Step[]; /** Why the agent chose what it did in a turn; absent before 22/12/2026. */ reasons?: { turn: number; text: string }[]; turns: number; stopped: string | null; compactions: { turn: number; tokens_before: number; tokens_after: number; issues: string[] }[]; checks: { code: string; label: string; passed: boolean }[] } | null;
  usage?: { calls: number; input_tokens: number | null; output_tokens: number | null; seconds: number; cost: number | null };
};
type Saved = {
  id: string; state: "pending" | "completed" | "failed"; created_at: string;
  /** Why the figures are older than the run beside them; null while they still match. */
  outdated?: string | null;
  review: Issue[] | null;
  /** Sentences code took out because the agent had not put them right in its repairs; absent before 22/12/2026. */
  dropped?: string[];
  output: Output | null; error: string | null; changed: string[];
  gaps?: { prompt_id: string; question: string; named: string; cause: string; passage?: string;
    /** What to change in the article: its content, or the brand name in a sentence AI already used. Absent before 22/12/2026. */
    kind?: "content" | "name" }[];
  gaps_left?: string;
  signals?: { found: { id: string; label: string; tension: boolean }[] } | null;
  examples: Record<"improved" | "unimproved", { prompt_id: string; repeat: number; question: string }[]> | null;
  trace: Trace;
};
type Reports = {
  reports: Saved[];
  formulas?: { label: string; text: string }[];
  formula_note?: string;
  suggestion_note?: string;
};

function Table({ caption, head, rows }: { caption: string; head: string[]; rows: string[][] }) {
  return <div className="vr-report-table"><table>
    <caption className="sr-only">{caption}</caption>
    <thead><tr>{head.map(cell => <th scope="col" key={cell}>{cell}</th>)}</tr></thead>
    <tbody>{rows.map(([name, ...cells]) => <tr key={name}>
      <th scope="row">{name}</th>{cells.map((cell, index) => <td key={index}>{cell}</td>)}
    </tr>)}</tbody>
  </table></div>;
}

type OpenAnswer = (promptId: string, repeat: number) => void;

/** One row of the report: its name and who wrote it on the left, the content on the right. */
function Part({ title, by, folded = false, children }: { title: string; by: "Agent viết" | "Code tính" | "Nhật ký"; folded?: boolean; children: ReactNode }) {
  const name = <><strong>{title}</strong><small>{by}</small></>;
  return folded ? <details className="vr-report-part" data-folded="yes"><summary>{name}</summary><div>{children}</div></details>
    : <section className="vr-report-part" aria-label={title}><h4>{name}</h4><div>{children}</div></section>;
}

const refusals: Record<string, string> = { denied: "Bị từ chối, không có quyền", invalid: "Sai tham số", refused: "Chưa được viết, còn thiếu dữ liệu", error: "Công cụ lỗi", reused: "Đã có, không đọc lại" };
const count = new Intl.NumberFormat("vi-VN");
const usd = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 4 });

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function StepResult({ step }: { step: Step }) {
  const notes = [step.by === "code" && "code đọc thay agent", step.attempts > 1 && `thử ${step.attempts} lần`, step.ms >= 1000 && `${count.format(Math.round(step.ms / 100) / 10)} giây`].filter(Boolean).join(", ");
  return <li data-status={step.status}>
    {step.detail && <span>{step.detail}</span>}
    <span className="vr-log-result">{step.recalled ? "Xem lại kết quả đã lưu" : refusals[step.status] ?? step.summary}{notes && ` (${notes})`}</span>
  </li>;
}

/** What the agent chose to read, turn by turn, and the checks code ran on it. */
function Journal({ trace }: { trace: Trace }) {
  const { agent, usage } = trace;
  if (!agent) return null;
  const reason = new Map(agent.reasons?.map(item => [item.turn, item.text]));
  const tokens = usage && usage.input_tokens !== null && usage.output_tokens !== null ? usage.input_tokens + usage.output_tokens : null;
  const facts = [["Bước đã làm", count.format(agent.steps.length)], usage && ["Lời gọi model", count.format(usage.calls)], tokens !== null && ["Token", count.format(tokens)],
    usage && ["Thời gian", `${count.format(Math.round(usage.seconds))} giây`], usage && usage.cost !== null && ["Chi phí", `${usd.format(usage.cost)} USD`]].filter(Boolean) as string[][];
  // Calls of one tool in a row read as one line with several results.
  const turns = [...new Set(agent.steps.map(step => step.turn))].map(turn => {
    const groups: Step[][] = [];
    for (const step of agent.steps.filter(item => item.turn === turn)) {
      if (groups.at(-1)?.[0].label === step.label) groups.at(-1)!.push(step); else groups.push([step]);
    }
    return { turn, groups, packs: agent.compactions.filter(item => item.turn === turn) };
  });
  return <Part title="Agent đã làm gì" by="Nhật ký" folded>
    <dl className="vr-log-facts">{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
    <ul className="vr-report-checks" aria-label="Kết quả kiểm tra">{agent.checks.map(item => <li key={item.code} data-passed={item.passed}>
      {item.passed ? <Check size={14} aria-hidden="true" /> : <X size={14} aria-hidden="true" />}<span>{item.label}<span className="sr-only">{item.passed ? ": đạt" : ": chưa đạt"}</span></span></li>)}</ul>
    <ol className="vr-log" aria-label="Các bước agent đã chọn">{turns.map(({ turn, groups, packs }) => <li key={turn}>
      <strong className="vr-log-turn">Lượt {turn}</strong>
      <div>
        {reason.has(turn) && <p className="vr-log-why"><strong>Lý do Agent nêu:</strong> {reason.get(turn)}</p>}
        <dl className="vr-log-steps">{groups.map((steps, index) => <div key={index}>
          <dt>{steps[0].label}</dt>
          <dd><ul>{steps.map((step, place) => <StepResult key={place} step={step} />)}</ul></dd>
        </div>)}</dl>
        {packs.map((item, index) => <p className="vr-log-pack" data-passed={!item.issues.length} key={index}>
          <strong>Nén ngữ cảnh</strong> {item.issues.length ? `Không nén: ${item.issues.join(" ")}`
            : `Từ ${count.format(item.tokens_before)} còn ${count.format(item.tokens_after)} token (ước tính), giảm ${Math.round(100 * (1 - item.tokens_after / item.tokens_before))}%. Kiểm tra sau nén: đạt.`}</p>)}
      </div>
    </li>)}</ol>
    {(agent.stopped || !agent.compactions.length) && <p className="vr-muted">{[agent.stopped, !agent.compactions.length && "Ngữ cảnh còn ngắn nên chưa cần nén."].filter(Boolean).join(" ")}</p>}
  </Part>;
}

const kinds = [["content", "Thêm hoặc viết rõ nội dung", "AI chưa lấy được câu trả lời từ bài."],
  ["name", "Nêu tên thương hiệu", "AI đã dùng nội dung của bài nhưng không nhắc tên. Sửa ngay trong câu chứa thông tin đó."]] as const;
type Gap = NonNullable<Saved["gaps"]>[number];
/** Reports written before the kind was saved still say it in the cause. */
const kindOf = (gap?: Gap) => gap?.kind ?? (gap?.cause.includes("không nêu tên") ? "name" : "content");

/** The figures sit right above on the page, so this holds what the agent adds to them. The PDF carries everything. */
function Body({ saved, reports, onOpenAnswer }: { saved: Saved; reports?: Reports; onOpenAnswer: OpenAnswer }) {
  const output = saved.output!;
  const asked = new Map(saved.gaps?.map(item => [item.prompt_id, item]));
  const question = (side: "improved" | "unimproved", item: Example) =>
    saved.examples?.[side].find(row => row.prompt_id === item.prompt_id && row.repeat === item.repeat)?.question ?? item.prompt_id;
  return <article className="vr-report-body">
    <Part title="Kết luận" by="Agent viết"><p className="vr-report-lead">{output.conclusion}</p></Part>
    {!!output.readings?.length && <Part title="Đọc các chỉ số cùng nhau" by="Agent viết">
      <ol className="vr-report-advice">{output.readings.map(item => <li key={item.signal}>
        <strong>{saved.signals?.found.find(row => row.id === item.signal)?.label ?? item.signal}</strong>
        <p>{item.meaning}</p>
        <dl className="vr-report-reading">
          <div><dt>Nguyên nhân</dt><dd>{item.cause}</dd></div>
          <div><dt>Nên làm</dt><dd>{item.action}</dd></div>
          {item.evidence.length > 0 && <div><dt>Câu trả lời</dt><dd>{item.evidence.map(row =>
            <button type="button" className="vr-report-jump" key={`${row.prompt_id}-${row.repeat}-${row.corpus}`} onClick={() => onOpenAnswer(row.prompt_id, row.repeat)}>
              Câu {row.prompt_id}, lượt {row.repeat}, kho {row.corpus === "after" ? "Sau" : "Trước"}</button>)}</dd></div>}
        </dl>
      </li>)}</ol>
    </Part>}
    {!!output.suggestions?.length && <Part title="Nên bổ sung vào bài" by="Agent viết">
      <div className="vr-report-kinds">{kinds.map(([kind, title, note]) => {
        const rows = output.suggestions!.filter(item => kindOf(asked.get(item.prompt_id)) === kind);
        return rows.length > 0 && <section key={kind} aria-label={title}>
          <h5>{title}</h5><p className="vr-muted">{note}</p>
          <ol className="vr-report-advice">{rows.map(item => {
            const gap = asked.get(item.prompt_id);
            return <li key={item.prompt_id ?? item.title}>
              <div className="vr-report-advice-head"><strong>{item.title}</strong>{gap && <small>{gap.named} câu trả lời có nhắc</small>}</div>
              <p>{item.advice}</p>
              {gap && <details><summary>Vì sao có gợi ý này</summary>
                <p className="vr-report-asked">Câu hỏi: <button type="button" onClick={() => onOpenAnswer(gap.prompt_id, 1)}>{gap.question}</button> {gap.cause}.</p>
                {gap.passage && <p className="vr-report-asked">Đoạn trong bài: {gap.passage}</p>}</details>}
            </li>;
          })}</ol>
        </section>;
      })}</div>
      {reports?.suggestion_note && <p className="vr-muted">
        {saved.gaps_left && saved.gaps_left !== "0" ? `Còn ${saved.gaps_left} câu khác AI chưa nhắc thương hiệu ở ít nhất một lượt. ` : ""}{reports.suggestion_note}</p>}
    </Part>}
    <Part title="Ví dụ" by="Agent viết"><div className="vr-report-split">
      {(["improved", "unimproved"] as const).map(side => <div className="vr-report-example" data-side={side} key={side}>
        <span className="vr-report-side">{side === "improved" ? "Cải thiện" : "Chưa cải thiện"}</span>
        {!output[side].length && <p className="vr-muted">Không tìm thấy ví dụ.</p>}
        {output[side].map(item => <div key={`${item.prompt_id}-${item.repeat}`}>
          <strong>{question(side, item)}</strong>
          <p>{item.comment}</p>
          <button type="button" className="vr-report-jump" onClick={() => onOpenAnswer(item.prompt_id, item.repeat)}>
            Xem câu trả lời <ArrowRight size={13} aria-hidden="true" /></button>
        </div>)}
      </div>)}
    </div></Part>
    {output.previous_run.length > 0 && <Part title="So với lần đo trước" by="Code tính" folded><div className="vr-report-split">
      <Table caption="Kho Sau của hai lần đo" head={["Chỉ số ở kho Sau", "Lần trước", "Lần này", "Chênh lệch"]}
        rows={output.previous_run.map(row => [labels[row.metric], row.previous, row.current, row.delta])} />
      <div>
        <strong>Hệ thống đã đổi gì</strong>
        {saved.changed.length ? <ul>{saved.changed.map(item => <li key={item}>{sentence(item)}</li>)}</ul>
          : <p>Không đổi.</p>}
        <p className="vr-muted">Hai lần đo dùng cùng câu hỏi, nguồn và bài viết, nên không quy chênh lệch này cho bài viết.</p>
      </div>
    </div></Part>}
    <Part title="Giới hạn và việc tiếp theo" by="Agent viết" folded><div className="vr-report-split">
      <div><h5>Giới hạn</h5><ul className="vr-report-notes">{output.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>
      <div><h5>Việc nên làm tiếp</h5><ol className="vr-report-notes">{output.next_steps.map(item => <li key={item}>{item}</li>)}</ol></div>
    </div></Part>
    {!!reports?.formulas?.length && <Part title="Phạm vi và cách tính" by="Code tính" folded>
      <div className="vr-report-scope"><h5>Phạm vi</h5><p>{output.scope}</p></div>
      <div className="vr-report-scope"><h5>Cách tính</h5>
        <dl className="vr-report-formulas">{reports.formulas.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{sentence(item.text)}</dd></div>)}</dl>
        <p className="vr-muted">{reports.formula_note}</p></div>
    </Part>}
    <Journal trace={saved.trace} />
  </article>;
}

/** The report agent writes from the saved figures; the server checks every number before showing it. */
export default function VisibilityReport({ jobId, onOpenAnswer }: { jobId: string; onOpenAnswer: OpenAnswer }) {
  const [data, setData] = useState<Reports>();
  const [composing, setComposing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState(false);
  const [error, setError] = useState("");
  /** A failed read; reading goes on and the next one that works clears it. */
  const [loadError, setLoadError] = useState("");
  const [reload, setReload] = useState(0);
  const request = useRef("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    const update = async () => {
      try {
        const next = await api<Reports>(`/visibility/jobs/${jobId}/reports`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setData(next);
        setLoadError("");
        if (next.reports.some(item => item.state === "pending")) timer = window.setTimeout(update, 2000);
      } catch (problem) {
        if (controller.signal.aborted) return;
        setLoadError(problem instanceof Error ? problem.message : "Chưa tải được báo cáo.");
        timer = window.setTimeout(update, 4500);
      }
    };
    void update();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [jobId, reload]);

  async function create() {
    setBusy(true);
    setError("");
    request.current ||= crypto.randomUUID();
    try {
      await post(`/visibility/jobs/${jobId}/reports`, { confirm_provider: true, request_id: request.current });
      request.current = "";
      setComposing(false);
      setReload(value => value + 1);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa tạo được báo cáo.");
    } finally {
      setBusy(false);
    }
  }

  async function savePdf(report: Saved) {
    setPrinting(true);
    setError("");
    try {
      download(await apiFile(`/visibility/jobs/${jobId}/reports/${report.id}/pdf`), "application/pdf",
        `bao-cao-do-hien-dien-${formatDate(report.created_at).replace(/[/:]/g, "").replace(" ", "-")}.pdf`);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa tạo được file PDF.");
    } finally {
      setPrinting(false);
    }
  }

  const reports = data?.reports ?? [];
  // One report per run on the page: the newest finished one stays up while a rewrite runs or if it fails.
  const latest = reports[0];
  const saved = reports.find(item => item.output);
  const writing = reports.some(item => item.state === "pending");
  const repairs = saved ? Math.max(0, saved.trace.rounds.length - 1) : 0;
  const form = !!data && !writing && (composing || !reports.length);
  return <section className="vr-report" aria-label="Báo cáo">
    <header className="vr-report-head">
      <h3 className="sr-only">Báo cáo của lần đo này</h3>
      {saved && <span className="vr-muted">Viết lúc {formatDate(saved.created_at)}</span>}
      <div className="vr-report-actions">
        {saved && <button type="button" className="button button-secondary button-small" disabled={printing} onClick={() => void savePdf(saved)}>
          <Download size={14} aria-hidden="true" /> {printing ? "Đang tạo PDF…" : "Tải PDF"}</button>}
        {reports.length > 0 && <button type="button" className="button button-ghost button-small" aria-expanded={composing}
          disabled={busy || writing} onClick={() => setComposing(value => !value)}>
          <FileText size={14} aria-hidden="true" /> {writing ? "Đang viết…" : "Viết lại báo cáo"}</button>}
      </div>
    </header>
    {(error || loadError) && <p className="visibility-notice" role="alert">{error || loadError}</p>}
    {form && <div className="vr-report-form">
      <p className="vr-muted">{saved && "Bản mới sẽ thay bản đang hiện. "}Agent viết từ số liệu đã đo, code đối chiếu lại từng con số. Có gửi vài câu trả lời mẫu đến model và tốn token.</p>
      <button type="button" className="button button-primary button-small" disabled={busy} onClick={() => void create()}>{saved ? "Viết lại" : "Tạo báo cáo"}</button>
    </div>}
    {latest?.state === "pending" && <p role="status" className="vr-muted">
      {latest.trace.agent && !latest.trace.rounds.length && latest.trace.agent.steps.length > 0 && latest.trace.agent.steps.at(-1)!.label !== "Chuyển sang viết"
        ? `Agent đang đọc dữ liệu, đã xong ${latest.trace.agent.steps.length} bước.` : latest.trace.rounds.length ? "Bộ kiểm tra tìm thấy chỗ chưa khớp, agent đang sửa lại." : "Agent đang viết báo cáo. Có thể rời trang, báo cáo vẫn được lưu."}</p>}
    {latest?.state === "failed" && <p className="visibility-notice">{latest.error}{saved && " Đang hiện báo cáo viết trước đó."}</p>}
    {saved?.output && <>
      {saved.outdated && <p className="visibility-notice">{saved.outdated}</p>}
      {!!saved.review?.length && <details className="vr-review">
        <summary>Cần xem lại trước khi dùng, còn {saved.review.length} điểm chưa khớp sau {repairs} lần sửa</summary>
        <ul>{saved.review.map((item, index) => <li key={index}>{item.message}</li>)}</ul>
      </details>}
      {!!saved.dropped?.length && <details className="vr-dropped">
        <summary>Bộ kiểm đã bỏ {saved.dropped.length} câu mà agent chưa sửa đúng sau {repairs} lần sửa</summary>
        <ul>{saved.dropped.map((text, index) => <li key={index}>{text}</li>)}</ul>
      </details>}
      <Body key={saved.id} saved={saved} reports={data} onOpenAnswer={onOpenAnswer} />
    </>}
  </section>;
}
