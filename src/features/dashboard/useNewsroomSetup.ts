import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Workspace } from "../../types";
import { type Calendar, primeCalendarCache } from "../articles/ContentCalendar";

export const MIN_PROMPTS_TO_WRITE = 30;

type SavedDedupRun = {
  status?: string;
  input?: { origin?: string; brand?: { name?: string; attributes?: { name?: string } } };
  result?: { prompt_set?: { prompts?: { text?: string }[] } | null };
};

export interface NewsroomSetupState {
  promptCount: number;
  hasEnoughPrompts: boolean;
  loaded: boolean;
  questionsDone: boolean;
  knowledgeDone: boolean;
  calendarDone: boolean;
  completed: number;
  total: number;
  allDone: boolean;
}

export function useNewsroomSetup(
  roomId?: string | null,
  workspace?: Workspace | null,
): NewsroomSetupState {
  const [promptCount, setPromptCount] = useState(0);
  const [calendarCount, setCalendarCount] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    const onUpdated = (event: Event) => {
      const detail = (event as CustomEvent<{ roomId?: string }>).detail;
      if (!detail?.roomId || !roomId || detail.roomId === roomId) {
        setReloadTick((n) => n + 1);
      }
    };
    window.addEventListener("folio:prompts-updated", onUpdated);
    return () => window.removeEventListener("folio:prompts-updated", onUpdated);
  }, [roomId]);

  useEffect(() => {
    if (!roomId) {
      setPromptCount(0);
      setCalendarCount(0);
      setLoaded(false);
      return;
    }
    const controller = new AbortController();
    const headers = { "X-Folio-Newsroom": roomId };
    const brandName = (workspace?.brand?.name || "").trim().toLowerCase();

    Promise.allSettled([
      api<SavedDedupRun[]>("/b04/runs", { signal: controller.signal, headers }),
      api<unknown[]>("/content-calendars", { signal: controller.signal, headers }),
    ]).then(([promptsRes, calendarsRes]) => {
      if (controller.signal.aborted) return;

      // Only a set that passed B04 (30 questions, cosine below 0.9) opens the gate, the same sets
      // UC07 accepts for measurement; unfinished sets no longer add up across runs.
      if (promptsRes.status === "fulfilled" && Array.isArray(promptsRes.value)) {
        let best = 0;
        for (const run of promptsRes.value) {
          if (run.status !== "passed" || run.input?.origin === "fixture") continue;
          const runBrand = (run.input?.brand?.attributes?.name || run.input?.brand?.name || "")
            .trim()
            .toLowerCase();
          if (brandName && runBrand && runBrand !== brandName) continue;
          const texts = new Set((run.result?.prompt_set?.prompts ?? [])
            .map((prompt) => prompt?.text?.trim().toLowerCase())
            .filter(Boolean));
          best = Math.max(best, texts.size);
        }
        setPromptCount(best);
      }

      if (calendarsRes.status === "fulfilled" && Array.isArray(calendarsRes.value)) {
        primeCalendarCache(roomId, calendarsRes.value as Calendar[]);
        setCalendarCount(calendarsRes.value.length);
      }

      setLoaded(true);
    });

    return () => controller.abort();
  }, [roomId, workspace?.brand?.name, workspace?.articles?.length, workspace?.sourceMembershipCount, reloadTick]);

  const questionsDone = promptCount >= MIN_PROMPTS_TO_WRITE;
  const knowledgeDone =
    (workspace?.sourceMembershipCount ?? 0) > 0 ||
    (workspace?.sources?.some((s) => s.origin !== "brand-profile") ?? false);
  const calendarDone = calendarCount > 0 || (workspace?.articles?.length ?? 0) > 0;
  const completed =
    (questionsDone ? 1 : 0) +
    (knowledgeDone ? 1 : 0) +
    (calendarDone ? 1 : 0);

  return {
    promptCount,
    hasEnoughPrompts: questionsDone,
    loaded,
    questionsDone,
    knowledgeDone,
    calendarDone,
    completed,
    total: 3,
    allDone: completed >= 3,
  };
}
