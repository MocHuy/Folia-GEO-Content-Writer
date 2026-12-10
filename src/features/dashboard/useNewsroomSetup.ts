import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Workspace } from "../../types";

export const MIN_PROMPTS_TO_WRITE = 30;

type SavedPromptInput = {
  origin?: string;
  brand?: { name?: string; attributes?: { name?: string } };
  prompt_set?: { prompts?: { text?: string }[] };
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
      api<SavedPromptInput[]>("/b04/inputs", { signal: controller.signal, headers }),
      api<unknown[]>("/content-calendars", { signal: controller.signal, headers }),
      api<WordPressStatus>("/wordpress", { signal: controller.signal, headers }),
    ]).then(([promptsRes, calendarsRes, wpRes]) => {
      if (controller.signal.aborted) return;

      if (promptsRes.status === "fulfilled" && Array.isArray(promptsRes.value)) {
        const seen = new Set<string>();
        for (const item of promptsRes.value) {
          if (item.origin === "fixture") continue;
          const itemBrand = (item.brand?.attributes?.name || item.brand?.name || "")
            .trim()
            .toLowerCase();
          if (brandName && itemBrand && itemBrand !== brandName) continue;
          for (const prompt of item.prompt_set?.prompts ?? []) {
            const text = prompt?.text?.trim().toLowerCase();
            if (text) seen.add(text);
          }
        }
        setPromptCount(seen.size);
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
