import { ArrowLeft, ChevronLeft, ChevronRight, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";

type Check = { label: string; expected: string; actual?: string; passed: boolean };
type MemoryCase = {
  id: string;
  title: string;
  notes: string[];
  paragraph: string;
  checks: Check[];
  passed: boolean;
};
type ModelStatus = {
  unavailable: string | null;
  error: string | null;
  progress: { completed: number; total: number } | null;
  report: {
    finishedAt: string;
    model: string;
    providerCalls: number;
    total?: number;
    error: string | null;
    cases: MemoryCase[];
  } | null;
};

const endpoint = "/admin/evaluations/calendar-model";
const calendarHash = "admin/evaluations/UC-09";
export const calendarMemoryHash = calendarHash + "/ghi-nho";

function excerptMarks(item: MemoryCase) {
  const excerpt = item.paragraph.replace(/(?:\s+\[\d+\])+\s*$/, "").trimEnd();
  const positions = item.checks.flatMap((check, index) => {
    const text = check.actual || (check.passed ? check.expected.replace(/^(?:Bắt đầu|Kết thúc) bằng · /, "") : "");
    if (!text || excerpt.length < text.length) return [];
    if (/^(?:Đoạn mở bắt đầu|Mở đoạn theo)/.test(check.label) && excerpt.startsWith(text)) {
      return [{ start: 0, end: text.length, index }];
    }
    if (/^(?:Đoạn mở kết thúc|Kết đoạn theo)/.test(check.label) && excerpt.endsWith(text)) {
      return [{ start: excerpt.length - text.length, end: excerpt.length, index }];
    }
    return [];
  }).sort((a, b) => a.start - b.start);
  return positions.filter((position, index) => !index || position.start >= positions[index - 1].end);
}

export function CalendarModelEvaluation() {
  const { data, loading, error, refresh } = useAdminData<ModelStatus>(endpoint);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const [phaseId, setPhaseId] = useState("");
  const [checkIndex, setCheckIndex] = useState<number>();
  const running = !!data?.progress;
  const report = data?.report;
  const cases = report?.cases ?? [];
  const activeIndex = Math.max(0, cases.findIndex((item) => item.id === phaseId));
  const active = cases[activeIndex];
  const check = checkIndex === undefined ? undefined : active?.checks[checkIndex];
  const marks = active ? excerptMarks(active) : [];

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post(endpoint);
      setCheckIndex(undefined);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt đánh giá.");
    } finally {
      refresh();
      setStarting(false);
    }
  }

  function selectPhase(id: string) {
    setPhaseId(id);
    setCheckIndex(undefined);
  }

  function selectCheck(index: number) {
    setCheckIndex(index);
    requestAnimationFrame(() => document.getElementById("uc09-memory-check")?.scrollIntoView({ block: "nearest" }));
  }

  return <section className="editorial-reader" aria-label="Đối chiếu ghi nhớ UC-09">
    <a className="text-link editorial-reader-back" href={"#" + calendarHash}><ArrowLeft size={16} /> Kết quả UC-09</a>
    <div className="editorial-reader-layout">
      <article className="editorial-manuscript calendar-eval-manuscript">
        <h1>Đoạn mở bài{active ? " · Phiên " + (activeIndex + 1) : ""}</h1>
        {active ? <>
          <p className="calendar-eval-phase">{active.title}</p>
          <p className="editorial-lead">{marks.map((mark, index) => (
            <span key={mark.index}>
              {active.paragraph.slice(marks[index - 1]?.end ?? 0, mark.start)}
              <button type="button" className="editorial-mark" data-source={active.checks[mark.index].passed ? "passed" : "found"}
                aria-pressed={checkIndex === mark.index} aria-controls="uc09-memory-check" onClick={() => selectCheck(mark.index)}>
                <mark>{active.paragraph.slice(mark.start, mark.end)}</mark>
              </button>
            </span>
          ))}{active.paragraph.slice(marks.at(-1)?.end ?? 0)}</p>
        </> : <p className="calendar-eval-phase">Đoạn mở sẽ hiện sau khi Bé Gạo viết xong.</p>}
      </article>
      <aside className="editorial-review-notes" aria-label="Kết quả kiểm ghi nhớ">
        <header className="editorial-review-controls">
          <div className="editorial-reader-stepper">
            <label className="editorial-reader-choice">Phiên kiểm tra
              <select value={active?.id ?? ""} disabled={!active} onChange={(event) => selectPhase(event.target.value)}>
                {!active && <option value="">Chưa có kết quả</option>}
                {cases.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
              </select>
            </label>
            <button type="button" className="icon-button" aria-label="Phiên trước" disabled={activeIndex === 0}
              onClick={() => selectPhase(cases[activeIndex - 1].id)}><ChevronLeft size={17} /></button>
            <button type="button" className="icon-button" aria-label="Phiên tiếp theo" disabled={activeIndex + 1 >= cases.length}
              onClick={() => selectPhase(cases[activeIndex + 1].id)}><ChevronRight size={17} /></button>
          </div>
          <button type="button" className="button button-primary"
            disabled={loading || starting || running || !!data?.unavailable || !!error}
            onClick={() => void start()}><Play size={16} /> Chạy đánh giá với model</button>
          <div role="status" className="editorial-reader-status">
            {data?.progress && <p>Đã kiểm {data.progress.completed}/{data.progress.total} bản thảo…</p>}
            {data?.unavailable && <p>{data.unavailable}</p>}
          </div>
        </header>
        <div className="editorial-review-results calendar-eval-results">
          <h2>Đối chiếu ghi nhớ</h2>
          {(startError || error || data?.error) && <p className="error-inline" role="alert">{startError || error || data?.error}</p>}
          {error && <button type="button" className="button button-secondary" disabled={loading} onClick={refresh}>
            Tải lại trạng thái
          </button>}
          {!report && !error && <p className="editorial-reader-meta">Bé Gạo viết qua ba phiên lưu, sửa và xóa ghi nhớ. Tối đa 9 lượt gọi.</p>}
          {report && <>
            <p className="editorial-reader-score"><strong>{cases.filter((item) => item.passed).length}/{report.total ?? 2} phiên đạt</strong>
              {active && <> · <span className={active.passed ? "admin-pass" : "admin-fail"}>Phiên này {active.passed ? "đạt" : "trượt"}</span></>}</p>
            <p className="editorial-reader-meta">{running ? "Lượt trước" : "Lượt gần nhất"} · {report.model} · {" "}
              <time dateTime={report.finishedAt}>{new Date(report.finishedAt).toLocaleString("vi-VN")}</time> · {report.providerCalls} lượt gọi</p>
            {report.error && <p className="error-inline" role="alert">{report.error}</p>}
          </>}
          {active && <>
            <details className="editorial-reader-checks">
              <summary>Ghi nhớ gửi cho Bé Gạo</summary>
              {active.notes.length ? <ul>{active.notes.map((note, index) => <li key={index}>{note}</li>)}</ul> : <p>Không có ghi nhớ.</p>}
            </details>
            {check && <section id="uc09-memory-check" className="editorial-note-detail" aria-live="polite">
              <h3>{check.label}</h3>
              <p><strong>Kỳ vọng</strong></p><div className="admin-memory-check-value">{check.expected}</div>
              {check.actual !== undefined && <><p><strong>Thực tế</strong></p><div className="admin-memory-check-value">{check.actual}</div></>}
            </section>}
            <ul className="editorial-note-list">
              {active.checks.map((item, index) => <li key={index} data-source={item.passed ? "passed" : "found"}>
                <button type="button" className="editorial-note-toggle calendar-check-toggle"
                  aria-pressed={checkIndex === index} onClick={() => selectCheck(index)}>
                  <strong>{item.label}</strong>
                  <small className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Trượt"}</small>
                </button>
              </li>)}
            </ul>
          </>}
        </div>
      </aside>
    </div>
  </section>;
}
