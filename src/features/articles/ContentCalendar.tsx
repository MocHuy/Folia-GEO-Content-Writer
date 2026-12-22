import { useEffect, useRef, useState } from "react";
import {
  CalendarLayout,
  CalendarStartPicker,
  calendarToday,
  nextLocalDay,
} from "./CalendarLayout";
import { api } from "../../api";
import { CalendarProgress } from "./CalendarProgress";

type PromptInput = { key: string };

export type CalendarItem = {
  articleId: string;
  title: string;
  keyword: string;
  week: number;
  plannedFor: string;
  plannedTime?: string;
  autoPublishOnApprove?: boolean;
  status: string;
  checkpoint: { error?: string } | null;
  targetPrompt: { id: string; text: string };
};

export type Calendar = {
  id: string;
  origin?: string;
  defaultPublishTime?: string;
  startDate: string;
  endDate: string;
  engine: "ai" | "demo";
  status: "planned" | "running" | "completed" | "completed_with_errors" | "cancelled";
  items: CalendarItem[];
};

type CalendarRoomCache = {
  calendars?: Calendar[];
  promptKey?: string;
};

const roomCache = new Map<string, CalendarRoomCache>();
const cacheListeners = new Set<(newsroomId: string | undefined) => void>();
const cacheKeyFor = (newsroomId?: string) => newsroomId || "__default__";

function notifyCalendarCache(newsroomId: string | undefined) {
  for (const listener of cacheListeners) {
    try {
      listener(newsroomId);
    } catch {
      /* Ignore listener errors. */
    }
  }
}

export function subscribeCalendarCache(
  listener: (newsroomId: string | undefined) => void,
): () => void {
  cacheListeners.add(listener);
  return () => {
    cacheListeners.delete(listener);
  };
}

export function getCachedCalendars(newsroomId: string | undefined): Calendar[] | undefined {
  return roomCache.get(cacheKeyFor(newsroomId))?.calendars;
}

export function isVisibleStartedCalendar(plan: Calendar): boolean {
  if (plan.status === "planned") return false;
  const remaining = plan.items.filter((item) => item.status !== "deleted");
  return remaining.length > 0;
}

export function primeCalendarCache(newsroomId: string | undefined, calendars: Calendar[]) {
  const key = cacheKeyFor(newsroomId);
  const prev = roomCache.get(key) ?? {};
  roomCache.set(key, { ...prev, calendars });
  notifyCalendarCache(newsroomId);
}

export function upsertCachedCalendar(newsroomId: string | undefined, plan: Calendar) {
  const key = cacheKeyFor(newsroomId);
  const prev = roomCache.get(key) ?? {};
  const list = prev.calendars ?? [];
  const next = list.some((item) => item.id === plan.id)
    ? list.map((item) => (item.id === plan.id ? plan : item))
    : [...list, plan];
  roomCache.set(key, { ...prev, calendars: next });
  notifyCalendarCache(newsroomId);
}

export function removeCachedCalendar(newsroomId: string | undefined, planId: string) {
  const key = cacheKeyFor(newsroomId);
  const prev = roomCache.get(key) ?? {};
  const list = prev.calendars ?? [];
  roomCache.set(key, { ...prev, calendars: list.filter((item) => item.id !== planId) });
  notifyCalendarCache(newsroomId);
}

export function getCachedCalendar(newsroomId: string | undefined, planId: string): Calendar | undefined {
  return roomCache.get(cacheKeyFor(newsroomId))?.calendars?.find((item) => item.id === planId);
}

export function primePromptKeyCache(newsroomId: string | undefined, promptKey: string) {
  const key = cacheKeyFor(newsroomId);
  const prev = roomCache.get(key) ?? {};
  roomCache.set(key, { ...prev, promptKey });
}

