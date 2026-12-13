import { useEffect, useState } from "react";
import DateTimeFilter from './DateTimeFilter';
import { api } from "../../api";

type PromptInput = {
  key: string;
  origin: string;
  prompt_set: { topics: string[]; version: number; prompts: unknown[] };
};

type CalendarItem = {
  articleId: string;
  title: string;
  keyword: string;
  week: number;
  plannedFor: string;
  status: string;
  checkpoint: { error?: string } | null;
};

type Calendar = {
  id: string;
  startDate: string;
  endDate: string;
  engine: "ai" | "demo";
  status: "planned" | "running" | "completed" | "completed_with_errors";
  items: CalendarItem[];
};

const calendarLabels = {
  planned: "Đã lưu",
  running: "Đang tạo bài",
  completed: "Đã xử lý xong",
  completed_with_errors: "Có bài cần xử lý",
};

const itemLabels: Record<string, string> = {
  todo: "Chưa chạy", researching: "Tìm nguồn", drafting: "Đang xử lý",
  review: "Chờ duyệt", approved: "Đã duyệt", failed: "Lỗi xử lý", deleted: "Đã xóa bài",
};

const prettyDate = (value: string) => value.split("-").reverse().join("/");

const engineLabel = (engine: Calendar["engine"]) => engine === "ai" ? "Tạo bằng AI" : "Dữ liệu mẫu";

