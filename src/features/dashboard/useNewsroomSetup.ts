import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Workspace } from "../../types";

export const MIN_PROMPTS_TO_WRITE = 30;

type SavedDedupRun = {
  status?: string;
  input?: { origin?: string; brand?: { name?: string; attributes?: { name?: string } } };
  result?: { prompt_set?: { prompts?: { text?: string }[] } | null };
};

type WordPressStatus = {
  connected?: boolean;
};

export interface NewsroomSetupState {
  promptCount: number;
  hasEnoughPrompts: boolean;
  loaded: boolean;
  questionsDone: boolean;
  knowledgeDone: boolean;
  calendarDone: boolean;
  wordpressDone: boolean;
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
  const [wordpressConnected, setWordpressConnected] = useState(false);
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
      setWordpressConnected(false);
      setLoaded(false);
      return;
    }
    const controller = new AbortController();
    const headers = { "X-Folio-Newsroom": roomId };
    const brandName = (workspace?.brand?.name || "").trim().toLowerCase();

    Promise.allSettled([
      api<SavedDedupRun[]>("/b04/runs", { signal: controller.signal, headers }),
      api<unknown[]>("/content-calendars", { signal: controller.signal, headers }),
      api<WordPressStatus>("/wordpress", { signal: controller.signal, headers }),
    ]).then(([promptsRes, calendarsRes, wpRes]) => {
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
        setCalendarCount(calendarsRes.value.length);
      }

      if (wpRes.status === "fulfilled" && wpRes.value) {
        setWordpressConnected(!!wpRes.value.connected);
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
  const wordpressDone = wordpressConnected;
  const completed =
    (questionsDone ? 1 : 0) +
    (knowledgeDone ? 1 : 0) +
    (calendarDone ? 1 : 0) +
    (wordpressDone ? 1 : 0);

  return {
    promptCount,
    hasEnoughPrompts: questionsDone,
    loaded,
    questionsDone,
    knowledgeDone,
    calendarDone,
    wordpressDone,
    completed,
    total: 4,
    allDone: completed >= 4,
  };
}
