import { useEffect, useId, useRef, useState } from "react";
import { ArrowLeft, ArrowUpRight, CalendarDays, Pencil } from "lucide-react";
import { api } from "../../api";
import { type Calendar, getCachedCalendar, upsertCachedCalendar } from "./ContentCalendar";
import { TimeSelect, calendarToday, nextLocalDay } from "./CalendarLayout";
import { CalendarProgress, calendarItemLabels } from "./CalendarProgress";
import { notifyToast } from "../../components/ToastHost";

type Topic = { title: string; keyword: string; targetPrompt: { id: string } };
const dayFormat = new Intl.DateTimeFormat("vi-VN", {
  weekday: "short", day: "numeric", month: "numeric", timeZone: "UTC",
});
const dayLabel = (date: string) => dayFormat.format(new Date(`${date}T00:00:00Z`));

export default function CalendarTopicPage({ planId, newsroomId, aiConfigured, canEdit, connected, onCancel, onOpenArticle, onStarted, compact = false }: {
  compact?: boolean;
  planId: string;
  newsroomId: string;
  aiConfigured: boolean;
  canEdit: boolean;
  connected: boolean;
  onCancel: () => void;
  onOpenArticle: (id: string) => void;
  onStarted?: (plan: Calendar) => void;
}) {
  const id = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (compact) heading.current?.focus({ preventScroll: true });
  }, [compact]);

  const [plan, setPlan] = useState<Calendar | undefined>(() => getCachedCalendar(newsroomId, planId));
  const [choices, setChoices] = useState<Topic[]>();
  const [editing, setEditing] = useState("");
  const [replacement, setReplacement] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const base = `/content-calendars/${encodeURIComponent(planId)}`;
  const running = plan?.status === "running";

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal, headers: {"X-Folio-Newsroom": newsroomId} };
    api<Calendar>(base, options).then(value => {
      if (!controller.signal.aborted) {
        upsertCachedCalendar(newsroomId, value);
        setPlan(value);
      }
    }).catch((cause: Error) => {
      if (!controller.signal.aborted) setError(cause.message);
    });
    api<Topic[]>(`${base}/topics`, options).then(value => {
      if (!controller.signal.aborted) setChoices(value);
    }).catch((cause: Error) => {
      if (!controller.signal.aborted) setError(cause.message);
    });
    return () => controller.abort();
  }, [base, newsroomId]);

  useEffect(() => {
    if (!running) return;
    const controller = new AbortController();
    let timer = 0;
    const load = async () => {
      try {
        const current = await api<Calendar>(base, {
          signal: controller.signal, headers: {"X-Folio-Newsroom": newsroomId},
        });
        if (controller.signal.aborted) return;
        upsertCachedCalendar(newsroomId, current);
        setPlan(current);
        if (current.status !== "running") return;
      } catch (cause) {
        if (controller.signal.aborted) return;
        setError((cause as Error).message);
      }
      timer = window.setTimeout(load, 1800);
    };
    timer = window.setTimeout(load, 1800);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [base, newsroomId, running]);

  async function update(path: string, method: "PATCH" | "POST", body?: object) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const headers = { "X-Folio-Newsroom": newsroomId };
      if (method === "POST" && path.endsWith("/start") && containsPastDays) {
        const shifted = await api<Calendar>(base, {
          method: "PATCH",
          headers,
          body: JSON.stringify({ startDate: nextLocalDay() }),
        });
        upsertCachedCalendar(newsroomId, shifted);
        setPlan(shifted);
        notifyToast({
          message: "Đã tự động dời lịch nháp sang từ ngày mai để bắt đầu tạo bài.",
          tone: "info",
        });
      }
      const updated = await api<Calendar>(path, {
        method, headers, body: JSON.stringify(body ?? {}),
      });
      upsertCachedCalendar(newsroomId, updated);
      setPlan(updated);
      setEditing("");
      setReplacement("");
      const isTimePatch = method === "PATCH" && body && "plannedTime" in body && !("promptId" in body);
      const msg = isTimePatch
        ? "Đã cập nhật giờ đăng dự kiến."
        : method === "PATCH"
          ? "Đã đổi chủ đề, giữ nguyên ngày."
          : `Đã bắt đầu tạo ${updated.items.length} bài viết theo lịch.`;
      if (method === "PATCH") setNotice(msg);
      notifyToast({ message: msg, tone: "ok" });
      if (method === "POST") {
        window.dispatchEvent(
          new CustomEvent("folio:workspace-changed", { detail: { watchRunningMs: 25_000 } }),
        );
        window.dispatchEvent(
          new CustomEvent("folio:calendars-updated", {
            detail: {
              roomId: newsroomId,
              planId: updated.id,
              action: "started",
              itemCount: updated.items.length,
            },
          }),
        );
        onStarted?.(updated);
      }
    } catch (cause) {
      const msg = (cause as Error).message;
      setError(msg);
      notifyToast({ message: msg, tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const editable = canEdit && plan?.status === "planned";
  const locked = busy || !connected;
  const items = (plan?.items ?? []).filter(item => item.status !== "deleted");
  const today = calendarToday();
  const containsPastDays = items.some(item => item.plannedFor < today);
  const used = new Set(items.map(item => item.targetPrompt.id));
  const choicePool = (choices ?? []).filter(topic => !used.has(topic.targetPrompt.id));

  return <section className={`calendar-topic-page${compact ? " is-compact" : ""}`} aria-labelledby={`${id}-title`}>
    <header className="calendar-topic-header">
      {!compact && <button type="button" className="text-link" onClick={onCancel} disabled={busy}><ArrowLeft size={16} /> Quay lại lịch</button>}
      {compact ? <h2 id={`${id}-title`} ref={heading} tabIndex={-1} className="sr-only">Chủ đề theo lịch</h2> : <h1 id={`${id}-title`}>Chủ đề theo lịch</h1>}
      {plan && <p><CalendarDays size={15} aria-hidden="true" /> {dayLabel(plan.startDate)} đến {dayLabel(plan.endDate)}, {items.length} bài</p>}
    </header>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {notice && <p className="content-calendar-note" role="status">{notice}</p>}
    {!plan && !error && <p role="status">Đang tải chủ đề…</p>}
    {!compact && editable && <p className="calendar-topic-instruction">Bấm vào một chủ đề để chọn lại. Folia chỉ bắt đầu viết khi bạn xác nhận.</p>}
    {editable && containsPastDays && <p className="content-calendar-note">Lịch có ngày đã qua. Khi bấm Tạo {items.length} bài, Folia sẽ tự động dời lịch sang từ ngày mai.</p>}
    {editable && choices && !choicePool.length && <p className="content-calendar-note">Không còn chủ đề chưa dùng trong bộ câu hỏi của lịch.</p>}
    {plan && <div className="calendar-topic-layout"><div className="calendar-topic-weeks">
      {[1, 2, 3, 4].map(week => <section key={week} className="calendar-topic-week" aria-labelledby={`${id}-week-${week}`}>
        {compact ? <h3 id={`${id}-week-${week}`}>Tuần {week}</h3> : <h2 id={`${id}-week-${week}`}>Tuần {week}</h2>}
        <ul>{items.filter(item => item.week === week).map(item => <li key={item.articleId} data-planned-for={item.plannedFor}>
          <div className="calendar-topic-slot-row">
            <time dateTime={item.plannedFor}>
              {dayLabel(item.plannedFor)}, {item.plannedTime || "00:00"}
            </time>
            {editable && (
              <span className="calendar-topic-time-edit">
                <TimeSelect
                  value={item.plannedTime || "00:00"}
                  disabled={locked}
                  ariaLabel={`Đổi giờ đăng ngày ${dayLabel(item.plannedFor)}`}
                  onChange={(nextTime) => {
                    if (nextTime && !locked) {
                      void update(base, "PATCH", { articleId: item.articleId, plannedTime: nextTime });
                    }
                  }}
                />
              </span>
            )}
          </div>
          {editable ? <button type="button" className="calendar-topic-choice" disabled={locked || !choicePool.length}
            aria-expanded={editing === item.articleId} aria-label={`Đổi chủ đề ngày ${dayLabel(item.plannedFor)}: ${item.title}`}
            onClick={() => { setEditing(editing === item.articleId ? "" : item.articleId); setReplacement(""); }}>
            <span>{item.title}</span><Pencil size={15} aria-hidden="true" />
          </button> : <strong>{item.title}</strong>}
          <small>Từ khóa: {item.keyword}</small>
          {editable && editing === item.articleId && <form className="calendar-topic-editor" onSubmit={event => {
            event.preventDefault();
            if (replacement && !locked) void update(`${base}/items/${encodeURIComponent(item.articleId)}/topic`, "PATCH", {promptId: replacement});
          }}>
            <label>Chọn chủ đề khác
              <select value={replacement} onChange={event => setReplacement(event.target.value)} disabled={locked}>
                <option value="">Chọn từ bộ câu hỏi của lịch</option>
                {choicePool.map(topic => <option key={topic.targetPrompt.id} value={topic.targetPrompt.id}>{topic.title}</option>)}
              </select>
            </label>
            <div>
              <button type="button" className="button button-secondary" disabled={locked} onClick={() => setEditing("")}>Bỏ qua</button>
              <button type="submit" className="button button-primary" disabled={locked || !replacement}>Lưu chủ đề</button>
            </div>
          </form>}
          {!editable && <div className="calendar-topic-status">
            <span>{calendarItemLabels[item.status] ?? item.status}</span>
            {["review", "approved"].includes(item.status) &&
              <button type="button" className="text-link" onClick={() => onOpenArticle(item.articleId)}>Mở bài <ArrowUpRight size={13} /></button>}
          </div>}
          {item.checkpoint?.error && <p className="error-inline">{item.checkpoint.error}</p>}
        </li>)}</ul>
      </section>)}
    </div>
    <CalendarProgress plan={plan} compact={compact} />
    </div>}
    {(compact || editable) && <footer className="calendar-topic-footer">
      <button type="button" className="button button-secondary" disabled={busy} onClick={onCancel}>{compact ? "Quay lại lịch" : "Hủy tạo lịch"}</button>
      {editable && <button type="button" className="button button-primary" disabled={locked || !!editing || (plan.engine === "ai" && !aiConfigured)}
        onClick={() => void update(`${base}/start`, "POST")}>Tạo {items.length} bài</button>}
    </footer>}
  </section>;
}