export function ContentCalendar({ aiConfigured, openPrompts, newsroomId }: {
  aiConfigured: boolean;
  openPrompts: () => void;
  newsroomId?: string;
}) {
  const [inputs, setInputs] = useState<PromptInput[]>([]);
  const [calendars, setCalendars] = useState<Calendar[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [promptKey, setPromptKey] = useState("");
  const [startDate, setStartDate] = useState(() => new Date().toLocaleDateString("sv-SE"));
  const [engine, setEngine] = useState<Calendar["engine"]>(aiConfigured ? "ai" : "demo");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selectedInput = inputs.find((set) => set.key === promptKey);
  const selected = calendars.find((calendar) => calendar.id === selectedId);
  const runningId = selected?.status === "running" ? selected.id : undefined;

  useEffect(() => {
    const request = new AbortController();
    const headers = newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined;
    Promise.all([
      api<PromptInput[]>("/b04/inputs", { signal: request.signal, headers }),
      api<Calendar[]>("/content-calendars", { signal: request.signal, headers }),
    ]).then(([promptSets, plans]) => {
      if (request.signal.aborted) return;
      setInputs(promptSets);
      setPromptKey(promptSets[0]?.key || "");
      setCalendars(plans);
      setSelectedId((plans.find((plan) => plan.status === "running") ?? plans.at(-1))?.id || "");
    }).catch((cause: Error) => {
      if (!request.signal.aborted) setError(cause.message);
    }).finally(() => {
      if (!request.signal.aborted) setLoading(false);
    });
    return () => request.abort();
  }, [newsroomId]);

  useEffect(() => {
    if (!runningId) return;
    const request = new AbortController();
    let timer: number;
    const load = async () => {
      try {
        const plan = await api<Calendar>(`/content-calendars/${runningId}`, { signal: request.signal,
          headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined });
        if (request.signal.aborted) return;
        setCalendars((current) => current.map((item) => item.id === plan.id ? plan : item));
        setError("");
        if (plan.status !== "running") return;
      } catch (cause) {
        if (request.signal.aborted) return;
        setError((cause as Error).message);
      }
      timer = window.setTimeout(load, 2000);
    };
    timer = window.setTimeout(load, 2000);
    return () => {
      request.abort();
      window.clearTimeout(timer);
    };
  }, [runningId, newsroomId]);

  async function saveOrStart(path: string, body?: object) {
    setBusy(true);
    setError("");
    try {
      const plan = await api<Calendar>(path, {
        method: "POST",
        headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
        body: JSON.stringify(body ?? {}),
      });
      setCalendars((current) => current.some((item) => item.id === plan.id)
        ? current.map((item) => item.id === plan.id ? plan : item)
        : [...current, plan]);
      setSelectedId(plan.id);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="form-stack content-calendar">
    {loading && <p role="status">Đang tải lịch và bộ prompt…</p>}
    {error && <p className="error-inline" role="alert">{error}</p>}
    {!!calendars.length && <label className="content-calendar-field">
      Lịch đã lưu
      <select value={selectedId} disabled={busy} onChange={(event) => {
        setSelectedId(event.target.value);
        setError("");
      }}>
        <option value="">Tạo lịch mới</option>
        {calendars.map((plan) => <option key={plan.id} value={plan.id}>
          {prettyDate(plan.startDate)} đến {prettyDate(plan.endDate)}: {engineLabel(plan.engine)}, {calendarLabels[plan.status]}
        </option>)}
      </select>
    </label>}
    {!loading && !selected && inputs.length > 0 && <p className="content-calendar-note">
      <strong>4 tuần, 8 bài viết.</strong> Chọn ngày bắt đầu và nguồn câu hỏi để lên kế hoạch.
    </p>}
    {selected ? <>
      <p className="role-context" role="status">
        {calendarLabels[selected.status]}, {selected.items.length} bài ({selected.engine === "ai" ? "tạo bằng AI" : "dữ liệu mẫu"})
      </p>
      <div className="content-calendar-weeks">
        {[1, 2, 3, 4].map((week) => <section key={week}>
          <h3>Tuần {week}</h3>
          <ul>{selected.items.filter((item) => item.week === week).map((item) => <li key={item.articleId}>
            <strong>{item.title}</strong>
            <small>Từ khóa chính: {item.keyword}</small>
            <small>
              <time dateTime={item.plannedFor}>{prettyDate(item.plannedFor)}</time>, {itemLabels[item.status] ?? item.status}
            </small>
            {item.checkpoint?.error && <small className="error-inline">{item.checkpoint.error}</small>}
          </li>)}</ul>
        </section>)}
      </div>
      {selected.status === "planned" && <div className="modal-actions">
        <button type="button" className="button button-primary" disabled={busy || (selected.engine === "ai" && !aiConfigured)}
          onClick={() => void saveOrStart(`/content-calendars/${selected.id}/start`)}>
          {busy ? "Đang bắt đầu…" : `Bắt đầu tạo ${selected.items.length} bài`}
        </button>
      </div>}
      {selected.status === "planned" && selected.engine === "ai" && !aiConfigured &&
        <p className="role-context">Chưa cấu hình AI để chạy lịch này.</p>}
    </> : !loading && (inputs.length ? <form onSubmit={(event) => {
      event.preventDefault();
      if (!busy && promptKey && startDate) void saveOrStart("/content-calendars", { promptSetKey: promptKey, startDate, engine });
    }}>
      <label className="content-calendar-field">
        Bộ câu hỏi khách hàng
        <select required value={promptKey} disabled={busy} onChange={(event) => setPromptKey(event.target.value)}>
          {inputs.map((input) => <option key={input.key} value={input.key}>
            Phiên bản {input.prompt_set.version}, {input.prompt_set.prompts.length} câu
            {input.origin === "authored_fixture" ? ", bộ mẫu" : ""}
          </option>)}
        </select>
      </label>
      {selectedInput && <p className="content-calendar-note content-calendar-topics">
        {selectedInput.prompt_set.topics.join(", ")}
      </p>}
      <div className="content-calendar-settings">
        <div className="content-calendar-field">
          <span>Ngày bắt đầu</span>
          <DateTimeFilter label="Ngày bắt đầu" dateOnly value={startDate} disabled={busy} onChange={setStartDate} />
        </div>
        <label className="content-calendar-field">
          Cách tạo bài
          <select value={engine} disabled={busy} onChange={(event) => setEngine(event.target.value as Calendar["engine"])}>
            <option value="ai" disabled={!aiConfigured}>Tạo bằng AI</option>
            <option value="demo">Dữ liệu mẫu</option>
          </select>
        </label>
      </div>
      <div className="content-calendar-footer">
        <p className="content-calendar-note">Lưu lịch chưa bắt đầu tạo bài.</p>
        <button type="submit" className="button button-primary" disabled={busy || !promptKey || !startDate}>
          {busy ? "Đang lưu…" : "Lưu và xem lịch"}
        </button>
      </div>
    </form> : !error && <>
      <p className="role-context">Tòa soạn chưa có bộ câu hỏi khách hàng. Tạo hoặc nhập một bộ câu hỏi để lập lịch.</p>
      <button type="button" className="button button-secondary" onClick={openPrompts}>Mở Câu hỏi khách hàng</button>
    </>)}
  </div>;
}
