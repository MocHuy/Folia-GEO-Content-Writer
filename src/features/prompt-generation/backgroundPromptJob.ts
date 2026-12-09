import { useSyncExternalStore } from "react";
import { ApiError, sessionExpiryHandler } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import type { PromptResult } from "./types";

export type BackgroundPromptPhase =
  | "activating"
  | "generating"
  | "deduping"
  | "done"
  | "needs_review"
  | "error";

export interface BackgroundPromptJob {
  roomId: string;
  profile: BrandProfile;
  topics: string[];
  phase: BackgroundPromptPhase;
  progress: number;
  label: string;
  promptCount?: number;
  inputKey?: string;
  activated?: boolean;
  error?: string;
  updatedAt: number;
}

const jobs = new Map<string, BackgroundPromptJob>();
const listeners = new Set<() => void>();

function notify() {
  for (const listener of listeners) listener();
}

function setJob(roomId: string, next: BackgroundPromptJob) {
  jobs.set(roomId, next);
  notify();
}

function updateJob(roomId: string, patch: Partial<BackgroundPromptJob>) {
  const current = jobs.get(roomId);
  if (!current) return;
  jobs.set(roomId, { ...current, ...patch, updatedAt: Date.now() });
  notify();
}

function extractMessage(cause: unknown, fallback: string) {
  if (cause instanceof ApiError) {
    if (cause.payload && typeof cause.payload === "object" && "error" in cause.payload) {
      const inner = (cause.payload as { error?: unknown }).error;
      if (typeof inner === "string" && inner.trim()) return inner;
      if (inner && typeof inner === "object" && "message" in inner) {
        const msg = (inner as { message?: unknown }).message;
        if (typeof msg === "string" && msg.trim()) return msg;
      }
    }
    if (cause.message.trim()) return cause.message;
  }
  if (cause instanceof Error && cause.message.trim()) return cause.message;
  return fallback;
}

/**
 * Direct room-scoped fetch that does NOT abort when the global active newsroom
 * transitions during onboarding -> workspace entry.
 */
async function scopedRoomFetch<T>(
  roomId: string,
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const expireSession = sessionExpiryHandler();
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-Folio-Newsroom": roomId,
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Không kết nối được máy chủ khi sinh bộ câu hỏi.");
  }
  let result: unknown;
  try {
    result = await response.json();
  } catch {
    throw new Error("Máy chủ chưa phản hồi hợp lệ khi sinh bộ câu hỏi.");
  }
  if (response.status === 401) expireSession();
  if (!response.ok) {
    const errObj = result as { error?: string | { message?: string } };
    const message =
      typeof errObj?.error === "string"
        ? errObj.error
        : errObj?.error?.message || "Không thể hoàn tất sinh bộ câu hỏi.";
    throw new ApiError(response.status, message, result);
  }
  return result as T;
}

