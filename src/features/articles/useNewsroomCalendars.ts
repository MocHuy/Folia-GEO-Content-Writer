import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api";
import {
  type Calendar,
  getCachedCalendars,
  isVisibleStartedCalendar,
  primeCalendarCache,
  subscribeCalendarCache,
} from "./ContentCalendar";

function calendarProgressSignature(plans: Calendar[]): string {
  return plans
    .map(
      (plan) =>
        `${plan.id}:${plan.status}:${plan.items
          .map((item) => `${item.articleId}=${item.status}`)
          .join(",")}`,
    )
    .join("|");
}

export interface NewsroomCalendarsState {
  calendars: Calendar[];
  startedCalendars: Calendar[];
  runningCount: number;
  loading: boolean;
  error: string;
  refresh: () => Promise<void>;
}

export function useNewsroomCalendars(
  roomId?: string | null,
  options?: { enabled?: boolean; pollRunning?: boolean },
): NewsroomCalendarsState {
  const enabled = options?.enabled ?? true;
  const pollRunning = options?.pollRunning ?? false;
  const normalizedRoomId = roomId || undefined;
  const [calendars, setCalendars] = useState<Calendar[]>(
    () => (enabled && normalizedRoomId ? getCachedCalendars(normalizedRoomId) ?? [] : []),
  );
  const [loading, setLoading] = useState<boolean>(
    () => Boolean(enabled && normalizedRoomId && getCachedCalendars(normalizedRoomId) === undefined),
  );
  const [error, setError] = useState("");
  const lastSignatureRef = useRef("");

  const fetchCalendars = useCallback(
    async (signal?: AbortSignal, notifyWorkspaceOnDelta = false) => {
      if (!enabled || !normalizedRoomId) return;
      try {
        const list = await api<Calendar[]>("/content-calendars", {
          signal,
          headers: { "X-Folio-Newsroom": normalizedRoomId },
        });
        if (signal?.aborted) return;
        const nextSig = calendarProgressSignature(list);
        const changed =
          notifyWorkspaceOnDelta &&
          lastSignatureRef.current !== "" &&
          lastSignatureRef.current !== nextSig;
        lastSignatureRef.current = nextSig;
        primeCalendarCache(normalizedRoomId, list);
        setCalendars(list);
        setError("");
        if (changed) {
          window.dispatchEvent(new CustomEvent("folio:workspace-changed"));
        }
      } catch (cause) {
        if (signal?.aborted) return;
        setError((cause as Error).message);
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [enabled, normalizedRoomId],
  );

  useEffect(() => {
    if (!enabled || !normalizedRoomId) {
      lastSignatureRef.current = "";
      setCalendars([]);
      setLoading(false);
      setError("");
      return;
    }
    const cached = getCachedCalendars(normalizedRoomId);
    if (cached !== undefined) {
      lastSignatureRef.current = calendarProgressSignature(cached);
      setCalendars(cached);
      setLoading(false);
    } else {
      lastSignatureRef.current = "";
      setCalendars([]);
      setLoading(true);
    }
    const controller = new AbortController();
    void fetchCalendars(controller.signal);

    const unsubscribe = subscribeCalendarCache((changedRoomId) => {
      if ((changedRoomId || undefined) !== normalizedRoomId) return;
      const latest = getCachedCalendars(normalizedRoomId);
      if (latest !== undefined) {
        setCalendars(latest);
        setLoading(false);
      }
    });

    const onCalendarEvent = (event: Event) => {
      const detail = (event as CustomEvent<{ roomId?: string }>).detail;
      if (!detail?.roomId || detail.roomId === normalizedRoomId) {
        void fetchCalendars();
      }
    };

    window.addEventListener("folio:calendars-updated", onCalendarEvent);
    return () => {
      controller.abort();
      unsubscribe();
      window.removeEventListener("folio:calendars-updated", onCalendarEvent);
    };
  }, [enabled, normalizedRoomId, fetchCalendars]);

  const startedCalendars = useMemo(() => {
    const visible = calendars.filter(isVisibleStartedCalendar);
    // Keep newest first, with actively running schedules pinned at top.
    return [...visible].reverse().sort((a, b) => {
      const aRun = a.status === "running" ? 0 : 1;
      const bRun = b.status === "running" ? 0 : 1;
      return aRun - bRun;
    });
  }, [calendars]);

  const runningCount = useMemo(
    () => startedCalendars.filter((plan) => plan.status === "running").length,
    [startedCalendars],
  );

  useEffect(() => {
    if (!enabled || !normalizedRoomId || !pollRunning || runningCount === 0) return;
    const controller = new AbortController();
    let timer = 0;
    const tick = async () => {
      await fetchCalendars(controller.signal, true);
      if (!controller.signal.aborted) {
        timer = window.setTimeout(tick, 2500);
      }
    };
    timer = window.setTimeout(tick, 2500);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [enabled, normalizedRoomId, pollRunning, runningCount, fetchCalendars]);

  return {
    calendars,
    startedCalendars,
    runningCount,
    loading,
    error,
    refresh: () => fetchCalendars(),
  };
}