function pickInitialPlan(plans: Calendar[], initialPlanId?: string) {
  const visiblePlans = plans.filter(
    (plan) => plan.items.some((item) => item.status !== "deleted"),
  );
  return plans.find((plan) => plan.id === initialPlanId)
    ?? visiblePlans.find((plan) => plan.status === "running")
    ?? visiblePlans.at(-1);
}

export function ContentCalendar({ aiConfigured, openPrompts, newsroomId, onReview, initialPlanId, onCancel }: {
  aiConfigured: boolean;
  openPrompts: () => void;
  newsroomId?: string;
  onReview: (id: string) => void;
  initialPlanId?: string;
  onCancel?: () => void;
}) {
  const initialCache = roomCache.get(cacheKeyFor(newsroomId));
  const [calendars, setCalendars] = useState<Calendar[]>(() => initialCache?.calendars ?? []);
  const [selectedId, setSelectedId] = useState(() => pickInitialPlan(initialCache?.calendars ?? [], initialPlanId)?.id || "");
  const [promptKey, setPromptKey] = useState(() => initialCache?.promptKey ?? "");
  const [startDate, setStartDate] = useState(nextLocalDay);
  const engine: Calendar["engine"] = aiConfigured ? "ai" : "demo";
  const [loading, setLoading] = useState(() => !(initialCache?.calendars !== undefined && initialCache?.promptKey !== undefined));
  const [revealId, setRevealId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const userClearedSelection = useRef(false);
  const selected = calendars.find((calendar) => calendar.id === selectedId);
  const runningId = selected?.status === "running" ? selected.id : undefined;

  useEffect(() => {
    userClearedSelection.current = false;
    const cached = roomCache.get(cacheKeyFor(newsroomId));
    const hasWarmCache = cached?.calendars !== undefined && cached?.promptKey !== undefined;
    if (hasWarmCache) {
      setCalendars(cached.calendars!);
      setPromptKey(cached.promptKey!);
      setSelectedId(pickInitialPlan(cached.calendars!, initialPlanId)?.id || "");
      setLoading(false);
    } else {
      setLoading(true);
    }
    const request = new AbortController();
    const headers = newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined;
    Promise.all([
      api<PromptInput[]>("/b04/inputs?view=summary", { signal: request.signal, headers }),
      api<Calendar[]>("/content-calendars", { signal: request.signal, headers }),
    ]).then(([promptSets, plans]) => {
      if (request.signal.aborted) return;
      const latestKey = promptSets[0]?.key || "";
      primePromptKeyCache(newsroomId, latestKey);
      primeCalendarCache(newsroomId, plans);
      setPromptKey(latestKey);
      setCalendars(plans);
      const picked = pickInitialPlan(plans, initialPlanId);
      if (!userClearedSelection.current) {
        setSelectedId(picked?.id || "");
      }
      const today = calendarToday();
      if (picked && picked.status === "planned" && picked.items.some((item) => item.plannedFor < today)) {
        const freshStart = nextLocalDay();
        api<Calendar>(`/content-calendars/${picked.id}`, {
          method: "PATCH",
          signal: request.signal,
          headers,
          body: JSON.stringify({ startDate: freshStart }),
        }).then((shifted) => {
          if (request.signal.aborted) return;
          upsertCachedCalendar(newsroomId, shifted);
          setCalendars((current) => current.map((item) => item.id === shifted.id ? shifted : item));
        }).catch(() => {
          // Keep original draft visible; user can still click Tạo bài or adjust date manually.
        });
      }
    }).catch((cause: Error) => {
      if (!request.signal.aborted) setError(cause.message);
    }).finally(() => {
      if (!request.signal.aborted) setLoading(false);
    });
    return () => request.abort();
  }, [newsroomId, initialPlanId]);

  useEffect(() => {
    if (!runningId) return;
    const request = new AbortController();
    let timer: number;
    const load = async () => {
      try {
        const plan = await api<Calendar>(`/content-calendars/${runningId}`, { signal: request.signal,
          headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined });
        if (request.signal.aborted) return;
        upsertCachedCalendar(newsroomId, plan);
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

  async function saveOrStart(path: string, body?: object, method: "POST" | "PATCH" = "POST") {
    setBusy(true);
    setError("");
    try {
      const plan = await api<Calendar>(path, {
        method,
        headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
        body: JSON.stringify(body ?? {}),
      });
      userClearedSelection.current = false;
      upsertCachedCalendar(newsroomId, plan);
      setCalendars((current) => current.some((item) => item.id === plan.id)
        ? current.map((item) => item.id === plan.id ? plan : item)
        : [...current, plan]);
      setSelectedId(plan.id);
      if (path === "/content-calendars") setRevealId(plan.id);
      return true;
    } catch (cause) {
      setError((cause as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return <div className="form-stack content-calendar">
    {loading && <p role="status">Đang tải lịch và bộ prompt…</p>}
    {error && <p className="error-inline" role="alert">{error}</p>}
    {selected ? <>
      <div className="content-calendar-plan-scroll">
        <CalendarLayout key={selected.id} plan={selected} busy={busy} reveal={revealId === selected.id}
          progress={selected.status !== "planned" && (
            <CalendarProgress plan={selected} compact>
              <button type="button" className="text-link calendar-progress-detail" onClick={() => onReview(selected.id)}>
                {selected.status === "running" ? "Xem chi tiết" : "Xem chủ đề"}
              </button>
              {selected.status !== "running" && <button type="button" className="text-link calendar-progress-detail"
                onClick={() => { userClearedSelection.current = true; setSelectedId(""); setRevealId(""); setError(""); }}>Lịch mới</button>}
            </CalendarProgress>
          )}
          onStartDateChange={(startDate) => saveOrStart(`/content-calendars/${selected.id}`, { startDate }, "PATCH")}
          onChange={(day, articleId) => saveOrStart(`/content-calendars/${selected.id}`,
            { plannedFor: day, ...(articleId ? { articleId } : {}) }, "PATCH")} />
        {selected.status === "planned" && selected.engine === "ai" && !aiConfigured &&
          <p className="role-context">Chưa cấu hình AI để chạy lịch này.</p>}
      </div>
      {selected.status === "planned" && <div className="content-calendar-run">
        <button type="button" className="button button-secondary" disabled={busy} onClick={() => {
          userClearedSelection.current = true;
          setSelectedId("");
          setRevealId("");
          setError("");
        }}>Lịch mới</button>
        <button type="button" className="button button-primary"
          disabled={busy}
          onClick={() => onReview(selected.id)}>
          {busy ? "Đang lưu…" : `Xem ${selected.items.length} chủ đề`}
        </button>
      </div>}
    </> : !loading && (promptKey ? <form className="content-calendar-create" onSubmit={(event) => {
      event.preventDefault();
      if (!busy && startDate >= calendarToday()) {
        void saveOrStart("/content-calendars", {
          promptSetKey: promptKey,
          startDate,
          engine,
        });
      }
    }}>
      <CalendarStartPicker
        value={startDate}
        disabled={busy}
        onChange={setStartDate}
      />
      {!aiConfigured && <p className="content-calendar-note">Chưa cấu hình AI, lịch dùng dữ liệu mẫu.</p>}
      <div className="content-calendar-footer">
        {onCancel && <button type="button" className="button button-secondary" disabled={busy} onClick={onCancel}>Hủy tạo lịch</button>}
        <button type="submit" className="button button-primary" disabled={busy || startDate < calendarToday()}>
          {busy ? "Đang xếp lịch…" : "Gợi ý 8 ngày"}
        </button>
      </div>
    </form> : !error && <>
      <p className="role-context">Tòa soạn chưa có bộ câu hỏi khách hàng. Tạo hoặc nhập một bộ câu hỏi để lập lịch.</p>
      <button type="button" className="button button-secondary" onClick={openPrompts}>Mở Câu hỏi khách hàng</button>
    </>)}
  </div>;
}