async function runJob(roomId: string) {
  const initial = jobs.get(roomId);
  if (!initial) return;
  const { profile, topics } = initial;
  const versionPath = `/brand-profiles/${encodeURIComponent(profile.id)}/versions/${profile.version}`;

  let activated = Boolean(initial.activated);
  let inputKey = initial.inputKey || "";
  let promptCount = initial.promptCount || 0;

  try {
    if (!activated) {
      updateJob(roomId, {
        phase: "activating",
        progress: 18,
        label: "Đang kích hoạt hồ sơ…",
        error: undefined,
      });
      try {
        const preview = await scopedRoomFetch<{ canActivate: boolean; baseBrandHash: string }>(
          roomId,
          `${versionPath}/preview`,
        );
        if (preview.canActivate) {
          await scopedRoomFetch(roomId, `${versionPath}/activate`, {
            method: "POST",
            body: JSON.stringify({
              confirm: true,
              expectedBrandHash: preview.baseBrandHash,
            }),
          });
        }
        activated = true;
        updateJob(roomId, { activated: true });
      } catch {
        // Activation failure must not block prompt generation for the saved v1 profile.
      }
    }

    if (!inputKey) {
      updateJob(roomId, {
        phase: "generating",
        progress: 45,
        label: `Đang sinh câu hỏi cho ${topics.length} chủ đề…`,
        error: undefined,
      });
      let promptResult: PromptResult | undefined;
      for (let attempt = 1; attempt <= 2; attempt += 1) {
        try {
          promptResult = await scopedRoomFetch<PromptResult>(roomId, `${versionPath}/prompts`, {
            method: "POST",
            body: JSON.stringify({ topics }),
          });
          break;
        } catch (cause) {
          const canRetry = attempt === 1 && cause instanceof ApiError && cause.status === 502;
          if (!canRetry) throw cause;
          updateJob(roomId, {
            phase: "generating",
            progress: 58,
            label: "Đang thử lại sinh câu hỏi (lần 2)…",
            error: undefined,
          });
        }
      }
      if (!promptResult || !promptResult.report?.passed || !promptResult.prompt_set?.prompts?.length) {
        throw new Error(
          "Bộ câu hỏi sinh ra chưa đạt đủ tiêu chí quy tắc. Bạn có thể thử lại trong mục Câu hỏi khách hàng.",
        );
      }
      promptCount = promptResult.prompt_set.prompts.length;
      const savedInput = await scopedRoomFetch<{ key: string }>(roomId, "/b04/inputs", {
        method: "POST",
        body: JSON.stringify({
          brand: profile,
          prompt_set: promptResult.prompt_set,
          origin: "user_supplied",
          ...(promptResult.suggestedSetName ? { set_name: promptResult.suggestedSetName } : {}),
        }),
      });
      inputKey = savedInput.key;
      updateJob(roomId, { inputKey, promptCount });
    }

    updateJob(roomId, {
      phase: "deduping",
      progress: 80,
      label: `Đang lọc trùng ${promptCount || ""} câu hỏi…`.replace(/\s+/g, " "),
      error: undefined,
    });
    const config = await scopedRoomFetch<{ workflow_revision: string }>(roomId, "/b04/config");
    const run = await scopedRoomFetch<{ status: string }>(roomId, "/b04/runs", {
      method: "POST",
      body: JSON.stringify({
        input_key: inputKey,
        request_id: "onboarding-" + inputKey.replace(/[^A-Za-z0-9-]/g, "-").slice(0, 56),
        max_refills: 3,
        refill_policy: "automatic",
        workflow_revision: config.workflow_revision,
        confirm_provider: true,
      }),
    });

    if (run.status === "passed") {
      updateJob(roomId, {
        phase: "done",
        progress: 100,
        label: promptCount > 0 ? `Đã lưu ${promptCount} câu hỏi` : "Đã lưu bộ câu hỏi",
      });
    } else {
      updateJob(roomId, {
        phase: "needs_review",
        progress: 100,
        label: "Cần rà soát lọc trùng",
      });
    }
    window.dispatchEvent(new CustomEvent("folio:prompts-updated", { detail: { roomId } }));
  } catch (cause) {
    updateJob(roomId, {
      phase: "error",
      label: "Sinh câu hỏi bị gián đoạn",
      error: extractMessage(cause, "Chưa hoàn tất sinh bộ câu hỏi khách hàng."),
    });
  }
}

export function startBackgroundPromptJob({
  roomId,
  profile,
  topics,
}: {
  roomId: string;
  profile: BrandProfile;
  topics: string[];
}) {
  setJob(roomId, {
    roomId,
    profile,
    topics,
    phase: "activating",
    progress: 12,
    label: "Đang chuẩn bị sinh câu hỏi…",
    updatedAt: Date.now(),
  });
  void runJob(roomId);
}

export function retryBackgroundPromptJob(roomId: string) {
  const current = jobs.get(roomId);
  if (!current) return;
  if (
    current.phase === "activating" ||
    current.phase === "generating" ||
    current.phase === "deduping"
  ) {
    return;
  }
  void runJob(roomId);
}

export function dismissBackgroundPromptJob(roomId: string) {
  if (jobs.delete(roomId)) notify();
}

export function isBackgroundPromptRunning(job: BackgroundPromptJob | undefined): boolean {
  return !!job && (job.phase === "activating" || job.phase === "generating" || job.phase === "deduping");
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useBackgroundPromptJob(roomId?: string): BackgroundPromptJob | undefined {
  return useSyncExternalStore(
    subscribe,
    () => (roomId ? jobs.get(roomId) : undefined),
    () => undefined,
  );
}
