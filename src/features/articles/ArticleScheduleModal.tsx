import { useEffect, useMemo, useState } from "react";
import { CalendarDays, Clock, Loader2, Trash2 } from "lucide-react";
import { api } from "../../api";
import { Modal } from "../../components";
import { notifyToast } from "../../components/ToastHost";
import { useSlidingIndicator } from "../../components/useSlidingIndicator";
import type { Article } from "../../types";
import {
  type Calendar,
  upsertCachedCalendar,
} from "./ContentCalendar";
import {
  CalendarStartPicker,
  TimeSelect,
  calendarToday,
  defaultPublishTimeForDate,
  nextLocalDay,
} from "./CalendarLayout";
import "./article-schedule-modal.css";

const DAY_MS = 86_400_000;
const WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const dateValue = (day: string) => new Date(`${day}T00:00:00Z`);
const addDays = (date: Date, days: number) => new Date(date.getTime() + days * DAY_MS);
const dayKey = (value: Date) => value.toISOString().slice(0, 10);
const shortFmt = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
});
const fullFmt = new Intl.DateTimeFormat("vi-VN", {
  weekday: "long",
  day: "numeric",
  month: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

function formatShort(isoDate: string): string {
  return shortFmt.format(dateValue(isoDate)).replace(/[-.]/g, "/");
}

function daysInPlanWindow(startDate: string, endDate: string) {
  const from = dateValue(startDate);
  const to = dateValue(endDate);
  const monday = (day: Date) => addDays(day, -((day.getUTCDay() + 6) % 7));
  const firstOfMonth = new Date(from.getTime());
  firstOfMonth.setUTCDate(1);
  const monthStart = monday(firstOfMonth);
  const leading = addDays(monthStart, 41) >= to ? monthStart : addDays(monday(from), -7);
  const startOffset = Math.round((from.getTime() - leading.getTime()) / DAY_MS);
  const totalDays = Math.round((to.getTime() - from.getTime()) / DAY_MS) + 1;
  const count = Math.max(42, Math.ceil((totalDays + startOffset) / 7) * 7);
  return Array.from({ length: count }, (_, index) => {
    const date = addDays(leading, index);
    const offset = index - startOffset;
    const week = offset >= 0 && offset < totalDays ? Math.floor(offset / 7) + 1 : 0;
    return { date, week, offset };
  });
}

function firstAvailableDayInPlan(plan: Calendar, articleId: string, today: string): string {
  const existing = plan.items.find(
    (item) => item.articleId === articleId && item.status !== "deleted",
  );
  if (existing) return existing.plannedFor;
  const occupied = new Set(
    plan.items
      .filter((item) => item.articleId !== articleId && item.status !== "deleted")
      .map((item) => item.plannedFor),
  );
  const start = dateValue(plan.startDate);
  for (let offset = 0; offset < 28; offset += 1) {
    const candidate = dayKey(addDays(start, offset));
    if (candidate >= today && !occupied.has(candidate)) {
      return candidate;
    }
  }
  return "";
}

type ScheduleMode = "existing" | "new";

export default function ArticleScheduleModal({
  open,
  article,
  calendars,
  newsroomId,
  connected = true,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  article: Article | null;
  calendars: Calendar[];
  newsroomId?: string;
  connected?: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => Promise<void> | void;
}) {
  const today = calendarToday();
  const selectableCalendars = useMemo(
    () => calendars.filter((plan) => plan.endDate >= today),
    [calendars, today],
  );
  const hasExisting = selectableCalendars.length > 0;

  const [mode, setMode] = useState<ScheduleMode>("new");
  const [selectedCalendarId, setSelectedCalendarId] = useState("");
  const [selectedDate, setSelectedDate] = useState(nextLocalDay);
  const [plannedTime, setPlannedTime] = useState("00:00");
  const [autoPublishOnApprove, setAutoPublishOnApprove] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const modeIndicator = useSlidingIndicator<HTMLDivElement>(
    "button.is-active",
    [mode, open, hasExisting],
  );

  // Initialize state cleanly whenever the modal opens for a target article.
  useEffect(() => {
    if (!open || !article) return;
    setError("");
    const linkedPlan =
      selectableCalendars.find(
        (plan) =>
          plan.id === (article.scheduledPublish?.calendarId || article.calendarId) ||
          plan.items.some((item) => item.articleId === article.id && item.status !== "deleted"),
      ) ?? selectableCalendars[0];

    const initialMode: ScheduleMode = linkedPlan ? "existing" : "new";
    setMode(initialMode);
    setAutoPublishOnApprove(article.scheduledPublish?.autoPublishOnApprove ?? true);

    if (initialMode === "existing" && linkedPlan) {
      setSelectedCalendarId(linkedPlan.id);
      const slot = linkedPlan.items.find(
        (item) => item.articleId === article.id && item.status !== "deleted",
      );
      const pickedDay =
        slot?.plannedFor ||
        firstAvailableDayInPlan(linkedPlan, article.id, today) ||
        nextLocalDay();
      setSelectedDate(pickedDay);
      setPlannedTime(
        article.scheduledPublish?.plannedTime ||
          slot?.plannedTime ||
          defaultPublishTimeForDate(pickedDay).time,
      );
    } else {
      setSelectedCalendarId("");
      const fallbackDate =
        article.scheduledPublish?.plannedFor && article.scheduledPublish.plannedFor >= today
          ? article.scheduledPublish.plannedFor
          : nextLocalDay();
      setSelectedDate(fallbackDate);
      setPlannedTime(
        article.scheduledPublish?.plannedTime ||
          defaultPublishTimeForDate(fallbackDate).time,
      );
    }
  }, [open, article?.id]);

  const activePlan = useMemo(
    () => selectableCalendars.find((plan) => plan.id === selectedCalendarId) ?? selectableCalendars[0],
    [selectableCalendars, selectedCalendarId],
  );

  const occupiedMap = useMemo(() => {
    const map = new Map<string, { title: string; time: string; tone: number; own: boolean }>();
    if (!activePlan || !article) return map;
    const sorted = [...activePlan.items]
      .filter((item) => item.status !== "deleted")
      .sort((a, b) => a.plannedFor.localeCompare(b.plannedFor));
    sorted.forEach((item, idx) => {
      const tone = sorted
        .slice(0, idx)
        .filter((other) => other.week === item.week).length;
      map.set(item.plannedFor, {
        title: item.title,
        time: item.plannedTime || "00:00",
        tone: tone % 2,
        own: item.articleId === article.id,
      });
    });
    return map;
  }, [activePlan, article]);

  const visibleDays = useMemo(
    () => (activePlan ? daysInPlanWindow(activePlan.startDate, activePlan.endDate) : []),
    [activePlan],
  );

  const leadInfo = useMemo(
    () => (selectedDate ? defaultPublishTimeForDate(selectedDate) : null),
    [selectedDate],
  );

  function switchMode(nextMode: ScheduleMode) {
    setMode(nextMode);
    setError("");
    if (nextMode === "existing" && activePlan && article) {
      const nextDay = firstAvailableDayInPlan(activePlan, article.id, today);
      setSelectedDate(nextDay);
      if (nextDay) {
        const own = activePlan.items.find(
          (item) => item.articleId === article.id && item.plannedFor === nextDay,
        );
        setPlannedTime(own?.plannedTime || defaultPublishTimeForDate(nextDay).time);
      }
    } else if (nextMode === "new") {
      const nextDay = selectedDate && selectedDate >= today ? selectedDate : nextLocalDay();
      setSelectedDate(nextDay);
      setPlannedTime(defaultPublishTimeForDate(nextDay).time);
    }
  }

  function handleSelectExistingPlan(planId: string) {
    setSelectedCalendarId(planId);
    setError("");
    const plan = selectableCalendars.find((item) => item.id === planId);
    if (!plan || !article) return;
    const nextDay = firstAvailableDayInPlan(plan, article.id, today);
    setSelectedDate(nextDay);
    if (nextDay) {
      const own = plan.items.find(
        (item) => item.articleId === article.id && item.plannedFor === nextDay,
      );
      setPlannedTime(own?.plannedTime || defaultPublishTimeForDate(nextDay).time);
    }
  }

  function handlePickDate(day: string) {
    setSelectedDate(day);
    setPlannedTime(defaultPublishTimeForDate(day).time);
    setError("");
  }

  async function submit(actionMode: ScheduleMode | "clear") {
    if (!article || busy || !connected) return;
    setBusy(true);
    setError("");
    try {
      const body =
        actionMode === "clear"
          ? { mode: "clear" }
          : {
              mode: actionMode,
              plannedFor: selectedDate,
              plannedTime,
              autoPublishOnApprove,
              ...(actionMode === "existing" && activePlan ? { calendarId: activePlan.id } : {}),
            };
      const result = await api<{ article: Article; calendar: Calendar | null }>(
        `/articles/${encodeURIComponent(article.id)}/schedule`,
        {
          method: "POST",
          headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
          body: JSON.stringify(body),
        },
      );
      if (result.calendar) {
        upsertCachedCalendar(newsroomId, result.calendar);
      }
      window.dispatchEvent(
        new CustomEvent("folio:calendars-updated", {
          detail: { roomId: newsroomId, action: actionMode === "clear" ? "cleared" : "scheduled" },
        }),
      );
      notifyToast({
        message:
          actionMode === "clear"
            ? "Đã bỏ lịch đăng dự kiến của bài viết."
            : `Đã hẹn lịch đăng ngày ${formatShort(selectedDate)} lúc ${plannedTime}.`,
        tone: "ok",
      });
      await onSaved();
      onOpenChange(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const hasCurrentSchedule = Boolean(article?.scheduledPublish || article?.calendarId);
  const canSubmit =
    Boolean(article) &&
    connected &&
    !busy &&
    Boolean(selectedDate) &&
    Boolean(plannedTime) &&
    (mode === "new" || Boolean(activePlan));

  return (
    <Modal
      open={open && Boolean(article)}
      onOpenChange={(next) => {
        if (!busy) onOpenChange(next);
      }}
      title="Lịch đăng bài"
      description={article?.title || ""}
      className="article-schedule-modal"
    >
      {article && (
        <div className="article-schedule-body">
          <div className="article-schedule-top">
            <span className="article-schedule-label">
              <CalendarDays size={15} aria-hidden="true" />
              <span>Chọn cách xếp lịch</span>
            </span>
            <div
              ref={modeIndicator.containerRef}
              className={`home-activity-scope article-schedule-tabs${modeIndicator.visible ? " has-sliding-indicator" : ""}`}
              role="tablist"
              aria-label="Chọn đăng trên lịch cũ hoặc lịch mới"
            >
              {modeIndicator.visible && (
                <span
                  className="sliding-indicator"
                  data-animated={modeIndicator.animated ? "true" : "false"}
                  style={modeIndicator.style}
                  aria-hidden="true"
                />
              )}
              <button
                type="button"
                role="tab"
                aria-selected={mode === "existing"}
                disabled={!hasExisting || busy}
                title={!hasExisting ? "Chưa có bộ lịch khả dụng trong tòa soạn" : undefined}
                className={mode === "existing" ? "is-active" : undefined}
                onClick={() => switchMode("existing")}
              >
                Lịch cũ
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "new"}
                disabled={busy}
                className={mode === "new" ? "is-active" : undefined}
                onClick={() => switchMode("new")}
              >
                Lịch mới
              </button>
            </div>
          </div>

          {error && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}

          {mode === "existing" && activePlan ? (
            <div className="calendar-layout article-schedule-existing">
              {selectableCalendars.length > 1 && (
                <label className="article-schedule-picker">
                  <span>Bộ lịch hiện có</span>
                  <select
                    value={activePlan.id}
                    disabled={busy}
                    onChange={(event) => handleSelectExistingPlan(event.target.value)}
                  >
                    {selectableCalendars.map((plan, idx) => {
                      const activeSlots = plan.items.filter((i) => i.status !== "deleted").length;
                      const stateTag =
                        plan.status === "running"
                          ? "Đang chạy"
                          : plan.status === "planned"
                            ? "Nháp"
                            : "Hoàn tất";
                      return (
                        <option key={plan.id} value={plan.id}>
                          Lịch {formatShort(plan.startDate)} đến {formatShort(plan.endDate)} ({activeSlots} bài, {stateTag})
                          {selectableCalendars.filter(
                            (p) => p.startDate === plan.startDate && p.endDate === plan.endDate,
                          ).length > 1
                            ? ` #${idx + 1}`
                            : ""}
                        </option>
                      );
                    })}
                  </select>
                </label>
              )}

              <div className="calendar-board" aria-label="Chọn ngày trên lịch có sẵn">
                <div className="calendar-board-header">
                  <div>
                    <strong>
                      <CalendarDays size={15} aria-hidden="true" />{" "}
                      {formatShort(activePlan.startDate)} đến {formatShort(activePlan.endDate)}
                    </strong>
                    <small>{dateValue(activePlan.endDate).getUTCFullYear()}</small>
                  </div>
                  <span>
                    {activePlan.items.filter((i) => i.status !== "deleted").length} ngày đã xếp
                  </span>
                </div>
                <div className="calendar-grid" role="group" aria-label="Ngày trong khung 4 tuần">
                  {WEEKDAYS.map((wd) => (
                    <span key={wd} className="calendar-weekday" aria-hidden="true">
                      {wd}
                    </span>
                  ))}
                  {visibleDays.map(({ date, week, offset }, index) => {
                    const key = dayKey(date);
                    const occupied = occupiedMap.get(key);
                    const isPickedByOther = Boolean(occupied && !occupied.own);
                    const isSelected = key === selectedDate;
                    const inWindow = week > 0;
                    const allowed =
                      inWindow &&
                      !isPickedByOther &&
                      (key >= today || Boolean(occupied?.own));
                    const left = index % 7 === 0 || offset % 7 === 0;
                    const right = index % 7 === 6 || offset % 7 === 6;

                    return (
                      <button
                        key={key}
                        type="button"
                        className="calendar-day"
                        data-week={week || undefined}
                        data-edge={left && right ? "both" : left ? "left" : right ? "right" : undefined}
                        data-picked={isPickedByOther ? true : undefined}
                        data-tone={isPickedByOther ? occupied?.tone : undefined}
                        data-schedule-selected={isSelected || undefined}
                        data-selectable={allowed && !isSelected ? true : undefined}
                        disabled={!allowed || busy}
                        aria-pressed={isSelected}
                        title={
                          isPickedByOther && occupied
                            ? `Đã xếp (${occupied.time}): ${occupied.title}`
                            : undefined
                        }
                        aria-label={`${fullFmt.format(date)}${week ? `, tuần ${week}` : ""}${
                          isPickedByOther && occupied ? `, đã có bài ${occupied.title}` : ""
                        }`}
                        onClick={() => handlePickDate(key)}
                      >
                        <span>
                          {date.getUTCDate()}
                          {date.getUTCDate() === 1 && !isPickedByOther && !isSelected && (
                            <sup>/{date.getUTCMonth() + 1}</sup>
                          )}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="article-schedule-legend" aria-hidden="true">
                <span>
                  <i className="is-selected" /> Ngày đang chọn
                </span>
                <span>
                  <i className="is-occupied" /> Ngày đã có bài
                </span>
                <span>
                  <i className="is-free" /> Ngày trống
                </span>
              </div>

              <div className="calendar-time-panel">
                <div className="calendar-time-fields">
                  <div className="calendar-time-field">
                    <span>
                      <Clock size={12} aria-hidden="true" /> Giờ đăng dự kiến
                      {selectedDate ? ` (${formatShort(selectedDate)})` : ""}
                    </span>
                    <TimeSelect
                      value={plannedTime}
                      disabled={busy || !selectedDate}
                      ariaLabel="Giờ đăng dự kiến"
                      onChange={setPlannedTime}
                    />
                  </div>
                  <div className="article-schedule-presets" role="group" aria-label="Chọn nhanh giờ đăng">
                    <button
                      type="button"
                      disabled={busy || !selectedDate}
                      onClick={() =>
                        selectedDate && setPlannedTime(defaultPublishTimeForDate(selectedDate).time)
                      }
                    >
                      Mặc định
                    </button>
                    {["00:00", "08:00", "18:00"].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        className={plannedTime === preset ? "is-active" : undefined}
                        disabled={busy || !selectedDate}
                        onClick={() => setPlannedTime(preset)}
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                </div>
                {leadInfo && (
                  <p className="calendar-time-hint">
                    {leadInfo.isTodayLead
                      ? leadInfo.overflowedMidnight
                        ? "Chọn hôm nay cộng 5 giờ trừ hao viết bài đã chạm cuối ngày (23:59)."
                        : `Chọn hôm nay tự cộng 5 giờ trừ hao viết bài (${leadInfo.time}).`
                      : "Ngày hôm sau mặc định 00:00 sáng, chỉ tự đăng sau khi bài đã được duyệt."}
                  </p>
                )}
              </div>
            </div>
          ) : (
            <CalendarStartPicker
              singleMode
              value={selectedDate || nextLocalDay()}
              disabled={busy}
              firstTime={plannedTime}
              onFirstTimeChange={setPlannedTime}
              onChange={handlePickDate}
            />
          )}

          <label className="article-schedule-auto">
            <input
              type="checkbox"
              checked={autoPublishOnApprove}
              disabled={busy}
              onChange={(event) => setAutoPublishOnApprove(event.target.checked)}
            />
            <span>
              Đăng theo khung giờ dự kiến sau khi bài được duyệt (trước mắt hệ thống ưu tiên hoàn thiện bản thảo và chờ bạn xác nhận).
            </span>
          </label>

          <footer className="article-schedule-footer">
            <div className="article-schedule-footer-left">
              {hasCurrentSchedule && (
                <button
                  type="button"
                  className="text-link article-schedule-clear"
                  disabled={busy || !connected}
                  onClick={() => void submit("clear")}
                >
                  <Trash2 size={13} aria-hidden="true" />
                  <span>Bỏ lịch</span>
                </button>
              )}
            </div>
            <div className="article-schedule-footer-right">
              <button
                type="button"
                className="button button-secondary"
                disabled={busy}
                onClick={() => onOpenChange(false)}
              >
                Hủy
              </button>
              <button
                type="button"
                className="button button-primary"
                disabled={!canSubmit}
                onClick={() => void submit(mode)}
              >
                {busy && <Loader2 size={14} className="spin" aria-hidden="true" />}
                <span>Lưu lịch đăng</span>
              </button>
            </div>
          </footer>
        </div>
      )}
    </Modal>
  );
}
